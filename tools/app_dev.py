"""The app's screens in an ordinary browser, for building and checking them: python3 tools/app_dev.py [--fake] [port]
Open /?as=tv for the TV look. --fake uses made-up titles instead of AniList."""
import http.server, json, mimetypes, os, sys, tempfile, types, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
LIB = os.path.join(ROOT, 'script.lantern/resources/lib')
pkg = types.ModuleType('lantern'); pkg.__path__ = [LIB]; sys.modules['lantern'] = pkg
sys.path[:0] = [os.path.join(ROOT, 'app/src/main/python'), HERE]
import lantern_app as L
import pkgutil
real_data = pkgutil.get_data
pkgutil.get_data = lambda p, f: open(os.path.join(ROOT, 'app', f), 'rb').read() if p == 'lantern' else real_data(p, f)       # the build puts it there
WEB = os.path.join(ROOT, 'app/src/main/assets/web')
VERSION = re.search(r'name="Lantern" version="([\d.]+)"', open(ROOT + '/script.lantern/addon.xml', encoding='utf-8').read()).group(1)


class H(http.server.BaseHTTPRequestHandler):
    art = None
    def log_message(self, *a): pass
    def out(self, data, kind, code=200):
        self.send_response(code); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        m, a = json.loads(self.rfile.read(int(self.headers['Content-Length']))); self.out(L.call(m, json.dumps(a)).encode(), 'application/json')
    def do_GET(self):
        p = self.path.split('?')[0]
        if p.startswith('/art/') and H.art: return self.out(H.art(p), 'image/jpeg')
        f = os.path.normpath(WEB + (p if p != '/' else '/index.html'))
        if not f.startswith(WEB) or not os.path.isfile(f): return self.out(b'', 'text/plain', 404)
        self.out(open(f, 'rb').read(), mimetypes.guess_type(f)[0] or 'application/octet-stream')


def age(self):
    """Only here: makes a visit to a service look long enough to count."""
    p = self.base + 'sent.json'; d = L.api_mod.read_json(p); d['at'] -= 1500; L.api_mod.write_json(p, d)
L.App.do_test_age = age


def serve(port, folder):
    L.start(folder, VERSION)
    s = http.server.ThreadingHTTPServer(('127.0.0.1', port), H); s.daemon_threads = True
    return s


if __name__ == '__main__':
    if '--fake' in sys.argv:
        import app_fake; app_fake.install(L, H)
    port = next((int(a) for a in sys.argv[1:] if a.isdigit()), 8080)
    print('http://127.0.0.1:%d/?as=tv' % port); serve(port, os.environ.get('LANTERN_DATA') or tempfile.mkdtemp()).serve_forever()
