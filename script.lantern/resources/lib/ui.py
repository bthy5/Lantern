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
from . import ask as ask_mod
from . import choice
from . import dubs
from . import foryou
from . import home
from . import legal
from . import lists
from . import match
from . import panels
from . import people
from . import phone
from . import progress
from . import qr
from . import smart
from . import track
from . import update
from . import voice
from . import year as year_mod
from .panels import glyph, row

ADDON = xbmcaddon.Addon()
PATH = xbmcvfs.translatePath(ADDON.getAddonInfo('path'))
BASE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
DATA = people.People(BASE).folder()     # the files of whoever is watching
MAL_FILE = foryou.mal_file(DATA)
DUBS = dubs.Dubs(BASE)
READING = threading.RLock()             # held while lists are being read, so nobody takes over halfway
BACK, MENU = (9, 10, 92), 117
FORMAT = {'TV': 'TV', 'TV_SHORT': 'Short', 'MOVIE': 'Movie', 'OVA': 'OVA', 'ONA': 'Web', 'SPECIAL': 'Special', 'MUSIC': 'Music'}
LISTS = ('mylist', 'watched', 'foryou')       # sorted and filtered here, not by AniList
RATE = [('Loved it', 95, 'heart'), ('Liked it', 80, 'up'), ('It was okay', 60, 'level'), ('Did not like it', 30, 'down'), ('Skip rating', 0, 'minus')]
RAIL = [('home', 'Home', 'home'), ('foryou', 'For you', 'spark'), ('season', 'This season', 'leaf'), ('categories', 'Categories', 'tiles'), ('calendar', 'Calendar', 'calendar'),
        ('mylist', 'My list', 'bookmark'), ('watched', 'Watched', 'check'), ('search', 'Search', 'search')]
TITLE = {k: n for k, n, _ in RAIL}
VIEWS = [('Showcase', 'showcase', 'One title large, with its story'), ('Poster grid', 'grid', 'Seven to a row'), ('Large posters', 'large', 'Five to a row, easy to see from the sofa'),
         ('Small posters', 'small', 'Ten to a row, for long lists'), ('Posters with details', 'details', 'The story of the one in focus beside them'),
         ('Wide cards', 'cards', 'Landscape pictures with the name on them'), ('List with details', 'list', 'Names in full, one under the other')]
REMEMBERED = {'unseen': 'hide_seen', 'voice': 'voice'}      # filters that stay on from page to page
SLOTS = (61, 62, 63)        # the rows above Trending on Home
VIEW_ID = {'showcase': 52, 'grid': 50, 'list': 51, 'large': 53, 'small': 54, 'details': 55, 'cards': 56}
VIEW_SETTING = {'1': 'showcase', '2': 'grid', '3': 'list', '4': 'large', '5': 'small', '6': 'details', '7': 'cards'}
GROUPS = ['Worlds', 'Action', 'Feel-good', 'Dark', 'Made for', 'Adults only']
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
        if k in self.d['saved'] and ADDON.getSetting('report') != 'false' and ADDON.getSetting('sync') == 'true':
            background(plan_to_watch, m)
        return k in self.d['saved']

    def mark(self, m, score):
        """Marks a title as watched. A score of None removes the mark."""
        self.d['watched'].pop(str(m['id']), None)
        if score is not None:
            self.d['watched'][str(m['id'])] = {'media': lists.trim(m), 'score': score, 'at': time.time()}
        else:
            progress.Progress(DATA).forget(m)
        self.save()

    def remember(self, text):
        text = text.strip()
        if len(text) > 2:
            self.d['recent'] = ([text] + [r for r in self.d['recent'] if r.lower() != text.lower()])[:5]
            self.save()


def take_over(who):
    """Someone else is watching now."""
    global DATA, MAL_FILE
    held = READING.acquire(timeout=10)
    try:
        everyone = people.People(BASE)
        everyone.switch(who, ADDON.getSetting, ADDON.setSetting)
        DATA = everyone.folder()
        MAL_FILE = foryou.mal_file(DATA)
        track.send_off(None, '')
    finally:
        if held:
            READING.release()


def who_is_watching():
    """Asked when Lantern opens, once more than one person uses it. Back keeps the last one."""
    everyone = people.People(BASE)
    if len(everyone.d['list']) < 2:
        return
    ids = [p['id'] for p in everyone.d['list']]
    i = panels.choose('Who is watching?', [row(p['name'], 'person') for p in everyone.d['list']], ids.index(everyone.d['now']))
    if i >= 0:
        take_over(ids[i])


def adults():
    return ADDON.getSetting('adult') == 'true'


def title_of(m):
    t = m.get('title') or {}
    first, second = ('romaji', 'english') if ADDON.getSetting('titles') == '1' else ('english', 'romaji')
    return t.get(first) or t.get(second) or t.get('native') or 'Untitled'


def clock(t):
    return time.strftime('%I:%M %p', t).lstrip('0')


def meta_of(m, voice=True):
    bits = [FORMAT.get(m.get('format'), '')]
    if smart.year_of(m):
        bits.append(str(smart.year_of(m)))
    if m.get('episodes') and m.get('format') != 'MOVIE':
        bits.append('%d eps' % m['episodes'])
    elif m.get('format') == 'MOVIE' and m.get('duration'):
        bits.append('%d min' % m['duration'])
    if m.get('averageScore'):
        bits.append('%d%%' % m['averageScore'])
    if voice:
        bits.append(dubs.LONG[DUBS.state(m)])
    return '  \u00b7  '.join(b for b in bits if b)


def plot_of(m):
    why = m.get('why') + '\n' if m.get('why') else ''
    if ADDON.getSetting('spoilers') == 'true':
        return why + 'Synopsis hidden. You can turn this off in Settings.'
    return why + (api_mod.clean(m.get('description')) or 'No synopsis yet.')


def pictures(m):
    cover = m.get('coverImage') or {}
    big = cover.get('extraLarge') or cover.get('large') or ''
    # the smallest cover, stretched over the wall, is a soft wash of the title's colours
    return {'poster': big, 'backdrop': m.get('bannerImage') or big, 'ambient': cover.get('medium') or big.replace('/cover/large/', '/cover/small/').replace('/cover/medium/', '/cover/small/')}


def item(m, badge='', mark=''):
    li = xbmcgui.ListItem(title_of(m), offscreen=True)
    li.setArt(pictures(m))
    li.setProperties({'id': str(m['id']), 'meta': meta_of(m), 'brief': meta_of(m, False), 'genres': '  \u00b7  '.join((m.get('genres') or [])[:5]),
                      'plot': plot_of(m), 'dub': dubs.SHORT[DUBS.state(m)], 'badge': badge, 'mark': glyph(mark)})
    return li


def plain(text, icon='', **props):
    li = xbmcgui.ListItem(text, offscreen=True)
    li.setProperties(dict({k: str(v) for k, v in props.items()}, glyph=glyph(icon)))
    return li


def ask(m, heading, rows, **k):
    """A menu that shows which title it is about."""
    return panels.choose(title_of(m), rows, sub=heading, poster=pictures(m)['poster'], **k)


def tell(text):
    xbmcgui.Dialog().notification('Lantern', text, xbmcgui.NOTIFICATION_INFO, 2500, False)


def rate(m, store):
    """Asks how it was and marks it as watched. True if anything changed."""
    have = store.d['watched'].get(str(m['id']))
    rows = [row(n, g, on=bool(have) and have.get('score') == v) for n, v, g in RATE] + ([row('Remove from Watched', 'close')] if have else [])
    i = ask(m, 'How was it?', rows)
    if i < 0:
        return False
    store.mark(m, RATE[i][1] if i < len(RATE) else None)
    if i < len(RATE):
        background(report, m, RATE[i][1])
    return True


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


def next_episode(media, e, now=None):
    """The episode to go on with, or 0 if it is not out yet or there is no saying."""
    if media.get('format') == 'MOVIE' or e and e['status'] == lists.DONE:
        return 0
    n = progress.after(progress.Progress(DATA).get(media), e['progress'] if e else 0)
    return n if n <= progress.aired(media, now) else 0


def to_addon(media, addon):
    """What to run once Lantern has closed: the add-on's Search with this title."""
    title, movie = title_of(media), media.get('format') == 'MOVIE'

    def go(trip=None):
        track.send_off(media, addon['id'])
        addons.send(addon, title, movie, [title] + smart.names(media), smart.year_of(media), trip)
    return go


def straight(media, e=None):
    """The way that worked before: the next episode in the list the last one was played from, or the add-on's search.
    None if nothing has worked yet."""
    p = progress.Progress(DATA)
    have = {a['id']: a for a in addons.installed(('video', 'executable', 'audio'))}
    r, way = p.get(media), p.way(media)
    addon, ep = have.get(r.get('addon')), next_episode(media, e)
    if addon and r.get('folder') and media.get('format') != 'MOVIE':
        def go(trip=None):
            track.send_off(media, addon['id'], ep)
            if addons.play_next(addon, r['folder'], ep, trip) is None:       # the list has moved: look for the title again
                to_addon(media, addon)(trip)
        return go
    addon = have.get(way.get('addon'))
    return to_addon(media, addon) if addon else None


