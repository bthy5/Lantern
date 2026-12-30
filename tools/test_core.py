"""Checks of the app's backend that need no screen: noticing what other apps play, talking to Kodi, updating, alerts."""
import app_dev, app_fake, json, os, socket, tempfile, threading, time, hashlib, io
L = app_dev.L; app_fake.install(L, app_dev.H); K = app_fake.K
D = tempfile.mkdtemp(); L.start(D, '2.5.0'); A = L.app; A.api.build_index(); A.load_index(); A.dubs.refresh()
def do(m, **a):
    r = json.loads(L.call(m, json.dumps(a))); assert 'ok' in r, (m, r); return r['ok']
# what players say, in the shapes services use. (title, artist, album, minutes) -> (title id, episode)
CASES = [(("Episode 5 - The Hero's Party", "Frieren: Beyond Journey's End", '', 24), (1, 5)), (("E5 Phantoms", 'Frieren: Beyond Journey\u2019s End', 'Season 1', 24), (1, 5)), (('S2 E3 - Southwestward', 'Attack on Titan', '', 24), (3, 3)),
         (('Attack on Titan', 'Season 2 Episode 3', '', 24), (3, 3)), (('Attack on Titan S1 E4', '', '', 24), (2, 4)), (('Attack on Titan - Episode 4', '', '', 0), (2, 4)), (('3. Southwestward', 'Attack on Titan Season 2', '', 23), (3, 3)),
         (('Your Name.', '', '', 107), (16, 1)), (('Bohemian Song', 'Some Band', 'An Album', 6), None), (('Attack on Titan', 'Linked Horizon', 'Guren no Yumiya', 5), None), (('Episode 5', 'A cooking show', '', 24), None), (('Monster', 'Some Singer', 'Monster', 4), None)]
for (t, ar, al, n), want in CASES:
    hit = A.recognise(t, ar, al, n, {}); assert (hit and (hit[0]['id'], hit[1])) == want, (t, ar, hit and (hit[0]['id'], hit[1]), want)
sent = {'media': K.M[4], 'site': 'Crunchyroll', 'at': time.time()}; hit = A.recognise('Episode 2', '', '', 24, sent); assert hit and (hit[0]['id'], hit[1]) == (5, 2)
# an episode is noted once, near its end, and Lantern then does not ask
do('going', id=1, site='Crunchyroll'); now = [1.8e9]; real = time.time; L.time.time = lambda: now[0]
json.dump(dict(json.load(open(D + '/sent.json')), at=now[0]), open(D + '/sent.json', 'w')); got = []
for n in range(0, 1440, 5): now[0] += 5; got.append(do('playing', app='cr', title='Episode 1', artist="Frieren: Beyond Journey's End", length=1440, position=n))
assert [x for x in got if x] == [{'name': "Frieren: Beyond Journey's End", 'episode': 1}] and 240 < [bool(x) for x in got].index(True) < 250; b = do('back'); assert b['noted'] == 1 and A.state[1]['progress'] == 1 and do('back') is None
A.heard.clear(); [do('playing', app='cr', title='Episode 2', artist="Frieren: Beyond Journey's End", length=1440, position=1400) for _ in range(3)]; assert A.state[1]['progress'] == 1       # jumping to the end is not watching
L.time.time = real
# going there for a moment asks nothing
do('going', id=5, site='HIDIVE'); assert do('back') is None and do('title', id=5)['way'] == {'site': 'HIDIVE'}
# Kodi: a pretend one that answers the way the real one does, with other messages in between
def kodi_(theirs, heard, addon=True):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(('127.0.0.1', 0)); s.listen(5); L.kodi.PORT = s.getsockname()[1]
    def serve():
        while True:
            try: c, _ = s.accept()
            except OSError: return
            text = ''
            while True:
                b = c.recv(65536)
                if not b: break
                text += b.decode()
                while text:
                    try: m, at = json.JSONDecoder().raw_decode(text)
                    except ValueError: break
                    text = text[at:]; heard.append(m)
                    say = lambda o: c.sendall(json.dumps(o).encode())
                    say({'jsonrpc': '2.0', 'method': 'Player.OnPlay', 'params': {'data': None, 'sender': 'xbmc'}})
                    if m['method'] == 'JSONRPC.NotifyAll':
                        say({'jsonrpc': '2.0', 'method': 'Other.lantern.seen', 'params': {'data': m['params']['data'], 'sender': 'lantern.app'}}); say({'id': 1, 'jsonrpc': '2.0', 'result': 'OK'}); say({'jsonrpc': '2.0', 'method': 'Other.lantern.answer', 'params': {'data': theirs, 'sender': 'lantern'}})
                    elif m['method'] == 'Addons.GetAddonDetails' and not addon: say({'id': 1, 'jsonrpc': '2.0', 'error': {'code': -32602}})
                    else: say({'id': 1, 'jsonrpc': '2.0', 'result': {}})
    threading.Thread(target=serve, daemon=True).start(); return s
