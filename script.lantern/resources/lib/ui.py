import json
import os
import threading
import time
import traceback
import urllib.parse

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from . import accounts
from . import addons
from . import api as api_mod
from . import foryou
from . import lists
from . import phone
from . import qr
from . import smart
from . import update
from . import voice

ADDON = xbmcaddon.Addon()
PATH = xbmcvfs.translatePath(ADDON.getAddonInfo('path'))
DATA = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
MAL_FILE = foryou.mal_file(DATA)
BACK, MENU = (9, 10, 92), 117
FORMAT = {'TV': 'TV', 'TV_SHORT': 'Short', 'MOVIE': 'Movie', 'OVA': 'OVA', 'ONA': 'Web', 'SPECIAL': 'Special', 'MUSIC': 'Music'}
LISTS = ('mylist', 'watched', 'foryou')       # sorted and filtered here, not by AniList
RATE = [('Loved it', 95), ('Liked it', 80), ('It was okay', 60), ('Did not like it', 30), ('Skip rating', 0)]
RAIL = [('home', 'Home'), ('foryou', 'For you'), ('season', 'This season'), ('categories', 'Categories'), ('calendar', 'Calendar'), ('mylist', 'My list'), ('watched', 'Watched'),
        ('search', 'Search')]
VIEWS = [('Showcase', 'showcase'), ('Poster grid', 'grid'), ('List with details', 'list')]
VIEW_ID = {'showcase': 52, 'grid': 50, 'list': 51}
TRY = ['funny isekai', 'sad romance movie', 'like Death Note', '90s space', 'cooking']


def log(msg):
    xbmc.log('[Lantern] ' + msg, xbmc.LOGINFO)


class Store:
    """My list, view choices and recent searches."""

    def __init__(self):
        os.makedirs(DATA, exist_ok=True)
        self.path = os.path.join(DATA, 'store.json')
        try:
            self.d = api_mod.read_json(self.path)
        except (OSError, ValueError):
            self.d = {}
        for k, v in (('saved', {}), ('watched', {}), ('views', {}), ('recent', [])):
            self.d.setdefault(k, v)

    def save(self):
        api_mod.write_json(self.path, self.d)

    def toggle(self, m):
        k = str(m['id'])
        if k in self.d['saved']:
            del self.d['saved'][k]
        else:
            self.d['saved'][k] = {x: m.get(x) for x in m if x not in ('relations', 'recommendations', 'externalLinks', 'why')}
        self.save()
        return k in self.d['saved']

    def mark(self, m, score):
        """Marks a title as watched. A score of None removes the mark."""
        self.d['watched'].pop(str(m['id']), None)
        if score is not None:
            self.d['watched'][str(m['id'])] = {'media': lists.trim(m), 'score': score}
        self.save()

    def remember(self, text):
        text = text.strip()
        if len(text) > 2:
            self.d['recent'] = ([text] + [r for r in self.d['recent'] if r.lower() != text.lower()])[:5]
            self.save()


def adults():
    return ADDON.getSetting('adult') == 'true'


def title_of(m):
    t = m.get('title') or {}
    first, second = ('romaji', 'english') if ADDON.getSetting('titles') == '1' else ('english', 'romaji')
    return t.get(first) or t.get(second) or t.get('native') or 'Untitled'


def meta_of(m):
    bits = [FORMAT.get(m.get('format'), '')]
    if smart.year_of(m):
        bits.append(str(smart.year_of(m)))
    if m.get('episodes') and m.get('format') != 'MOVIE':
        bits.append('%d eps' % m['episodes'])
    elif m.get('format') == 'MOVIE' and m.get('duration'):
        bits.append('%d min' % m['duration'])
    if m.get('averageScore'):
        bits.append('%d%%' % m['averageScore'])
    return '  \u00b7  '.join(b for b in bits if b)


def plot_of(m):
    why = m.get('why') + '\n' if m.get('why') else ''
    if ADDON.getSetting('spoilers') == 'true':
        return why + 'Synopsis hidden. You can turn this off in Settings.'
    return why + (api_mod.clean(m.get('description')) or 'No synopsis yet.')


def item(m, badge=''):
    li = xbmcgui.ListItem(title_of(m), offscreen=True)
    cover = m.get('coverImage') or {}
    li.setArt({'poster': cover.get('extraLarge') or cover.get('large') or '',
               'backdrop': m.get('bannerImage') or cover.get('extraLarge') or ''})
    li.setProperties({'id': str(m['id']), 'meta': meta_of(m), 'genres': '  \u00b7  '.join((m.get('genres') or [])[:5]),
                      'plot': plot_of(m), 'badge': badge})
    return li


def plain(text, **props):
    li = xbmcgui.ListItem(text, offscreen=True)
    if props:
        li.setProperties({k: str(v) for k, v in props.items()})
    return li


def background(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


def rpc(method, **params):
    r = json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})))
    return r.get('result') or {}


