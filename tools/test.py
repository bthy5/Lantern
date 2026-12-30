import harness as H, time, os, sys, json
from resources.lib import api, smart, ui
api.Api._post = H.fake_post
real_choose, ui.panels.choose = ui.panels.choose, H.choose
real_back, ui.came_back = ui.came_back, lambda m, site: None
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
# only a few hundred titles are kept, also of a longer list from an older version, and it stays as old as it was
api.write_json(b.index_path, [dict(H.M[0], id=n) for n in range(1500)]); os.utime(b.index_path, (5e8, 5e8)); assert len(b.load_index()) == len(api.read_json(b.index_path)) == api.KEEP == 300 and b.index_stale()
real_page, calls_ = api.Api.page, []; api.Api.page = lambda s, **a: (calls_.append(a), ([dict(H.M[0], id=a.get('page', 1) * 100 + n) for n in range(50)], True))[1]; b.build_index(wait=lambda s: False); assert len(calls_) == 6 and len(b.load_index()) == 300; api.Api.page = real_page
os.remove(b.index_path); b.build_index(wait=lambda s: False)
like_ = b.look_up(smart.parse('like death note')); assert len(like_) > 5 and like_[0]['title']['english'] == 'Death Note', [m['title']['english'] for m in like_]
assert [m['title']['english'][:4] for m in b.look_up(smart.parse('funny isekai'))][-2:] == ['KONO', 'That']
# the big catalog: finds which titles, AniList says the rest
import shutil
from resources.lib import catalog as CA, playing as PL, foryou as FY
b2 = api.Api(OUT + '/cat'); assert not b2.catalog.find(smart.parse('mushishi')) and not b2.catalog.worth() and not b2.called(('mushishi', 1, False)); CA.URL = 'file://' + os.path.abspath('data/titles-1.json.gz')
assert b2.catalog.refresh() and not b2.catalog.refresh(); C_ = b2.catalog; T_ = {r[0]: r[2] for r in C_.load()}; assert 20000 < len(T_) < 21000 and not C_.signs('Hentai')
for q, w in (('mushishi', 'Mushishi'), ('atack on titen', 'Shingeki'), ('like death note', 'Death Note'), ('90s space', 'Cowboy Bebop'), ('sad romance movie', ('Koe', 'Kimi'))): f_ = C_.find(smart.parse(q)); assert T_[f_[0]].startswith(w) and len(f_) <= 40, (q, [T_[i] for i in f_[:4]])
assert not C_.find(smart.parse('qqqqzz')) and not C_.find(smart.parse('')) and all(C_.signs(c) for c in smart.CAT if c != 'Hentai')
asked_ = []; real_page = api.Api.page
def page_(s, **a):
    asked_.append(a); ids = a.get('id_in') or []
    return [dict(C_.light(next(r for r in C_.load() if r[0] == i)), coverImage={}) for i in ids], False
api.Api.page = page_
hist_ = [(C_.light(r), LS_) for r in C_.load() if r[2] in ('Death Note', 'Zankyou no Terror', 'Monster') and r[9] > 8 for LS_ in [{'status': 'done', 'score': 90, 'progress': 1}]]; assert len(hist_) >= 2
t = time.time(); got = FY.from_catalog(b2, hist_); assert len(got) == 150 and len(asked_) == 3 and not {m['id'] for m, _ in hist_} & {m['id'] for m in got}; print('picks from the catalog %.1f s' % (time.time() - t), [m['title']['romaji'] for m in got[:8]])
asked_.clear(); one = FY.for_mood(b2, ('Comedy',), (1, 13)); assert len(one) == 50 and len(asked_) == 1 and all(m['episodes'] <= 13 and smart.in_category(m, 'Comedy') for m in one) and [m['id'] for m in one] == [m['id'] for m in FY.for_mood(b2, ('Comedy',), (1, 13))]
assert all(m['format'] == 'MOVIE' for m in FY.for_mood(b2, (), 'movie'))
play_ = lambda **i: (lambda h: h and (h[0]['title']['romaji'], h[1]))(PL.who(i, None, lambda: (), b2.called))
assert play_(show='Mushishi', season='1', episode='3', length=24) == ('Mushishi', 3) and not play_(show='Mushishi', episode='3', length=55) and not play_(show='Mushishi', episode='90', length=24) and not play_(show='Mushishi', episode='3')
asked_.clear(); assert not play_(show='Mushishi', title='A song', length=4) and not play_(show='Breaking Bad', episode='3', length=47) and not asked_       # nothing is asked about what is not an anime
assert play_(title='Perfect Blue', length=81) == ('Perfect Blue', 1) and not play_(title='Perfect Blue', length=120)
api.Api.page = real_page; open(C_.path, 'wb').write(b'broken'); C_.rows = None; assert C_.load() == [] and not os.path.exists(C_.path); CA.URL = 'file:///nowhere'
# dubbed or not
from resources.lib import dubs as DU
DU.LIST = 'file://' + OUT + '/dubs.json'; json.dump({'dubbed': [m['idMal'] for m in H.M if m['id'] % 3] + list(range(90000, 91200)), 'incomplete': [5001]}, open(OUT + '/dubs.json', 'w'))
db = DU.Dubs(H.DATA); assert db.state(H.M[0]) == '' and db.suits(H.M[0], 'dub') and db.refresh() and not db.refresh() and [db.state(m) for m in H.M[:3]] == ['dub', 'part', 'sub'] and db.state(dict(H.M[0], idMal=None)) == ''
assert db.suits(H.M[1], 'dub') and not db.suits(H.M[2], 'dub') and db.suits(H.M[2], 'sub') and not db.refresh(time.time() + 90000)
open(OUT + '/dubs.json', 'w').write('404'); assert not db.refresh(time.time() + 2e5) and len(db.dub) > 1000; ui.DUBS.load()        # keeps what it had
# drive the real windows
w = ui.MainWindow('lantern-main.xml'); w.onInit(); time.sleep(.4)
def shot(n, f): H.draw(w, f, '%s/%s.jpg' % (OUT, n))
def click(c, pos): w.getControl(c).pos = pos; w.onClick(c); time.sleep(.35)
def chip(what, *answers):       # presses one of the buttons under the heading
    H.DIALOG[:] = list(answers); cid = 77 if w.section == 'search' else 73; click(cid, w.chips.index(what))
def press(d, what): d.getControl(200).pos = d.buttons.index(what); d.onClick(200)
assert w.view == 'showcase' and len(w.items) == 22 and w.foc == 52; shot('1-home', 52)
R = {k: i for i, (k, _, _) in enumerate(ui.RAIL)}
click(9000, R['season']); assert w.items and [i.label for i in w.getControl(73).items][2] == ui.season_name(0)
chip('season', 2); assert w.when == -1 and w.getProperty('title') == ui.season_name(-1); chip('season', -1); assert w.when == -1
assert (ui.season_of(1)[1] * 4 + ['WINTER', 'SPRING', 'SUMMER', 'FALL'].index(ui.season_of(1)[0])) - (ui.season_of(-3)[1] * 4 + ['WINTER', 'SPRING', 'SUMMER', 'FALL'].index(ui.season_of(-3)[0])) == 4
w.load_index(); click(9000, R['categories']); w.getControl(74).pos = 0; assert w.getControl(74).items[0].art['backdrop'].startswith('b:'); shot('2-categories', 74)
chip('Dark'); assert {i.p['group'] for i in w.getControl(74).items} == {'Dark'}; chip('')
click(74, 0); assert len(w.items) == 5; w.getControl(50).pos = 2; shot('3-isekai', 50)
# the filter panel: the page follows along
ACT = lambda n: type('A', (), {'getId': lambda s: n})()
def panel_(d):
    K = [k for k, _, _ in d.kinds]; assert K == ['sort', 'cats', 'voice', 'type', 'status', 'length', 'year', 'score', 'unseen'] and d.kind == 'sort' and d.foc == 410
    def to(k): d.foc = 410; d.getControl(410).pos = K.index(k); d.onAction(ACT(4)); assert d.kind == k; return [i.label for i in d.getControl(411).items]
    def tick(i): d.foc = 411; d.getControl(411).pos = i; d.onClick(411)
    opts = to('cats'); assert d.getControl(411).items[d.getControl(411).pos].label == 'Isekai'; tick(opts.index('Comedy'))
    assert d.getControl(410).items[1].p['value'] == 'Isekai, Comedy' and d.getControl(411).items[opts.index('Comedy')].p['on'] == '1'
    time.sleep(1); assert len(w.items) == 2 and d.getProperty('count') == '2 titles', (len(w.items), d.getProperty('count'))
    H.draw(d, 411, OUT + '/20-filter.jpg', under=OUT + '/3-isekai.jpg')
    to('type'); tick(1); time.sleep(1); assert not w.items and d.getProperty('count') == 'Nothing fits' and 'Take off a filter' in w.getProperty('message')
    tick(1); to('score'); tick(4); d.onAction(ACT(92)); assert d.foc == 410 and not getattr(d, 'closed', False)      # Back first returns to the left side
    to('sort'); tick(2); time.sleep(1); assert w.sort == 'SCORE_DESC' and len(w.items) == 2
    H.draw(d, 410, OUT + '/21-filter-sort.jpg', under=OUT + '/3-isekai.jpg')
    d.getControl(412).pos = 1; d.onClick(412); assert d.closed
w.setFocusId(50); H.Win.script = panel_; chip('filter'); H.Win.script = None
assert [c if isinstance(c, str) else c[0] for c in w.chips] == ['filter', 'sort', 'cats', 'cats', 'score', 'clear'] and w.getProperty('title') == 'Isekai  +  Comedy'
assert [i.label for i in w.getControl(73).items] == ['Filter', 'Top rated', 'Isekai', 'Comedy', '80%+', 'Clear all']; shot('22-tokens', 73)
chip(('score', 80)); assert ('score', 80) not in w.chips and len(w.items) == 2; chip(('cats', 'Comedy')); assert w.cats == ['Isekai'] and len(w.items) == 5
chip('sort', 1); assert w.sort == 'POPULARITY_DESC' and H.HEAD[0] == 'Sort by'
for v_, cid in ui.VIEW_ID.items():      # every view draws, holds the titles and takes the focus
    H.DIALOG[:] = [[v for _, v, _ in ui.VIEWS].index(v_)]; w.choose_view(); time.sleep(.1); assert w.view == v_ and len(w.getControl(cid).items) == 5 and w.foc == cid, v_
    keep_ = w.items; w.items = list(H.M); w.render(select=2); shot('30-' + v_, cid); w.items = keep_; w.render()