heard = []; s = kodi_({'who': 'Me', 'alone': True, 'eps': {'1': {'media': K.M[0], 'seen': 7, 'at': time.time()}, '7': {'media': K.M[6], 'seen': 2, 'at': 5}}}, heard)
assert A.with_kodi() and A.state[1]['progress'] == 7 and A.state[7]['progress'] == 2 and heard[0]['params']['data']['eps']['1']['seen'] == 1
assert do('kodi', id=3) == 'sent' and heard[-1]['params'] == {'addonid': 'script.lantern', 'params': ['watch=3']}; s.close()
s = kodi_({'who': 'Kai', 'alone': False, 'eps': {'9': {'media': K.M[8], 'seen': 2, 'at': 5}}}, [], addon=False); assert not A.with_kodi() and 9 not in A.state and do('kodi', id=3) == 'missing'; s.close(); L.kodi.PORT = 1; assert not A.with_kodi()
# updating: only to something newer, and only what was announced
apk = b'pretend app' * 5000; new = {'version': '2.5.1', 'sha256': hashlib.sha256(apk).hexdigest(), 'size': len(apk), 'notes': 'n'}; real_open = L.urllib.request.urlopen
L.urllib.request.urlopen = lambda r, timeout=0: io.BytesIO(json.dumps(new).encode() if r.full_url.endswith('.json') else apk)
assert do('update')['version'] == '2.5.1'; r = do('update', act='get'); assert open(r['path'], 'rb').read() == apk
asked_ = []; keep_ = L.urllib.request.urlopen; L.urllib.request.urlopen = lambda r, timeout=0: asked_.append(r.full_url) or keep_(r, timeout); do('update', act='get'); assert len(asked_) == 1 and do('update', act='auto')['path']; A.put('updates', 'false'); assert do('update', act='auto') is None; A.put('updates', 'true'); L.urllib.request.urlopen = keep_      # not downloaded twice
new['sha256'] = '0' * 64; assert 'one piece' in json.loads(L.call('update', '{"act":"get"}'))['error'] and not os.path.exists(r['path'] + '.part')
for v in ('2.5.0', '2.4.9', '1.10.0'): new['version'] = v; assert do('update') is None
L.urllib.request.urlopen = real_open
# the texts behind Settings, and old lookups cleared away
assert do('legal', what='privacy') == L.legal.text() and 'opendatacommons' in do('legal', what='notices'); n_ = do('legal', what='notices'); assert all(x in n_ for x in ('Chaquo Ltd', 'Python Software Foundation', 'Apache License', 'Julian R Seward', 'Expat', 'Mozilla Public License'))
old_ = os.path.join(A.api.cache, 'old.json'); open(old_, 'w').write('1'); os.utime(old_, (5e8, 5e8)); do('upkeep'); assert not os.path.exists(old_)
# marks made before signing in are sent after it, forward only; connected by name alone, Lantern says so
AC = L.accounts; A.put('mal', 'me'); assert 'Saved in Lantern only' in do('rate', id=10, score=90) and 'MyAnimeList' in do('rate', id=11, score=0); do('rate', id=12, score=70); A.put('mal', '')
log_ = []; have_ = {5011: {'status': 'completed'}, 5010: {'status': 'watching', 'num_episodes_watched': 2}}; real_call = AC.call
def pretend(url, data=None, token='', method=None, form=False):
    log_.append((url, data, method))
    if url.endswith('/api/token'): return {'service': 'mal', 'access': 'T', 'refresh': 'R', 'expires': 9999}
    if '@me' in url: return {'name': 'me'}
    if 'fields=my_list_status' in url: return {'my_list_status': have_.get(int(url.split('/anime/')[1].split('?')[0]))}
    return {}