def watch(media, store):
    """Streaming services for this title, then every video add-on installed in Kodi.
    Apps open over Lantern, which stays as it is. For an add-on, returns what to run once Lantern has closed."""
    every = [l for l in media.get('externalLinks') or [] if l.get('url') and not l.get('isDisabled')]
    links = [l for l in every if l.get('type') == 'STREAMING']
    official = [l for l in every if l.get('type') != 'STREAMING' and (l.get('site') or '').lower() == 'official site']
    found = addons.installed()
    last = store.d.get('last_addon')
    found.sort(key=lambda a: a['id'] != last)      # the one used last goes first
    rows = [('addon', a) for a in found if a['id'] == last] + [('link', l) for l in links] + [('official', l) for l in official]
    rows += [('addon', a) for a in found if a['id'] != last] + [('more', None)]
    i = pick(media, 'Watch with', rows)
    if i < 0:
        return None
    if rows[i][0] == 'more':
        known = {a['id'] for a in found}
        rows = [('addon', a) for a in addons.installed(('executable', 'audio')) if a['id'] not in known]
        if not rows:
            xbmcgui.Dialog().ok('Other add-ons', 'Kodi has no other add-ons that can be opened.')
            return None
        i = pick(media, 'Other add-ons', rows)
        if i < 0:
            return None
    kind, x = rows[i]
    if kind == 'addon':
        store.d['last_addon'] = x['id']
        store.save()
        return to_addon(media, x)
    if kind == 'link':
        progress.Progress(DATA).set_way(media, site=x['site'])
    return open_link(media, x, kind)


def site_way(media):
    """The streaming service picked for this show last time, if it has this title too."""
    site = progress.Progress(DATA).way(media).get('site')
    return next((l for l in media.get('externalLinks') or [] if site and l.get('site') == site and l.get('url') and not l.get('isDisabled')), None)


def how_far(media):
    """How much of this title has been seen, from what is on this device, or None."""
    marked = Store().d['watched']
    return next((e for m, e in lists.History(DATA, None).all(marked, progress.Progress(DATA).d['eps']) if m['id'] == media['id']), None)


def came_back(media, site):
    """Streaming apps do not say what was watched in them. This question waits under the app, so it is there on the
    way back, and one press brings Lantern and the accounts up to date."""
    e, movie = how_far(media), media.get('format') == 'MOVIE'
    out, first = progress.aired(media), 1 if movie else progress.after({}, e['progress'] if e and e['status'] != lists.DONE else 0)
    if first > out:
        return
    if movie:
        choices = [1]
        rows = [row('I watched it', 'check')]
    else:
        choices = list(range(first, min(out, first + 5) + 1))
        rows = [row('Episode %d' % n if n == first else 'Up to episode %d' % n, 'check') for n in choices] + [row('Another episode', 'text', 'Type its number')]
    i = ask(media, 'What did you watch in %s?' % site, rows + [row('Nothing this time', 'close')])
    if i < 0 or i == len(rows):
        return
    if i < len(choices):
        n = choices[i]
    else:
        said = xbmcgui.Dialog().numeric(0, 'Last episode you watched', str(first))
        n = min(int(said), out) if (said or '').isdigit() else 0
    if n < 1:
        return
    p, done = progress.Progress(DATA), False
    for k in range(min(first, n), n + 1):
        done = p.record(media, k)[1] or done
    tell('Finished' if done else 'Episode %d seen' % n)
    if ADDON.getSetting('report') != 'false' and not smart.is_adult(media):
        background(report_seen, media, n)


def open_link(media, x, kind='link'):
    url = x['url']
    if kind == 'official':      # needs a web browser, which many TVs do not have
        i = ask(media, 'Official site', [row('Open in a web browser', 'globe', 'Needs a browser on this device'), row('Show the address', 'text', 'To open on your phone')])
        if i < 0:
            return None
        if i == 1:
            xbmcgui.Dialog().ok('Official site', url)
            return None
    if urllib.parse.urlparse(url).scheme not in ('http', 'https') or any(ch in url for ch in '",()\\'):
        return None
    if xbmc.getCondVisibility('System.Platform.Android'):
        xbmc.executebuiltin('StartAndroidActivity("","android.intent.action.VIEW","","%s")' % url)
        if kind == 'link' and ADDON.getSetting('track') != 'false':
            came_back(media, x['site'])
        return None
    xbmcgui.Dialog().ok(x['site'], url)
    return None


def pick(media, heading, rows):
    out = []
    for kind, x in rows:
        if kind == 'addon':
            out.append(row(x['name'], '' if x['icon'] else 'puzzle', 'Searches this add-on for the title', art=x['icon']))
        elif kind == 'link':
            out.append(row(x['site'], '' if x.get('icon') else 'tv', 'Streaming service', art=x.get('icon') or ''))
        elif kind == 'official':
            out.append(row('Official site' + (' (%s)' % x['language'] if x.get('language') else ''), 'globe', urllib.parse.urlparse(x['url']).netloc))
        else:
            out.append(row('Other add-ons', 'dots', 'Program and music add-ons'))
    return ask(media, heading, out)


AGAIN = 'another one'


class TitleWindow(xbmcgui.WindowXMLDialog):
    api = store = media = source = entry = None      # source: the title a command came from. entry: how far the person is
    again = False       # came from Surprise me
    command = None      # Kodi command, or a function, to run once every Lantern window is closed

    def onInit(self):
        if getattr(self, 'ready', False):
            return
        self.ready, self.alive, self.row, self.tab, self.library, self.buttons = True, True, [], 0, None, []
        self.show_media(self.media)
        self.fill_buttons()
        self.getControl(210).addItems([plain('Watch order', 'sort', on='1'), plain('More like this', 'spark')])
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
        self.show_state()

    def show_state(self):
        """One line above the buttons: the next episode, or that it has been watched."""
        nxt, seen, text, icon = self.media.get('nextAiringEpisode') or {}, self.store.d['watched'].get(str(self.media['id'])), '', ''
        if nxt.get('airingAt', 0) > time.time():
            at = time.localtime(nxt['airingAt'])
            text, icon = 'Episode %d airs %s at %s' % (nxt['episode'], time.strftime('%A' if nxt['airingAt'] - time.time() < 6 * 86400 else '%A, %B %d', at), clock(at)), 'clock'
        elif self.entry and self.entry['status'] == lists.NOW and self.entry['progress']:
            total = self.media.get('episodes')
            text, icon = 'You have seen %d%s' % (self.entry['progress'], ' of %d episodes' % total if total else ' episode' + 's' * (self.entry['progress'] > 1)), 'eye'
        elif seen:
            text, icon = 'You have watched this' + next(('. ' + n for n, v, _ in RATE if v and v == seen.get('score')), ''), 'check'
        self.setProperty('state', text)
        self.setProperty('stateglyph', glyph(icon))

    def fill_buttons(self):
        """Watch comes first. My library and Trailer are there only when they lead somewhere."""
        k, c = str(self.media['id']), self.getControl(200)
        pos = c.getSelectedPosition()
        was = self.buttons[pos] if 0 <= pos < len(self.buttons) else 'where'
        p, ep = progress.Progress(DATA), next_episode(self.media, self.entry)
        known = bool(p.way(self.media) or p.get(self.media).get('addon'))
        rows = [('where', 'Episode %d' % ep if ep and p.get(self.media).get('folder') else 'Watch', 'play')]
        rows += [('again', 'Another one', 'dice')] if self.again else []
        rows += [('other', 'Watch elsewhere', 'puzzle')] if known else []
        rows += [('save', 'In my list', 'bookmarked') if k in self.store.d['saved'] else ('save', 'Add to my list', 'bookmark')]
        rows += [('watched', 'Watched', 'check') if k in self.store.d['watched'] else ('watched', 'Mark watched', 'eye')]
        rows += [('trailer', 'Trailer', 'film')] if (self.media.get('trailer') or {}).get('site') == 'youtube' else []
        rows += [('library', 'My library', 'shelf')] if self.library else []
        self.buttons = [b for b, _, _ in rows]
        on = {'save': k in self.store.d['saved'], 'watched': k in self.store.d['watched']}
        c.reset()
        c.addItems([plain(n, g, on='1' if on.get(b) else '') for b, n, g in rows])
        c.selectItem(self.buttons.index(was) if was in self.buttons else 0)

    def load(self):
        try:
            self.media = dict(self.media, **self.api.detail(self.media['id']))
            if self.alive:
                self.show_media(self.media)
        except api_mod.ApiError as e:
            log(str(e))
        try:
            self.library = find_in_library(self.media)
        except (ValueError, KeyError, TypeError):
            self.library = None
        if self.alive:
            self.fill_buttons()
        self.load_row(0)

    def load_row(self, tab):
        self.tab = tab
        for n in (0, 1):
            self.getControl(210).getListItem(n).setProperties({'on': '1' if n == tab else ''})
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
                self.command, self.source = open_title(self.api, self.store, self.row[i])
                if self.command:
                    self.finish()
                else:
                    self.fill_buttons()
        elif cid == 200:
            getattr(self, 'do_' + self.buttons[self.getControl(200).getSelectedPosition()])()

    def do_library(self):
        track.send_off(self.media, '')
        self.command = self.library
        self.finish()

    def do_where(self):
        self.command = straight(self.media, self.entry)
        link = None if self.command else site_way(self.media)
        if self.command:
            return self.finish()
        if not link:
            return self.do_other()
        open_link(self.media, link)
        self.after_app()

    def do_again(self):
        self.command = AGAIN
        self.finish()

    def do_other(self):
        self.command = watch(self.media, self.store)
        if self.command:
            return self.finish()
        self.after_app()

    def after_app(self):
        self.entry = how_far(self.media)
        self.fill_buttons()
        self.show_state()

    def do_trailer(self):
        t = self.media.get('trailer') or {}
        if t.get('site') != 'youtube' or not str(t.get('id', '')).replace('-', '').replace('_', '').isalnum():
            return
        if not xbmc.getCondVisibility('System.HasAddon(plugin.video.youtube)'):
            return xbmcgui.Dialog().ok('Trailer', 'Trailers play through the YouTube add-on. Install it from the Kodi repository first.')
        track.send_off(None, '')
        self.command = 'PlayMedia(plugin://plugin.video.youtube/play/?video_id=%s)' % t['id']
        self.finish()

    def do_save(self):
        self.store.toggle(self.media)
        self.fill_buttons()

    def do_watched(self):
        if rate(self.media, self.store):
            self.entry = None
            self.fill_buttons()
            self.show_state()

    def finish(self):
        self.alive = False
        self.close()

    def onAction(self, action):
        if action.getId() in BACK:
            self.finish()


