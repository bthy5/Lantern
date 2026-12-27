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
# alerts: titles being followed, once, and not on the first look
assert do('alerts') == []; A.d['alerted'] = time.time() - 7200; do('save', id=19) if not A.d['saved'].get('19') else 0
A.api.calendar = lambda a, b: [{'airingAt': time.time() - 60, 'episode': 8, 'media': K.M[18]}, {'airingAt': time.time() - 60, 'episode': 8, 'media': K.M[20]}, {'airingAt': time.time() + 60, 'episode': 9, 'media': K.M[18]}]
assert do('alerts') == [{'id': 19, 'name': 'SPY x FAMILY', 'text': 'Episode 8 is out'}] and do('alerts') == []
# trouble is told in words
L.api_mod.Api._post = lambda *a: (_ for _ in ()).throw(L.api_mod.ApiError("Can't reach AniList.")); A.api.cache = tempfile.mkdtemp()
assert json.loads(L.call('page', '{"section":"season"}')) == {'error': "Can't reach AniList."} and 'went wrong' in json.loads(L.call('nonsense'))['error']
print('app core passed')
