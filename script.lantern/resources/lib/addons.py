"""Sends a title to any installed add-on.

Add-ons share no common search address, so nothing here is specific to one of them. Lantern opens the
add-on at the Search entry of its own menu, waits for the keyboard and types the title. Where Search
leads to another menu with New search in it, Lantern goes through that as well. If exactly one result is
the title itself, Lantern opens it. Trip then waits for the person to come back out, so that Lantern can
show itself again where they left it. If the menu has no Search entry, the add-on opens at its start and the title is typed once a keyboard comes up.
"""
import json
import re
import threading
import time

import xbmc
import xbmcgui

from . import smart

ME = 'script.lantern'
PLUGIN, SCRIPT = 'xbmc.python.pluginsource', 'xbmc.python.script'
WINDOW = {'video': 'Videos', 'audio': 'Music', 'executable': 'Programs'}
SEARCH = re.compile(r'\b(search|find|suche|suchen|buscar|b\u00fasqueda|recherche|rechercher|cerca|ricerca|zoeken|pesquisar|pesquisa|'
                    r's\u00f6k|szukaj)\b|\u691c\u7d22|\u641c\u7d22|\u043f\u043e\u0438\u0441\u043a', re.I)
NEW = re.compile(r'\bnew\s+([\w-]+\s+)?search\b|\bsearch\s*[-(:]?\s*new\b|\bneue suche\b|\bnueva b\u00fasqueda\b|\bnouvelle recherche\b|'
                 r'\bnuova ricerca\b|\bnova (pesquisa|busca)\b', re.I)
NOT_SEARCH = re.compile(r'\b(history|recent|clear|delete|remove|settings?|actors?|people|person|cast|studio|genre|user)\b', re.I)
PRIVATE = re.compile(r'\b(password|passcode|pin|user ?name|user|e-?mail|log ?in|sign ?in|token|api|key|code|url|address)\b', re.I)


def rpc(method, **params):
    r = json.loads(xbmc.executeJSONRPC(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})))
    return r.get('result') or {}


def plain(label):
    """Label without Kodi's [B] and [COLOR] marks."""
    return re.sub(r'\[/?(?:B|I|LIGHT|UPPERCASE|LOWERCASE|CAPITALIZE|COLOR|CR)[^\]]*\]', '', label or '').strip()


def installed(contents=('video',)):
    """Every enabled add-on that offers one of these kinds of content, by name."""
    out = {}
    for content in contents:
        for kind in (PLUGIN, SCRIPT):
            for a in rpc('Addons.GetAddons', type=kind, content=content, enabled=True, properties=['name', 'thumbnail']).get('addons') or []:
                if a['addonid'] != ME:
                    out.setdefault(a['addonid'], {'id': a['addonid'], 'name': plain(a.get('name')) or a['addonid'],
                                                  'icon': a.get('thumbnail') or '', 'type': kind, 'content': content})
    return sorted(out.values(), key=lambda a: a['name'].lower())


def search_entry(files, movie=False, inside=False):
    """The best Search entry in an add-on's menu, or None. Inside a search menu only the label counts,
    because past searches there have search addresses too."""
    best = (0, None)
    for f in files:
        label, url = plain(f.get('label')), f.get('file') or ''
        if not url.startswith('plugin://') or NOT_SEARCH.search(label):
            continue
        new = bool(NEW.search(label))
        if inside and not new and re.search(r':\s*\S|["\']', label):
            continue        # a past search, such as "Search: naruto"
        score = 8 if new else 4 if SEARCH.search(label) else 2 if 'search' in url.lower() and not inside else 0
        if score:
            score += 2 if 'anime' in label.lower() else 0
            is_movie, is_show = re.search(r'\b(movies?|films?)\b', label, re.I), re.search(r'\b(tv|shows?|series)\b', label, re.I)
            if bool(is_movie) != bool(is_show):
                score += 1 if bool(is_movie) == movie else -1
        if score > best[0]:
            best = (score, f)
    return best[1]


def quoted(url):
    return '"%s"' % url.replace('\\', '\\\\').replace('"', '\\"')


def menu(addon, wait=20):
    """The add-on's first screen. None if the user cancelled, empty if the add-on did not answer."""
    got = []

    def ask():
        try:
            got.append(rpc('Files.GetDirectory', directory='plugin://%s/' % addon['id'], media='files').get('files') or [])
        except (ValueError, TypeError):
            got.append([])
    threading.Thread(target=ask, daemon=True).start()
    box, mon, end = xbmcgui.DialogProgress(), xbmc.Monitor(), time.time() + wait
    box.create('Lantern', 'Opening %s' % addon['name'])
    try:
        while not got and time.time() < end:
            if box.iscanceled() or mon.waitForAbort(.1):
                return None
            box.update(int(100 * (1 - (end - time.time()) / wait)))
    finally:
        box.close()
    return got[0] if got else []