assert w.store.d['views'] == {'categories': 'cards'}; w.store.d['views'].clear()
w.onAction(type('A', (), {'getId': lambda s: 92})()); assert w.getProperty('view') == 'categories'
click(9000, R['calendar']); assert w.items; shot('5-calendar', 50); click(73, 1); assert w.items and w.day == 1
ui.ask_mod.Page(H.DATA).__class__.fresh = lambda s, f: True; json.dump({'rows': [{'key': 'a', 'name': 'Because you liked Monster', 'items': H.M[:9]}, {'key': 'b', 'name': 'This season, your kind of thing', 'items': H.M[3:12]}, {'key': 'c', 'name': 'Hidden gems for you', 'items': H.M[2:9]}], 'ideas': ['Like Monster but funnier', 'Short and cozy']}, open(H.DATA + '/discover.json', 'w'))
click(9000, R['search']); shot('6-rows', 81)
assert w.seek and w.getControl(81).items and w.foc == 70 and not w.getProperty('asked') and w.suggest[0][1] == 'Pick a category'; shot('6-search', 70)
H.DIALOG[:] = ['funny isekai']; click(70, 0)
time.sleep(1.6); assert w.query == 'funny isekai' and w.getProperty('understood') and w.results[0][0]['title']['english'].startswith('KONO'), w.results[:2]; shot('6-found', 71)
def sp(d): d.getControl(410).pos = 3; d.onAction(ACT(4)); d.onClick(410); d.getControl(411).pos = 1; d.onClick(411); assert not w.results and d.getProperty('count') == 'Nothing fits'
H.Win.script = sp; chip('filter'); H.Win.script = None; assert w.chips == ['filter', 'sort', ('type', 'MOVIE')]; chip(('type', 'MOVIE')); assert w.results
w.set_query(''); time.sleep(.6); assert w.query == '' and not w.getProperty('asked')
# opening the exact title from an add-on's results
A = ui.addons; res = lambda *ls: [{'label': l, 'file': 'plugin://p/%d' % i, 'year': y, 'at': i} for i, (l, y) in enumerate(ls)]
def ex(names, year, *ls): h = A.exact_match(res(*[l if isinstance(l, tuple) else (l, '') for l in ls]), names, year); return h and h['at']
T_ = ['Attack on Titan', 'Shingeki no Kyojin']
assert ex(T_, 2013, 'Attack on Titan Season 2', '[B]Attack on Titan[/B] (2013)', 'Attack on Titan: Junior High') == 1
assert ex(T_, 2013, 'Attack on Titan Season 2', 'Attack on Titan OVA') is None and ex(T_, 2013, 'SHINGEKI NO KYOJIN [TV]', 'x') == 0
assert ex(['Attack on Titan Season 2'], 2017, 'Attack on Titan', 'Attack on Titan 2nd Season', 'Attack on Titan Season 3') == 1
assert ex(['Attack on Titan Season 3 Part 2'], 2019, 'Attack on Titan Season 3', 'Attack on Titan Season 3 Part 2') == 1
assert ex(['Attack on Titan Season 3'], 2018, 'Attack on Titan Season 3 Part 2') is None and ex(['Attack on Titan Season 2'], 2017, 'Attack on Titan Part 2') is None
assert ex(['Fruits Basket'], 2019, ('Fruits Basket', '2001'), ('Fruits Basket', '2019')) == 1 and ex(['Fruits Basket'], 2019, 'Fruits Basket (2001)') is None
assert ex(['Fruits Basket'], 2019, 'Fruits Basket', 'Fruits Basket (Dub)') is None and ex(['Fruits Basket'], 2019, 'Fruits Basket', 'Fruits Basket (2019)') == 1
assert ex(['K'], 2012, 'K-On!', 'K') == 1 and ex(T_, 0) is None and A.exact_match([{'label': 'Attack on Titan', 'file': 'videodb://1', 'at': 0}], T_) is None
def results(menus, start, results_at, names=T_, year=2013, playing=False):
    st = {'at': start, 'kb': True, 'sent': False}; H.SENT.clear(); H.CMDS.clear()
    def info(k):
        if H.SENT and st['kb']: st['kb'] = False; st['at'] = results_at
        rows = menus.get(st['at'], []); m = H.re.match(r'Container\.ListItemAbsolute\((\d+)\)\.(\w+)', k)
        if m: r = ([('..', '', True)] + rows + [('', '', False)] * 70)[int(m[1])]; return {'Label': r[0], 'FolderPath': r[1]}.get(m[2], '')
        return {'Container.PluginName': 'p', 'Container.FolderPath': st['at'], 'Container.NumItems': str(len(rows))}.get(k, '')
    def cond(c):
        if c.startswith('Window.IsActive'): return st['kb']
        if c == 'Player.HasVideo': return playing
        m = H.re.match(r'Container\.ListItemAbsolute\((\d+)\)\.IsFolder', c); return bool(m) and menus[st['at']][int(m[1]) - 1][2]
    def run(c): H.CMDS.append(c); st['at'] = c.split('"')[1]
    old = H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin; H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin = info, cond, run
    real_open = A.open_title; A.open_title = lambda *a, **k: real_open(*a, wait=1, trip=k.get('trip'))
    try: A.type_title({'id': 'p', 'type': A.PLUGIN}, T_[0], True, names=names, year=year)
    finally: H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin = old; A.open_title = real_open
    return list(H.CMDS)