def find_in_library(m):
    """Match against the Kodi library, which Jellyfin, Emby and Plex add-ons also fill."""
    want = {smart.split_season(smart.norm(n))[0] for n in smart.names(m)} - {''}
    movie = m.get('format') == 'MOVIE'
    kind, method = ('movies', 'VideoLibrary.GetMovies') if movie else ('tvshows', 'VideoLibrary.GetTVShows')
    best = (0, None)
    for x in rpc(method, properties=['originaltitle']).get(kind) or []:
        for t in (x.get('title') or x.get('label'), x.get('originaltitle')):
            n = smart.split_season(smart.norm(t))[0]
            for w in want:
                r = 1.0 if n == w else smart.SequenceMatcher(None, n, w).ratio() if n else 0
                if r > best[0]:
                    best = (r, x)
    if best[0] < .88:
        return None
    if movie:
        return 'PlayMedia(videodb://movies/titles/%d)' % best[1]['movieid']
    return 'ActivateWindow(Videos,videodb://tvshows/titles/%d/,return)' % best[1]['tvshowid']


def watch(media, store):
    """Streaming services for this title, then every video add-on installed in Kodi.
    Returns what to run once Lantern has closed, or None."""
    every = [l for l in media.get('externalLinks') or [] if l.get('url') and not l.get('isDisabled')]
    links = [l for l in every if l.get('type') == 'STREAMING']
    official = [l for l in every if l.get('type') != 'STREAMING' and (l.get('site') or '').lower() == 'official site']
    found = addons.installed()
    last = store.d.get('last_addon')
    found.sort(key=lambda a: a['id'] != last)      # the one used last goes first
    rows = [('addon', a) for a in found if a['id'] == last] + [('link', l) for l in links] + [('official', l) for l in official]
    rows += [('addon', a) for a in found if a['id'] != last] + [('more', None)]
    i = pick('Watch', rows)
    if i < 0:
        return None
    if rows[i][0] == 'more':
        known = {a['id'] for a in found}
        rows = [('addon', a) for a in addons.installed(('executable', 'audio')) if a['id'] not in known]
        if not rows:
            xbmcgui.Dialog().ok('Other add-ons', 'Kodi has no other add-ons that can be opened.')
            return None
        i = pick('Other add-ons', rows)
        if i < 0:
            return None
    kind, x = rows[i]
    if kind == 'addon':
        store.d['last_addon'] = x['id']
        store.save()
        title, movie = title_of(media), media.get('format') == 'MOVIE'
        return lambda: addons.send(x, title, movie, [title] + smart.names(media), smart.year_of(media))
    url = x['url']
    if kind == 'official':      # needs a web browser, which many TVs do not have
        i = xbmcgui.Dialog().select('Official site', ['Open in a web browser', 'Show the address'])
        if i < 0:
            return None
        if i == 1:
            xbmcgui.Dialog().ok('Official site', url)
            return None
    if urllib.parse.urlparse(url).scheme not in ('http', 'https') or any(ch in url for ch in '",()\\'):
        return None
    if xbmc.getCondVisibility('System.Platform.Android'):
        return 'StartAndroidActivity("","android.intent.action.VIEW","","%s")' % url
    xbmcgui.Dialog().ok(x['site'], url)
    return None


def pick(heading, rows):
    out = []
    for kind, x in rows:
        name, note, icon = {'addon': lambda: (x['name'], 'Search in this Kodi add-on', x['icon']),
                            'link': lambda: (x['site'], 'Streaming service', x.get('icon') or 'DefaultNetwork.png'),
                            'official': lambda: ('Official site' + (' (%s)' % x['language'] if x.get('language') else ''),
                                                 urllib.parse.urlparse(x['url']).netloc, 'DefaultNetwork.png'),
                            'more': lambda: ('Other add-ons', 'Program and music add-ons', 'DefaultAddon.png')}[kind]()
        li = xbmcgui.ListItem(name, note, offscreen=True)
        li.setArt({'icon': icon, 'thumb': icon})
        out.append(li)
    return xbmcgui.Dialog().select(heading, out, useDetails=True)