def on_screen(limit=60):
    """The entries of the menu Kodi is showing. Reading them does not run the add-on again."""
    try:
        count = min(limit, int(xbmc.getInfoLabel('Container.NumAllItems') or xbmc.getInfoLabel('Container.NumItems') or 0) + 1)
    except ValueError:
        return []
    at = 'Container.ListItemAbsolute(%d).'
    return [{'label': xbmc.getInfoLabel((at + 'Label') % i), 'file': xbmc.getInfoLabel((at + 'FolderPath') % i),
             'year': xbmc.getInfoLabel((at + 'Year') % i), 'at': i} for i in range(count)]


EXTRA = re.compile(r'[\[(](?:19|20)\d\d[\])]|[\[(](?:tv|movie|film|ova|ona|special|sub|dub|subbed|dubbed|sub ?[/&|+] ?dub|dual audio|hd|uncensored|'
                   r'\d+ ?(?:eps?|episodes?))[\])]', re.I)


def same_name(label):
    """What must agree for two names to be one title: the words, the season, and whether it is a part."""
    name = smart.norm(EXTRA.sub(' ', plain(label)))
    base, season = smart.split_season(name)
    return (base, season or 1, ' part ' in ' %s ' % name) if base else None


def exact_match(rows, names, year=0):
    """The one result that is this title, or None if there is none or more than one it could be."""
    want = {same_name(n) for n in names} - {None}
    found = {}
    for r in rows:
        if not r['file'].startswith('plugin://') or same_name(r['label']) not in want:
            continue
        said = re.search(r'[\[(]((?:19|20)\d\d)[\])]', plain(r['label']))
        its = int(said.group(1)) if said else int(r['year']) if r.get('year', '').isdigit() else 0
        if year and its and abs(its - year) > 1:
            continue        # a remake or an older show of the same name
        found.setdefault(r['file'], dict(r, its=its))
    hits = list(found.values())
    if len(hits) > 1 and year:
        hits = [h for h in hits if h['its'] == year] or hits
    return hits[0] if len(hits) == 1 else None


LISTINGS = (10025, 10502, 10001)        # Kodi's Videos, Music and Programs windows


def where():
    """(window, folder) on screen now. The folder counts only in windows that list things."""
    win = xbmcgui.getCurrentWindowId()
    return win, xbmc.getInfoLabel('Container.FolderPath') if win in LISTINGS else ''


def keyboard_up():
    return xbmc.getCondVisibility('Window.IsActive(virtualkeyboard)')


class Trip:
    """A visit to an add-on, the library or a trailer, and noticing when it is over.

    That is when the person is back on the screen Lantern was opened from, or on Kodi's home screen. It is also
    when they press Back on the page Lantern brought them to: what lies behind it is only the search that led there."""

    def __init__(self, origin, expect='plugin://'):
        self.origin, self.expect, self.away, self.asked, self.still = origin, expect, False, False, 0
        self.trail, self.landed, self.arrived, self.heading = set(), '', False, ''

    def over(self):
        now = where()
        if xbmc.getCondVisibility('Player.HasVideo') or not (now[0] == 10000 or now == self.origin):
            self.away, self.still = True, 0
            return False
        if xbmc.getCondVisibility('System.HasActiveModalDialog'):
            self.asked, self.still = True, 0
            return False
        self.still += 1
        # only a dialog so far (a keyboard, a busy sign): the add-on may still be on its way
        return self.still >= 3 if self.away else self.asked and self.still >= 40

    def passing(self, folder):
        """A menu on the way to the title."""
        if folder:
            self.trail.add(folder)

    def land(self, folder):
        self.trail.discard(folder)
        self.landed, self.arrived = folder, False

    def went_back(self):
        if not self.landed or xbmc.getCondVisibility('Player.HasVideo'):
            return False
        win, folder = where()
        if win not in LISTINGS or not folder:
            return False
        if keyboard_up():       # going back to a New search asks for the words again
            return self.arrived and bool(self.heading) and plain(xbmc.getInfoLabel('Control.GetLabel(311)')) == self.heading
        if folder not in self.trail:
            self.arrived = True
        return self.arrived and folder in self.trail

    def astray(self):
        """The person went on to something else in Kodi, so Lantern should not interrupt."""
        win, folder = where()
        if win >= 13000 or win in (12005, 12006) or (win, folder) == self.origin or xbmc.getCondVisibility('Player.HasVideo') \
                or xbmc.getCondVisibility('System.HasActiveModalDialog'):
            return False        # an add-on's own window, or something playing
        return bool(folder) and not folder.startswith(self.expect) if win in LISTINGS else True

    def wait(self, first=20):
        """True when it is time to show Lantern again."""
        mon, start, lost = xbmc.Monitor(), time.time(), 0
        while not mon.waitForAbort(.2):
            if xbmcgui.Window(10000).getProperty('lantern.open'):
                return False        # opened by hand meanwhile
            if self.over() or not self.away and time.time() - start > first:
                return True
            if self.went_back():
                if keyboard_up():
                    xbmc.executebuiltin('Dialog.Close(virtualkeyboard,true)')
                    mon.waitForAbort(.4)
                settle()
                xbmc.executebuiltin('ActivateWindow(Home)')
                mon.waitForAbort(.3)
                return True
            lost = lost + 1 if self.away and self.astray() else 0
            if lost > 15:
                return False
        return False