def open_title(api, store, media, entry=None, again=False):
    w = TitleWindow('lantern-title.xml', PATH, 'Default', '1080i')
    w.api, w.store, w.media, w.entry, w.again = api, store, media, entry, again
    w.doModal()
    cmd, source = w.command, w.source or w.media
    del w
    return cmd, source


class YearWindow(xbmcgui.WindowXMLDialog):
    """A year of anime in numbers."""
    entries, log, picked = (), None, None

    def onInit(self):
        if getattr(self, 'ready', False):
            return
        self.ready = True
        self.years = year_mod.years(self.entries, self.log)[:5] + [None]
        self.year = year_mod.usual(self.entries, self.log)
        self.year = self.year if self.year in self.years else None
        self.show()
        self.getControl(500).selectItem(self.years.index(self.year))
        self.setFocusId(500)

    def show(self):
        t = year_mod.tally(self.entries, self.log, self.year)
        self.best = t['best']
        c = self.getControl(500)
        if not c.size():
            c.addItems([plain(str(y) if y else 'All time') for y in self.years])
        for n, y in enumerate(self.years):
            c.getListItem(n).setProperties({'on': '1' if y == self.year else ''})
        big = lambda n: '{:,}'.format(n)
        for k, v in {'heading': 'Your %s in anime' % self.year if self.year else 'All your anime', 'hours': big(t['hours']), 'episodes': big(t['episodes']), 'titles': big(t['titles']),
                     'note': '\n'.join((['That is %.1f days without a break.' % (t['hours'] / 24.0)] if t['hours'] >= 48 else []) + (['Your busiest month was %s.' % t['busiest']] if t['busiest'] else [])),
                     'nobest': '' if t['best'] else 'Rate titles when you finish them, and your favorites show here.'}.items():
            self.setProperty(k, v)
        c = self.getControl(501)
        c.reset()
        c.addItems([plain(g, bar='bar-%d.png' % max(1, int(round(part * 20))), hours='%d h' % max(1, round(minutes / 60.0))) for g, minutes, part in t['genres']])
        c = self.getControl(502)
        c.reset()
        c.addItems([item(m, '%d%%' % next((e['score'] for x, e in self.entries if x['id'] == m['id']), 0)) for m in t['best']])

    def onClick(self, cid):
        pos = self.getControl(cid).getSelectedPosition()
        if cid == 500 and self.years[pos] != self.year:
            self.year = self.years[pos]
            self.show()
        elif cid == 502 and 0 <= pos < len(self.best):
            self.picked = self.best[pos]
            self.close()

    def onAction(self, action):
        if action.getId() in BACK:
            self.close()


class ConnectWindow(xbmcgui.WindowXMLDialog):
    page, code = None, ''

    def onInit(self):
        if getattr(self, 'ready', False):
            return
        self.ready = self.alive = True
        self.setProperty('qr', self.code)
        self.setProperty('address', self.page.url)
        self.setProperty('status', 'Waiting for your phone')
        self.getControl(300).addItems([plain('Close', 'close')])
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
        if ADDON.getSetting('report') != 'false':
            try:
                watched = api_mod.read_json(os.path.join(DATA, 'store.json')).get('watched', {})
            except (OSError, ValueError):
                watched = {}
            self.acc.catch_up(service, watched, progress.Progress(DATA).d['eps'])
            background(send_late)
        return accounts.LABEL[service], name

    def sign_out(self, service):
        self.acc.sign_out(service)
        ADDON.setSetting(service, '')


def report(media, score):
    """Sends a title marked as watched to the signed-in accounts. Adult titles stay in Lantern."""
    if ADDON.getSetting('report') == 'false' or smart.is_adult(media):
        return
    acc = accounts.Accounts(DATA, lists.helper_address(BASE))
    if not acc.names():
        named = [accounts.LABEL[s] for s in ('anilist', 'mal') if ADDON.getSetting(s).strip()]
        if named:       # by name only: that allows reading
            xbmcgui.Dialog().notification('Saved to Lantern only', 'To update %s, sign in: Watched > Connect accounts' % ' and '.join(named), xbmcgui.NOTIFICATION_INFO, 6000, False)
        return
    acc.report(media, score)
    tell_sent(acc, *acc.flush())


def report_drop(media, seen):
    """Sends a title that is not for them."""
    acc = accounts.Accounts(DATA, lists.helper_address(BASE))
    if acc.names():
        acc.drop(media, seen)
        acc.flush()


def plan_to_watch(media):
    """Sends a title added to My list."""
    acc = accounts.Accounts(DATA, lists.helper_address(BASE))
    if acc.names():
        acc.plan_to_watch(media)
        acc.flush()


def send_late():
    """The many that can take their time. The service leaves them alone meanwhile."""
    acc, home_ = accounts.Accounts(DATA, lists.helper_address(BASE)), xbmcgui.Window(10000)
    home_.setProperty('lantern.sending', '1')
    try:
        acc.send_late()
    finally:
        home_.clearProperty('lantern.sending')


def report_seen(media, seen):
    """Sends the number of episodes seen."""
    acc = accounts.Accounts(DATA, lists.helper_address(BASE))
    if acc.names():
        acc.report_episode(media, seen, bool(media.get('episodes')) and seen >= media['episodes'])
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
    xbmcgui.Dialog().notification('Lantern', text, xbmcgui.NOTIFICATION_INFO, 4000, False)


def connect():
    """Shows a QR code that opens a page on the phone for account names. True if something was sent."""
    address = phone.local_address(xbmc.getIPAddress())
    if not address:
        xbmcgui.Dialog().ok('Connect accounts', 'This device is not on a home network. You can type the names in Settings > Watch history instead.')
        return False

    helper = lists.helper_address(BASE)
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
    page = phone.Page(address, {k: ADDON.getSetting(k) for k, _ in phone.FIELDS}, save, os.path.exists(MAL_FILE), bool(helper), PhoneSignIn(helper, services) if services else None, DATA)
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


SEEK = (81, 82, 83, 84, 85)       # the search page's rows


def season_of(away=0):
    """(season, year) as AniList names them. away: how many seasons from now."""
    now = time.localtime()
    n = now.tm_year * 4 + (now.tm_mon - 1) // 3 + away
    return ['WINTER', 'SPRING', 'SUMMER', 'FALL'][n % 4], n // 4


def season_name(away=0):
    s, y = season_of(away)
    return '%s %d' % (s.title(), y)


def category_art(media):
    """A picture for each category: the best known title that is in it, each used once."""
    out, used = {}, set()
    best = sorted((m for m in media if m.get('bannerImage') and not smart.is_adult(m)), key=lambda m: -(m.get('popularity') or 0))
    for name, _, _ in smart.categories():
        hit = next((m for m in best if m['id'] not in used and smart.in_category(m, name)), None)
        if hit:
            used.add(hit['id'])
            out[name] = hit['bannerImage']
    return out


