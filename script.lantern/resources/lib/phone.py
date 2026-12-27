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

from . import legal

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
# Signing in is best where the helper can do it: private lists work and Mark as watched is sent back.
SIGN = '''<h1>Connect to Lantern</h1><p>Sign in to the ones you use, then press Done. You sign in on their own page, so Lantern never sees your password.</p>
%(note)s%(sign)s<form method="post" enctype="multipart/form-data">%(kitsu)s<small>Your Kitsu library must be public.</small>
%(rest)s<button>Done</button></form>'''
FIRST = '''<h1>Before you connect</h1><p>%s</p><details><summary>Read the privacy policy</summary>%s</details>
<form method="post" enctype="multipart/form-data"><input type="hidden" name="agree" value="1"><button>Agree and continue</button></form>
<small>Nothing is connected until you agree.</small>'''
MOST = 12000000     # bytes
PAGE = '''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Lantern</title><style>body{background:#10191c;color:#f3eee3;font:17px/1.5 system-ui,sans-serif;margin:0 auto;padding:24px;max-width:460px}
h1{font-size:24px;margin:0 0 8px}h2{font-size:18px;margin:20px 0 4px}ul{padding-left:20px;margin:4px 0}li{color:#a9b8b8;margin:6px 0;overflow-wrap:anywhere}p,small{color:#a9b8b8}label{display:block;margin:22px 0 6px;font-weight:600}small{display:block;margin-top:6px;font-size:15px}
input{box-sizing:border-box;width:100%%;padding:13px;border:1px solid #2c3d42;border-radius:10px;background:#1a272b;color:#f3eee3;font-size:17px}
button{width:100%%;margin-top:28px;padding:15px;border:0;border-radius:10px;background:#ffb454;color:#1b1408;font-size:18px;font-weight:600}a{color:#ffb454}.go{display:block;margin-top:14px;padding:15px;border-radius:10px;background:#1a272b;border:1px solid #ffb454;text-align:center;text-decoration:none;font-weight:600}.on{margin-top:14px;padding:13px;border-radius:10px;background:#1a272b}.on label{margin:8px 0 0}.note{color:#ffb454}ol{padding-left:22px;margin:6px 0 12px}details{margin-top:22px}summary{color:#a9b8b8}.tick{display:flex;gap:10px;font-weight:400}.tick input{width:auto}</style></head><body>%s</body></html>'''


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
    def __init__(self, address, current, save, have_file=False, by_name=False, signin=None, folder=None):
        """current: {field: value}. save(names, file bytes or None, forget the old file) returns a line to show,
        or raises ValueError with the reason it could not.
        signin: None, or an object with services {key: label}, names() {key: account}, link(key, back), finish(sealed) and sign_out(key).
        folder: where it is kept that the person agreed to the privacy policy. Nothing is taken until they have."""
        self.token, self.done = secrets.token_urlsafe(9), threading.Event()
        self.note, self.changed, self.agreed = '', False, bool(folder) and legal.agreed(folder)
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
                if secrets.compare_digest(self.path.split('?')[0].encode('utf-8', 'replace'), ('/' + page.token).encode()):
                    return True
                self.reply('<h1>That code has expired</h1><p>Scan the one on your TV again.</p>', 404)
                return False

            def back_from(self, query):
                """The phone returns from signing in. Then show the clean page, so a reload does not repeat this."""
                asked = urllib.parse.parse_qs(query)
                if asked.get('signed'):
                    try:
                        page.note = 'Signed in to %s as %s.' % signin.finish(asked['signed'][0])
                        page.changed = True
                    except ValueError as e:
                        page.note = str(e)
                elif asked.get('declined'):
                    page.note = 'Nothing was connected. You can try again.'
                self.send_response(303)
                self.send_header('Location', '/' + page.token)
                self.send_header('Content-Length', '0')
                self.end_headers()

            def sign_page(self, box):
                names, rows, by = signin.names(), '', ''
                for k, label in signin.services.items():
                    if k in names:
                        rows += '<div class="on">%s: signed in as <b>%s</b></div>' % (label, html.escape(names[k]))
                        by += '<label class="tick"><input type="checkbox" name="out_%s" value="1">Sign out of %s</label>' % (k, label)
                    else:
                        rows += '<a class="go" href="%s">Sign in with %s</a>' % (html.escape(signin.link(k, page.url), quote=True), label)
                left = [k for k in ('mal', 'anilist') if k not in names]
                rest = '<details><summary>Connect by name instead</summary><small>Reads a public list. Mark as watched stays on your TV.</small>%s</details>' % ''.join(box[k] for k in left) if left else ''
                if by or box['have']:
                    rest += '<details><summary>Remove a connection</summary>%s%s</details>' % (by, box['have'])
                note, page.note = page.note, ''
                return SIGN % dict(box, note='<p class="note">%s</p>' % html.escape(note) if note else '', sign=rows, rest=rest)

            def do_GET(self):
                if self.allowed():
                    if not page.agreed:
                        return self.reply(FIRST % (html.escape(legal.SHORT), legal.page()))
                    if '?' in self.path and signin:
                        return self.back_from(self.path.split('?', 1)[1])
                    box = {k: '<label for="%s">%s</label><input id="%s" name="%s" value="%s" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false">' % (
                        k, n, k, k, html.escape(current.get(k) or '', quote=True)) for k, n in FIELDS}
                    box['have'] = '<label class="tick"><input type="checkbox" name="forget" value="1">Remove the MyAnimeList file sent before</label>' if have_file else ''
                    if signin:
                        return self.reply(self.sign_page(box))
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
                    if not page.agreed:
                        if 'agree' not in form:
                            raise ValueError('Please agree to the privacy policy first.')
                        page.agreed = True
                        if folder:
                            legal.agree(folder)
                        self.send_response(303)
                        self.send_header('Location', '/' + page.token)
                        self.send_header('Content-Length', '0')
                        return self.end_headers()
                    note = save({k: tidy(k, form[k].decode('utf-8', 'replace')) for k, _ in FIELDS if k in form}, form.get('file') or None, 'forget' in form)
                    for k in (signin.services if signin else ()):
                        if 'out_' + k in form:
                            signin.sign_out(k)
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