def looks():
    return tuple(xbmc.getInfoLabel(k) for k in ('Container.FolderPath', 'Container.NumItems', 'Container.ListItemAbsolute(1).Label'))


def open_title(addon, names, year, before, wait=45, trip=None):
    """Waits for the results and opens the title if it is plainly there. Otherwise the results stay on screen."""
    mon, end, shown, still, hops = xbmc.Monitor(), time.time() + wait, None, 0, 0
    while time.time() < end:
        if mon.waitForAbort(.2) or xbmcgui.Window(10000).getProperty('lantern.open') or xbmc.getCondVisibility('Player.HasVideo'):
            return False
        if trip and trip.over():
            return False
        now = looks()
        if xbmc.getInfoLabel('Container.PluginName') != addon['id'] or now == before or \
                xbmc.getCondVisibility('Container.IsUpdating') or xbmc.getCondVisibility('System.HasActiveModalDialog'):
            shown, still = None, 0
            continue
        still = still + 1 if now == shown else 0
        shown = now
        if still < 2:
            continue
        rows = on_screen()
        hit = exact_match(rows, names, year)
        if trip:
            trip.land(now[0])
        if not hit or not xbmc.getCondVisibility('Container.ListItemAbsolute(%d).IsFolder' % hit['at']):
            return False        # not there, more than one, or something that would start playing by itself
        xbmc.executebuiltin('Container.Update(%s)' % quoted(hit['file']))
        opened = not hops and any(NEW.search(plain(r['label'])) for r in rows)
        if trip and (opened or len(rows) == 1):     # with more results, Back shows those first, in case it was another one
            trip.passing(now[0])
            trip.land(hit['file'])
        # a list of past searches: that opened the search, so its results come next
        if not opened:
            return True
        hops, before = hops + 1, now
    return False


def go_deeper(at_search, movie, been):
    """Opens New search if the menu on screen has it. Returns True if it opened something."""
    rows = [f for f in on_screen() if f['file'] not in been]
    if not at_search:       # the user is finding the way: only step in for a plain New search
        rows = [f for f in rows if NEW.search(plain(f['label']))]
    entry = search_entry(rows, movie, inside=True)
    if not entry:
        return False
    been.add(entry['file'])
    folder = xbmc.getCondVisibility('Container.ListItemAbsolute(%d).IsFolder' % entry['at'])
    xbmc.executebuiltin(('Container.Update(%s)' if folder else 'RunPlugin(%s)') % quoted(entry['file']))
    return True