class MainWindow(xbmcgui.WindowXML):
    restart = False     # someone else took over
    command = title = resume = left = None      # title: the title page to come back to. left: this page, to resume later

    def onInit(self):
        if getattr(self, 'ready', False):
            return      # Kodi calls this again when a video or dialog closes
        self.ready, self.alive = True, True
        self.api, self.store = api_mod.Api(BASE), Store()
        self.history = lists.History(DATA, self.api)
        self.token, self.items, self.section, self.group, self.art, self.entries = 0, [], '', '', {}, []
        self.choice, self.next_page, self.more, self.panel, self.done = choice.Choice(), 1, False, None, set()
        self.query, self.results, self.all_results = '', [], []
        self.mine, self.slots = {}, []      # Home's own rows, and which of them is in which place
        self.schoice = choice.Choice('Best match', None)
        self.day, self.when, self.schedule, self.index = 0, 0, [], smart.Index()
        self.finder, self.seek, self.searched = ask_mod.Finder(self.api, DUBS), [], ('', [])
        self.getControl(70).addItems([plain('Search', 'spark')])
        self.getControl(78).addItems([plain('Speak', 'mic')])
        self.getControl(9001).addItems([plain('Settings', 'gear')])
        self.setProperty('voice', '1' if voice.available() else '')
        background(self.load_dubs)
        if self.resume:
            return self.come_back(self.resume)
        background(self.load_index)
        self.go('home')
        self.how_was_it()

    KEEP = ('section', 'group', 'day', 'when', 'items', 'next_page', 'more', 'choice', 'schoice', 'schedule', 'query', 'all_results', 'index', 'art', 'title')

    def leave(self):
        """Everything needed to show this page again after a visit to an add-on."""
        cid = 71 if self.section == 'search' else VIEW_ID[self.view]
        return dict({k: getattr(self, k) for k in self.KEEP}, pos=max(0, self.getControl(cid).getSelectedPosition()), row=self.slot_of(self.getFocusId()))

    def come_back(self, was):
        for k in self.KEEP:
            setattr(self, k, was[k])
        self.know()
        self.fill_rail()
        self.getControl(9000).selectItem([k for k, _, _ in RAIL].index(self.section))
        if self.section == 'search':
            self.setProperty('title', 'Search')
            self.setProperty('view', 'search')
            self.setProperty('query', self.query)
            self.setProperty('asked', '1' if self.query or self.schoice.d['cats'] else '')
            self.finder.learn(self.entries)
            self.fill_chips()
            self.fill_suggestions()
            self.show_results()
            self.getControl(71).selectItem(was['pos'])
            self.focus(71 if self.results else 70)
        else:
            self.setProperty('chips', '1')
            self.show_title()
            self.setProperty('view', self.view)
            self.fill_chips()
            if not self.thin(VIEW_ID[self.view], was['pos']):
                self.render(select=was['pos'])
            row = [k for k, _ in self.slots].index(was['row']) if self.fill_rows() and was.get('row') in [k for k, _ in self.slots] else -1
            self.focus(SLOTS[row] if row >= 0 else VIEW_ID[self.view] if self.items else 73)
            if self.section == 'home':
                background(self.fresh_rows, self.token)
        if not self.index.media:
            background(self.load_index)
        media, self.title = self.title, None
        if media:
            self.launch(media)
        self.how_was_it()

    def how_was_it(self):
        """The last episode of something has just been seen."""
        m = progress.Progress(DATA).asked() if self.alive else None
        if m and str(m['id']) not in self.store.d['watched'] and rate(m, self.store):
            self.know()
            self.after_mark(0, -1)

    def know(self):
        """How far the person is with everything, from what is on this device."""
        self.entries = self.history.all(self.store.d['watched'], progress.Progress(DATA).d['eps'])
        self.done = {str(m['id']) for m, e in self.entries if e['status'] == lists.DONE}

    def entry_of(self, media):
        return next((e for m, e in self.entries if m['id'] == media['id']), None)

    def surprise(self):
        """A mood and an evening, and Lantern picks something."""
        i = panels.choose('Surprise me', [row(n, g, note) for (n, note, _), g in zip(foryou.MOODS, ('dice', 'smile', 'bolt', 'leaf', 'heart', 'globe', 'eye', 'drop'))], sub='What are you in the mood for?')
        if i < 0:
            return
        j = panels.choose('Surprise me', [row(n, 'clock' if n_ else 'dice', note) for n_, (n, note, _) in enumerate(foryou.TIMES)], sub='How much time do you have?')
        if j < 0:
            return
        self.setProperty('busy', '1')
        try:
            self.seen(quiet=True)       # so that nothing watched lately comes up
        except api_mod.ApiError as e:
            log(str(e))
        finally:
            self.setProperty('busy', '')
        suits = lambda m: DUBS.suits(m, self.choice.d['voice'])
        rows, pool, had = [x for x in foryou.Saved(DATA, ADDON.getSetting).rows if suits(x[0])], [m for m in self.index.media.values() if suits(m)], []
        pool += [m for m in foryou.for_mood(self.api, foryou.MOODS[i][2], foryou.TIMES[j][2], log) if suits(m)]
        while self.alive:
            m = foryou.surprise(rows, pool, self.entries, foryou.MOODS[i][2], foryou.TIMES[j][2], had)
            if not m:
                return xbmcgui.Dialog().ok('Surprise me', 'That was everything that fits.' if had else 'Nothing fits that. Try another mood or length.')
            had.append(m['id'])
            if not self.launch(m, again=True):
                return

    def show_year(self):
        w = YearWindow('lantern-year.xml', PATH, 'Default', '1080i')
        w.entries, w.log = [(m, e) for m, e in self.entries if not smart.is_adult(m)], progress.Progress(DATA).d['log']
        w.doModal()
        media = w.picked
        del w
        if media:
            self.launch(media)

    # ----- the rows on Home -----
    def my_rows(self):
        return home.Home(DATA).rows(self.entries, progress.Progress(DATA).d['eps'], self.store.d['saved'], adults())

    def fill_rows(self):
        """Continue watching and the others, from what is known already. Returns how many rows there are."""
        self.mine = self.my_rows() if self.section == 'home' else {}
        rows_here = self.section == 'home' and self.view == 'showcase' and not self.narrowed()
        self.slots = [(k, n) for k, n in home.ROWS if self.mine.get(k)] if rows_here else []
        for n, cid in enumerate(SLOTS):
            box = self.getControl(cid)
            pos = max(0, box.getSelectedPosition())
            box.reset()
            rows = self.mine[self.slots[n][0]] if n < len(self.slots) else []
            self.setProperty('row%d' % (n + 1), self.slots[n][1] if rows else '')
            items = []
            for m, badge, part in rows:
                li = item(m, badge)
                li.setProperties({'bar': 'bar-%d.png' % max(1, int(round(part * 20))) if part else ''})
                items.append(li)
            box.addItems(items)
            if rows:
                box.selectItem(min(pos, len(rows) - 1))
        self.setProperty('rows', str(len(self.slots)))
        return len(self.slots)

    def narrowed(self):
        """Whether filters are on that the person set just now, not ones Lantern remembers."""
        return any(k not in REMEMBERED for k, _, _ in self.choice.tokens())

    def slot_of(self, cid):
        """Which of Home's rows this is, or an empty string."""
        n = SLOTS.index(cid) if cid in SLOTS else 9
        return self.slots[n][0] if n < len(self.slots) else ''

    def fresh_rows(self, token):
        """Asks what is out by now, and shows it if Home is still open."""
        try:
            with READING:
                if not self.alive:
                    return
                self.seen(quiet=True)
                home.Home(DATA).refresh(self.api, self.entries, self.store.d['saved'])
        except api_mod.ApiError as e:
            return log(str(e))
        except Exception:
            return log(traceback.format_exc())
        if token != self.token or not self.alive or self.section != 'home' or self.panel:
            return
        shape = lambda mine: json.dumps({k: [(m['id'], b) for m, b, _ in v] for k, v in mine.items()}, sort_keys=True)
        if shape(self.my_rows()) == shape(self.mine):
            return
        cid = self.getFocusId()
        here = self.slot_of(cid)
        self.fill_rows()
        names = [k for k, _ in self.slots]
        if here:        # stay in the row the person was in
            self.focus(SLOTS[names.index(here)] if here in names else SLOTS[0] if names else 52)

    def personal(self):
        """The same titles for the views without rows: they go first."""
        if self.section != 'home' or self.view == 'showcase' or self.narrowed():
            return []
        out, have = [], set()
        for k, _ in home.ROWS:
            for m, b, _ in self.mine.get(k, ())[:12]:
                if m['id'] not in have:
                    have.add(m['id'])
                    out.append((m, b))
        return out

    def carry_on(self, media):
        """Goes on watching: straight to the next episode where Lantern knows the way."""
        cmd = straight(media, self.entry_of(media))
        if cmd:
            self.command = cmd
            return self.quit()
        self.watch_now(media)

    def load_dubs(self):
        """The list of dubbed titles. The first time, the labels appear as soon as it is here."""
        had = bool(DUBS.load().dub)
        if DUBS.refresh() and not had and self.alive and not self.panel and self.section != 'search' and self.has_views:
            self.fill_rows()
            self.render(select=max(0, self.getControl(VIEW_ID[self.view]).getSelectedPosition()))

    def load_index(self):
        self.index.add(self.api.load_index())
        for m in list(self.store.d['saved'].values()):
            if not smart.is_adult(m):       # these stay out of search
                self.index.add([m])
        self.art = category_art(self.index.media.values())
        if self.section == 'categories' and not self.cats:
            c = self.getControl(74)
            for n in range(c.size()):
                li = c.getListItem(n)
                li.setArt({'backdrop': self.art.get(li.getLabel(), '')})

    cats = property(lambda self: self.choice.d['cats'])
    filters = property(lambda self: self.choice.filters)
    sort = property(lambda self: self.choice.d['sort'])

    # ----- layout helpers -----
    def fill_rail(self):
        c = self.getControl(9000)
        pos = max(0, c.getSelectedPosition())
        c.reset()
        c.addItems([plain(n, g, on='1' if k == self.section else '') for k, n, g in RAIL])
        c.selectItem(pos)

    @property
    def view(self):
        """The view picked for this page by holding OK, else the one from Settings."""
        chosen = VIEW_SETTING.get(ADDON.getSetting('view'))
        mine = self.store.d['views'].get(self.section)
        return (mine if mine in VIEW_ID else None) or chosen or ('showcase' if self.section == 'home' else 'grid')

    @property
    def has_views(self):
        return self.section != 'search' and not (self.section == 'categories' and not self.cats)

    def open_settings(self):
        """Lantern's own settings. Each press changes something at once."""
        get = ADDON.getSetting
        before = {k: get(k) for k in ('view', 'titles', 'spoilers', 'adult')}
        state = lambda k: 'On' if get(k) == 'true' else 'Off'
        keys = []

        def rows():
            left = accounts.Accounts(DATA).late()
            names = [n for s, n in (('anilist', 'AniList'), ('mal', 'MyAnimeList'), ('kitsu', 'Kitsu')) if get(s).strip()] + (['MyAnimeList file'] if os.path.exists(MAL_FILE) else [])
            out = [('people', row('Who is watching', 'person', 'Lists, picks and accounts for each person', people.People(BASE).now['name'])),
                   ('view', row('View', 'v-' + VIEW_SETTING.get(get('view'), 'auto'), 'How titles are shown on every page', next((n for n, v, _ in VIEWS if v == VIEW_SETTING.get(get('view'))), 'Automatic'))),
                   ('titles', row('Names in', 'text', 'As titles are shown and searched', 'Romaji' if get('titles') == '1' else 'English')),
                   ('spoilers', row('Hide synopses', 'hide', 'Keeps stories free of spoilers', state('spoilers'))),
                   ('accounts', row('Accounts', 'link', ', '.join(names) or 'Connect AniList, MyAnimeList or Kitsu', '%d connected' % len(names) if names else '')),
                   ('sync', row('Keep my lists matched', 'refresh', 'Copies what is new between AniList and MyAnimeList', '%d to go' % left if left else state('sync'))),
                   ('track', row('Keep track of episodes', 'eye', 'Notes what you play, for Continue watching', state('track'))),
                   ('report', row('Update my accounts', 'send', 'With what you watch, once you have signed in', state('report'))),
                   ('alerts', row('New episode alerts', 'bell', 'When a title in My list airs', state('alerts'))),
                   ('adult', row('Adults-only category', 'lock', 'For viewers 18 and over', state('adult'))),
                   ('updates', row('Check for updates', 'refresh', 'Each time Lantern opens', state('updates'))),
                   ('privacy', row('Privacy policy', 'text', 'What stays here, and what is sent')),
                   ('more', row('More settings', 'gear', 'Type account names by hand'))]
            keys[:] = [k for k, _ in out]
            return [r for _, r in out]

        def press(i):
            k = keys[i]
            if k == 'people':
                self.restart = self.other_people()
                if self.restart:
                    return None
            elif k == 'view':
                self.choose_view(everywhere=True)
            elif k == 'titles':
                ADDON.setSetting('titles', '0' if get('titles') == '1' else '1')
            elif k == 'accounts':
                if connect():
                    before['titles'] = None     # the lists changed: show the page again
            elif k == 'sync':
                if get('sync') == 'true':
                    ADDON.setSetting('sync', 'false')
                    accounts.Accounts(DATA).stop_matching()
                else:
                    self.match_lists()
            elif k == 'privacy':
                xbmcgui.Dialog().textviewer('Privacy policy', legal.text())
            elif k == 'more':
                ADDON.openSettings()
            else:
                ADDON.setSetting(k, 'false' if get(k) == 'true' else 'true')
            return rows()
        panels.choose('Settings', rows(), sub='Changes are saved as you make them', handler=press)
        if self.restart:
            return self.quit()
        if get('view') != before['view'] and before['view'] is not None:
            self.store.d['views'] = {}      # also when it was changed under More settings
            self.store.save()
        if any(get(k) != v for k, v in before.items()):
            self.refresh_page()

    def match_lists(self):
        """Shows what would change on AniList and MyAnimeList, and does it if the person wants that."""
        self.setProperty('busy', '1')
        try:
            for l in self.history.d['lists'].values():
                l['at'] = 0
            everything = self.seen(quiet=True)
            changes, lost, instead = match.work_out(self.history, everything, self.store.d['saved'], DATA, ADDON.getSetting, lists.helper_address(BASE))
        finally:
            self.setProperty('busy', '')
        if instead == match.SAME:
            ADDON.setSetting('sync', 'true')
            match.told(DATA)
            instead += ' Lantern keeps them that way from now on.'
        if instead:
            return xbmcgui.Dialog().ok('Keep my lists matched', instead)
        n = sum(len(r) for r in changes.values())
        while True:
            i = panels.choose('Keep my lists matched', [row('Make this change' if n == 1 else 'Make these %d changes' % n, 'check', 'Nothing is removed or set back'), row('See every change', 'text'), row('Not now', 'close')], sub='. '.join(match.summary(changes)))
            if i != 1:
                break
            xbmcgui.Dialog().textviewer('Every change', match.details(changes, lost))
        if i == 0:
            ADDON.setSetting('sync', 'true')
            match.told(DATA)
            accounts.Accounts(DATA).queue([c for rows in changes.values() for _, _, c in rows])
            background(send_late)
            xbmcgui.Dialog().ok('Keep my lists matched', 'Your lists are being matched. It goes on while Kodi is open, and Settings shows how many are left. From now on Lantern keeps them that way. AniList may show the changes in your activity.')

    def other_people(self):
        """Switch, add, rename or remove people. True if someone else took over."""
        while True:
            everyone = people.People(BASE)
            them = everyone.d['list']
            rows = [row(p['name'], 'person', on=p['id'] == everyone.d['now']) for p in them]
            rows += [row('Add a person', 'plus', 'With their own lists, picks and accounts'), row('Rename %s' % everyone.now['name'], 'text')]
            rows += [row('Remove a person', 'close', 'Deletes their history from this device')] if len(them) > 1 else []
            i = panels.choose('Who is watching', rows, [p['id'] for p in them].index(everyone.d['now']))
            if i < 0 or i < len(them) and them[i]['id'] == everyone.d['now']:
                return False
            if i < len(them):
                take_over(them[i]['id'])
                return True
            what = i - len(them)
            if what < 2:
                name = xbmcgui.Dialog().input('Name', everyone.now['name'] if what else '').strip()
                if name and what:
                    everyone.rename(name)
                elif name:
                    take_over(everyone.add(name))
                    return True
                continue
            others = [p for p in them if p['id'] and p['id'] != everyone.d['now']]
            if not others:
                xbmcgui.Dialog().ok('Remove a person', '%s was here first and stays. To remove someone else, switch away from them.' % them[0]['name'])
                continue
            j = panels.choose('Remove a person', [row(p['name'], 'person') for p in others])
            if j >= 0 and xbmcgui.Dialog().yesno('Remove %s?' % others[j]['name'], 'Their history, lists and accounts are deleted from this device. AniList and MyAnimeList keep what is there.'):
                everyone.remove(others[j]['id'])

    def refresh_page(self):
        """Shows the page again after settings changed, staying in the menu."""
        if self.section == 'search':
            return self.show_results()
        if self.section == 'categories' and not self.cats:
            return self.show_categories()
        self.setProperty('view', self.view)
        self.know()
        self.fill_rows()
        if self.section in LISTS or self.section == 'home':
            self.reload(keep_focus=True)
        else:
            self.render()

    def choose_view(self, everywhere=False):
        """For every page, or only for this one."""
        auto = [row('Automatic', 'v-auto', 'Showcase on Home, posters elsewhere')] if everywhere else []
        now = VIEW_SETTING.get(ADDON.getSetting('view')) if everywhere else self.view
        at = next((n for n, (_, v, _) in enumerate(VIEWS) if v == now), -1) + len(auto)
        i = panels.choose('View', auto + [row(n, 'v-' + v, note, on=v == now) for n, v, note in VIEWS], at, 'For every page' if everywhere else 'For %s' % TITLE[self.section])
        if i < 0:
            return
        if not everywhere:
            return self.set_view(i)
        picked = VIEWS[i - 1][1] if i else None
        ADDON.setSetting('view', next((k for k, v in VIEW_SETTING.items() if v == picked), '0'))
        self.store.d['views'] = {}
        self.store.save()
        if self.has_views:      # seen at once behind the menu
            self.setProperty('view', self.view)
            self.fill_rows()
            self.render() if self.section != 'home' else self.reload(keep_focus=True)

    def go(self, section, cats=()):
        self.section, self.day, self.when = section, 0, 0
        first = {'mylist': 'Last added', 'watched': 'Last added', 'foryou': 'Best match'}.get(section)
        fixed = ('unseen',) if first else ()      # your own lists are not thinned out by what you have seen
        self.choice = choice.Choice(first, None, cats, adults(), fixed) if first else \
            choice.Choice(sort='TRENDING_DESC' if section == 'home' else 'POPULARITY_DESC', cats=cats, adult=adults())
        for k, kept in REMEMBERED.items():
            if self.store.d.get(kept) and (not first or k == 'voice' and section == 'foryou'):
                self.choice.d[k] = self.store.d[kept]
        self.know()
        self.items = []
        self.setProperty('message', '')
        self.setProperty('count', '')
        self.fill_rail()
        self.setProperty('chips', '' if section == 'search' else '1')
        if section == 'categories' and not cats:
            self.token += 1
            self.setProperty('title', 'Categories')
            self.setProperty('busy', '')
            self.setProperty('view', 'categories')
            self.group = ''
            self.fill_chips()
            self.show_categories()
            self.focus(74)
        elif section == 'search':
            self.token += 1
            self.setProperty('title', 'Search')
            self.setProperty('busy', '')
            self.setProperty('view', 'search')
            self.schoice.adult = adults()
            self.setProperty('asked', '1' if self.query or self.schoice.d['cats'] else '')
            self.finder.learn(self.entries)
            self.fill_chips()
            self.fill_suggestions()
            self.show_results()
            self.focus(70)
            background(self.find_seek, self.token)
        else:
            self.show_title()
            self.setProperty('view', self.view)
            self.fill_chips()
            self.fill_rows()
            self.reload()
            if section == 'home':
                background(self.fresh_rows, self.token)

    def show_title(self):
        text = TITLE[self.section]
        if self.section == 'season' and self.when:
            text = season_name(self.when)
        elif self.section == 'categories' and self.cats:
            text = '  +  '.join(self.cats)
        self.setProperty('title', text)

    def show_categories(self):
        c = self.getControl(74)
        c.reset()
        rows = [(n, g) for n, g, _ in smart.categories(adults()) if not self.group or g == self.group]
        items = [plain(n, group=g) for n, g in rows]
        for li, (n, _) in zip(items, rows):
            li.setArt({'backdrop': self.art.get(n, '')})
        c.addItems(items)
        self.setProperty('count', '')

    def focus(self, cid):
        for _ in range(20):     # a control can't take focus until its visible state has been applied
            if xbmc.getCondVisibility('Control.IsVisible(%d)' % cid):
                break
            xbmc.sleep(25)
        self.setFocusId(cid)

    # ----- the buttons under the heading -----
    def fill_chips(self):
        """Filter, Sort, then every filter in use. Pressing one of those takes it off again."""
        search = self.section == 'search'
        c, ch = self.getControl(77 if search else 73), self.schoice if search else self.choice
        pos = max(0, c.getSelectedPosition())
        if self.section == 'calendar':
            days = [time.localtime(time.time() + d * 86400) for d in range(7)]
            rows = [(d, 'Today' if not d else 'Tomorrow' if d == 1 else time.strftime('%a ', t) + str(t.tm_mday), 'calendar' if d == self.day else '', d == self.day) for d, t in enumerate(days)]
        elif self.section == 'categories' and not self.cats:
            groups = [g for g in GROUPS if g != 'Adults only' or adults()]
            rows = [('', 'All', '', not self.group)] + [(g, g, '', g == self.group) for g in groups] + [('mix', 'Mix several', 'plus', False)]
        else:
            tokens = ch.tokens()
            account = [('connect', 'Accounts', 'link', False)] if self.section in ('watched', 'foryou') else []
            first = account if account and not any(ADDON.getSetting(s).strip() for s in ('anilist', 'mal', 'kitsu')) and not os.path.exists(MAL_FILE) else []
            rows = first + [('filter', 'Filter', 'filter', bool(tokens)), ('sort', ch.text('sort'), 'sort', False)]
            rows += [('surprise', 'Surprise me', 'dice', False)] if self.section in ('home', 'foryou') else []
            rows += [('year', 'Your year', 'star', False)] if self.section == 'watched' and self.entries else []
            rows += [('season', season_name(self.when), 'leaf', False)] if self.section == 'season' else []
            rows += [] if first else account
            rows += [((k, v), n, 'close', True) for k, v, n in tokens] + ([('clear', 'Clear all', 'refresh', False)] if len(tokens) > 1 else [])
        self.chips = [r[0] for r in rows]
        if c.size() == len(rows):       # the same buttons: only refresh them, so the focus stays put
            for n, (_, text, icon, on) in enumerate(rows):
                li = c.getListItem(n)
                li.setLabel(text)
                li.setProperties({'glyph': glyph(icon), 'on': '1' if on else ''})
            return
        c.reset()
        c.addItems([plain(text, icon, on='1' if on else '') for _, text, icon, on in rows])
        c.selectItem(min(pos, len(rows) - 1))

    def chip(self, cid):
        k = self.chips[self.getControl(cid).getSelectedPosition()]
        ch = self.schoice if cid == 77 else self.choice
        if self.section == 'calendar':
            self.day = k
            self.fill_chips()
            return self.show_day()
        if self.section == 'categories' and not self.cats:
            if k == 'mix':
                return self.open_filters('cats')
            self.group = k
            self.fill_chips()
            return self.show_categories()
        if k == 'filter':
            return self.open_filters()
        if k == 'sort':
            rows = ch.options('sort')
            i = panels.choose('Sort by', [row(n, on=ch.has('sort', v)) for n, v, _ in rows], [v for _, v, _ in rows].index(ch.d['sort']), 'For %s' % TITLE[self.section])
            if i < 0 or ch.has('sort', rows[i][1]):
                return
            ch.pick('sort', rows[i][1])
        elif k == 'surprise':
            return self.surprise()
        elif k == 'year':
            return self.show_year()
        elif k == 'connect':
            if connect():
                self.fill_chips()
                self.reload(keep_focus=True)
            return
        elif k == 'season':
            offs = list(range(1, -8, -1))
            i = panels.choose('Season', [row(season_name(o), 'leaf', {1: 'Next season', 0: 'This season', -1: 'Last season'}.get(o, ''), on=o == self.when) for o in offs], offs.index(self.when), 'Shows that started then')
            if i < 0 or offs[i] == self.when:
                return
            self.when = offs[i]
        elif k == 'clear':
            ch.clear(keep_sort=True)
        else:
            ch.drop(*k)
        self.filtered()

    def open_filters(self, start=''):
        """The filter panel. The page behind it changes along with every tick."""
        search, before = self.section == 'search', self.getFocusId()
        w = panels.FilterPanel('lantern-filter.xml', panels.PATH, 'Default', '1080i')
        w.choice, w.changed, w.start = self.schoice if search else self.choice, self.filtered, start
        self.panel, was = w, json.dumps(w.choice.d)
        self.panel.setProperty('count', self.getProperty('count'))
        w.doModal()
        self.panel = None
        now = w.choice.d
        del w
        if was == json.dumps(now) or not self.alive:
            return
        if self.section == 'categories' and not self.cats:
            return self.go('categories')
        if search:
            return
        self.focus(before if before == 73 or self.items and before == VIEW_ID[self.view] else 73)

    def filtered(self):
        """Something in the filters changed."""
        if self.section == 'search':
            if self.searched != (self.query.strip(), self.schoice.d['cats']):
                self.token += 1
                return background(self.run_search, self.token)
            self.fill_chips()
            return self.show_results()
        for k, kept in REMEMBERED.items():
            if (self.choice.d[k] or False) != (self.store.d.get(kept) or False) and k not in self.choice.fixed and self.section not in ('mylist', 'watched'):
                self.store.d[kept] = self.choice.d[k] or False
                self.store.save()
        if self.section == 'categories' and not self.cats and not self.panel and not self.choice.tokens():
            return self.go('categories')        # the last category was taken off
        self.show_title()
        self.setProperty('view', self.view)
        self.fill_chips()
        self.fill_rows()
        self.reload(keep_focus=True, soon=.45 if self.panel else 0)

    def tell_count(self, text):
        self.setProperty('count', text)
        if self.panel:
            self.panel.setProperty('count', text)

    # ----- loading and showing titles -----
    def reload(self, keep_focus=False, soon=0):
        """soon: seconds to wait first, for when more changes are likely to follow."""
        self.items, self.next_page, self.more = [], 1, False
        self.getControl(VIEW_ID[self.view]).reset()
        self.tell_count('')
        self.setProperty('message', '')
        self.token += 1
        background(self.load, self.token, not keep_focus, soon)

    def load(self, token, take_focus=False, soon=0):
        if soon:
            self.setProperty('busy', '1')
            time.sleep(soon)
            if token != self.token:
                return
        self.setProperty('busy', '1')
        self.setProperty('message', '')
        start, msg = len(self.items), ''
        try:
            if self.section == 'mylist':
                got = self.my_list()
                msg = 'Nothing here yet. Hold OK on any title and choose Add to my list.'
            elif self.section == 'watched':
                got = self.watched_list()
                if token == self.token and 'year' not in self.chips and got:
                    self.fill_chips()
                msg = 'Nothing here yet. Hold OK on a title and choose Mark as watched, or bring in your lists with Accounts above.'
            elif self.section == 'foryou':
                got = self.for_you(token, take_focus)
                if self.items:
                    return
                msg = 'Lantern needs to know what you have watched. Mark a few titles as watched, or bring in your lists with Accounts above.'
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
                season = season_of(self.when) if self.section == 'season' else None
                drop = {int(i) for i in self.done} if self.choice.d['unseen'] else ()
                voice = self.choice.d['voice']
                got, page, more = self.api.browse(self.next_page, self.cats, self.filters, self.sort, season, drop, (lambda m: DUBS.suits(m, voice)) if voice else None)
                if token != self.token:
                    return
                if not start:
                    first = self.personal()
                    got = first + [m for m in got if m['id'] not in {x['id'] for x, _ in first}]
                self.next_page, self.more = page, more
                msg = 'Nothing fits all of that. Take off a filter above.' if self.choice.tokens() else 'Nothing here right now.'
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
        if not self.items:
            self.setProperty('message', '' if self.slots else 'Nothing fits all of that. Take off a filter above.' if self.section in LISTS and self.choice.tokens() and msg.startswith(('Nothing here', 'Lantern needs')) else msg)
            self.tell_count('' if not self.panel else 'Nothing fits')
        if take_focus:
            self.focus(SLOTS[0] if self.slots else VIEW_ID[self.view] if self.items else 73)

    @staticmethod
    def entry(x):
        return x if isinstance(x, tuple) else (x, '')

    def dressed(self, x):
        """A title with its badge, and a mark in the corner if it is watched or in My list."""
        m, badge = self.entry(x)
        k = str(m['id'])
        mark = 'check' if k in self.done and self.section != 'watched' else 'bookmarked' if k in self.store.d['saved'] and self.section != 'mylist' else ''
        return item(m, badge, mark)

    def render(self, start=0, select=None):
        c = self.getControl(VIEW_ID[self.view])
        pos = c.getSelectedPosition()
        if start and c.size() > start:
            c.removeItem(start)     # the old "Show more" tile
        elif not start:
            c.reset()
        c.addItems([self.dressed(m) for m in self.items[start:]])
        if self.more and self.items:
            c.addItem(plain('Show more', 'plus', more='1'))
        if select is not None:
            c.selectItem(select)
        elif start:     # stay where the person is, or on the first new one if they pressed Show more
            c.selectItem(max(0, min(pos, len(self.items) - 1)))
        if self.items or not self.panel:
            self.tell_count('%d%s title%s' % (len(self.items), '+' if self.more else '', '' if len(self.items) == 1 and not self.more else 's') if self.items else '')

    def near_end(self):
        """Loads the next titles before the person gets to the last ones."""
        cid = self.getFocusId()
        if self.more and self.items and self.has_views and cid == VIEW_ID[self.view] and not self.getProperty('busy') \
                and self.getControl(cid).getSelectedPosition() >= len(self.items) - 15:
            self.setProperty('busy', '1')
            self.token += 1
            background(self.load, self.token)

    def my_list(self):
        out = [(m, '') for m in reversed(list(self.store.d['saved'].values())) if adults() or not smart.is_adult(m)]
        known = {m['id'] for m, _ in out}
        for m, e in self.seen():
            if m['id'] not in known and e['status'] in (lists.NOW, lists.PLANNED):
                out.append((m, 'Left at episode %d' % e['progress'] if e.get('left') else 'Seen %d' % e['progress'] if e['progress'] else 'Planned' if e['status'] == lists.PLANNED else ''))
        return self.arrange(out)

    def arrange(self, rows):
        badge = {m['id']: b for m, b in rows}
        keep = [m for m, _ in rows if smart.keep(m, self.filters, self.cats) and DUBS.suits(m, self.choice.d['voice']) and not (self.choice.d['unseen'] and str(m['id']) in self.done)]
        return [(m, badge[m['id']]) for m in smart.order(keep, self.sort)]

    def seen(self, quiet=False):
        """Everything on the person's lists, read again if it is over an hour old."""
        with READING:
            if self.alive:
                use, acc = foryou.sources(DATA, ADDON.getSetting, log)
                if acc.d['waiting']:
                    tell_sent(acc, *acc.flush())
                self.history.refresh(use)
        for p in self.history.problems:
            log(p)
            if not quiet:
                xbmcgui.Dialog().notification('Lantern', p)
        marked = {i: x for i, x in self.store.d['watched'].items() if adults() or not smart.is_adult(x['media'])}
        self.know()
        return self.history.all(marked, {i: r for i, r in progress.Progress(DATA).d['eps'].items() if adults() or not smart.is_adult(r.get('media') or {})})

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
        over = lists.dropped(self.entries)
        mine = lambda rows, skip: self.arrange([(m, '%d%% match' % p) for m, p in rows if m['id'] not in skip and not lists.series(m) & over])
        rows = mine(saved.rows, {m['id'] for m, _ in self.entries})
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
            self.getControl(VIEW_ID[self.view]).addItems([self.dressed(x) for x in extra])     # leaves the focus where it is
            self.tell_count('%d titles' % len(self.items))
        return []

    def show_day(self):
        t = time.localtime(time.time() + self.day * 86400)
        day = (t.tm_year, t.tm_yday)
        self.items = []
        for s in self.schedule:
            at = time.localtime(s['airingAt'])
            if (at.tm_year, at.tm_yday) == day:
                self.items.append((s['media'], '%s  Ep %d' % (clock(at), s['episode'])))
        self.more = False
        self.render()
        self.setProperty('message', '' if self.items else 'Nothing airs on this day.')

    def set_view(self, i):
        """A view for this page only."""
        if VIEWS[i][1] == self.view:
            return
        pos = max(0, self.getControl(VIEW_ID[self.view]).getSelectedPosition())
        self.store.d['views'][self.section] = VIEWS[i][1]
        self.store.save()
        self.setProperty('view', self.view)
        if self.section == 'home':      # its rows come and go with the view
            self.fill_rows()
            return self.reload()
        self.render(select=pos)
        if self.items:
            self.focus(VIEW_ID[self.view])

    def tell_seen(self, media, e):
        """The person says how many episodes they have seen."""
        most = min(progress.aired(media), 9998)
        said = xbmcgui.Dialog().numeric(0, 'Episodes seen', str(e['progress'] if e else 0))
        if not (said or '').isdigit():
            return
        n = min(int(said), most)
        progress.Progress(DATA).set_seen(media, n)
        self.know()
        if ADDON.getSetting('report') != 'false' and not smart.is_adult(media):
            background(report_seen, media, n)

    def hold_menu(self):
        """Holding OK, or the menu key: Watch and My list for the title in focus, then what changes the page."""
        cid, media, pos = self.getFocusId(), None, -1
        slot = self.slot_of(cid)
        if slot or cid in VIEW_ID.values() or cid == 71:
            pos, rows = self.getControl(cid).getSelectedPosition(), [x[:2] for x in self.mine[slot]] if slot else self.results if cid == 71 else self.items
            media = self.entry(rows[pos])[0] if 0 <= pos < len(rows) else None
        elif cid in SEEK:
            pos = self.getControl(cid).getSelectedPosition()
            media = self.seek_at(cid, pos)
        if not media:
            if self.has_views:
                self.choose_view()
            return
        k = str(media['id'])
        saved, seen = k in self.store.d['saved'], k in self.store.d['watched']
        e, p = self.entry_of(media), progress.Progress(DATA)
        ep, known = next_episode(media, e), p.way(media) or p.get(media).get('addon')
        rows = [('watch', row('Play episode %d' % ep if ep and p.get(media).get('folder') else 'Watch', 'play')), ('save', row('Remove from my list', 'bookmarked') if saved else row('Add to my list', 'bookmark')),
                ('watched', row('Watched', 'check', 'Change your rating or remove it') if seen else row('Mark as watched', 'eye'))]
        if slot:        # pressing OK there plays
            rows.append(('about', row('About this title', 'text')))
        if known:
            rows.append(('other', row('Watch elsewhere', 'puzzle', 'Pick another add-on or service')))
        if media.get('format') != 'MOVIE' and e and e['status'] == lists.NOW:
            rows.append(('seen', row('Episodes seen', 'eye', 'Correct it if this is wrong', str(e['progress']))))
        off = bool(e) and e['status'] == lists.DROPPED
        if not seen and not (e and e['status'] == lists.DONE):
            rows.append(('notforme', row('Give it another chance', 'refresh') if off else row('Not for me', 'close', 'Stops suggesting it, and marks it as dropped')))
        if slot == 'continue':
            rows.append(('hide', row('Remove from this row', 'close', 'Until you play it again')))
        if self.section != 'calendar':
            rows.append(('filter', row('Filter and sort', 'filter')))
        if cid != 71 and not slot:
            rows.append(('view', row('Change view', 'v-' + self.view, 'Now: ' + next(n for n, v, _ in VIEWS if v == self.view))))
        i = ask(media, meta_of(media), [r for _, r in rows])
        what = rows[i][0] if i >= 0 else ''
        if what == 'watch':
            self.carry_on(media)
        elif what == 'other':
            self.watch_now(media, other=True)
        elif what == 'about':
            self.launch(media)
        elif what == 'seen':
            self.tell_seen(media, e)
            self.after_mark(cid, pos)
        elif what == 'hide':
            p.hide(media)
            self.fill_rows()
            self.focus(cid if self.slot_of(cid) else SLOTS[0] if self.slots else 52)
        elif what == 'notforme':
            self.not_for_me(media, e, cid, pos)
        elif what == 'save':
            self.store.toggle(media)
            tell('%s: %s' % ('Removed from My list' if saved else 'Added to My list', title_of(media)))
            self.after_mark(cid, pos)
        elif what == 'watched':
            if rate(media, self.store):
                self.after_mark(cid, pos)
        elif what == 'filter':
            self.open_filters()
        elif what == 'view':
            self.choose_view()

    def not_for_me(self, media, e, cid, pos):
        """Not for me, or taking that back."""
        off = lists.NotForMe(DATA).toggle(media)
        tell(('Not suggested any more: %s' if off else 'It can come up again: %s') % title_of(media))
        if off and ADDON.getSetting('report') != 'false' and not smart.is_adult(media):
            background(report_drop, media, e['progress'] if e else 0)
        self.know()
        gone = lambda rows: [x for x in rows if self.entry(x)[0]['id'] != media['id']]
        if off and self.section == 'search':
            self.finder.learn(self.entries)
            self.all_results = gone(self.all_results)
            self.show_results() if cid == 71 else self.fill_seek()
        elif off and self.section not in ('mylist', 'watched') and cid in VIEW_ID.values():
            self.items = gone(self.items)
            self.render(select=min(pos, max(0, len(self.items) - 1)))
        else:
            self.after_mark(cid, pos)

    def after_mark(self, cid, pos):
        """My list or Watched changed: update the page, or just the corner of that one title."""
        self.know()
        here, gone = self.slot_of(cid), self.thin(cid, pos)
        if self.section == 'home':
            self.fill_rows()
            if here:
                return self.focus(cid if self.slot_of(cid) else SLOTS[0] if self.slots else 52)
        if self.section in LISTS:
            return self.reload(keep_focus=True)
        if gone:
            return
        rows =self.results if cid == 71 else self.items
        if cid and 0 <= pos < len(rows) and pos < self.getControl(cid).size():
            k = str(self.entry(rows[pos])[0]['id'])
            self.getControl(cid).getListItem(pos).setProperties({'mark': glyph('check' if k in self.done else 'bookmarked' if k in self.store.d['saved'] else '')})

    def thin(self, cid=0, pos=-1):
        """With Not watched on, a title leaves the page once it has been watched. True if any did. LISTS are read again instead."""
        out = lambda rows: [n for n, x in enumerate(rows) if str(self.entry(x)[0]['id']) in self.done]
        if self.section == 'search':
            if not self.schoice.d['unseen'] or not out(self.results):
                return False
            self.show_results()
            if self.results:
                self.getControl(71).selectItem(max(0, min(pos, len(self.results) - 1)))
            else:
                self.setProperty('message', 'Nothing fits all of that. Take off a filter above.')
                if cid == 71:
                    self.focus(77)
            return True
        gone = out(self.items) if self.section not in LISTS + ('calendar',) and self.choice.d['unseen'] else []
        if not gone:
            return False
        box = VIEW_ID[self.view]
        pos = pos if cid == box and pos >= 0 else max(0, self.getControl(box).getSelectedPosition())
        self.items = [x for n, x in enumerate(self.items) if n not in gone]
        if not self.items:
            self.reload(keep_focus=cid != box)
            return True
        if self.getProperty('busy'):        # more titles are on their way, counted from the old end
            self.token += 1
            self.setProperty('busy', '')
        self.render(select=max(0, min(pos - sum(n < pos for n in gone), len(self.items) - 1)))
        self.near_end()
        return True

    def watch_now(self, media, other=False):
        self.setProperty('busy', '1')
        try:
            media = dict(media, **self.api.detail(media['id']))     # streaming services and official site
        except api_mod.ApiError as e:
            log(str(e))         # the add-ons still work
        finally:
            self.setProperty('busy', '')
        link = None if other else site_way(media)
        cid = self.getFocusId()
        cmd = open_link(media, link) if link else watch(media, self.store)
        if cmd:
            self.command = cmd
            return self.quit()
        self.after_mark(cid, self.getControl(cid).getSelectedPosition() if cid in VIEW_ID.values() or cid in SLOTS or cid == 71 else -1)
        self.how_was_it()

    # ----- search -----
    def fill_suggestions(self):
        """Ideas from what the person likes, and what they asked before. The first one opens the categories."""
        ideas = ask_mod.Page(DATA).d.get('ideas') or self.finder.ideas()
        self.suggest = [('', 'Pick a category', 'tiles')] + [(q, q, 'spark') for q in ideas[:6]] + [(q, q, 'clock') for q in self.store.d['recent']]
        self.setProperty('hint', 'A title, or describe it: \u201c%s\u201d' % (ideas[0] if ideas else 'like Death Note'))
        c = self.getControl(72)
        c.reset()
        c.addItems([plain(n, g) for _, n, g in self.suggest])
        self.fill_seek()

    def fill_seek(self):
        """The rows before anything is asked."""
        rows = [(r['name'], [m for m in r['items'] if m['id'] not in self.finder.seen and not lists.series(m) & self.finder.over]) for r in ask_mod.Page(DATA).d.get('rows') or []]
        self.seek = [r for r in rows if r[1]][:len(SEEK)]
        for n, cid in enumerate(SEEK):
            name, media = self.seek[n] if n < len(self.seek) else ('', [])
            self.setProperty('seek%d' % (n + 1), name)
            c = self.getControl(cid)
            pos = max(0, c.getSelectedPosition())
            c.reset()
            c.addItems([self.dressed(self.for_them(m)) for m in media])
            if media:
                c.selectItem(min(pos, len(media) - 1))

    def for_them(self, m, badge=''):
        """A title with how well it fits the person, if they have not seen it."""
        n = self.finder.match(m) if m['id'] not in self.finder.seen else 0
        return m, badge or ('%d%% for you' % n if n else '')

    def find_seek(self, token):
        """Works the rows out again, once a day or when the lists changed."""
        here = lambda: token == self.token and self.alive and self.section == 'search'
        if not self.seek and here():
            self.setProperty('message', 'Finding titles you might like')
        try:
            self.finder.learn(self.seen(quiet=True))
            if ask_mod.Page(DATA).refresh(self.finder) and here():
                self.fill_suggestions()
        except api_mod.ApiError as e:
            log(str(e))
        except Exception:
            log(traceback.format_exc())
        if here():
            self.setProperty('message', '')

    def ask_for(self):
        """Opens the keyboard."""
        said = xbmcgui.Dialog().input('A title, a category, or describe it', self.query)
        if said and said.strip():
            self.set_query(said)
            self.store.remember(said)
            background(self.focus_results, self.token, 70)

    def set_query(self, q):
        self.query = q[:120]
        self.setProperty('query', self.query)
        self.token += 1
        background(self.run_search, self.token)

    def voice_search(self):
        said = voice.ask()
        if said:
            self.set_query(said)
            self.store.remember(said)
            background(self.focus_results, self.token, 78)

    def focus_results(self, token, start):
        """After asking, move to the first match unless the user has gone elsewhere."""
        for _ in range(100):
            time.sleep(.15)
            if token != self.token or not self.alive or self.getFocusId() != start:
                return
            if self.results:
                return self.focus(71)

    def run_search(self, token):
        """What the whole sentence asks for, with the categories that are ticked."""
        q, cats = self.query.strip(), self.schoice.d['cats']
        self.setProperty('asked', '1' if q or cats else '')
        self.setProperty('understood', '')
        self.setProperty('message', '')
        self.searched = (q, list(cats))
        self.fill_chips()
        if not q and not cats:
            self.all_results = []
            return self.show_results()
        self.setProperty('busy', '1')
        msg, got = 'Nothing fits that. Try fewer words, or say it another way.', []
        try:
            self.finder.learn(self.entries)
            r = self.finder.search(q, cats)
            heard = r['heard']
            got = [self.for_them(m) for m, _ in r['items']]
            if not got and not self.finder.prepare():       # the catalog is still on its way
                got = [(m, '') for m in self.index.search(q)]
            have = {m['id'] for m, _ in got}
            got += [(m, 'Related') for m in (r['more'][1] if r['more'] and got else ()) if m['id'] not in have]
        except api_mod.ApiError as e:
            msg, heard, got = str(e), [], [(m, '') for m in self.index.search(q)]
        if token != self.token or not self.alive:
            return
        self.setProperty('busy', '')
        self.setProperty('understood', '  \u00b7  '.join(heard))
        self.index.add([m for m, _ in got])
        self.all_results = got
        self.show_results()
        self.setProperty('message', '' if self.results else msg)

    def show_results(self):
        c = self.getControl(71)
        ch = self.schoice
        badge = {m['id']: b for m, b in self.all_results}
        self.results = [(m, badge[m['id']]) for m in smart.order([m for m, _ in self.all_results if smart.keep(m, ch.filters) and DUBS.suits(m, ch.d['voice']) and not (ch.d['unseen'] and str(m['id']) in self.done)], ch.d['sort'])]
        pos = c.getSelectedPosition()
        c.reset()
        c.addItems([self.dressed(m) for m in self.results])
        if 0 < pos < len(self.results):
            c.selectItem(pos)
        n = len(self.results)
        self.tell_count('%d match%s' % (n, '' if n == 1 else 'es') if n else 'Nothing fits' if self.panel else '')

    # ----- input -----
    def seek_at(self, cid, pos):
        n = SEEK.index(cid)
        return self.seek[n][1][pos] if n < len(self.seek) and 0 <= pos < len(self.seek[n][1]) else None

    def launch(self, media, again=False):
        """The title's page. again: offer another one there. True if that was pressed."""
        state = lambda: json.dumps([sorted(self.store.d['saved']), self.store.d['watched'], progress.Progress(DATA).d['eps']])
        before, cid = state(), self.getFocusId()
        cmd, source = open_title(self.api, self.store, media, self.entry_of(media), again)
        if cmd == AGAIN:
            return True
        if cmd:
            self.command, self.title = cmd, source
            self.quit()
        elif before != state() and (cid in VIEW_ID.values() or cid in SLOTS or cid == 71):
            self.after_mark(cid, self.getControl(cid).getSelectedPosition())
            self.how_was_it()
        elif before != state():     # opened from somewhere else, such as Surprise me
            self.know()
            self.thin()

    def onClick(self, cid):
        try:
            self.clicked(cid)
        except Exception:
            log(traceback.format_exc())
            xbmcgui.Dialog().notification('Lantern', 'That did not work. The Kodi log has the details.')

    def clicked(self, cid):
        pos = self.getControl(cid).getSelectedPosition() if cid not in (9001, 78) else -1
        if cid == 9000:
            self.go(RAIL[pos][0])
        elif cid == 9001:       # slides out when pressing left on the menu
            self.open_settings()
            self.setFocusId(9000)
        elif cid in VIEW_ID.values():
            if pos == len(self.items) and self.more:
                self.token += 1
                background(self.load, self.token)
            elif 0 <= pos < len(self.items):
                media, badge = self.entry(self.items[pos])
                if self.section == 'home' and badge and media['id'] in [x[0]['id'] for x in self.mine.get('continue', ())]:
                    return self.carry_on(media)
                self.launch(media)
        elif self.slot_of(cid) and 0 <= pos < len(self.mine[self.slot_of(cid)]):
            media, p = self.mine[self.slot_of(cid)][pos][0], progress.Progress(DATA)
            if self.slot_of(cid) == 'continue' or self.slot_of(cid) == 'new' and p.get(media).get('folder'):
                return self.carry_on(media)
            self.launch(media)
        elif cid in (73, 77):
            self.chip(cid)
        elif cid == 74:
            self.go('categories', [self.getControl(74).getSelectedItem().getLabel()])
        elif cid == 70:
            self.ask_for()
        elif cid in SEEK and self.seek_at(cid, pos):
            self.launch(self.seek_at(cid, pos))
        elif cid == 78:
            self.voice_search()
        elif cid == 72:
            if not self.suggest[pos][0]:
                self.open_filters('cats')
                return self.focus(77 if self.schoice.d['cats'] else 72)
            self.set_query(self.suggest[pos][0])
            background(self.focus_results, self.token, 72)
        elif cid == 71 and 0 <= pos < len(self.results):
            self.launch(self.results[pos][0])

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
        else:
            self.near_end()

    def quit(self):
        if self.command:
            self.left = self.leave()        # now, while the window still has its lists
        self.alive = False
        self.token += 1
        self.close()