class TitleWindow(xbmcgui.WindowXMLDialog):
    api = store = media = None
    command = None      # Kodi command, or a function, to run once every Lantern window is closed

    def onInit(self):
        if getattr(self, 'ready', False):
            return
        self.ready, self.alive, self.row, self.tab = True, True, [], 0
        self.show_media(self.media)
        self.fill_buttons()
        self.getControl(210).addItems([plain('Watch order'), plain('More like this')])
        self.setFocusId(200)
        background(self.load)

    def show_media(self, m):
        cover = m.get('coverImage') or {}
        t = m.get('title') or {}
        other = [x for x in (t.get('english'), t.get('romaji'), t.get('native')) if x and x != title_of(m)]
        studio = ', '.join(s['name'] for s in ((m.get('studios') or {}).get('nodes') or [])[:2])
        for k, v in {'name': title_of(m), 'other': '  \u00b7  '.join(other), 'meta': '  \u00b7  '.join(x for x in (meta_of(m), studio) if x),
                     'genres': '  \u00b7  '.join(m.get('genres') or []), 'plot': plot_of(m),
                     'poster': cover.get('extraLarge') or cover.get('large') or '',
                     'backdrop': m.get('bannerImage') or ''}.items():
            self.setProperty(k, v)

    def fill_buttons(self):
        saved = str(self.media['id']) in self.store.d['saved']
        self.buttons = ['library', 'where', 'trailer', 'save', 'watched']
        c = self.getControl(200)
        pos = max(0, c.getSelectedPosition())
        c.reset()
        c.addItems([plain('My library'), plain('Watch'), plain('Trailer'), plain('Remove from list' if saved else 'Add to my list'),
                    plain('Watched \u2713' if str(self.media['id']) in self.store.d['watched'] else 'Mark as watched')])
        c.selectItem(pos)

    def load(self):
        try:
            self.media = dict(self.media, **self.api.detail(self.media['id']))
            if self.alive:
                self.show_media(self.media)
        except api_mod.ApiError as e:
            log(str(e))
        self.load_row(0)

    def load_row(self, tab):
        self.tab = tab
        c = self.getControl(211)
        c.reset()
        self.row = []
        self.setProperty('rowmessage', 'Loading')
        badges, msg = [], ''
        try:
            if tab == 0:
                row = self.api.watch_order(self.media['id'], smart.is_adult(self.media))
                badges = ['%d%s' % (i + 1, '  This one' if m['id'] == self.media['id'] else '') for i, m in enumerate(row)]
                if len(row) < 2:
                    msg = 'This one stands alone. Nothing to watch before or after it.'
            else:
                nodes = ((self.media.get('recommendations') or {}).get('nodes')) or []
                row = [n['mediaRecommendation'] for n in nodes if n.get('mediaRecommendation')]
                row = [m for m in row if m.get('type') == 'ANIME' and not m.get('isAdult')]
                msg = '' if row else 'No suggestions for this one yet.'
        except api_mod.ApiError as e:
            row, msg = [], str(e)
        if not self.alive or tab != self.tab:
            return
        self.row = row
        c.reset()
        c.addItems([item(m, badges[i] if badges else '') for i, m in enumerate(row)])
        self.setProperty('rowmessage', msg if not row or tab else '')

    def onClick(self, cid):
        if cid == 210:
            background(self.load_row, self.getControl(210).getSelectedPosition())
        elif cid == 211:
            i = self.getControl(211).getSelectedPosition()
            if 0 <= i < len(self.row) and self.row[i]['id'] != self.media['id']:
                self.command = open_title(self.api, self.store, self.row[i])
                if self.command:
                    self.finish()
                else:
                    self.fill_buttons()
        elif cid == 200:
            getattr(self, 'do_' + self.buttons[self.getControl(200).getSelectedPosition()])()

    def do_library(self):
        self.command = find_in_library(self.media)
        if self.command:
            self.finish()
        else:
            xbmcgui.Dialog().ok('Not in your library', 'Kodi has no match for this title. Titles from your own files, or from a '
                                'Jellyfin, Emby or Plex add-on that syncs to the Kodi library, show up here.')

    def do_where(self):
        self.command = watch(self.media, self.store)
        if self.command:
            self.finish()

    def do_trailer(self):
        t = self.media.get('trailer') or {}
        if t.get('site') != 'youtube' or not str(t.get('id', '')).replace('-', '').replace('_', '').isalnum():
            return xbmcgui.Dialog().ok('Trailer', 'There is no trailer listed for this title.')
        if not xbmc.getCondVisibility('System.HasAddon(plugin.video.youtube)'):
            return xbmcgui.Dialog().ok('Trailer', 'Trailers play through the YouTube add-on. Install it from the Kodi repository first.')
        self.command = 'PlayMedia(plugin://plugin.video.youtube/play/?video_id=%s)' % t['id']
        self.finish()

    def do_save(self):
        self.store.toggle(self.media)
        self.fill_buttons()

    def do_watched(self):
        have = str(self.media['id']) in self.store.d['watched']
        i = xbmcgui.Dialog().select('How was it?', [n for n, _ in RATE] + (['Remove from watched'] if have else []))
        if i >= 0:
            self.store.mark(self.media, RATE[i][1] if i < len(RATE) else None)
            self.fill_buttons()
            if i < len(RATE):
                background(report, self.media, RATE[i][1])

    def finish(self):
        self.alive = False
        self.close()

    def onAction(self, action):
        if action.getId() in BACK:
            self.finish()


def open_title(api, store, media):
    w = TitleWindow('lantern-title.xml', PATH, 'Default', '1080i')
    w.api, w.store, w.media = api, store, media
    w.doModal()
    cmd = w.command
    del w
    return cmd


class ConnectWindow(xbmcgui.WindowXMLDialog):
    page, code = None, ''

    def onInit(self):
        if getattr(self, 'ready', False):
            return
        self.ready = self.alive = True
        self.setProperty('qr', self.code)
        self.setProperty('address', self.page.url)
        self.setProperty('status', 'Waiting for your phone')
        self.getControl(300).addItems([plain('Close')])
        self.setFocusId(300)
        background(self.wait)

    def wait(self):
        mon, end = xbmc.Monitor(), time.time() + 900
        while self.alive and time.time() < end:
            if self.page.done.is_set():
                self.setProperty('status', 'Got it. Loading your lists.')
                mon.waitForAbort(1.5)
                break
            if mon.waitForAbort(.3):
                break
        if self.alive:
            self.finish()

    def finish(self):
        self.alive = False
        self.close()

    def onClick(self, cid):
        self.finish()

    def onAction(self, action):
        if action.getId() in BACK:
            self.finish()