def type_title(addon, title, at_search, first=30, later=120, movie=False, been=(), names=(), year=0, trip=None):
    """Types the title into the next search keyboard, as long as the user stays in the add-on."""
    mon, start, seen = xbmc.Monitor(), time.time(), False
    been, steps, shown, still = set(been), 0, None, 0
    while time.time() - start < (later if seen else first):
        if mon.waitForAbort(.2) or xbmcgui.Window(10000).getProperty('lantern.open') or trip and trip.over():
            return False
        if keyboard_up():
            if mon.waitForAbort(.3):
                return False
            heading = plain(xbmc.getInfoLabel('Control.GetLabel(311)'))
            search = bool(SEARCH.search(heading))
            if PRIVATE.search(heading) and not search:
                continue        # a sign-in box, not a search
            # Press OK only when this is surely a search. Otherwise the user confirms the text.
            before = looks()
            if trip:
                trip.passing(before[0] if where()[0] in LISTINGS and before[0].startswith('plugin://%s' % addon['id']) else '')
                trip.heading = heading
            rpc('Input.SendText', text=title, done=at_search or search)
            if names and addon.get('type') == PLUGIN:
                open_title(addon, names, year, before, trip=trip)
            return True
        if xbmc.getInfoLabel('Container.PluginName') == addon['id']:
            seen = True
            # Wait until the menu has stopped changing, then look for New search in it.
            now = (xbmc.getInfoLabel('Container.FolderPath'), xbmc.getInfoLabel('Container.NumItems'))
            busy = xbmc.getCondVisibility('Container.IsUpdating') or xbmc.getCondVisibility('System.HasActiveModalDialog')
            still = still + 1 if now == shown and not busy else 0
            shown = now
            if trip and at_search:
                trip.passing(now[0])
            if still == 2 and steps < 3 and go_deeper(at_search, movie, been):
                steps, at_search = steps + 1, True
        elif seen:
            return False        # left the add-on
    return False


def play_next(addon, folder, ep, trip=None, wait=30):
    """Opens the list the last episode was played from and plays the next one, as pressing it would. Without an
    episode, or when it is not plainly there, the list stays on screen. None if the add-on did not show the list."""
    from . import track
    settle()
    xbmc.executebuiltin('ActivateWindow(%s,%s,return)' % (WINDOW[addon['content']], quoted(folder)))
    mon, end, shown, still = xbmc.Monitor(), time.time() + wait, None, 0
    while time.time() < end:
        if mon.waitForAbort(.2) or xbmcgui.Window(10000).getProperty('lantern.open') or trip and trip.over():
            return False
        now = looks()
        if xbmc.getInfoLabel('Container.PluginName') != addon['id'] or xbmc.getCondVisibility('Container.IsUpdating') or xbmc.getCondVisibility('System.HasActiveModalDialog'):
            shown, still = None, 0
            continue
        still = still + 1 if now == shown else 0
        shown = now
        if still < 2:
            continue
        if not ep:
            return True
        at, hits = 'Container.ListItemAbsolute(%d).', []
        for r in on_screen(500):
            said = xbmc.getInfoLabel((at + 'Episode') % r['at'])
            if r['file'].startswith('plugin://') and (int(said) if said.isdigit() else track.number(r['label'])) == ep:
                hits.append(r)
        if len(hits) == 1:
            r = hits[0]
            if xbmc.getCondVisibility((at + 'IsFolder') % r['at']):
                xbmc.executebuiltin('Container.Update(%s)' % quoted(r['file']))
            elif xbmc.getInfoLabel((at + 'Property(IsPlayable)') % r['at']).lower() == 'true':
                xbmc.executebuiltin('PlayMedia(%s)' % quoted(r['file']))
            else:
                xbmc.executebuiltin('RunPlugin(%s)' % quoted(r['file']))
        return True
    return None


def settle():
    """Kodi refuses to open a window while a dialog is still closing."""
    mon = xbmc.Monitor()
    for _ in range(30):
        if not xbmc.getCondVisibility('System.HasActiveModalDialog') or mon.waitForAbort(.1):
            return


def send(addon, title, movie=False, names=(), year=0, trip=None):
    settle()
    if addon['type'] == SCRIPT:
        xbmc.executebuiltin('RunAddon(%s)' % addon['id'])
        return type_title(addon, title, False, trip=trip)
    files = menu(addon)
    if files is None:
        return False
    settle()
    entry = search_entry(files, movie)
    root = 'plugin://%s/' % addon['id']
    window = WINDOW[addon['content']]
    if entry and entry.get('filetype') == 'directory':
        xbmc.executebuiltin('ActivateWindow(%s,%s,return)' % (window, quoted(entry['file'])))
    else:
        xbmc.executebuiltin('ActivateWindow(%s,%s,return)' % (window, quoted(root)))
        if entry:       # an action rather than a folder: run it from inside the add-on
            mon, end = xbmc.Monitor(), time.time() + 15
            while xbmc.getInfoLabel('Container.PluginName') != addon['id'] and time.time() < end:
                if mon.waitForAbort(.2):
                    return False
            xbmc.executebuiltin('RunPlugin(%s)' % quoted(entry['file']))
    if trip and entry:
        trip.passing(entry['file'])
    return type_title(addon, title, bool(entry), movie=movie, been=[entry['file']] if entry else [], names=names, year=year, trip=trip)
