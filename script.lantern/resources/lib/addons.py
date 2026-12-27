"""Sends a title to any installed add-on.

Add-ons share no common search address, so nothing here is specific to one of them. Lantern opens the
add-on at the Search entry of its own menu, waits for the keyboard and types the title. If the menu has
no Search entry, the add-on opens at its start and the title is typed once a keyboard comes up.
"""
import json
import re
import threading
import time

import xbmc
import xbmcgui

ME = 'script.lantern'
PLUGIN, SCRIPT = 'xbmc.python.pluginsource', 'xbmc.python.script'
WINDOW = {'video': 'Videos', 'audio': 'Music', 'executable': 'Programs'}
SEARCH = re.compile(r'\b(search|find|suche|suchen|buscar|b\u00fasqueda|recherche|rechercher|cerca|ricerca|zoeken|pesquisar|pesquisa|'
                    r's\u00f6k|szukaj)\b|\u691c\u7d22|\u641c\u7d22|\u043f\u043e\u0438\u0441\u043a', re.I)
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


def search_entry(files, movie=False):
    """The best Search entry in an add-on's menu, or None."""
    best = (0, None)
    for f in files:
        label, url = plain(f.get('label')), f.get('file') or ''
        if not url.startswith('plugin://') or NOT_SEARCH.search(label):
            continue
        score = 4 if SEARCH.search(label) else 2 if 'search' in url.lower() else 0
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


def type_title(addon, title, at_search, first=30, later=120):
    """Types the title into the next search keyboard, as long as the user stays in the add-on."""
    mon, start, seen = xbmc.Monitor(), time.time(), False
    while time.time() - start < (later if seen else first):
        if mon.waitForAbort(.2) or xbmcgui.Window(10000).getProperty('lantern.open'):
            return False
        if xbmc.getCondVisibility('Window.IsActive(virtualkeyboard)'):
            if mon.waitForAbort(.3):
                return False
            heading = plain(xbmc.getInfoLabel('Control.GetLabel(311)'))
            search = bool(SEARCH.search(heading))
            if PRIVATE.search(heading) and not search:
                continue        # a sign-in box, not a search
            # Press OK only when this is surely a search. Otherwise the user confirms the text.
            rpc('Input.SendText', text=title, done=at_search or search)
            return True
        if xbmc.getInfoLabel('Container.PluginName') == addon['id']:
            seen = True
        elif seen:
            return False        # left the add-on
    return False


def settle():
    """Kodi refuses to open a window while a dialog is still closing."""
    mon = xbmc.Monitor()
    for _ in range(30):
        if not xbmc.getCondVisibility('System.HasActiveModalDialog') or mon.waitForAbort(.1):
            return


def send(addon, title, movie=False):
    settle()
    if addon['type'] == SCRIPT:
        xbmc.executebuiltin('RunAddon(%s)' % addon['id'])
        return type_title(addon, title, False)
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
    return type_title(addon, title, bool(entry))
