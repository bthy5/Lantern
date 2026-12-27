import harness as H, time, os, sys, json
from resources.lib import api, smart, ui
api.Api._post = H.fake_post
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)
ix = smart.Index(H.M)
def top(q, n=3): return [m['title']['english'] for m in ix.search(q)[:n]]
CASES = [('aot', 'Attack on Titan'), ('aot s3', 'Attack on Titan Season 3'), ('atack on titen', 'Attack on Titan'), ('shingeki', 'Attack on Titan'), ('friren', 'Frieren'), ('jjk', 'Jujutsu'), ('demon slayer', 'Demon Slayer'), ('demon slyer', 'Demon Slayer'),
 ('funny isekai', 'KONOSUBA'), ('sad romance movie', ('Your', 'A Silent')), ('like death note', ('MONSTER', 'Code')), ('90s space', ('Cowboy', 'Trigun')), ('cooking', 'Food Wars'), ('student finds a notebook that kills', 'Death Note'), ('slime', 'That Time'),
 ('volleyball', 'Haikyu'), ('isekai 2016', ('KONO', 'Re:Z')), ('dea', 'Death'), ('konosuba', 'KONO'), ('your name', 'Your Name'), ('qqqqzz', None)]
for q, w in CASES:
    r = top(q); ok = (not r) if w is None else bool(r) and r[0].startswith(w); print('ok  ' if ok else 'FAIL', q, '->', r)
    assert ok
big = smart.Index([dict(m, id=i * 100 + m['id'], title={'english': m['title']['english'] + ' ' + str(i), 'romaji': m['title']['romaji'], 'native': None}) for i in range(68) for m in H.M])
for q in ('atack on titen', 'funny isekai', 'like death note'):
    t = time.time(); big.search(q); print('1500 titles, %-16s %.0f ms' % (q, 1000 * (time.time() - t)))
names = [c[0] for c in smart.CATEGORIES]; assert len(set(names)) == len(names) and set(smart.WORDS.values()) <= set(names)
b = api.Api(H.DATA); assert [m['title']['english'][:4] for m in b.browse(1, ['Isekai', 'Comedy'])[0]] == ['KONO', 'That']
assert 'secret' not in api.clean(H.M[0]['description'])
b.build_index(wait=lambda s: False)
# drive the real windows
w = ui.MainWindow('lantern-main.xml'); w.onInit(); time.sleep(.4)
def shot(n, f): H.draw(w, f, '%s/%s.jpg' % (OUT, n))
def click(c, pos): w.getControl(c).pos = pos; w.onClick(c); time.sleep(.35)
assert w.view == 'showcase' and len(w.items) == 22 and w.foc == 52; shot('1-home', 52)
R = {k: i for i, (k, _) in enumerate(ui.RAIL)}
click(9000, R['season']); assert w.items
click(9000, R['categories']); w.getControl(74).pos = 0; shot('2-categories', 74)
click(74, 0); assert len(w.items) == 5; w.getControl(50).pos = 2; shot('3-isekai', 50)
H.DIALOG[:] = [[names.index('Isekai'), names.index('Comedy')]]; click(73, 1); assert len(w.items) == 2
H.DIALOG[:] = [2]; w.change_view(); time.sleep(.2); assert w.view == 'list'; shot('4-mix-list', 51)
H.DIALOG[:] = [2]; click(73, 0); assert w.sort == 'SCORE_DESC'
w.onAction(type('A', (), {'getId': lambda s: 92})()); assert w.getProperty('view') == 'categories'
click(9000, R['calendar']); assert w.items; shot('5-calendar', 50); click(73, 1); assert w.items
click(9000, R['search'])
for ch in 'funny isekai': (click(76, 0) if ch == ' ' else w.set_query(w.query + ch))
time.sleep(1.4); assert w.results[0]['title']['english'].startswith('KONO'); shot('6-search', 71)
H.DIALOG[:] = [2]; click(77, 1); assert not w.results; H.DIALOG[:] = [0]; click(77, 1); assert w.results
# official sites
LINKS = [{'site': 'Official Site', 'url': 'https://title.example/', 'type': 'INFO', 'language': 'Japanese', 'isDisabled': False},
              {'site': 'Official Site', 'url': 'https://gone.example/', 'type': 'INFO', 'language': None, 'isDisabled': True},
              {'site': 'Twitter', 'url': 'https://x.example/', 'type': 'SOCIAL', 'language': None, 'isDisabled': False}]
def site(*choices):
    def go(d): d.media = dict(d.media, externalLinks=LINKS); H.DIALOG[:] = list(choices); d.getControl(200).pos = 1; d.onClick(200)
    H.Win.script = go; H.CMDS.clear(); w.command = None; w.alive = True; w.store.d.pop('last_addon', None); w.launch(H.M[1]); return w.command