AC.call = pretend; si = L.SignIn(A, 'https://h.example', ['mal']); assert si.finish('mal.' + 'a' * 60) == ('MyAnimeList', 'me')
end = time.time() + 20
while time.time() < end and any(w.get('late') for w in AC.Accounts(A.folder).d['waiting']): time.sleep(.2)
put = {int(u.split('/anime/')[1].split('/')[0]): d for u, d, m in log_ if m == 'PATCH'}; assert put[5009]['status'] == 'completed' and put[5009]['score'] == 9 and put[5010]['status'] == 'completed' and 5011 not in put, put
assert not AC.Accounts(A.folder).d['waiting'] and 'Saved to MyAnimeList' in do('rate', id=13, score=80); si.sign_out('mal'); AC.call = real_call; [do('rate', id=i, score=None) for i in (10, 11, 12, 13)]
# matching the lists: two pretend services with different lists, brought together without taking anything away
LS = L.lists; keep2 = AC.call, LS.get_json, LS.api_mod.Api.anilist_all, LS.helper_address
ani = {5: {'status': 'COMPLETED', 'progress': 10, 'score': 90}, 6: {'status': 'CURRENT', 'progress': 8, 'score': 0}, 7: {'status': 'PLANNING', 'progress': 0, 'score': 55}, 8: {'status': 'DROPPED', 'progress': 2, 'score': 0}, 9: {'status': 'COMPLETED', 'progress': 12, 'score': 0}}
mal = {5005: {'status': 'watching', 'num_episodes_watched': 3, 'score': 7}, 5006: {'status': 'completed', 'num_episodes_watched': 24, 'score': 8, 'finish_date': '2024-05-02'}, 5008: {'status': 'completed', 'num_episodes_watched': 12, 'score': 6}, 5011: {'status': 'on_hold', 'num_episodes_watched': 4, 'score': 0}}
by = {m['id']: m for m in K.M}; WAS = json.loads(json.dumps([ani, mal])); sent_ = []; limit = [0]
def service(url, data=None, token='', method=None, form=False):
    if url.endswith('/api/token'): return {'service': data['signed'].split('.')[0], 'access': 'T', 'refresh': 'R', 'expires': 9999}
    if '@me' in url: return {'name': 'me'}
    if 'Viewer' in str(data): return {'data': {'Viewer': {'name': 'me'}}}
    if 'my_list_status' in url and method != 'PATCH': return {'my_list_status': mal.get(int(url.split('/anime/')[1].split('?')[0]))}
    if method == 'PATCH':
        i = int(url.split('/anime/')[1].split('/')[0]); sent_.append(('mal', i, data)); x = mal.setdefault(i, {}); x.update({'num_episodes_watched' if k == 'num_watched_episodes' else k: v for k, v in data.items()}); return {}
    q = data['query']
    if limit[0]: limit[0] -= 1; raise AC.urllib.error.HTTPError(url, 429, 'busy', {}, None)
    if q.startswith('mutation{'):
        assert q.count('{') == q.count('}') and q.count('(') == q.count(')'), q
        for part in L.smart.re.findall(r'SaveMediaListEntry\((.*?)\)\{id\}', q):
            v = dict(L.smart.re.findall(r'(\w+):(\w+)', part)); sent_.append(('anilist', int(v['mediaId']), part)); x = ani.setdefault(int(v['mediaId']), {}); x.update({b: (v[a] if a == 'status' else int(v[a])) for a, b in (('status', 'status'), ('progress', 'progress'), ('scoreRaw', 'score')) if a in v})
        return {'data': {'m0': {'id': 1}}}
    if q.startswith('mutation'): v = data['variables']; ani.setdefault(v['id'], {}).update(status=v['status']); sent_.append(('anilist', v['id'], v)); return {'data': {}}
    return {'data': {'Page': {'media': [{'id': i, 'mediaListEntry': ani.get(i)} for i in data['variables']['ids']]}}}