def watch_from_app(i):
    """The Lantern app on this device sends a title over, to be opened in one of Kodi's add-ons."""
    if xbmcgui.Window(10000).getProperty('lantern.open'):
        return tell('Close Lantern in Kodi first, then try again.')
    try:
        got = [m for adult in ((False, True) if adults() else (False,)) for m in api_mod.Api(BASE).page(ttl=86400, id_in=[i], adult=adult)[0]]
    except api_mod.ApiError as e:
        return tell(str(e))
    if got:
        cmd = straight(got[0], how_far(got[0])) or watch(got[0], Store())
        if cmd:
            cmd()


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
    origin, was = addons.where(), None
    who_is_watching()
    while True:
        w = MainWindow('lantern-main.xml', PATH, 'Default', '1080i')
        w.resume = was
        try:
            w.doModal()
            cmd, was, restart = w.command, w.left, w.restart
        finally:
            home.clearProperty('lantern.open')
            del w
        if restart:
            home.setProperty('lantern.open', '1')
            was = None
            continue
        if not cmd:
            return
        # Lantern steps aside. When the person comes back out, it shows itself again as it was
        trip = addons.Trip(origin, 'plugin://' if callable(cmd) else 'videodb://')
        if callable(cmd):
            cmd(trip)
        else:
            xbmc.executebuiltin(cmd)
        if not trip.wait():
            return
        track.send_off(None, '')
        home.setProperty('lantern.open', '1')