class PhoneSignIn:
    """What the phone page needs to sign in to AniList and MyAnimeList."""

    def __init__(self, helper, services):
        self.acc = accounts.Accounts(DATA, helper)
        self.secret, self.print = accounts.new_secret()
        self.services = {s: accounts.LABEL[s] for s in services}
        self.names = self.acc.names

    def link(self, service, back):
        return accounts.lan_link(self.acc.helper, service, self.print, back)

    def finish(self, sealed):
        try:
            if not accounts.looks_sealed(sealed):
                raise ValueError
            service, name = self.acc.finish(sealed, self.secret)
        except (OSError, ValueError, KeyError, TypeError, accounts.SignIn) as e:
            log('Sign-in did not finish: ' + type(e).__name__)
            raise ValueError('Signing in did not finish. Please try again.')
        ADDON.setSetting(service, name)
        return accounts.LABEL[service], name

    def sign_out(self, service):
        self.acc.sign_out(service)
        ADDON.setSetting(service, '')


def report(media, score):
    """Sends a title marked as watched to the signed-in accounts. Adult titles stay in Lantern."""
    if ADDON.getSetting('report') == 'false' or smart.is_adult(media):
        return
    acc = accounts.Accounts(DATA, lists.helper_address(DATA))
    if not acc.names():
        return
    acc.report(media, score)
    tell_sent(acc, *acc.flush())


def tell_sent(acc, sent, problems):
    names = lambda which: ' and '.join(accounts.LABEL[s] for s in which)
    ended = [s for s in problems if acc.ended(s)]
    if ended:
        text = 'Sign in to %s again: Watched > Connect accounts.' % names(ended)
    elif problems:
        text = '%s could not be updated right now.' % names(problems)
    elif sent:
        text = 'Saved to %s.' % names(sent)
    else:
        return
    log(text)
    xbmcgui.Dialog().notification('Lantern', text, xbmcgui.NOTIFICATION_INFO, 4000)


def connect():
    """Shows a QR code that opens a page on the phone for account names. True if something was sent."""
    address = phone.local_address(xbmc.getIPAddress())
    if not address:
        xbmcgui.Dialog().ok('Connect accounts', 'This device is not on a home network. You can type the names in Settings > Watch history instead.')
        return False

    helper = lists.helper_address(DATA)
    services = accounts.available(helper)

    def save(names, sent, forget):
        note = ''
        if sent:
            found = lists.parse_mal_export(sent)
            os.makedirs(DATA, exist_ok=True)
            api_mod.write_json(MAL_FILE, found)
            note = 'Got %d titles from MyAnimeList.' % len(found)
        elif forget and os.path.exists(MAL_FILE):
            os.remove(MAL_FILE)
        for k, v in names.items():
            ADDON.setSetting(k, v)
        return note
    page = phone.Page(address, {k: ADDON.getSetting(k) for k, _ in phone.FIELDS}, save, os.path.exists(MAL_FILE), bool(helper), PhoneSignIn(helper, services) if services else None)
    code = os.path.join(DATA, 'connect-%s.png' % page.token)      # a new name each time, because Kodi keeps old pictures
    try:
        os.makedirs(DATA, exist_ok=True)
        qr.png(page.url, code)
        w = ConnectWindow('lantern-connect.xml', PATH, 'Default', '1080i')
        w.page, w.code = page, code
        w.doModal()
        del w
        return page.done.is_set() or page.changed
    finally:
        page.close()
        if os.path.exists(code):
            os.remove(code)


KEYS = list('abcdefghijklmnopqrstuvwxyz0123456789')