AC.call = service; LS.helper_address = lambda folder: 'https://h.example'
LS.get_json = lambda url, headers=None: {'data': [{'node': {'id': i}, 'list_status': x} for i, x in mal.items()]}
LS.api_mod.Api.anilist_all = lambda s_, u, t='': [dict(x, media=dict(by[i], isAdult=False)) for i, x in ani.items()]
assert 'Sign in' in do('match')['instead']; si = L.SignIn(A, 'https://h.example', ['anilist', 'mal']); si.finish('mal.' + 'a' * 60); si.finish('anilist.' + 'b' * 60); do('lists')
if '13' not in A.d['saved']: do('save', id=13)
time.sleep(1); ani.pop(13, None); mal.pop(5012, None); sent_.clear(); p_ = do('match'); print(p_['lines']); print(p_['text'])
assert not p_['instead'] and p_['total'] == sum(1 for l in p_['text'].split('\n') if l.startswith('- ')) and not sent_, 'nothing is sent before the person agrees'
limit[0] = 1; AC.Accounts.send_late.__defaults__ = (.05, .05); do('match', act='go'); end = time.time() + 40
while time.time() < end and do('match', act='left'): time.sleep(.1)
assert do('match', act='left') == 0
S_ = AC.SAYS; rank = lambda x: LS.RANK[S_[x['status']]]
for i, x in WAS[0].items(): assert rank(ani[int(i)]) >= rank(x) and ani[int(i)]['progress'] >= x['progress'] and (not x['score'] or ani[int(i)]['score'] == x['score']), (i, x, ani[int(i)])
for i, x in WAS[1].items(): assert rank(mal[int(i)]) >= rank(x) and mal[int(i)]['num_episodes_watched'] >= x['num_episodes_watched'] and (not x['score'] or mal[int(i)]['score'] == x['score']), (i, x, mal[int(i)])
pair = {i: (S_[ani[i]['status']], S_[mal[by[i]['idMal']]['status']]) for i in ani}; assert all(a == b for a, b in pair.values()) and pair[13] == ('planned', 'planned') and pair[8][0] == 'dropped' and ani[9]['score'] == 60 and ani[12]['status'] == 'PAUSED' and set(by[i]['idMal'] for i in ani) == set(mal), (pair, ani, mal)
assert any('completedAt:{year:2024,month:5}' in str(d) for s_, i, d in sent_ if s_ == 'anilist'); n_ = len(sent_); assert 'already match' in do('match')['instead'] and len(sent_) == n_
real_all_ = LS.api_mod.Api.anilist_all; LS.api_mod.Api.anilist_all = lambda *a: (_ for _ in ()).throw(LS.api_mod.ApiError('AniList is busy.')); assert 'busy' in do('match')['instead']; LS.api_mod.Api.anilist_all = real_all_      # a list that can't be read never counts as empty
si.sign_out('mal'); si.sign_out('anilist'); AC.call, LS.get_json, LS.api_mod.Api.anilist_all, LS.helper_address = keep2; do('save', id=13); do('lists')
# not for me: dropped in the lists, its other seasons gone too, sent to signed-in accounts, and undone. A finished show left behind counts as such
from resources.lib import ask as AS
aot = next(m for m in K.M if (m['title']['english'] or '') == 'Attack on Titan'); s2 = next(m for m in K.M if (m['title']['english'] or '') == 'Attack on Titan Season 2')
off_ = do('notforme', id=aot['id']); assert off_['off'] and do('title', id=aot['id'])['off'] and A.state[aot['id']]['status'] == 'dropped' and LS.series(s2) & LS.dropped(A.entries)
assert not do('notforme', id=aot['id'])['off'] and (A.state.get(aot['id']) or {}).get('status') != 'dropped'
day_, sh = 86400, {'id': 1, 'status': 'FINISHED', 'episodes': 24, 'title': {'english': 'X'}}; at_ = time.time() - 100 * day_
assert LS.left_behind(sh, LS.entry('now', 0, 2, '', at_)) and not any((LS.left_behind(sh, LS.entry('now', 0, 2, '', time.time() - day_)), LS.left_behind(sh, LS.entry('now', 0, 2)), LS.left_behind(dict(sh, status='RELEASING'), LS.entry('now', 0, 2, '', at_)), LS.left_behind(sh, LS.entry('now', 0, 12, '', at_)), LS.left_behind(dict(sh, episodes=4), LS.entry('now', 0, 3, '', at_)), LS.left_behind(sh, LS.entry('paused', 0, 2, '', at_))))
assert LS.liking(dict(LS.entry('now', 0, 2), left=True), 70) < 0 < LS.liking(LS.entry('now', 0, 2), 70)
acc_ = AC.Accounts(tempfile.mkdtemp()); acc_.load(); acc_.d['signed'] = {'anilist': {'name': 'x', 'token': 't'}}; acc_.save(); acc_.drop(aot, 2); w_ = acc_.d['waiting'][0]; assert w_['as'] == 'dropped' and not acc_.ahead(w_, AC.NONE) and acc_.ahead(w_, {'status': 'dropped', 'progress': 2, 'score': 0}) and acc_.ahead(w_, {'status': 'done', 'progress': 25, 'score': 0, 'again': False}), w_
real_have, real_call, posted_ = AC.Accounts.have, AC.call, []; AC.call = lambda url, d, *a, **k: posted_.append(d) or {}; AC.Accounts.have = classmethod(lambda c, s, ids, t: {ids[0]: {'status': 'now', 'progress': 5, 'score': 80, 'again': False}}); AC.Accounts.send(w_, 't')
assert posted_[0]['variables'] == {'status': 'DROPPED', 'id': aot['id']}, posted_; AC.Accounts.have, AC.call = real_have, real_call        # neither the rating nor the episodes there change
# what does not belong on a page any more: watched ones with Not watched on, anything known in For you
hid_ = A.d.get('hide_seen'); do('rate', id=2, score=80); every = [m['id'] for m in K.M]; over_ = lambda s, u: do('gone', section=s, choice_={'unseen': u}, ids=every)
assert 2 in over_('categories', True) == over_('search', True) == [i for i in every if i in A.done] and not over_('categories', None) and not over_('calendar', True) and over_('foryou', None) == [i for i in every if i in A.state]
do('rate', id=2, score=None); assert 2 not in over_('home', True); A.d['hide_seen'] = hid_; A.save()
# alerts: titles being followed, once, and not on the first look
assert do('alerts') == []; A.d['alerted'] = time.time() - 7200; do('save', id=19) if not A.d['saved'].get('19') else 0
A.api.calendar = lambda a, b: [{'airingAt': time.time() - 60, 'episode': 8, 'media': K.M[18]}, {'airingAt': time.time() - 60, 'episode': 8, 'media': K.M[20]}, {'airingAt': time.time() + 60, 'episode': 9, 'media': K.M[18]}]
assert do('alerts') == [{'id': 19, 'name': 'SPY x FAMILY', 'text': 'Episode 8 is out'}] and do('alerts') == []
# trouble is told in words
L.api_mod.Api._post = lambda *a: (_ for _ in ()).throw(L.api_mod.ApiError("Can't reach AniList.")); A.api.cache = tempfile.mkdtemp()
assert json.loads(L.call('page', '{"section":"season"}')) == {'error': "Can't reach AniList."} and 'went wrong' in json.loads(L.call('nonsense'))['error']
print('app core passed')
