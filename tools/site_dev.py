"""The browser version with made-up answers, for checking it: python3 tools/site_dev.py PYODIDE_FOLDER [port]
Builds the real site, and points it at this server instead of AniList, the helper and GitHub."""
import glob, http.server, io, json, mimetypes, os, shutil, sys, tempfile, time, urllib.parse, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import app_dev, app_fake, build_site
L, K = app_dev.L, app_fake.K
app_fake.install(L, app_dev.H)
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8480
ME = 'http://127.0.0.1:%d' % PORT
OUT = tempfile.mkdtemp(); SITE = OUT + '/Lantern'
api = L.api_mod.Api(tempfile.mkdtemp()); shutil.copy(os.path.join(build_site.ROOT, 'data/titles-1.json.gz'), api.folder); log = []
MINE = {21: {'status': 'watching', 'score': 0, 'num_episodes_watched': 3}}


def point():
    """Swaps the addresses in what was built."""
    swaps = [('https://graphql.anilist.co', ME + '/pretend/anilist'), ('https://raw.githubusercontent.com/MAL-Dubs/MAL-Dubs/main/data/dubInfo.json', ME + '/pretend/dubs'),
             ('https://raw.githubusercontent.com/bthy5/Lantern/main/helper-address.txt', ME + '/pretend/address'), ("r'(https://[A-Za-z0-9.-]+)(?:/|$)'", "r'(http://[0-9.:]+)(?:/|$)'")]
    name = glob.glob(SITE + '/core-*.zip')[0]; old = zipfile.ZipFile(io.BytesIO(open(name, 'rb').read()))
    with zipfile.ZipFile(name, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in old.namelist():
            t = old.read(n).decode()
            for a, b in swaps: t = t.replace(a, b)
            z.writestr(n, t)
    p = SITE + '/index.html'; t = open(p).read().replace("connect-src 'self'", "connect-src 'self' " + ME); open(p, 'w').write(t)


def answer(q, v, token):
    if 'Viewer' in q: return {'Viewer': {'name': 'Mika'}}
    if 'SaveMediaListEntry' in q: return {'SaveMediaListEntry': {'id': 1}}
    if 'mediaListEntry' in q: return {'Page': {'media': [{'id': i, 'mediaListEntry': None} for i in v['ids']]}}
    return api._post(q, v, token)


class H(app_dev.H):
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers['Content-Length'])) or 'null'); p = urllib.parse.urlparse(self.path).path
        log.append([p, b, self.headers.get('Authorization') or ''])
        if p == '/pretend/anilist' and os.environ.get('DELAY'): time.sleep(float(os.environ['DELAY']))
        if p == '/pretend/anilist': return self.out(json.dumps({'data': answer(b['query'], b.get('variables') or {}, self.headers.get('Authorization') or '')}).encode(), 'application/json')
        if p == '/api/token': return self.out(json.dumps({'service': b['signed'].split('.')[0], 'access': 'tok_' + 'x' * 30, 'refresh': 'r', 'expires': 2415600}).encode(), 'application/json')
        if p == '/api/relay':
            if b['path'].startswith('users/@me?'): return self.out(b'{"name":"MikaM"}', 'application/json')
            if 'animelist' in b['path']: return self.out(json.dumps({'data': [{'node': {'id': i}, 'list_status': s} for i, s in MINE.items()], 'paging': {}}).encode(), 'application/json')
            return self.out(b'{"my_list_status": {}}', 'application/json')
        self.out(b'{}', 'application/json', 404)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path); p, q = u.path, dict(urllib.parse.parse_qsl(u.query))
        if p == '/pretend/log': return self.out(json.dumps(log).encode(), 'application/json')
        if p == '/pretend/dubs': return self.out(open(L.dubs.LIST[7:], 'rb').read(), 'application/json')
        if p == '/pretend/address': return self.out(ME.encode(), 'text/plain')
        if p == '/api/login':
            if 'service' not in q: return self.out(b'{"mal": true, "anilist": true}', 'application/json')
            self.send_response(302); self.send_header('Location', q['back'] + ('?signed=%s.%s' % (q['service'], 'A' * 60))); self.send_header('Content-Length', '0'); return self.end_headers()
        if p.startswith('/art/'): return self.out(app_dev.H.art(p), 'image/jpeg')
        f = os.path.normpath(OUT + (p + 'index.html' if p.endswith('/') else p))
        if not f.startswith(OUT) or not os.path.isfile(f): return self.out(b'', 'text/plain', 404)
        self.out(open(f, 'rb').read(), {'.wasm': 'application/wasm', '.webmanifest': 'application/manifest+json'}.get(os.path.splitext(f)[1]) or mimetypes.guess_type(f)[0] or 'application/octet-stream')


if __name__ == '__main__':
    build_site.main(SITE, sys.argv[1]); point()
    s = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), H); s.daemon_threads = True
    s.handle_error = lambda *a: None       # a page that was left does not wait for its pictures
    print(ME + '/Lantern/', flush=True); s.serve_forever()