Q = 'plugin://p/'; aot = ('Attack on Titan', Q + 'aot', True)
assert results({Q + 'r': [('Attack on Titan Season 2', Q + 's2', True), aot], Q + 'aot': [('Episode 1', Q + 'e', False)]}, Q, Q + 'r') == ['Container.Update("plugin://p/aot")']
assert results({Q + 'r': [('Attack on Titan Season 2', Q + 's2', True)]}, Q, Q + 'r') == [] and results({Q + 'r': [aot[:2] + (False,)]}, Q, Q + 'r') == []      # not there; or would play
assert results({Q + 'r': [aot]}, Q, Q + 'r', playing=True) == [] and results({Q: [aot]}, Q, Q) == []          # playing already; nothing new on screen
assert results({Q + 'h': [('New search', Q + 'n', True), ('Attack on Titan', Q + 'q', True)], Q + 'q': [aot], Q + 'aot': []}, Q, Q + 'h') == ['Container.Update("plugin://p/q")', 'Container.Update("plugin://p/aot")']      # through past searches
# noticing when a visit to an add-on is over
def visit(scenes, trip, first=20):
    """scenes: (window, folder, what else is up) shown one after another, each for a few looks. The last one stays."""
    n = [0]; at = lambda: scenes[min(n[0] // 24, len(scenes) - 1)]
    def win(): n[0] += 1; return at()[0]
    def info(k): n[0] += 1; return at()[1] if k == 'Container.FolderPath' else 'Search' if 'GetLabel(311)' in k else ''
    def cond(c): n[0] += 1; up = at()[2]; return {'Player.HasVideo': up == 'video', 'System.HasActiveModalDialog': up in ('modal', 'keyboard'), 'Window.IsActive(virtualkeyboard)': up == 'keyboard'}.get(c, False)
    old = H.x.getInfoLabel, H.x.getCondVisibility, H.g.getCurrentWindowId, H.Win.getProperty; H.CMDS.clear()
    H.x.getInfoLabel, H.x.getCondVisibility, H.g.getCurrentWindowId = info, cond, win
    H.Win.getProperty = lambda s_, k: 'x' if k == 'lantern.open' and at()[2] == 'other' else ''
    try: return trip.wait(first)
    finally: H.x.getInfoLabel, H.x.getCondVisibility, H.g.getCurrentWindowId, H.Win.getProperty = old
HOME, S_, R_, T1, E1 = (10000, '', ''), (10025, 'plugin://p/search', ''), (10025, 'plugin://p/results', ''), (10025, 'plugin://p/title', ''), (10025, 'plugin://p/title/e', '')
def on_title(several=False): t = A.Trip((10000, '')); t.passing(S_[1]); t.passing('' if several else R_[1]); t.land(R_[1] if several else T1[1]); t.heading = 'Search'; return t
assert visit([S_, HOME], A.Trip((10000, ''))) is True and not H.CMDS                                  # backed all the way out
assert visit([R_, T1, E1, (12005, '', 'video'), E1, T1, R_], on_title()) is True and H.CMDS[-1] == 'ActivateWindow(Home)'       # watched, then Back past the title
seen_r = on_title(True); assert visit([R_, T1, R_, T1, R_, S_], seen_r) is True and visit([R_, T1, R_, (10004, '', '')], on_title(True)) is False       # several results: Back shows them first
assert visit([T1, T1[:2] + ('keyboard',)], on_title()) is True and 'Dialog.Close(virtualkeyboard,true)' in H.CMDS               # New search asking again
assert visit([T1, (13001, '', ''), T1, (10025, 'videodb://movies/', '')], on_title()) is False           # the add-on's own window is fine; going on to the library is not a return
assert visit([T1, (10004, '', '')], on_title()) is False and visit([T1, T1[:2] + ('other',)], on_title()) is False       # Kodi's settings; Lantern opened by hand
assert visit([(10025, 'addons://sources/video/', ''), S_, (10025, 'addons://sources/video/', '')], A.Trip((10025, 'addons://sources/video/'))) is True       # opened from the add-on list
assert visit([HOME], A.Trip((10000, '')), first=.3) is True        # the add-on never opened
assert visit([HOME, (12005, '', 'video'), HOME], A.Trip((10000, ''), 'videodb://')) is True        # a trailer
# holding OK on a title
MENU_ = type('A', (), {'getId': lambda s: 117})()
def fresh_start(): os.path.exists(H.DATA + '/progress.json') and os.remove(H.DATA + '/progress.json')       # no add-on has worked yet
def hold(section, cid, *choices):
    fresh_start(); H.Win.script = None; w.alive = True; w.command = None; H.CMDS.clear(); H.SHOWN.clear(); w.store.d.pop('last_addon', None)
    if section: click(9000, R[section])
    w.setFocusId(cid); H.DIALOG[:] = list(choices); w.onAction(MENU_); time.sleep(.2)
hold('season', ui.VIEW_ID[w.view], -1); assert H.SHOWN == ['Watch', 'Add to my list', 'Mark as watched', 'Not for me', 'Filter and sort', 'Change view'], H.SHOWN
cid_ = ui.VIEW_ID[w.view]; hold('season', cid_, 0, 0); assert 'crunchyroll' in H.CMDS[-1] and H.SHOWN[0] == 'Crunchyroll' and w.command is None and not getattr(w, 'closed', False), (w.command, H.SHOWN)       # an app opens over Lantern
hold('season', cid_, 0, 1); H.MENU[:] = []; w.command(); assert H.SENT[-1][0] == ui.title_of(w.items[0])
hold('season', cid_, 0, -1); assert w.command is None
keep_ = dict(w.store.d['saved']); w.store.d['saved'].clear()
hold('season', cid_, 1); id_ = str(w.items[0]['id']); assert id_ in w.store.d['saved'] and H.CMDS[-1][1].startswith('Added') and 'bookmarked' in w.getControl(cid_).items[0].p['mark']
hold('mylist', ui.VIEW_ID['grid'], 1); time.sleep(.3); assert H.SHOWN[1] == 'Remove from my list' and not w.items and not w.store.d['saved']; w.store.d['saved'].update(keep_)
hold('season', cid_, 5, 6); assert w.view == 'list' and w.foc == 51; hold(None, 51, 5, 1); assert w.view == 'grid'
hold(None, 9000, -1); assert H.SHOWN[0] == 'Showcase'           # in the menu: just the views, as before
click(9000, R['search']); w.set_query('death note'); time.sleep(1.4); hold(None, 71, -1); assert H.SHOWN == ['Watch', 'Add to my list', 'Mark as watched', 'Not for me', 'Filter and sort']
# not for me: gone from the page and from search, dropped in the lists, and back on a second press
click(9000, R['season']); gone_ = w.items[0][0] if isinstance(w.items[0], tuple) else w.items[0]; n_ = len(w.items); hold('season', cid_, 3)
assert len(w.items) == n_ - 1 and all(w.entry(x)[0]['id'] != gone_['id'] for x in w.items) and w.entry_of(gone_)['status'] == 'dropped' and gone_['id'] not in {m['id'] for m in ui.foryou.__dict__.get('nothing', [])}
click(9000, R['search']); w.set_query(ui.title_of(gone_)); time.sleep(1.4); assert w.results[0][0]['id'] == gone_['id'], 'still found by name'; hold(None, 71, -1); assert 'Give it another chance' in H.SHOWN; hold(None, 71, 3); time.sleep(.3); assert not w.entry_of(gone_); w.set_query('')
# the view, in Settings
w.alive = True; assert [n for _, n, _ in ui.RAIL] == ['Home', 'For you', 'This season', 'Categories', 'Calendar', 'My list', 'Watched', 'Search']
views_ = dict(w.store.d['views']); w.store.d['views'].clear()
click(9000, R['season']); assert w.view == 'grid'; w.store.d['views']['mylist'] = 'showcase'
def settings(*a): H.DIALOG[:] = list(a) + [-1]; click(9001, 0)
settings(1, 7); assert H.SET['view'] == '3' and w.view == 'list' == w.getProperty('view') and w.getControl(51).items and not w.store.d['views'] and w.foc == 9000
click(9000, R['home']); assert w.view == 'list'; hold(None, 51, 5, 0); assert w.view == 'showcase'; click(9000, R['season']); assert w.view == 'list'        # holding OK changes one page
click(9000, R['home']); settings(); assert w.view == 'showcase'        # nothing changed there: keep it
settings(3, 8, 9, 10); assert [H.SET[k] for k in ('spoilers', 'alerts', 'adult', 'updates')] == ['true', 'false', 'true', 'false'] and 'hidden' in w.getControl(52).items[0].p['plot']; settings(3, 8, 9, 10)
settings(2); assert H.SET['titles'] == '1' and w.getControl(52).items[0].label == 'Sousou no Frieren'; settings(2)
settings(11); assert H.CMDS[-1][:2] == ('text', 'Privacy policy') and 'AniList' in H.CMDS[-1][2]; H.PICK['view'] = '4'; settings(12); H.PICK.clear(); assert w.view == 'large' and w.getControl(53).items          # Kodi's own settings window works too
settings(1, 0); assert H.SET['view'] == '0' and w.view == 'showcase'
w.store.d['views'] = views_; w.getControl(9000).pos = 0; shot('11-menu', 9000); shot('12-settings', 9001)
# the pop-out menus themselves
def sheet_(d):
    H.draw(d, 400, OUT + '/%s.jpg' % d.shot, under=OUT + '/3-isekai.jpg'); d.getControl(400).pos = d.press_; d.onClick(400)
    if d.handler: H.draw(d, 400, OUT + '/%s.jpg' % d.shot, under=OUT + '/3-isekai.jpg'); assert not getattr(d, 'closed', False); d.onAction(ACT(92))
    assert d.closed
def real(shot_, press_, fn): ui.panels.Sheet.shot, ui.panels.Sheet.press_ = shot_, press_; ui.panels.choose = real_choose; H.Win.script = sheet_; fn(); H.Win.script = None; ui.panels.choose = H.choose
click(9000, R['season']); w.setFocusId(ui.VIEW_ID[w.view]); w.getControl(ui.VIEW_ID[w.view]).pos = 0
real('40-hold', 1, lambda: w.onAction(MENU_)); assert w.store.d['saved']; w.store.toggle(w.entry(w.items[0])[0])
real('41-watch', 0, lambda: w.watch_now(H.M[4])); assert 'StartAndroid' in H.CMDS[-1]; w.alive, w.command = True, None
real('42-view', 3, lambda: w.choose_view(True)); assert H.SET['view'] == '4'; H.SET['view'] = '0'
real('43-settings', 8, w.open_settings); assert H.SET['alerts'] == 'false'; H.SET['alerts'] = 'true'
real('44-rate', 0, lambda: ui.rate(H.M[4], w.store)); assert w.store.d['watched']['5']['score'] == 95; w.store.mark(H.M[4], None)
real('45-season', 2, lambda: click(73, w.chips.index('season'))); assert w.when == -1
# watched titles: marked in the corner, and hidden when asked
w.store.mark(H.M[1], 80); click(9000, R['season']); it_ = [i for i in w.getControl(ui.VIEW_ID[w.view]).items if i.label == 'Attack on Titan'][0]; assert 'check' in it_.p['mark']
n_ = len(w.items); w.choice.pick('unseen', True); w.filtered(); time.sleep(.4); assert len(w.items) == n_ - 1 and ('unseen', True) in w.chips
click(9000, R['home']); assert ('unseen', True) in w.chips and 2 not in [m['id'] for m in w.items]; chip(('unseen', True)); assert 2 in [m['id'] for m in w.items] and not w.store.d['hide_seen']
w.store.mark(H.M[1], None)
# with Not watched on, a title leaves the page as soon as it is marked, and the focus goes to the one that takes its place
def ids(): return [w.entry(x)[0]['id'] for x in w.items]
def marks_(i, how, cid=None):
    cid = cid or ui.VIEW_ID[w.view]; w.setFocusId(cid); w.getControl(cid).pos = i; H.DIALOG[:] = [2, 0]
    if how == 'hold': w.onAction(ACT(117))
    else:
        def go(d): H.DIALOG[:] = [0]; press(d, 'watched')
        H.Win.script = go; w.launch(w.entry(w.items[i])[0]); H.Win.script = None
    time.sleep(.4)
for sec_ in ('season', 'home'):
    click(9000, R[sec_]); w.choice.pick('unseen', True); w.filtered(); time.sleep(.4); had_ = ids(); g_ = w.getControl(ui.VIEW_ID[w.view])
    marks_(1, 'hold'); assert str(had_[1]) in w.store.d['watched'] and ids() == had_[:1] + had_[2:] == [i for i in had_ if i != had_[1]] and g_.pos == 1 and len([i for i in g_.items if i.label != 'Show more']) == len(ids()), (sec_, had_, ids(), g_.pos)
    marks_(2, 'page'); assert ids() == [i for i in had_ if i not in (had_[1], had_[3])] and g_.pos == 2, (sec_, had_, ids(), g_.pos)
    marks_(len(w.items) - 1, 'hold'); assert g_.pos == len(w.items) - 1 and had_[-1] not in ids()
    w.choice.pick('unseen', None); w.filtered(); time.sleep(.4); assert ids() == had_; marks_(0, 'hold'); assert ids() == had_ and 'check' in g_.items[0].p['mark']       # without it they stay, with a mark
    w.store.d['watched'].clear(); w.store.save(); w.know()
click(9000, R['season']); w.choice.pick('unseen', True); w.filtered(); time.sleep(.4); w.items = w.items[:1]; w.more = False; w.render(); marks_(0, 'hold'); assert len(w.items) > 1 and w.foc == ui.VIEW_ID[w.view]       # the last one: looks for more
w.store.d['watched'].clear(); w.store.save(); w.know(); w.choice.pick('unseen', None); w.filtered(); time.sleep(.4)
# more titles load before the end is reached
w.more, w.next_page = True, 2; grid_ = w.getControl(ui.VIEW_ID[w.view]); grid_.pos = 3; w.setFocusId(ui.VIEW_ID[w.view]); w.items = w.items[:12]; w.render(); grid_.pos = 3; w.onAction(ACT(4)); time.sleep(.5)
assert len(w.items) == 22 and grid_.pos == 3 and not w.more and [i.label for i in grid_.items].count('Show more') == 0, (len(w.items), grid_.pos)
# official sites
LINKS = [{'site': 'Official Site', 'url': 'https://title.example/', 'type': 'INFO', 'language': 'Japanese', 'isDisabled': False},
              {'site': 'Official Site', 'url': 'https://gone.example/', 'type': 'INFO', 'language': None, 'isDisabled': True},
              {'site': 'Twitter', 'url': 'https://x.example/', 'type': 'SOCIAL', 'language': None, 'isDisabled': False}]
def site(*choices):
    def go(d): d.media = dict(d.media, externalLinks=LINKS); H.DIALOG[:] = list(choices); press(d, 'where')
    fresh_start(); H.Win.script = go; H.CMDS.clear(); w.command = None; w.alive = True; w.store.d.pop('last_addon', None); w.launch(H.M[1]); assert w.command is None; return next((c for c in H.CMDS if 'StartAndroid' in c), None)
assert site(0, 0) == 'StartAndroidActivity("","android.intent.action.VIEW","","https://title.example/")'
assert site(0, 1) is None and H.CMDS == [('ok', 'Official site', 'https://title.example/')]
site(-1); assert [x for x in H.SHOWN if 'fficial' in x or 'Twitter' in x] == ['Official site (Japanese)'], H.SHOWN
H.Win.script = None; w.alive = True
# QR codes: read back with an independent decoder where there is one
from resources.lib import qr, phone
try:
    import cv2
    for t in ('http://192.168.1.23:8765/AbC-_123xyZ9', 'http://10.0.0.2:8765/aaaaaaaaaaaa', 'x', 'h' * 53):
        qr.png(t, OUT + '/qr.png'); assert cv2.QRCodeDetector().detectAndDecode(cv2.imread(OUT + '/qr.png'))[0] == t, t
    print('QR codes read back')
except ImportError: print('no decoder here: QR codes not checked')
try: qr.matrix('h' * 54); assert 0
except ValueError: pass
# the phone page
from resources.lib import lists as LS
real_helper, LS.helper_address = LS.helper_address, lambda folder: ''
import urllib.request as UR, urllib.error, urllib.parse as UP
def ask(url, data=None):
    try:
        with UR.build_opener(UR.ProxyHandler({})).open(url, data, timeout=5) as r: return r.status, r.read().decode()
    except urllib.error.HTTPError as e: return e.code, e.read().decode()
import gzip, email.generator
def multi(fields):
    b = b''.join(b'--XX\r\nContent-Disposition: form-data; name="%s"%s\r\n\r\n%s\r\n' % (k.encode(), b'; filename="a.gz"\r\nContent-Type: application/octet-stream' if k == 'file' else b'', v) for k, v in fields.items())
    return b + b'--XX--\r\n'
def send(url, fields): return ask(UR.Request(url, headers={'Content-Type': 'multipart/form-data; boundary=XX'}), multi(fields))
got_ = []; pg = phone.Page('127.0.0.1', {'anilist': '"><script>'}, lambda *a: got_.append(a)); root = pg.url.rsplit('/', 1)[0]
# nothing is shown or taken before the person agrees to the privacy policy, and they are asked once
LE = phone.legal; AGREED = H.DATA + '/agreed.txt'; first_ = ask(pg.url)[1]; open(OUT + '/phone0.html', 'w').write(first_)
assert 'Agree and continue' in first_ and 'MyAnimeList and Kitsu: your name' in first_ and 'name="anilist"' not in first_ and 'login' not in first_
assert send(pg.url, {'anilist': b'x'})[0] == 400 and not got_ and not pg.done.is_set() and 'Agree and continue' in ask(pg.url + '?signed=junk')[1]
assert send(pg.url, {'agree': b'1'})[0] == 200 and 'name="anilist"' in ask(pg.url)[1] and not got_ and not os.path.exists(AGREED)
two_ = phone.Page('127.0.0.1', {}, lambda *a: '', folder=H.DATA); assert send(two_.url, {'agree': b'1'})[0] == 200 and LE.agreed(H.DATA); two_.close()
two_ = phone.Page('127.0.0.1', {}, lambda *a: '', folder=H.DATA); assert 'name="anilist"' in ask(two_.url)[1]; two_.close(); LE.VERSION += 1; assert not LE.agreed(H.DATA); LE.VERSION -= 1
assert open('PRIVACY.md', encoding='utf-8').read() == LE.markdown() and '<' not in LE.text()
assert ask(root + '/')[0] == ask(root + '/wrong')[0] == send(root + '/wrong', {'anilist': b'x'})[0] == 404 and not got_
code_, body = ask(pg.url); assert code_ == 200 and '<script>' not in body and 'go=export' in body and 'Remove the' not in body
open(OUT + '/phone.html', 'w').write(body.replace('&quot;&gt;&lt;script&gt;', ''))
assert ask(pg.url, b'anilist=x')[0] == 400 and not got_
binary = bytes(range(256)) * 9 + b'\r\n--X\r\n\n\r'
assert send(pg.url, {'anilist': b' https://anilist.co/user/Some%20One/animelist ', 'mal': b'me_2', 'malkey': b' ab12-', 'kitsu': b'', 'spoilers': b'true', 'file': binary})[0] == 200
assert got_ == [({'anilist': 'Some One', 'mal': 'me_2', 'malkey': 'ab12', 'kitsu': ''}, binary, False)] and pg.done.is_set(), got_
pg.close(); pg = phone.Page('127.0.0.1', {}, lambda *a: '', True, True, folder=H.DATA); body2 = ask(pg.url)[1]; open(OUT + '/phone2.html', 'w').write(body2)
assert body2.index('id="mal"') < body2.index('id="anilist"') and 'client ID' not in body2 and 'name="file"' in body2 and 'Remove the' in body2
pg.close(); assert phone.local_address('192.168.1.5') == '192.168.1.5'
XML_ = lambda rows: ('<?xml version="1.0" encoding="UTF-8" ?>\n<!-- made by MAL -->\n<myanimelist><myinfo><user_export_type>1</user_export_type></myinfo>%s</myanimelist>' % ''.join(
    '<anime><series_animedb_id>%s</series_animedb_id><series_title><![CDATA[A & B]]></series_title><my_watched_episodes>%s</my_watched_episodes><my_score>%s</my_score><my_status>%s</my_status></anime>' % r for r in rows)).encode()
from resources.lib import lists as LS
ok_ = gzip.compress(XML_([(5004, 10, 9, 'Completed'), (5005, 3, 0, 'On-Hold'), (5010, 0, 0, 'Plan to Watch'), ('', 1, 1, 'Completed')]))
assert LS.parse_mal_export(ok_) == {5004: LS.entry('done', 90, 10), 5005: LS.entry('paused', 0, 3), 5010: LS.entry('planned')}
for bad in (b'', b'hello', ok_[:60], XML_([]), b'<!DOCTYPE a [<!ENTITY b "c">]><myanimelist/>'):
    try: LS.parse_mal_export(bad); assert 0, bad
    except ValueError as e: assert 'MyAnimeList' in str(e) or 'anime list' in str(e)
# the whole way round: open the code on the TV, send a name from the phone, the lists load
def scan(d):
    assert d.getProperty('address').startswith('http://192.168.1.23:'); H.draw(d, 300, OUT + '/10-connect.jpg')
    here = d.getProperty('address').replace('192.168.1.23', '127.0.0.1')
    if d.want == 'name': assert send(here, {'anilist': b'someone', 'file': b''})[0] == 200
    elif d.want == 'file':
        assert send(here, {'anilist': b'', 'file': b'oops'})[0] == 400 and not d.page.done.is_set()
        assert 'Got 3 titles' in send(here, {'anilist': b'', 'file': ok_})[1]
    else: assert 'Remove the' in ask(here)[1] and send(here, {'forget': b'1', 'file': b''})[0] == 200
def settle():       # until the list has finished loading
    end = time.time() + 15; time.sleep(.3)
    while w.getProperty('busy') and time.time() < end: time.sleep(.05)
    time.sleep(.2)
def connect_with(what): ui.ConnectWindow.want = what; H.Win.script = scan; w.alive = True; w.getControl(73).pos = w.chips.index('connect'); w.onClick(73); settle()
H.Win.script = None; w.alive = True; click(9000, R['watched']); assert w.chips[0] == 'connect'; connect_with('name')
assert H.SET['anilist'] == 'someone' and len(w.items) == 4 and not [f for f in os.listdir(H.DATA) if f.startswith('connect-')], w.items
connect_with('file'); assert [(x[0]['id'], x[1]) for x in w.items] == [(5, 'Watched  90%'), (6, 'On hold')], w.items
connect_with('forget'); assert not w.items and not os.path.exists(ui.MAL_FILE)
H.Win.script = lambda d: d.onClick(300); assert ui.connect() is False       # closed without scanning
# signing in, start to finish, against pretend services
AC = ui.accounts; web_ = {'log': [], 'mode': 'ok'}; real_call = AC.call
def pretend(url, data=None, token='', method=None, form=False):
    web_['log'].append((url, data, token, method)); mode = web_['mode']
    if url.endswith('/api/login'): return {'mal': True, 'anilist': True}
    if url.endswith('/api/token'):
        if 'refresh' in data:
            if mode == 'gone': raise AC.SignIn()
            return {'service': 'mal', 'access': 'M2', 'refresh': 'R2', 'expires': 9999}
        assert data['secret'] and accounts_print(data['secret']) == web_['print']; s = data['signed'].split('.')[0]
        return {'service': s, 'access': {'mal': 'M1', 'anilist': 'A1'}[s], 'refresh': 'R1' if s == 'mal' else '', 'expires': 9999}
    if mode == 'off': raise OSError('offline')
    if url.endswith('users/@me?fields=name'): return {'name': 'malme'}
    if data and 'Viewer' in str(data.get('query')): return {'data': {'Viewer': {'name': 'someone'}}}
    if 'my_list_status' in url and token == 'M1' and mode in ('old', 'gone'): raise AC.SignIn()
    return {}
import hashlib, base64
accounts_print = lambda s: base64.urlsafe_b64encode(hashlib.sha256(s.encode()).digest()).decode().rstrip('=')
AC.call = pretend; LS.helper_address = lambda folder: 'https://h.example'
def signing(d):
    here = d.getProperty('address').replace('192.168.1.23', '127.0.0.1'); body = ask(here)[1]
    links = [UP.parse_qs(UP.urlparse(l.replace('&amp;', '&')).query) for l in H.re.findall('href="(https://h.example/api/login[^"]+)"', body)]
    assert [l['service'][0] for l in links] == ['anilist', 'mal'] and links[0]['back'][0] == d.getProperty('address'); web_['print'] = links[0]['print'][0]
    open(OUT + '/phone3.html', 'w').write(body)
    assert 'did not finish' in ask(here + '?signed=junk')[1] and 'Nothing was connected' in ask(here + '?declined=mal')[1]
    page_ = ask(here + '?signed=anilist.' + 'a' * 60)[1]; assert 'Signed in to AniList as someone' in page_ and 'Sign in with AniList' not in page_
    assert 'Signed in to' not in ask(here)[1]
    ask(here + '?signed=mal.' + 'b' * 60); body = ask(here)[1]; open(OUT + '/phone4.html', 'w').write(body); assert 'signed in as <b>malme' in body and 'Connect by name' not in body
seen_ = []; real_all = api.Api.anilist_all; api.Api.anilist_all = lambda s, u, t='': seen_.append((u, t)) or real_all(s, u)
def malweb(url, headers=None): seen_.append((url, headers)); return {'data': [{'node': {'id': 5006}, 'list_status': {'status': 'completed', 'score': 9, 'num_episodes_watched': 24}}]}
real_get, LS.get_json = LS.get_json, malweb
click(9000, R['watched']); H.Win.script = signing; w.alive = True; w.getControl(73).pos = w.chips.index('connect'); w.onClick(73); settle()       # closed without pressing Done: still counts
assert H.SET['anilist'] == 'someone' and H.SET['mal'] == 'malme' and ('someone', 'A1') in seen_ and any('/@me/' in u and h == {'Authorization': 'Bearer M1'} for u, h in seen_), seen_
def mark_(m, pick):
    def go(d): H.DIALOG[:] = [pick]; press(d, 'watched'); time.sleep(.3)
    web_['log'].clear(); H.CMDS.clear(); H.Win.script = go; w.launch(m); H.Win.script = None; settle()
    return [x for x in web_['log'] if 'my_list_status' in x[0] or 'SaveMedia' in str(x[1])]
out_ = mark_(H.M[4], 0); assert out_[0][1]['variables'] == {'id': 5, 'status': 'COMPLETED', 'score': 95, 'seen': 10} and out_[0][2] == 'A1', out_
assert out_[1] == (AC.MAL + 'anime/5004/my_list_status', {'status': 'completed', 'score': 10, 'num_watched_episodes': 10}, 'M1', 'PATCH') and ('Lantern', 'Saved to AniList and MyAnimeList.') == H.CMDS[-1][:2], H.CMDS
out_ = mark_(H.M[5], 4); assert 'score' not in out_[0][1]['variables'] and 'score' not in out_[1][1]          # no rating: leaves theirs alone
assert not mark_(H.M[5], 5) and not mark_(H.ADULT[0], 0)          # removing the mark, and adult titles, send nothing
out_ = mark_(dict(H.M[6], status='RELEASING', nextAiringEpisode={'episode': 8, 'airingAt': 0}), 1)
acc_ = AC.Accounts(H.DATA, 'https://h.example')
acc_.report(dict(H.M[6], status='RELEASING', nextAiringEpisode={'episode': 8}), 80); assert acc_.d['waiting'][0]['seen'] == 7 and not acc_.d['waiting'][0]['done']; acc_.flush()
web_['mode'] = 'off'; mark_(H.M[7], 0); assert 'could not be updated' in H.CMDS[-1][1] and len(AC.Accounts(H.DATA).d['waiting']) == 2       # offline: waits
web_['mode'] = 'old'; web_['log'].clear(); click(9000, R['watched']); settle(); acc_ = AC.Accounts(H.DATA)
assert not acc_.d['waiting'] and acc_.d['signed']['mal']['access'] == 'M2', acc_.d       # sent next time, with renewed access
acc_.d['signed']['mal']['access'] = 'M1'; acc_.save(); web_['mode'] = 'gone'; mark_(H.M[8], 0); assert 'Sign in to MyAnimeList again' in H.CMDS[-1][1], H.CMDS
web_['mode'] = 'ok'; H.SET['report'] = 'false'; assert not [x for x in mark_(H.M[9], 0) if '5009' in x[0] or "'id': 10" in str(x[1])]; assert not AC.Accounts(H.DATA).ended('mal'); H.SET['report'] = 'true'
assert os.stat(H.DATA + '/accounts.json').st_mode & 0o77 == 0
def leaving(d): assert send(d.getProperty('address').replace('192.168.1.23', '127.0.0.1'), {'kitsu': b'', 'out_mal': b'1', 'out_anilist': b'1', 'file': b''})[0] == 200
H.Win.script = leaving; w.alive = True; ui.connect(); assert not AC.Accounts(H.DATA).names() and not H.SET['mal'] and not H.SET['anilist']
AC.call, LS.get_json, api.Api.anilist_all, LS.helper_address = real_call, real_get, real_all, lambda folder: ''; w.store.d['watched'].clear(); H.Win.script = None
# watched and recommendations
from resources.lib import lists as LS
H.Win.script = None; w.alive = True; saved_db = dict(w.store.d['saved']); w.store.d['saved'].clear()
for k in ('watched', 'foryou'): click(9000, R[k]); assert not w.items and w.getProperty('message'), k
def mark(m, pick):
    def go(d): H.DIALOG[:] = [pick]; press(d, 'watched')
    H.Win.script = go; w.launch(m); H.Win.script = None; time.sleep(.3)
name = lambda x: x[0]['title']['english']
click(9000, R['foryou']); mark(H.M[4], 0); mark(H.M[5], 1)              # loves KONOSUBA, likes Re:Zero
click(9000, R['watched']); assert [name(x)[:4] for x in w.items] == ['Re:Z', 'KONO'] and w.items[1][1] == 'Watched  95%', w.items
click(9000, R['foryou']); names_ = [name(x) for x in w.items]; print('for you:', names_[:5]); shot('8-for-you', 50)
assert {n[:4] for n in names_[:2]} == {'That', 'Over'} and w.items[0][1].endswith('% match') and 'KONOSUBA' in w.items[0][0]['why']
mark(H.M[4], 5); mark(H.M[5], 5); assert not w.store.d['watched']        # and can be undone
H.SET['anilist'] = 'someone'; click(9000, R['watched']); assert [name(x)[:4] for x in w.items] == ['KONO', 'Re:Z', 'MONS', 'SPY '], w.items
assert w.items[2][1] == 'Dropped  30%' and w.items[3][1] == 'Seen 4'; shot('9-watched', 50)
click(9000, R['mylist']); assert sorted(x[1] for x in w.items) == ['Planned', 'Seen 4']
click(9000, R['foryou']); assert not {5, 6, 12, 1, 19} & {x[0]['id'] for x in w.items}
# ratings matter: same themes, better rated goes first; well rated but unlike anything watched does not win
A_ = dict(H.M[6], id=701, averageScore=62, title={'english': 'Low', 'romaji': None}); B_ = dict(A_, id=702, averageScore=88, title={'english': 'High', 'romaji': None})
C_ = dict(H.M[17], id=703, averageScore=92, title={'english': 'Ball game', 'romaji': None})
r = LS.recommend([(H.M[4], LS.entry('done', 95)), (H.M[5], LS.entry('done', 90))], [A_, B_, C_] + H.M); r = [m['id'] for m, _ in r]
assert r.index(702) < r.index(701) and r.index(702) < r.index(703) if 703 in r else r.index(702) < r.index(701)
assert LS.recommend([], H.M) == [] and not any(m['id'] in (3, 4) for m, _ in LS.recommend([(H.M[1], LS.entry('done', 90))], H.M))   # no later seasons of a seen show
# For you opens at once from what was saved, then adds new picks after it
from resources.lib import foryou as FY
fy = H.DATA + '/foryou.json'; H.SET['anilist'] = 'someone'
if os.path.exists(fy): os.remove(fy)
assert FY.prepare(H.DATA, w.api, H.Add().getSetting, {}) and not FY.prepare(H.DATA, w.api, H.Add().getSetting, {})      # the service: once, then nothing to do
kept = api.read_json(fy); assert len(kept['rows']) > 5 and kept['rows'][0][0]['why']
slow = {'go': False, 'n': 0}; real_work = FY.work_out
def slowly(*a, **k):
    slow['n'] += 1
    while not slow['go']: time.sleep(.01)
    return real_work(*a, **k)
FY.work_out = slowly
click(9000, R['foryou']); assert len(w.items) == len(kept['rows']) and slow['n'] == 0 and not w.getProperty('busy')       # up to date: no work at all
kept['at'] -= 7200; kept['rows'] = kept['rows'][3:]; api.write_json(fy, kept)
click(9000, R['foryou']); first = [x[0]['id'] for x in w.items]; assert first == [m['id'] for m, _ in kept['rows']] and slow['n'] == 1 and w.foc == ui.VIEW_ID[w.view]
grid = w.getControl(ui.VIEW_ID[w.view]); grid.pos = 4; slow['go'] = True; settle()
now_ = [x[0]['id'] for x in w.items]; assert now_[:len(first)] == first and len(now_) == len(first) + 3 and grid.pos == 4 and len(grid.items) == len(now_) and w.getProperty('count') == '%d titles' % len(now_)
click(9000, R['foryou']); assert [x[0]['id'] for x in w.items][:3] == now_[-3:]          # next time they are in their proper place
slow['go'] = False; w.store.mark(H.M[now_[0] - 1], 95); click(9000, R['foryou']); assert w.items and now_[0] not in [x[0]['id'] for x in w.items]       # just watched: gone at once
click(9000, R['season']); n_items = len(w.items); slow['go'] = True; time.sleep(.6); assert w.section == 'season' and len(w.items) == n_items       # left the page meanwhile
def broke(*a, **k): raise api.ApiError('down')
FY.work_out = broke; d_ = api.read_json(fy); d_['at'] = 0; api.write_json(fy, d_); click(9000, R['foryou']); assert w.items and not w.getProperty('message') and not w.getProperty('busy')
H.SET['anilist'] = 'another'; click(9000, R['foryou']); assert not w.items and w.getProperty('message') == 'down'       # someone else's picks are not shown
FY.work_out = real_work; w.store.d['watched'].clear(); H.SET['anilist'] = ''; os.remove(fy)
# MyAnimeList and Kitsu, two pages each
def web(url, headers=None):
    asked.append(url)
    if 'myanimelist' in url:
        assert headers['X-MAL-CLIENT-ID'] == 'key'
        if 'offset' in url: return {'data': [{'node': {'id': 5009}, 'list_status': {'status': 'plan_to_watch', 'score': 0, 'num_episodes_watched': 0}}], 'paging': {'next': 'https://evil.example/'}}
        return {'data': [{'node': {'id': 5006}, 'list_status': {'status': 'completed', 'score': 9, 'num_episodes_watched': 24}}], 'paging': {'next': LS.MAL + 'users/x/animelist?offset=500'}}
    if '/users?' in url: return {'data': [] if 'slug' in url else [{'id': '42'}]}
    n = lambda i, site, ext, st, r: {'data': [{'attributes': {'status': st, 'ratingTwenty': r, 'progress': 2}, 'relationships': {'anime': {'data': {'type': 'anime', 'id': i}}}}],
        'included': [{'type': 'anime', 'id': i, 'relationships': {'mappings': {'data': [{'type': 'mappings', 'id': 'm' + i}]}}}, {'type': 'mappings', 'id': 'm' + i, 'attributes': {'externalSite': site, 'externalId': ext}}], 'links': {}}
    if 'offset' in url: return n('8', 'myanimelist/anime', '5015', 'on_hold', None)
    return dict(n('7', 'anilist/anime', '7', 'current', 14), links={'next': 'https://kitsu.io/api/edge/library-entries?offset=100'})
asked = []; real, LS.get_json = LS.get_json, web; acc = {'mal': ('me', 'key'), 'kitsu': ('Me', '')}
hist = LS.History(H.tempfile.mkdtemp(), w.api); hist.refresh(acc); got = {m['id']: e for m, e in hist.all()}
assert not hist.problems and set(got) == {7, 10, 16} and got[7] == {'status': 'done', 'score': 90, 'progress': 24} and got[16]['status'] == 'paused', (got, hist.problems)
assert not any('evil' in u for u in asked); n_ = len(asked); hist.refresh(acc); assert len(asked) == n_       # not read twice within the hour
def broken(url, headers=None): raise LS.urllib.error.HTTPError(url, 404, 'no', {}, None)
LS.get_json = broken; hist.refresh(acc, now=time.time() + 9999); assert len(hist.problems) == 2 and len(hist.all()) == 3, hist.problems   # keeps what it had
print(hist.problems); hist.refresh({}); assert not hist.all(); LS.get_json = real
hist.refresh({'mal': ('me', '')}); assert 'not available' in hist.problems[0]
# MyAnimeList by name through the helper site
def web(url, headers=None):
    assert url == 'https://h.example/api/mal?user=me&dates=1' and headers == {'Authorization': 'none'}; return {'entries': [[5006, 'completed', 9, 24, '2026-03-04'], [5009, 'odd', 0, 0], [5010, 'watching', 0, 3]]}
LS.get_json = web; hist.refresh({'mal': ('me', 'https://h.example')}); assert {m['id']: (e['status'], e['score'], e['progress']) for m, e in hist.all()} == {7: ('done', 90, 24), 11: ('now', 0, 3)}, hist.problems
LS.get_json = real
class Net:
    text, calls = b'', 0
    def open(s, req, timeout=0):
        s.calls += 1
        if s.text is None: raise OSError('offline')
        return H.io.BytesIO(s.text)
net, box_ = Net(), H.tempfile.mkdtemp(); old_open, LS.urllib.request.urlopen = LS.urllib.request.urlopen, net.open; t0 = 1e9
assert real_helper(box_, t0) == '' and real_helper(box_, t0 + 60) == '' and net.calls == 1
net.text = b'https://lantern-helper.vercel.app/\n'; assert real_helper(box_, t0 + 700) == real_helper(box_, t0 + 9000) == 'https://lantern-helper.vercel.app' and net.calls == 2
net.text = None; assert real_helper(box_, t0 + 200000) == 'https://lantern-helper.vercel.app'       # offline: keeps the last one
net.text = b'http://plain.example'; assert real_helper(box_, t0 + 200000) == ''; LS.urllib.request.urlopen = old_open
H.SET['anilist'] = ''; w.store.d['saved'].update(saved_db)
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
click(9000, R['search']); assert w.foc == 70; V.ask = lambda: 'like death note'; w.setFocusId(78); w.onClick(78); time.sleep(1.4)
assert w.query == 'like death note' and w.results and w.foc == 71; w.getControl(78).pos = 0; shot('6b-voice', 78)
V.ask = lambda: ''; w.onClick(78); assert w.query == 'like death note'        # backing out keeps the search
def tw(d):
    H.draw(d, 200, OUT + '/7-title.jpg'); assert [m['id'] for m in d.row] == [2, 3, 4]
    press(d, 'save'); assert '2' in w.store.d['saved']
    d.getControl(210).pos = 1; d.onClick(210); time.sleep(.3); assert len(d.row) == 5
    H.DIALOG[:] = [0]; press(d, 'where')
H.Win.script = tw
w.launch(H.M[1]); assert 'StartAndroidActivity' in H.CMDS[-1]; print(H.CMDS[-1])
# any installed add-on
assert H.SHOWN == ['Crunchyroll', 'Alpha', 'Vid script', 'Zed', 'Other add-ons'], H.SHOWN
def pick(*choices):
    fresh_start()
    def go(d): H.DIALOG[:] = list(choices); press(d, 'where')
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
# episodes: what is out, what is next
api.Api._post = H.fake_post
from resources.lib import progress as PR, track as TR, home as HO
N0 = 1.8e9; W_ = PR.WEEK; airing = lambda ep, at, **k: dict(H.M[0], status='RELEASING', episodes=28, nextAiringEpisode={'episode': ep, 'airingAt': N0 + at}, **k)
assert [PR.aired(m, N0) for m in (H.M[0], airing(9, 100), airing(9, -100), airing(9, -2 * W_ - 5), airing(28, -9 * W_), dict(H.M[0], status='NOT_YET_RELEASED'))] == [28, 8, 9, 11, 28, 0]
assert PR.last_aired(airing(9, 100), N0) == N0 + 100 - W_ and PR.last_aired(airing(9, -100), N0) == N0 - 100 and PR.last_aired(H.M[0]) == 0
assert [TR.number(t) for t in ('S01E05 Name', '1x07', 'Episode 12: The end', 'Ep. 3', '[B]4. Hello[/B]', '86 - x', 'Eighty', 'E9', 'The 3 of us')] == [5, 7, 12, 3, 4, 86, 0, 9, 0]
ME = H.tempfile.mkdtemp() + '/'; P_ = PR.Progress(ME)
assert P_.record(H.M[0], 3, 'plugin.video.alpha', 'plugin://a/f', N0) == (True, False) and P_.record(H.M[0], 2, now=N0 + 1) == (False, False) and P_.get(H.M[0])['seen'] == 3
P_.partly(H.M[0], 4, 11.6, 'plugin.video.alpha', 'plugin://a/f', N0 + 2); assert PR.after(P_.get(H.M[0]), 3) == 4 and P_.get(H.M[0])['part'] == {'ep': 4, 'left': 12}
assert P_.record(H.M[0], 28, now=N0) == (True, True) and P_.asked()['id'] == 1 and P_.asked() is None and sum(P_.d['log'][time.strftime('%Y-%m', time.localtime(N0))].values()) == 3
P_.set_way(H.M[1], addon='plugin.video.alpha'); assert PR.Progress(ME).way(H.M[2]) == {'addon': 'plugin.video.alpha'} and not P_.way(H.M[4])          # the next season too
# recognising what plays
pool_ = lambda: H.M; inf = lambda **k: dict({'show': '', 'season': '', 'episode': '', 'title': '', 'length': 24}, **k)
def who(sent=None, **k): h = TR.who(inf(**k), sent, pool_); return h and (h[0]['id'], h[1])
assert who(show='Attack on Titan', season='1', episode='5') == (2, 5) and who(show='Attack on Titan', season='2', episode='5') == (3, 5) and who(show='Shingeki no Kyojin 2', season='1', episode='5') == (3, 5)
assert who(show='Attack on Titan', season='1', episode='26') is None and who(show='Something else', episode='1') is None and who(show='Attack on Titan', episode='5', length=3) is None
assert who(H.M[2], show='Attack on Titan', season='1', episode='5') == (2, 5) and who(H.M[2], show='Attack on Titan', episode='5') == (3, 5)       # season 1 chosen after all; no season said
assert who(H.M[3], title='Episode 7') == (4, 7) and who(H.M[3], title='The wall') is None and who(H.M[3], title='The wall', label='7. The wall') == (4, 7) and who(H.M[3], show='Overlord', season='1', episode='2') == (8, 2)
assert who(H.M[14], title='Koe no Katachi', length=110) == (15, 1) and who(title='A Silent Voice', length=110) == (15, 1) and who(title='A Silent Voice', length=24) is None and who(title='Some film', length=110) is None
fin = dict(H.M[1], id=77, episodes=16, title={'english': 'Attack on Titan Final Season', 'romaji': None, 'native': None}); assert TR.who(inf(show='Attack on Titan', season='4', episode='3'), fin, pool_)[0]['id'] == 77
# the tracker, over a whole evening
props_ = {}; old_p = H.Win.getProperty, H.Win.setProperty, H.Win.clearProperty
def tv(steps, mark_=lambda *a: told_.append(a[1:])):
    st = {}; tr = TR.Tracker(lambda: ME, pool_, mark_)
    class Pl: getTime = lambda s: st['pos']; getTotalTime = lambda s: st['len']; getPlayingFile = lambda s: st['file']
    old = H.x.getInfoLabel, H.x.getCondVisibility, H.g.getCurrentWindowId, getattr(H.x, 'Player', None)
    H.x.getInfoLabel, H.x.getCondVisibility, H.g.getCurrentWindowId, H.x.Player = lambda k: st.get(k, ''), lambda c: c == 'Player.HasVideo' and 'pos' in st, lambda: 10025, Pl
    H.Win.getProperty, H.Win.setProperty, H.Win.clearProperty = lambda s, k: props_.get(k, ''), lambda s, k, v: props_.__setitem__(k, v), lambda s, k: props_.pop(k, None)
    try:
        for n, s_ in enumerate(steps): st.clear(); st.update(s_); tr.tick(N0 + n * 2)
    finally: H.x.getInfoLabel, H.x.getCondVisibility, H.g.getCurrentWindowId, H.x.Player = old; H.Win.getProperty, H.Win.setProperty, H.Win.clearProperty = old_p
told_ = []; os.remove(ME + 'progress.json'); LIST = {'Container.FolderPath': 'plugin://z/season', 'Container.PluginName': 'plugin.video.zed', 'ListItem.Label': 'Ep 5', 'ListItem.Episode': '5'}
play = lambda pos, file='http://x/5', n=1440, **k: dict({'pos': pos, 'len': n, 'file': file}, **{'VideoPlayer.' + a: b for a, b in k.items()})
S5 = dict(TVShowTitle='Frieren: Beyond Journey\u2019s End', Season='1', Episode='5')
tv([LIST, play(5), play(30, **S5), play(1300, **S5), play(1400, **S5), LIST]); r_ = PR.Progress(ME).d; assert told_ == [(5, False)] and r_['eps']['1']['seen'] == 5 and r_['eps']['1']['folder'] == 'plugin://z/season' and r_['eps']['1']['addon'] == 'plugin.video.zed', (told_, r_)
assert PR.Progress(ME).way(H.M[0]) == {'addon': 'plugin.video.zed'}
S6 = dict(S5, Episode='6'); tv([LIST, play(1300, 'http://x/6', **S6), play(10, 'http://x/7', **dict(S5, Episode='7')), play(700, 'http://x/7', **dict(S5, Episode='7')), LIST]); r_ = PR.Progress(ME).d['eps']['1']; assert r_['seen'] == 6 and r_['part'] == {'ep': 7, 'left': 12}, r_       # the add-on's own play next
tv([play(100, 'http://t', 150, Title='Trailer'), LIST, play(1300, 'http://q', Title='News')]); assert PR.Progress(ME).d['eps'].keys() == {'1'}
# add-ons that say nothing: the title Lantern sent, and the episode pressed in the list
props_['lantern.sent'] = json.dumps({'media': H.M[4], 'addon': 'plugin.video.zed', 'ep': 0, 'at': N0}); tv([LIST, play(1300, 'http://k')]); assert PR.Progress(ME).d['eps']['5']['seen'] == 5
tv([dict(LIST, **{'Container.PluginName': 'plugin.video.other'}), play(1300, 'http://k2')]); assert PR.Progress(ME).d['eps']['5']['seen'] == 5 and len(PR.Progress(ME).d['eps']) == 2       # something from another add-on
props_['lantern.sent'] = json.dumps({'media': H.M[4], 'addon': 'plugin.video.zed', 'ep': 6, 'at': N0}); none_ = dict(LIST, **{'ListItem.Label': '..', 'ListItem.Episode': ''})
tv([none_, play(1300, 'http://k3'), none_, play(1300, 'http://k4')]); assert PR.Progress(ME).d['eps']['5']['seen'] == 6          # started by Lantern, and only that one
# Home's rows
E_ = LS.entry; sv = {'9': airing(4, 100, id=9)}
rows_ = lambda ent, eps={}, saved={}, **k: {a: [(m['id'], b, c) for m, b, c in v] for a, v in HO.Home(k.get('at', H.tempfile.mkdtemp())).rows(ent, eps, saved, now=N0).items()}
got_ = rows_([(H.M[0], E_('now', 0, 7)), (H.M[1], E_('now', 0, 3)), (airing(6, 100, id=40), E_('now', 0, 4)), (airing(6, 100, id=41), E_('now', 0, 5)), (airing(6, 100, id=42), E_('now', 0, 2)), (H.M[3], E_('done')), (H.M[14], E_('now'))],
             {'2': {'at': 9, 'seen': 3, 'part': {'ep': 4, 'left': 12}}, '1': {'at': 5, 'seen': 7}}, sv)
assert got_['continue'] == [(2, 'Episode 4  \u00b7  12 min left', 3 / 25), (1, 'Episode 8  \u00b7  7 of 28 seen', .25), (42, 'Episode 3  \u00b7  2 of 28 seen', 2 / 28), (15, 'Movie', 0)], got_
assert sorted(got_['new']) == [(9, 'Episode 3 is out', 0), (40, 'Episode 5 is out', 0)] and not got_['sequels']      # 41 is up to date
box2 = H.tempfile.mkdtemp(); ho = HO.Home(box2); assert ho.refresh(w.api, [(H.M[1], E_('done'))], {}) and [(m['id'], b) for m, b in ho.d['sequels']] == [(3, 'Season 2')] and 'Attack on Titan' in ho.d['sequels'][0][0]['why']
assert not HO.Home(box2).refresh(w.api, [(H.M[1], E_('done'))], {}) and rows_([(H.M[1], E_('done'))], at=box2)['sequels'] == [(3, 'Season 2', 0)] and not rows_([(H.M[1], E_('done')), (H.M[2], E_('dropped'))], at=box2)['sequels']
# playing the next one from the add-on's own list
def nxt(rows, ep, folder='plugin://p/season', shown=True):
    H.CMDS.clear(); st = {'at': ''}
    def info(k):
        m = H.re.match(r'Container\.ListItemAbsolute\((\d+)\)\.(.+)', k)
        if m: x_ = ([('..', '', '', '')] + rows + [('',) * 4] * 600)[int(m[1])]; return {'Label': x_[0], 'FolderPath': x_[1], 'Episode': x_[2], 'Property(IsPlayable)': x_[3]}.get(m[2], '')
        return {'Container.PluginName': 'p' if st['at'] and shown else '', 'Container.FolderPath': st['at'], 'Container.NumItems': str(len(rows))}.get(k, '')
    def run(c): H.CMDS.append(c); st['at'] = folder
    old = H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin; H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin = info, lambda c: False, run
    try: return A.play_next({'id': 'p', 'content': 'video'}, folder, ep, wait=.6), H.CMDS[1:]
    finally: H.x.getInfoLabel, H.x.getCondVisibility, H.x.executebuiltin = old
eps_ = [('%d. x' % n, 'plugin://p/e%d' % n, str(n) if n % 2 else '', 'true' if n < 100 else '') for n in range(1, 131)]
assert nxt(eps_, 6) == (True, ['PlayMedia("plugin://p/e6")']) and nxt(eps_, 129) == (True, ['RunPlugin("plugin://p/e129")']) and nxt(eps_, 200) == (True, []) and nxt(eps_, 0) == (True, []) and nxt(eps_, 3, shown=False) == (None, [])
# the same things on screen
w.alive = True; w.store.d['watched'].clear(); w.store.d['saved'].clear(); w.store.save(); pp = PR.Progress(H.DATA); pp.d.clear(); pp.change(lambda d: d.clear() or d.update(eps={}, ways={}, log={})); h_ = H.DATA + '/home.json'; os.path.exists(h_) and os.remove(h_)
w.store.d['views'].clear(); click(9000, R['home']); assert w.getProperty('rows') == '0' and w.foc == 52
pp = PR.Progress(H.DATA); pp.record(H.M[4], 2, 'plugin.video.zed', 'plugin://plugin.video.zed/s'); pp.record(H.M[0], 7, 'plugin.video.zed', 'plugin://plugin.video.zed/f'); pp.partly(H.M[0], 8, 12, 'plugin.video.zed', 'plugin://plugin.video.zed/f'); w.store.mark(H.M[1], 90)
soon = dict(H.M[18], status='RELEASING', episodes=24, nextAiringEpisode={'episode': 9, 'airingAt': time.time() + 86400}); w.store.d['saved']['19'] = soon; H.M[18] = soon
click(9000, R['home']); time.sleep(.5); assert [k for k, _ in w.slots] == ['continue', 'new', 'sequels'] and w.foc == 61 and [i.label[:4] for i in w.getControl(61).items] == ['Frie', 'KONO'] and w.getControl(61).items[0].p['badge'] == 'Episode 8  \u00b7  12 min left', (w.slots, w.foc)
assert w.getControl(62).items[0].p['badge'] == 'Episode 8 is out' and w.getControl(63).items[0].p['badge'] == 'Season 2' and w.getControl(61).items[0].p['bar'] == 'bar-5.png'
for f_, n_ in ((61, '50-home-rows'), (62, '51-home-rows-2'), (52, '52-home-rows-end'), (73, '53-home-rows-chips')): shot(n_, f_)
chip('sort', 2); assert w.getProperty('rows') == '3' and w.foc != 0
def go_on(cid, pos): w.command = None; w.alive = True; w.setFocusId(cid); click(cid, pos); c_ = w.command; w.command, w.alive = None, True; return c_
calls_ = []; real_next, real_send = A.play_next, A.send; A.play_next = lambda a, f, ep, trip=None: calls_.append((a['id'], f, ep)) or True; A.send = lambda a, *k: calls_.append((a['id'], k[0]))
go_on(61, 0)(None); go_on(61, 1)(None); assert calls_ == [('plugin.video.zed', 'plugin://plugin.video.zed/f', 8), ('plugin.video.zed', 'plugin://plugin.video.zed/s', 3)], calls_
A.play_next = lambda *a, **k: None; go_on(61, 1)(None); assert calls_[-1] == ('plugin.video.zed', H.M[4]['title']['english'])        # the list has moved: search again
assert w.left['row'] == 'continue'
def about(d): assert d.buttons[0] == 'where' and d.getControl(200).items[0].label == 'Episode 8' and 'other' in d.buttons and d.getProperty('state').startswith('You have seen 7 of 28'); H.draw(d, 200, OUT + '/54-title-next.jpg')
H.Win.script = about; w.setFocusId(61); w.getControl(61).pos = 0; H.DIALOG[:] = [3]; w.onAction(MENU_); H.Win.script = None
assert H.SHOWN == ['Play episode 8', 'Add to my list', 'Mark as watched', 'About this title', 'Watch elsewhere', 'Episodes seen', 'Not for me', 'Remove from this row', 'Filter and sort'], H.SHOWN
H.DIALOG[:] = [5, 9]; w.setFocusId(61); w.getControl(61).pos = 0; w.onAction(MENU_); assert w.getControl(61).items[0].p['badge'] == 'Episode 10  \u00b7  9 of 28 seen'; time.sleep(.1)
H.DIALOG[:] = [5, 4]; w.setFocusId(61); w.getControl(61).pos = 0; w.onAction(MENU_); assert w.getControl(61).items[0].p['badge'].startswith('Episode 5 ')           # and back down
H.DIALOG[:] = [7]; w.setFocusId(61); w.getControl(61).pos = 0; w.onAction(MENU_); assert [i.label[:4] for i in w.getControl(61).items] == ['KONO'] and w.foc == 61
pp = PR.Progress(H.DATA); pp.set_way(H.M[6], addon='plugin.video.zed'); calls_.clear(); w.command = None; w.carry_on(H.M[6]); w.command(None); assert calls_ == [('plugin.video.zed', H.M[6]['title']['english'])]; w.alive, w.command = True, None
pp.set_way(H.M[6], site='Crunchyroll'); H.CMDS.clear(); w.carry_on(H.M[6]); assert 'crunchyroll' in H.CMDS[-1] and w.command is None         # a streaming app picked before
pp.set_way(H.M[6], addon='plugin.video.gone'); H.DIALOG[:] = [-1]; w.carry_on(H.M[6]); assert H.HEAD[1] == 'Watch with'          # uninstalled since: ask
H.DIALOG[:] = [H.SHOWN.index('Crunchyroll')]; w.watch_now(H.M[6], other=True); assert PR.Progress(H.DATA).way(H.M[6]) == {'site': 'Crunchyroll'}
w.store.d['views']['home'] = 'grid'; click(9000, R['home']); assert not w.slots and w.entry(w.items[0]) [0]['id'] == 5 and w.entry(w.items[0])[1].startswith('Episode 3') and len({w.entry(x)[0]['id'] for x in w.items}) == len(w.items); shot('55-home-grid', 50)
assert callable(go_on(50, 0)); w.store.d['views'].clear(); w.store.save()
pp.record(H.M[4], 10); w.store = ui.Store(); H.DIALOG[:] = [0]; w.how_was_it(); assert H.HEAD[1] == 'How was it?' and w.store.d['watched']['5']['score'] == 95 and not w.entry_of(H.M[4])['status'] != 'done'
A.play_next, A.send = real_next, real_send; H.M[18] = dict(soon, status='FINISHED', episodes=12, nextAiringEpisode=None); w.store.d['watched'].clear(); w.store.d['saved'].clear(); w.store.save(); os.remove(H.DATA + '/progress.json'); os.remove(h_)
# back from a streaming app: one press says what was watched
def back(m, *a): H.DIALOG[:] = list(a); real_back(m, 'Crunchyroll'); return PR.Progress(H.DATA).get(m).get('seen')
PR.Progress(H.DATA).record(H.M[4], 2, 'plugin.video.zed', 'plugin://z/s'); assert back(H.M[4], 1) == 4 and H.HEAD[1] == 'What did you watch in Crunchyroll?' and H.SHOWN[:2] == ['Episode 3', 'Up to episode 4'] and H.SHOWN[-1] == 'Nothing this time' and H.CMDS[-1][1] == 'Episode 4 seen'
assert PR.Progress(H.DATA).get(H.M[4])['folder'] == 'plugin://z/s' and back(H.M[4], -1) == 4 == back(H.M[4], len(H.SHOWN) - 1) and back(H.M[4], len(H.SHOWN) - 2, 99) == 10 and H.CMDS[-1][1] == 'Finished'       # no further than there are episodes
assert back(H.M[14], 0) == 1 and H.SHOWN == ['I watched it', 'Nothing this time']; os.remove(H.DATA + '/progress.json')
# Keep my lists matched: off at first; shows the changes, sends nothing without a yes
MT = ui.match; real_work, real_late, real_seen = MT.work_out, ui.send_late, w.seen; w.seen = lambda quiet=False: []; got_m = []
MT.work_out = lambda *a: ({'mal': [('add', H.M[4], {'service': 'mal', 'id': 5004, 'as': 'done', 'done': True, 'seen': 10, 'score': 90, 'careful': True, 'late': True})]}, 0, ''); ui.send_late = lambda: got_m.append(1)
H.DIALOG[:] = [5, 1, 2, -1]; click(9001, 0); assert H.CMDS[-1][0] == 'text' and 'KONOSUBA' in H.CMDS[-1][2] and 'add as watched, rating 90%' in H.CMDS[-1][2] and not got_m and not AC.Accounts(H.DATA).d['waiting'] and H.SET['sync'] == 'false'
H.DIALOG[:] = [5, 0, -1]; click(9001, 0); time.sleep(.2); assert H.SET['sync'] == 'true' and got_m and AC.Accounts(H.DATA).d['waiting'][0]['id'] == 5004; a_ = AC.Accounts(H.DATA); a_.d['waiting'] = []; a_.save()
MT.work_out, ui.send_late, w.seen = real_work, real_late, real_seen; H.DIALOG[:] = [5, -1]; click(9001, 0); assert H.SET['sync'] == 'false'; H.DIALOG[:] = [5, -1]; click(9001, 0); assert H.CMDS[-1][0] == 'ok' and 'Sign in' in H.CMDS[-1][2] and H.SET['sync'] == 'false'
# accounts only ever move forward with episodes
AC.call = lambda url, data=None, token='', method=None, form=False: (log_.append((url, data, method)), {'my_list_status': have_} if 'fields=my' in url else {'data': {'Page': {'media': [{'id': 5, 'mediaListEntry': have_ and dict(have_, status={'completed': 'COMPLETED', 'watching': 'CURRENT'}[have_['status']])}]}}} if 'mediaListEntry' in str(data) else {})[1]
def episode(seen, done=False, **have):
    global have_; have_ = have or None; log_.clear(); a_ = AC.Accounts(ME); a_.d = {'signed': {'mal': {'access': 'M', 'name': 'x'}, 'anilist': {'access': 'A', 'name': 'x'}}, 'waiting': []}; a_.save()
    a_.report_episode(H.M[4], seen, done); a_.flush(); assert not AC.Accounts(ME).d['waiting']; return [d for u, d, m in log_ if m == 'PATCH' or 'SaveMedia' in str(d)]
log_ = []; a1, a2 = episode(3); assert a1 == {'status': 'watching', 'num_watched_episodes': 3} and a2['variables'] == {'id': 5, 'status': 'CURRENT', 'seen': 3}, (a1, a2)
assert episode(10, True)[0]['status'] == 'completed' and episode(3, status='completed', num_episodes_watched=10, progress=10) == [] and episode(3, status='watching', num_episodes_watched=5, progress=5) == []
AC.call = real_call
# the app on the same device
from resources.lib import swap as SW
class P1: now = {'name': 'Me'}; d = {'list': [1]}
class P2: now = {'name': 'Kai'}; d = {'list': [1, 2]}
m1, m2 = H.M[0], H.M[1]; mine_ = {'1': {'media': m1, 'seen': 5, 'at': 10, 'part': {'ep': 6, 'left': 3}, 'addon': 'a'}}
assert SW.merge(mine_, {'1': {'media': m1, 'seen': 6, 'at': 20}, '2': {'media': m2, 'seen': 1, 'at': 5}, 'x': 3, '9': {'media': m1}}) and mine_['1']['seen'] == 6 and mine_['1']['addon'] == 'a' and mine_['1']['part'] is None and set(mine_) == {'1', '2'}
assert not SW.merge(mine_, {'1': {'media': m1, 'seen': 4, 'at': 5}}) and SW.merge(mine_, {'1': {'media': m1, 'seen': 2, 'at': 30, 'said': True}}) and mine_['1']['seen'] == 2       # a correction may go down
b_ = SW.brief(P1, mine_); assert SW.same_person(P1, b_) and not SW.same_person(P2, b_) and SW.same_person(P2, dict(b_, who='kai', alone=False)) and list(b_['eps']) == ['1', '2'] and 'addon' not in b_['eps']['1']
# the background service, loaded
import importlib.util; sp = importlib.util.spec_from_file_location('service', H.ROOT + '/service.py'); SV = importlib.util.module_from_spec(sp); sp.loader.exec_module(SV)
# only dubs, on every page until it is taken off
api.Api._post = H.fake_post; w.alive = True; w.command = None; click(9000, R['season']); n_ = len(w.items); assert {i.p['dub'] for i in w.getControl(ui.VIEW_ID[w.view]).items} == {'Dub', 'Sub'} and 'Dubbed' in ui.meta_of(H.M[0]) and 'Sub only' in ui.meta_of(H.M[2])
w.choice.pick('voice', 'dub'); w.filtered(); time.sleep(.4); assert 0 < len(w.items) < n_ and ('voice', 'dub') in w.chips and all(m['id'] % 3 or m['id'] == 2 for m in w.items)
click(9000, R['home']); assert ('voice', 'dub') in w.chips and not w.narrowed(); click(9000, R['mylist']); assert ('voice', 'dub') not in w.chips; click(9000, R['season']); chip(('voice', 'dub')); assert len(w.items) == n_ and not w.store.d['voice']
# Surprise me
FO = ui.foryou; ids_ = {FO.surprise([(H.M[6], 98), (H.M[2], 90)], H.M, [(H.M[0], E_('done')), (H.M[2], E_('now', 0, 1))], pick=lambda: n / 40.0)['id'] for n in range(40)}; assert 7 in ids_ and not {1, 2, 3, 4} & ids_
assert len(ids_) > 4, ids_        # mostly the picks, no second seasons
assert FO.surprise([], H.M, [], ('Romance',), 'movie')['id'] in (15, 16) and FO.surprise([], H.M, [], (), (27, 9999))['id'] in (1, 10, 12) and FO.surprise([], H.M, [(H.M[14], E_('done')), (H.M[15], E_('planned'))], (), 'movie') is None
api.Api._post = H.fake_post; w.alive = True; w.command = None; click(9000, R['home']); n_ = [0]; w.load_index()
def sur(d):
    n_[0] += 1; assert d.buttons[1] == 'again' and d.media.get('why'); H.draw(d, 200, OUT + '/56-surprise.jpg')
    if n_[0] < 3: press(d, 'again')
H.Win.script = sur; chip('surprise', 1, 0); H.Win.script = None; assert n_[0] == 3 and H.HEAD[1] == 'How much time do you have?' and not w.command
chip('surprise', 4, 1); assert n_[0] == 3
# a year in numbers
YR = ui.year_mod; Y = time.localtime().tm_year; en_ = [(H.M[0], E_('done', 95, 28, '%d-03' % Y)), (H.M[1], E_('done', 80, 25, '%d-05' % (Y - 1))), (H.M[14], E_('done', 70, 1)), (H.M[4], E_('now', 0, 4)), (H.M[5], E_('planned'))]; lo_ = {'%d-03' % Y: {'5': 3}, '%d-11' % (Y - 1): {'5': 1}}
t_ = YR.tally(en_, lo_, Y); assert (t_['episodes'], t_['titles'], t_['hours'], t_['busiest']) == (31, 2, 12, 'March') and t_['genres'][0][2] == 1 and [m['id'] for m in t_['best']] == [1], t_
assert YR.years(en_, lo_) == [Y, Y - 1] and YR.tally(en_, lo_)['episodes'] == 58 and YR.usual(en_, lo_) == Y and YR.usual(en_[1:], {}) is None and YR.tally([], {})['hours'] == 0
real_know = ui.MainWindow.know; ui.MainWindow.know = lambda s: setattr(s, 'entries', en_) or setattr(s, 'done', set()); PR.Progress(H.DATA).change(lambda d: d.update(log=lo_))
click(9000, R['watched']); assert 'year' in w.chips
def yr(d):
    if not isinstance(d, ui.YearWindow): seen_t.append(d.media['id']); return
    assert d.year == Y and d.getProperty('episodes') == '31'; H.draw(d, 500, OUT + '/57-year.jpg'); d.getControl(500).pos = 2; d.onClick(500); assert d.year is None and d.getProperty('heading') == 'All your anime' and d.getProperty('episodes') == '58'; H.draw(d, 502, OUT + '/58-year-all.jpg')
    d.getControl(502).pos = 1; d.onClick(502)
seen_t = []; H.Win.script = yr; chip('year'); H.Win.script = None; assert seen_t == [2]; ui.MainWindow.know = real_know; os.remove(H.DATA + '/progress.json')
# more than one person
PE = ui.people; assert PE.People(ui.BASE).now['name'] == 'Me' and ui.DATA == ui.BASE; w.store.mark(H.M[0], 90); H.SET.update(anilist='', kitsu='mykitsu', adult='true')
w.know(); assert w.entry_of(H.M[0]); w.alive = True; H.DIALOG[:] = [0, 2, 'Sam', 1, 'Kai']; w.open_settings(); assert w.restart and not w.alive and ui.DATA != ui.BASE and H.SET['kitsu'] == '' and H.SET['adult'] == 'false', (w.restart, ui.DATA, H.DIALOG, H.SHOWN)
assert PE.People(ui.BASE).d['list'][0]['name'] == 'Sam' and PE.People(ui.BASE).now['name'] == 'Kai' and not ui.Store().d['watched'] and SV.mine() == ui.DATA
w2 = ui.MainWindow('lantern-main.xml'); w2.onInit(); time.sleep(.3); assert not w2.entries; w2.store.mark(H.M[4], 80); w2.know(); assert [m['id'] for m, _ in w2.entries] == [5]
kai = PE.People(ui.BASE).d['now']; H.DIALOG[:] = [0]; ui.who_is_watching(); assert H.HEAD[0] == 'Who is watching?' and H.SHOWN == ['Sam', 'Kai'] and ui.DATA == ui.BASE and H.SET['kitsu'] == 'mykitsu' and H.SET['adult'] == 'true' and '1' in ui.Store().d['watched']
H.DIALOG[:] = [-1]; ui.who_is_watching(); assert ui.DATA == ui.BASE; w2.close(); w2.alive = False; w.alive, w.restart = True, False
H.DIALOG[:] = [4, 0, False, 4, 0, True, -1]; assert w.other_people() is False and len(PE.People(ui.BASE).d['list']) == 1 and not os.path.exists(H.DATA + '/people/' + kai); H.DIALOG[:] = []; ui.who_is_watching()
H.SET.update(kitsu='', adult='false'); w.store = ui.Store(); w.store.d['watched'].clear(); w.store.save(); os.remove(H.DATA + '/people.json')
# the background service
H.SET['anilist'] = 'someone'; SV.prepare(H.DATA + '/', w.api); assert os.path.exists(H.DATA + '/foryou.json') and api.read_json(H.DATA + '/home.json')['cards']; H.SET['anilist'] = ''
assert len(SV.pool()) >= 22; rp_ = []; H.x.executeJSONRPC, keep_rpc = lambda q: rp_.append(json.loads(q)) or '{}', H.x.executeJSONRPC; SV.Ear().onNotification('lantern.app', 'Other.lantern.seen', json.dumps(b_)); H.x.executeJSONRPC = keep_rpc
assert rp_[0]['params']['message'] == 'lantern.answer' and PR.Progress(H.DATA).get(m1)['seen'] == 2; os.remove(H.DATA + '/progress.json')
ui.straight, keep_st = lambda m, e: (lambda *a: calls_.append(m['id'])), ui.straight; calls_.clear(); ui.watch_from_app(3); ui.straight = keep_st; assert calls_ == [3], calls_
H.CMDS.clear(); SV.told(H.M[0], 3, False); assert H.CMDS[-1][1] == 'Episode 3 seen'
for f_ in ('foryou.json', 'home.json', 'history.json'): os.path.exists(H.DATA + '/' + f_) and os.remove(H.DATA + '/' + f_)
# the whole way round: Lantern, an add-on, and back to the same page and title
api.Api._post = H.fake_post; ui.panels.choose = H.choose; H.SET['updates'] = 'false'; H.MENU[:] = []; seen_w = []
real_where, A.where = A.where, lambda: (10000, ''); real_wait = A.Trip.wait; backs = [True, True, False]; A.Trip.wait = lambda s_, first=20: backs.pop(0)
def tour(x_):
    if isinstance(x_, ui.TitleWindow):
        seen_w.append(('title', x_.media['id']))
        if len(seen_w) == 2: H.DIALOG[:] = [1]; press(x_, 'where'); assert x_.command
        return
    if not isinstance(x_, ui.MainWindow): return
    seen_w.append(('main', x_.section, x_.getProperty('title'), [c for c in x_.chips], x_.getControl(ui.VIEW_ID[x_.view]).pos if x_.section != 'search' else x_.getControl(71).pos, len(x_.items)))
    if len(seen_w) == 1:       # Isekai, top rated, third title, its page, then Watch
        x_.go('categories', ['Isekai']); time.sleep(.4); x_.choice.pick('sort', 'SCORE_DESC'); x_.filtered(); time.sleep(.4); x_.getControl(50).pos = 2; x_.onClick(50); assert x_.command
    elif x_.section == 'categories':
        assert x_.foc == 50 and x_.sort == 'SCORE_DESC'; x_.go('search'); x_.set_query('death note'); time.sleep(1.4); x_.getControl(71).pos = 0; x_.setFocusId(71); H.DIALOG[:] = [0, 0]; x_.onAction(MENU_); assert x_.command
    else: assert x_.getProperty('query') == 'death note' and x_.results and x_.foc == 71; x_.setFocusId(71); H.DIALOG[:] = [0, 0]; x_.onAction(MENU_)
H.Win.script = tour; ui.Store().d.pop('last_addon', None); ui.run(); H.Win.script = None; A.where, A.Trip.wait = real_where, real_wait
print(seen_w); assert [s_[0] for s_ in seen_w] == ['main', 'title', 'title', 'main', 'main'] and seen_w[1][1] == seen_w[2][1] and seen_w[3][1:3] == ('categories', 'Isekai') and seen_w[3][4:] == (2, 5) and seen_w[4][1] == 'search' and seen_w[4][4] == 0 and not backs
print('all UI checks passed')