class MainWindow(xbmcgui.WindowXML):
    command = None

    def onInit(self):
        if getattr(self, 'ready', False):
            return      # Kodi calls this again when a video or dialog closes
        self.ready, self.alive = True, True
        self.api, self.store = api_mod.Api(DATA), Store()
        self.history = lists.History(DATA, self.api)
        self.token, self.items, self.section, self.cats = 0, [], '', []
        self.filters, self.sort, self.next_page, self.more = {}, 'TRENDING_DESC', 1, False
        self.query, self.results, self.all_results, self.sfilters, self.ssort = '', [], [], {}, None
        self.day, self.schedule, self.index = 0, [], smart.Index()
        self.getControl(70).addItems([plain(k.upper()) for k in KEYS])
        self.getControl(76).addItems([plain('Space'), plain('Delete')])
        self.getControl(78).addItems([plain('Voice search')])
        self.getControl(9001).addItems([plain('Settings')])
        self.setProperty('voice', '1' if voice.available() else '')
        background(self.load_index)
        self.go('home')

    def load_index(self):
        self.index.add(self.api.load_index())
        for m in list(self.store.d['saved'].values()):
            if not smart.is_adult(m):       # these stay out of search
                self.index.add([m])

    # ----- layout helpers -----
    def fill_rail(self):
        c = self.getControl(9000)
        pos = max(0, c.getSelectedPosition())
        c.reset()
        c.addItems([plain(n, on='1' if k == self.section else '') for k, n in RAIL])
        c.selectItem(pos)

    @property
    def view(self):
        """The view picked for this page by holding OK, else the one from Settings."""
        chosen = {'1': 'showcase', '2': 'grid', '3': 'list'}.get(xbmcaddon.Addon().getSetting('view'))
        return self.store.d['views'].get(self.section) or chosen or ('showcase' if self.section == 'home' else 'grid')

    def open_settings(self):
        before = xbmcaddon.Addon().getSetting('view')
        ADDON.openSettings()
        if xbmcaddon.Addon().getSetting('view') == before:
            return
        self.store.d['views'] = {}      # a new choice there is for every page
        self.store.save()
        if self.section != 'search' and not (self.section == 'categories' and not self.cats):
            self.setProperty('view', self.view)
            self.render()

    def go(self, section, cats=()):
        self.section, self.cats = section, list(cats)
        self.filters, self.day = {}, 0
        self.sort = {'home': 'TRENDING_DESC', 'mylist': None, 'watched': None, 'foryou': None}.get(section, 'POPULARITY_DESC')
        self.items = []
        self.setProperty('message', '')
        self.setProperty('count', '')
        self.fill_rail()
        if section == 'categories' and not cats:
            self.token += 1
            self.setProperty('title', 'Categories')
            self.setProperty('chips', '')
            self.setProperty('busy', '')
            c = self.getControl(74)
            c.reset()
            c.addItems([plain(n, group=g) for n, g, _ in smart.categories(adults())])
            self.setProperty('view', 'categories')
            self.focus(74)
        elif section == 'search':
            self.token += 1
            self.setProperty('title', 'Search')
            self.setProperty('chips', '')
            self.setProperty('busy', '')
            self.setProperty('view', 'search')
            self.fill_search_chips()
            self.fill_suggestions()
            self.show_results()
            self.focus(78 if self.getProperty('voice') else 70)
        else:
            self.setProperty('title', '  +  '.join(cats) if cats else dict(RAIL)[section])
            self.setProperty('chips', '1')
            self.setProperty('view', self.view)
            self.fill_chips()
            self.reload()

    def focus(self, cid):
        for _ in range(20):     # a control can't take focus until its visible state has been applied
            if xbmc.getCondVisibility('Control.IsVisible(%d)' % cid):
                break
            xbmc.sleep(25)
        self.setFocusId(cid)

    # ----- chips -----
    def fill_chips(self):
        c = self.getControl(73)
        pos = max(0, c.getSelectedPosition())
        c.reset()
        if self.section == 'calendar':
            now = time.time()
            self.chips = list(range(7))
            c.addItems([plain('Today' if d == 0 else time.strftime('%A', time.localtime(now + d * 86400)), on='1' if d == self.day else '') for d in self.chips])
        else:
            self.chips = (['connect'] if self.section in ('watched', 'foryou') else []) + ['sort', 'mix', 'type', 'year', 'length', 'status']
            names = {'connect': 'Connect accounts', 'sort': dict((v, k) for k, v in smart.SORTS).get(self.sort, 'Best match' if self.section == 'foryou' else 'Recently added'),
                     'mix': 'Mix categories' if len(self.cats) < 2 else '%d categories' % len(self.cats)}
            c.addItems([plain(names.get(k) or self.filters.get(k + '_name') or self.choices(k)[0][0],
                              on='1' if self.filters.get(k) or (k == 'mix' and len(self.cats) > 1) else '') for k in self.chips])
        c.selectItem(min(pos, len(self.chips) - 1))

    @staticmethod
    def choices(kind):
        return {'type': smart.TYPES, 'year': smart.year_choices(), 'length': smart.LENGTHS, 'status': smart.STATUSES}[kind]

    def pick_filter(self, kind, filters):
        """Returns True if something changed."""
        heading = {'type': 'Type', 'year': 'Year', 'length': 'Length', 'status': 'Status'}[kind]
        ch = self.choices(kind)
        i = xbmcgui.Dialog().select(heading, [n for n, _ in ch])
        if i < 0:
            return False
        filters[kind], filters[kind + '_name'] = ch[i][1], ch[i][0] if i else None
        return True

    def chip(self):
        k = self.chips[self.getControl(73).getSelectedPosition()]
        if self.section == 'calendar':
            self.day = k
            self.fill_chips()
            return self.show_day()
        if k == 'connect':
            if connect():
                self.reload(keep_focus=True)
            return
        if k == 'sort':
            sorts = ([('Best match' if self.section == 'foryou' else 'Recently added', None)] if self.section in LISTS else []) + [s for s in smart.SORTS if self.section not in LISTS or s[1] != 'TRENDING_DESC']
            i = xbmcgui.Dialog().select('Sort by', [n for n, _ in sorts])
            if i < 0:
                return
            self.sort = sorts[i][1]
        elif k == 'mix':
            all_names = [n for n, _, _ in smart.categories(adults() or smart.ADULT in self.cats)]
            r = xbmcgui.Dialog().multiselect('Show titles that fit all of these', all_names, preselect=[all_names.index(x) for x in self.cats])
            if r is None:
                return
            self.cats = [all_names[i] for i in r]
            self.setProperty('title', '  +  '.join(self.cats) or dict(RAIL)[self.section])
        elif not self.pick_filter(k, self.filters):
            return
        self.fill_chips()
        self.reload(keep_focus=True)

    # ----- loading and showing titles -----
    def reload(self, keep_focus=False):
        self.items, self.next_page, self.more = [], 1, False
        self.getControl(VIEW_ID[self.view]).reset()
        self.setProperty('count', '')
        self.token += 1
        background(self.load, self.token, not keep_focus)

    def load(self, token, take_focus=False):
        self.setProperty('busy', '1')
        self.setProperty('message', '')
        start, msg = len(self.items), ''
        try:
            if self.section == 'mylist':
                got = self.my_list()
                msg = 'Nothing here yet. Open any title and choose Add to my list, or enter your AniList name in Settings.'
            elif self.section == 'watched':
                got = self.watched_list()
                msg = 'Nothing here yet. Open a title and choose Mark as watched, or use Connect accounts above.'
            elif self.section == 'foryou':
                got = self.for_you(token, take_focus)
                if self.items:
                    return
                msg = 'Lantern needs to know what you have watched. Mark a few titles as watched, or use Connect accounts above.'
            elif self.section == 'calendar':
                t = time.localtime()
                midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
                schedule = self.api.calendar(int(midnight), int(midnight + 7 * 86400))
                if token == self.token:
                    self.schedule = schedule
                    self.show_day()
                    if take_focus:
                        self.focus(VIEW_ID[self.view] if self.items else 73)
                return
            else:
                now = time.localtime()
                season = (['WINTER', 'SPRING', 'SUMMER', 'FALL'][(now.tm_mon - 1) // 3], now.tm_year) if self.section == 'season' else None
                got, page, more = self.api.browse(self.next_page, self.cats, self.filters, self.sort, season)
                if token != self.token:
                    return
                self.next_page, self.more = page, more
                msg = 'Nothing fits all of those. Try removing a filter.'
        except api_mod.ApiError as e:
            got, msg = [], str(e)
        except Exception:
            log(traceback.format_exc())
            got, msg = [], 'Something went wrong. The Kodi log has the details.'
        finally:
            if token == self.token:
                self.setProperty('busy', '')
        if token != self.token or not self.alive:
            return
        have = {self.entry(m)[0]['id'] for m in self.items}
        self.items += [m for m in got if self.entry(m)[0]['id'] not in have]
        self.render(start)
        self.setProperty('message', '' if self.items else msg)
        if take_focus:
            self.focus(VIEW_ID[self.view] if self.items else 73)

    @staticmethod
    def entry(x):
        return x if isinstance(x, tuple) else (x, '')

    def render(self, start=0, select=None):
        c = self.getControl(VIEW_ID[self.view])
        if start and c.size() > start:
            c.removeItem(start)     # the old "Show more" tile
        elif not start:
            c.reset()
        c.addItems([item(*self.entry(m)) for m in self.items[start:]])
        if self.more and self.items:
            c.addItem(plain('Show more', meta='Load the next set'))
        if select is not None:
            c.selectItem(select)
        elif start:
            c.selectItem(start if len(self.items) > start else max(0, start - 1))
        self.setProperty('count', '%d%s titles' % (len(self.items), '+' if self.more else '') if self.items else '')

    def my_list(self):
        out = [(m, '') for m in reversed(list(self.store.d['saved'].values())) if adults() or not smart.is_adult(m)]
        known = {m['id'] for m, _ in out}
        for m, e in self.seen():
            if m['id'] not in known and e['status'] in (lists.NOW, lists.PLANNED):
                out.append((m, 'Seen %d' % e['progress'] if e['progress'] else 'Planned' if e['status'] == lists.PLANNED else ''))
        return self.arrange(out)

    def arrange(self, rows):
        badge = {m['id']: b for m, b in rows}
        keep = [m for m, _ in rows if smart.keep(m, self.filters, self.cats)]
        return [(m, badge[m['id']]) for m in smart.order(keep, self.sort)]

    def seen(self):
        """Everything on the person's lists, read again if it is over an hour old."""
        use, acc = foryou.sources(DATA, ADDON.getSetting, log)
        if acc.d['waiting']:
            tell_sent(acc, *acc.flush())
        self.history.refresh(use)
        for p in self.history.problems:
            log(p)
            xbmcgui.Dialog().notification('Lantern', p)
        marked = {i: x for i, x in self.store.d['watched'].items() if adults() or not smart.is_adult(x['media'])}
        return self.history.all(marked)

    def watched_list(self):
        rows = []
        for m, e in self.seen():
            if e['status'] != lists.PLANNED:
                state = {lists.DONE: 'Watched', lists.NOW: 'Seen %d' % e['progress'], lists.PAUSED: 'On hold', lists.DROPPED: 'Dropped'}[e['status']]
                rows.append((m, '%s  %d%%' % (state, e['score']) if e['score'] else state))
        return self.arrange(rows)

    def for_you(self, token, take_focus):
        """Shows the picks worked out last time at once. New ones are added after them when they are ready."""
        marked = self.store.d['watched']
        saved = foryou.Saved(DATA, ADDON.getSetting)
        mine = lambda rows, skip: self.arrange([(m, '%d%% match' % p) for m, p in rows if m['id'] not in skip])
        rows = mine(saved.rows, {m['id'] for m, _ in self.history.all(marked)})
        if rows:
            if token != self.token or not self.alive:
                return []
            self.items = list(rows)
            self.render()
            if take_focus:
                self.focus(VIEW_ID[self.view])
            if saved.current(marked):
                return []
        try:
            fresh = foryou.work_out(self.api, self.seen(), self.index.media.values(), log)
        except Exception:
            if not rows:
                raise
            log(traceback.format_exc())     # what is on screen still stands
            return []
        if fresh:
            saved.write(fresh, marked)
        if not rows:
            return mine(fresh, ())
        extra = mine(fresh, {m['id'] for m, _ in rows})
        if extra and token == self.token and self.alive:
            self.items += extra
            self.getControl(VIEW_ID[self.view]).addItems([item(*x) for x in extra])     # leaves the focus where it is
            self.setProperty('count', '%d titles' % len(self.items))
        return []

    def show_day(self):
        t = time.localtime(time.time() + self.day * 86400)
        day = (t.tm_year, t.tm_yday)
        self.items = []
        for s in self.schedule:
            at = time.localtime(s['airingAt'])
            if (at.tm_year, at.tm_yday) == day:
                self.items.append((s['media'], '%s  Ep %d' % (time.strftime('%I:%M %p', at).lstrip('0'), s['episode'])))
        self.more = False
        self.render()
        self.setProperty('message', '' if self.items else 'Nothing airs on this day.')

    def change_view(self):
        if self.section in ('search', '') or (self.section == 'categories' and not self.cats):
            return
        i = xbmcgui.Dialog().select('View', [n for n, _ in VIEWS], preselect=[v for _, v in VIEWS].index(self.view))
        if i >= 0:
            self.set_view(i)

    def set_view(self, i):
        if VIEWS[i][1] == self.view:
            return
        pos = max(0, self.getControl(VIEW_ID[self.view]).getSelectedPosition())
        self.store.d['views'][self.section] = VIEWS[i][1]
        self.store.save()
        self.setProperty('view', self.view)
        self.render(select=pos)
        if self.items:
            self.focus(VIEW_ID[self.view])

    def hold_menu(self):
        """Holding OK, or the menu key: Watch and My list for the title in focus, then the views."""
        cid, media = self.getFocusId(), None
        if cid in (50, 51, 52, 71):
            pos, rows = self.getControl(cid).getSelectedPosition(), self.results if cid == 71 else self.items
            media = self.entry(rows[pos])[0] if 0 <= pos < len(rows) else None
        if not media:
            return self.change_view()
        views = [] if cid == 71 else VIEWS
        saved = str(media['id']) in self.store.d['saved']
        i = xbmcgui.Dialog().select(title_of(media), ['Watch', 'Remove from list' if saved else 'Add to my list'] + [n for n, _ in views])
        if i > 1:
            self.set_view(i - 2)
        elif i == 1:
            self.store.toggle(media)
            if self.section == 'mylist':
                self.reload(keep_focus=True)
            else:
                xbmcgui.Dialog().notification('Lantern', '%s: %s' % ('Removed from My list' if saved else 'Added to My list', title_of(media)), xbmcgui.NOTIFICATION_INFO, 2500)
        elif i == 0:
            self.watch_now(media)

    def watch_now(self, media):
        self.setProperty('busy', '1')
        try:
            media = dict(media, **self.api.detail(media['id']))     # streaming services and official site
        except api_mod.ApiError as e:
            log(str(e))         # the add-ons still work
        finally:
            self.setProperty('busy', '')
        cmd = watch(media, self.store)
        if cmd:
            self.command = cmd
            self.quit()

    # ----- search -----
    def fill_suggestions(self):
        recent = self.store.d['recent']
        self.suggest = recent or TRY
        self.setProperty('hint', 'Recent searches' if recent else 'Try one of these')
        c = self.getControl(72)
        c.reset()
        c.addItems([plain(s) for s in self.suggest])

    def fill_search_chips(self):
        c = self.getControl(77)
        pos = max(0, c.getSelectedPosition())
        c.reset()
        self.schips = ['sort', 'type', 'year', 'status']
        names = {'sort': dict((v, k) for k, v in smart.SORTS).get(self.ssort, 'Best match')}
        c.addItems([plain(names.get(k) or self.sfilters.get(k + '_name') or self.choices(k)[0][0], on='1' if self.sfilters.get(k) else '') for k in self.schips])
        c.selectItem(pos)

    def search_chip(self):
        k = self.schips[self.getControl(77).getSelectedPosition()]
        if k == 'sort':
            sorts = [('Best match', None)] + smart.SORTS[1:]
            i = xbmcgui.Dialog().select('Sort by', [n for n, _ in sorts])
            if i < 0:
                return
            self.ssort = sorts[i][1]
        elif not self.pick_filter(k, self.sfilters):
            return
        self.fill_search_chips()
        self.show_results()

    def set_query(self, q):
        self.query = q[:60]
        self.setProperty('query', self.query)
        self.token += 1
        background(self.run_search, self.token)

    def voice_search(self):
        said = voice.ask()
        if said:
            self.set_query(said)
            background(self.focus_results, self.token)

    def focus_results(self, token):
        """After speaking, move to the first match unless the user has gone elsewhere."""
        for _ in range(40):
            time.sleep(.15)
            if token != self.token or not self.alive or self.getFocusId() != 78:
                return
            if self.results:
                return self.focus(71)

    def run_search(self, token):
        """Local titles right away, then AniList once typing pauses."""
        q = self.query.strip()
        parsed = smart.parse(q)
        self.setProperty('understood', smart.understood(parsed) if q else '')
        self.setProperty('message', '')
        if len(q) < 2:
            self.all_results = []
            return self.show_results()
        time.sleep(.12)
        if token != self.token:
            return
        found = self.index.search(q)
        if token != self.token:
            return
        self.all_results = found
        self.show_results()
        time.sleep(.7)
        if token != self.token or not self.alive:
            return
        self.setProperty('busy', '1')
        msg, extra = 'No match. Try fewer words, or describe the story.', []
        try:
            text = parsed['like'] or parsed['title']
            if parsed['season']:
                text += ' season %d' % parsed['season']
            extra = self.api.search(text)
            if parsed['cats'] and not parsed['like']:
                extra += self.api.browse(1, parsed['cats'], {'year': parsed['years'], 'type': parsed['format']}, 'POPULARITY_DESC')[0]
        except api_mod.ApiError as e:
            msg = str(e)
        if token != self.token or not self.alive:
            return
        self.setProperty('busy', '')
        self.index.add(extra)
        merged = self.index.search(q)
        have = {m['id'] for m in merged}
        if not parsed['like']:      # AniList may know a name we could not match
            merged += [m for m in extra if m['id'] not in have][:10]
        if [m['id'] for m in merged] != [m['id'] for m in self.all_results]:
            self.all_results = merged
            self.show_results()
        self.setProperty('message', '' if self.results else msg)

    def show_results(self):
        c = self.getControl(71)
        self.results = smart.order([m for m in self.all_results if smart.keep(m, self.sfilters)], self.ssort)
        pos = c.getSelectedPosition()
        c.reset()
        c.addItems([item(m) for m in self.results])
        if 0 < pos < len(self.results):
            c.selectItem(pos)
        self.setProperty('count', '%d matches' % len(self.results) if self.results else '')

    # ----- input -----
    def launch(self, media):
        before = json.dumps(self.store.d['watched'])
        cmd = open_title(self.api, self.store, media)
        if cmd:
            self.command = cmd
            self.quit()
        elif self.section == 'mylist' or self.section in LISTS and before != json.dumps(self.store.d['watched']):
            self.reload(keep_focus=True)

    def onClick(self, cid):
        try:
            self.clicked(cid)
        except Exception:
            log(traceback.format_exc())
            xbmcgui.Dialog().notification('Lantern', 'That did not work. The Kodi log has the details.')

    def clicked(self, cid):
        pos = self.getControl(cid).getSelectedPosition() if cid in (9000, 50, 51, 52, 70, 71, 72, 73, 74, 76, 77) else -1
        if cid == 9000:
            self.go(RAIL[pos][0])
        elif cid == 9001:       # slides out when pressing left on the menu
            self.open_settings()
            self.setFocusId(9000)
        elif cid in (50, 51, 52):
            if pos == len(self.items) and self.more:
                self.token += 1
                background(self.load, self.token)
            elif 0 <= pos < len(self.items):
                self.launch(self.entry(self.items[pos])[0])
        elif cid == 73:
            self.chip()
        elif cid == 74:
            self.go('categories', [self.getControl(74).getSelectedItem().getLabel()])
        elif cid == 70:
            self.set_query(self.query + KEYS[pos])
        elif cid == 76:
            self.set_query(self.query[:-1] if pos else self.query + ' ')
        elif cid == 78:
            self.voice_search()
        elif cid == 72:
            self.set_query(self.suggest[pos])
        elif cid == 77:
            self.search_chip()
        elif cid == 71 and 0 <= pos < len(self.results):
            self.store.remember(self.query)
            self.fill_suggestions()
            self.launch(self.results[pos])

    def onAction(self, action):
        a = action.getId()
        if a in BACK:
            if self.section == 'categories' and self.cats:
                self.go('categories')
            elif self.getFocusId() != 9000:
                self.setFocusId(9000)
            else:
                self.quit()
        elif a == MENU:
            self.hold_menu()

    def quit(self):
        self.alive = False
        self.token += 1
        self.close()


def run():
    home = xbmcgui.Window(10000)
    if home.getProperty('lantern.open'):
        return
    home.setProperty('lantern.open', '1')
    try:
        fresh = ADDON.getSetting('updates') != 'false' and update.run(Store())
    except Exception:
        log(traceback.format_exc())
        fresh = False
    if fresh:
        home.clearProperty('lantern.open')
        return xbmc.executebuiltin('RunScript(script.lantern)')
    w = MainWindow('lantern-main.xml', PATH, 'Default', '1080i')
    try:
        w.doModal()
        cmd = w.command
    finally:
        home.clearProperty('lantern.open')
        del w
    if callable(cmd):
        cmd()
    elif cmd:
        xbmc.executebuiltin(cmd)
