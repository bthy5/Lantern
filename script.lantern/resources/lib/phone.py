"""A page on the home network where a phone can fill in account names. No Kodi imports.

It runs only while the QR code is on screen, at an address with a random part that only the code shows,
and it can change nothing but the names below. It never asks for a password."""
import email.parser
import email.policy
import html
import http.server
import re
import secrets
import socket
import threading
import urllib.parse

FIELDS = [('anilist', 'AniList name'), ('kitsu', 'Kitsu name'), ('mal', 'MyAnimeList name'), ('malkey', 'MyAnimeList client ID')]
FORM = '''<h1>Connect to Lantern</h1><p>Fill in only the ones you use. No passwords needed.</p>
<form method="post" enctype="multipart/form-data">%(anilist)s%(names)s<label for="file">MyAnimeList</label>%(steps)s
<button>Send to TV</button></form>'''
STEPS = '''<ol><li><a href="https://myanimelist.net/panel.php?go=export" target="_blank" rel="noreferrer">Open your MyAnimeList export page</a> and export your anime list.</li>
<li>Come back here and choose the file it saved.</li></ol><input type="file" id="file" name="file">%(have)s
<details><summary>Keep MyAnimeList updated automatically (advanced)</summary><small>Needs a public list and your own free client ID from
<a href="https://myanimelist.net/apiconfig" target="_blank" rel="noreferrer">myanimelist.net/apiconfig</a>. Use the Client ID, not the secret.</small>%(mal)s%(malkey)s</details>'''
# With the helper site a name is enough, and the file is only for private lists.
BY_NAME = '''<h1>Connect to Lantern</h1><p>Type the names you use and leave the rest empty. No passwords needed.</p>
<form method="post" enctype="multipart/form-data">%(mal)s%(anilist)s%(kitsu)s<small>Your lists must be public.</small>
<details><summary>MyAnimeList list is private?</summary><ol><li><a href="https://myanimelist.net/panel.php?go=export" target="_blank" rel="noreferrer">Open your MyAnimeList export page</a> and export your anime list.</li>
<li>Come back here and choose the file it saved.</li></ol><input type="file" id="file" name="file">%(have)s</details>
<button>Send to TV</button></form>'''
MOST = 12000000     # bytes
PAGE = '''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Lantern</title><style>body{background:#10191c;color:#f3eee3;font:17px/1.5 system-ui,sans-serif;margin:0 auto;padding:24px;max-width:460px}
h1{font-size:24px;margin:0 0 8px}p,small{color:#a9b8b8}label{display:block;margin:22px 0 6px;font-weight:600}small{display:block;margin-top:6px;font-size:15px}
input{box-sizing:border-box;width:100%%;padding:13px;border:1px solid #2c3d42;border-radius:10px;background:#1a272b;color:#f3eee3;font-size:17px}
button{width:100%%;margin-top:28px;padding:15px;border:0;border-radius:10px;background:#ffb454;color:#1b1408;font-size:18px;font-weight:600}a{color:#ffb454}ol{padding-left:22px;margin:6px 0 12px}details{margin-top:22px}summary{color:#a9b8b8}.tick{display:flex;gap:10px;font-weight:400}.tick input{width:auto}</style></head><body>%s</body></html>'''


def local_address(guess=''):
    """This device's address on the home network, or an empty string."""
    if not re.match(r'^\d+\.\d+\.\d+\.\d+$', guess or '') or guess.startswith(('127.', '0.')):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('192.0.2.1', 9))     # sends nothing, only picks the network in use
            guess = s.getsockname()[0]
        except OSError:
            guess = ''
        finally:
            s.close()
    return '' if guess.startswith(('127.', '0.')) else guess


def tidy(field, value):
    """A bare name, also when the person pastes the address of their profile."""
    value = (value or '').strip()
    m = re.search(r'(?:anilist\.co/user|myanimelist\.net/(?:profile|animelist)|kitsu\.(?:app|io)/users)/([^/?#\s]+)', value)
    value = urllib.parse.unquote(m.group(1)) if m else value
    value = ''.join(c for c in value if c.isprintable())
    return re.sub(r'[^0-9A-Za-z]', '', value)[:64] if field == 'malkey' else value[:60]


class Page:
    def __init__(self, address, current, save, have_file=False, by_name=False):
        """current: {field: value}. save(names, file bytes or None, forget the old file) returns a line to show,
        or raises ValueError with the reason it could not."""
        self.token, self.done = secrets.token_urlsafe(9), threading.Event()
        page = self

        class Handler(http.server.BaseHTTPRequestHandler):
            timeout = 15

            def log_message(self, *a):
                pass

            def reply(self, body, code=200):
                data = (PAGE % body).encode('utf-8')
                self.send_response(code)
                for k, v in (('Content-Type', 'text/html; charset=utf-8'), ('Content-Length', str(len(data))), ('Cache-Control', 'no-store'),
                             ('Referrer-Policy', 'no-referrer'), ('Content-Security-Policy', "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")):
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(data)

            def allowed(self):
                if secrets.compare_digest(self.path.encode('utf-8', 'replace'), ('/' + page.token).encode()):
                    return True
                self.reply('<h1>That code has expired</h1><p>Scan the one on your TV again.</p>', 404)
                return False

            def do_GET(self):
                if self.allowed():
                    box = {k: '<label for="%s">%s</label><input id="%s" name="%s" value="%s" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false">' % (
                        k, n, k, k, html.escape(current.get(k) or '', quote=True)) for k, n in FIELDS}
                    box['have'] = '<label class="tick"><input type="checkbox" name="forget" value="1">Remove the MyAnimeList file sent before</label>' if have_file else ''
                    self.reply(BY_NAME % box if by_name else FORM % dict(box, names=box['kitsu'] + '<small>AniList and Kitsu lists must be public.</small>', steps=STEPS % box))

            def do_POST(self):
                size = self.headers.get('Content-Length') or ''
                if not self.allowed():
                    return
                try:
                    if not size.isdigit() or int(size) > MOST:
                        raise ValueError('That file is too big.')
                    kind = self.headers.get('Content-Type') or ''
                    if not kind.startswith('multipart/form-data') or '\n' in kind:
                        raise ValueError('Something went wrong on the way.')
                    body = self.rfile.read(int(size))
                    parts = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(b'Content-Type: ' + kind.encode('latin-1', 'replace') + b'\r\n\r\n' + body)
                    form = {p.get_param('name', header='content-disposition'): p.get_payload(decode=True) or b'' for p in parts.iter_parts()}
                    note = save({k: tidy(k, form[k].decode('utf-8', 'replace')) for k, _ in FIELDS if k in form}, form.get('file') or None, 'forget' in form)
                except ValueError as e:
                    return self.reply('<h1>That did not work</h1><p>%s</p><p><a href="/%s">Try again</a></p>' % (html.escape(str(e)), page.token), 400)
                page.done.set()         # first, so the TV can't close in between
                self.reply('<h1>Done</h1><p>%s</p><p>Your TV is loading your lists. You can close this page.</p>' % html.escape(note or ''))

        for port in (8765, 0):
            try:
                self.server = http.server.ThreadingHTTPServer(('0.0.0.0', port), Handler)
                break
            except OSError:
                if not port:
                    raise
        self.server.daemon_threads = True
        self.url = 'http://%s:%d/%s' % (address, self.server.server_address[1], self.token)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