assert site(0, 0) == 'StartAndroidActivity("","android.intent.action.VIEW","","https://title.example/")'
assert site(0, 1) is None and H.CMDS == [('ok', 'Official site', 'https://title.example/')]
site(-1); assert [x for x in H.SHOWN if 'fficial' in x or 'Twitter' in x] == ['Official site (Japanese)'], H.SHOWN
H.Win.script = None; w.alive = True
# voice search
V = ui.voice
def speak(steps, platform=True):
    """steps: what the keyboard's text field shows over time. Returns what ask() gives and whether OK was pressed for the user."""
    st = {'open': False, 'i': -1, 'text': ''}; H.SENT.clear(); H.CMDS.clear(); old = H.x.getInfoLabel, H.x.getCondVisibility, H.x.Keyboard
    def words(k):
        if 'Action(VoiceRecognizer)' in H.CMDS and st['i'] < len(steps) - 1: st['i'] += 1
        st['text'] = steps[st['i']] if st['i'] >= 0 else ''; return st['text']
    class KB:
        def __init__(s, *a): pass
        def doModal(s):
            st['open'] = True; end = time.time() + 1.2
            while time.time() < end and not H.SENT: time.sleep(.01)
            st['open'] = False
        def isConfirmed(s): return bool(H.SENT)
        def getText(s): return H.SENT[0][0]
    H.x.getInfoLabel, H.x.getCondVisibility, H.x.Keyboard = words, lambda c: st['open'] if 'virtualkeyboard' in c else platform, KB
    try: return V.ask(), H.CMDS.count('Action(VoiceRecognizer)')
    finally: H.x.getInfoLabel, H.x.getCondVisibility, H.x.Keyboard = old
assert speak(['', '', 'funny', 'funny isekai']) == ('funny isekai', 1)
assert speak(['', 'd', 'de', 'dea', 'deat']) == ('', 1) and not H.SENT       # typing: the user presses OK
assert speak(['', '']) == ('', 1)                                             # nothing heard
assert V.tidy('Search for Death Note.') == 'Death Note' and V.tidy('Search') == 'Search' and V.tidy('Your Name') == 'Your Name'
click(9000, R['search']); assert w.foc == 78; V.ask = lambda: 'like death note'; w.onClick(78); time.sleep(1.4)
assert w.query == 'like death note' and w.results and w.foc == 71; w.getControl(78).pos = 0; shot('6b-voice', 78)
V.ask = lambda: ''; w.onClick(78); assert w.query == 'like death note'        # backing out keeps the search
def tw(d):
    H.draw(d, 200, OUT + '/7-title.jpg'); assert [m['id'] for m in d.row] == [2, 3, 4]
    d.getControl(200).pos = 3; d.onClick(200); assert '2' in w.store.d['saved']
    d.getControl(210).pos = 1; d.onClick(210); time.sleep(.3); assert len(d.row) == 5
    H.DIALOG[:] = [0]; d.getControl(200).pos = 1; d.onClick(200)
H.Win.script = tw
w.launch(H.M[1]); assert 'StartAndroidActivity' in w.command; print(w.command)
# any installed add-on
assert H.SHOWN == ['Crunchyroll', 'Alpha', 'Vid script', 'Zed', 'Other add-ons'], H.SHOWN
def pick(*choices):
    def go(d): H.DIALOG[:] = list(choices); d.getControl(200).pos = 1; d.onClick(200)
    H.Win.script = go; H.CMDS.clear(); H.SENT.clear(); w.command = None; w.alive = True
    w.launch(H.M[1]); w.command(); return list(H.CMDS), list(H.SENT)
row = lambda l, f, t='directory': {'label': l, 'file': f, 'filetype': t}
S = 'plugin://plugin.video.zed/?a=search,"x"(1)'
H.MENU[:] = [row('Search history', 'plugin://z/h'), row('[B]Search[/B]', S), row('Search movies', 'plugin://z/m')]
assert pick(3) == (['ActivateWindow(Videos,"plugin://plugin.video.zed/?a=search,\\"x\\"(1)",return)'], [('Attack on Titan', True)])
H.MENU[:] = [row('Airing', 'plugin://z/a')]        # no search: opens at the start, user confirms the text; last used is listed first
assert pick(0) == (['ActivateWindow(Videos,"plugin://plugin.video.zed/",return)'], [('Attack on Titan', False)]) and H.SHOWN[0] == 'Zed', H.SHOWN
H.INFO['Container.PluginName'] = 'plugin.video.zed'; H.MENU[:] = [row('Find', 'plugin://z/f', 'file')]
assert pick(0)[0][1] == 'RunPlugin("plugin://z/f")'
assert pick(3) == (['RunAddon(script.vid)'], [('Attack on Titan', False)])
H.MENU[:] = []; assert pick(4, 0)[0] == ['ActivateWindow(Programs,"plugin://plugin.program.tool/",return)'] and H.SHOWN == ['Tool'], H.SHOWN
H.INFO['Control.GetLabel(311)'] = 'Enter password'; H.SENT.clear()
assert not ui.addons.type_title({'id': 'q'}, 'x', True, first=.2) and not H.SENT
H.INFO.clear()
# Search that leads to a menu with New search: a small add-on simulator
def walk(menus, start, at_search=True, movie=False):
    A = ui.addons; st = {'at': start, 'kb': False}; H.SENT.clear(); H.CMDS.clear()
    def info(k):
        rows = menus[st['at']]; m = H.re.match(r'Container\.ListItemAbsolute\((\d+)\)\.(\w+)', k)
        if m:
            r = ([('..', '', True)] + rows + [('', '', False)] * 9)[int(m[1])]; return r[0] if m[2] == 'Label' else r[1]
        return {'Container.PluginName': 'p', 'Container.FolderPath': st['at'], 'Container.NumItems': str(len(rows))}.get(k, '')
    def cond(c):
        if c.startswith('Window.IsActive'): return st['kb']
        m = H.re.match(r'Container\.ListItemAbsolute\((\d+)\)\.IsFolder', c)
        return bool(m) and menus[st['at']][int(m[1]) - 1][2]
    def run(c):
        H.CMDS.append(c); u = c.split('"')[1]
        if u in menus: st['at'] = u
        else: st['kb'] = True
    old = H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin
    H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin = info, cond, run
    try: A.type_title({'id': 'p'}, 'T', at_search, first=1, later=1, movie=movie, been=[start])
    finally: H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin = old
    return list(H.CMDS), list(H.SENT)
P = 'plugin://p/'
past = ('naruto', P + 'search?q=naruto', True)
assert walk({P + 's': [past, ('[B]New Search[/B]', P + 'new', True), ('Clear search history', P + 'c', False)]}, P + 's') == (['Container.Update("plugin://p/new")'], [('T', True)])
assert walk({P + 's': [('New search...', P + 'new', False)]}, P + 's') == (['RunPlugin("plugin://p/new")'], [('T', True)])
two = {P + 's': [('Search movies', P + 'm', True), ('Search TV shows', P + 't', True)], P + 't': [('New search', P + 'tn', True), past], P + 'm': [('New search', P + 'mn', True)]}
assert walk(two, P + 's')[0] == ['Container.Update("plugin://p/t")', 'Container.Update("plugin://p/tn")'] and H.SENT == [('T', True)]
assert walk(two, P + 's', movie=True)[0][-1] == 'Container.Update("plugin://p/mn")'
assert walk({P + 's': [past, ('Search: bleach', P + 'search?q=b', True)]}, P + 's') == ([], [])     # never opens a past search
assert walk(two, P + 's', at_search=False) == ([], []) and walk(two, P + 't', at_search=False)[1] == [('T', True)]
assert ui.addons.search_entry([row('Search', 'plugin://z/s'), row('New search', 'plugin://z/n')])['file'].endswith('/n')
assert ui.find_in_library(H.M[0]) == 'ActivateWindow(Videos,videodb://tvshows/titles/7/,return)' and ui.find_in_library(H.M[1]) is None
H.Win.script = None; w.alive = True; click(9000, R['mylist']); assert len(w.items) == 1
# adults-only category: off by default, on by choice, and kept to itself
labels = lambda: [i.label for i in w.getControl(74).items]
click(9000, R['categories']); assert len(labels()) == 48 and 'Hentai' not in labels()
H.SET['adult'] = 'true'; click(9000, R['categories']); assert labels()[-1] == 'Hentai'
click(74, 48); assert [m['id'] for m in w.items] == [900], w.items        # barred tags never show
w.store.toggle(H.ADULT[0]); click(9000, R['mylist']); assert len(w.items) == 2
H.SET['adult'] = 'false'; click(9000, R['mylist']); assert len(w.items) == 1
w.index = smart.Index(); w.load_index(); assert not w.index.search('adult title')
click(9000, R['home']); assert not any(smart.is_adult(w.entry(m)[0]) for m in w.items)
def down(*a): raise api.ApiError("Can't reach AniList.")
api.Api._post = down; w.api.cache = H.tempfile.mkdtemp(); click(9000, R['home']); assert 'reach' in w.getProperty('message')
print('all UI checks passed')
