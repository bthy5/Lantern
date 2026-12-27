"""Lantern's core inside a web page. It is the app's own code (lantern_app.py), run by Python in the browser, with the
browser's way of asking the network, and without threads: what the app does on the side waits in a line, and worker.js
runs it while nothing else is asked for."""
import base64
import io
import json
import time
import urllib.error
import urllib.request

import js
from pyodide.ffi import to_js

import lantern_app as L
from lantern import accounts, catalog, foryou, legal, lists, phone

line, SELF = [], ('user-agent', 'host', 'connection', 'accept-encoding', 'content-length')       # the browser sets these itself
KITSU, MOST = lists.KITSU, 12000000


def background(fn, *a):
    line.append((fn, a))


def ask(url, method='GET', body=None, head=()):
    x = js.XMLHttpRequest.new()
    x.open(method, url, False)
    x.responseType = 'arraybuffer'
    for k, v in head:
        if k.lower() not in SELF:
            x.setRequestHeader(k, v)
    try:
        x.send(to_js(body) if body is not None else None)
    except Exception as e:
        raise urllib.error.URLError('no answer') from e
    if not x.status:
        raise urllib.error.URLError('no answer')
    data = x.response.to_py().tobytes() if x.response else b''
    if x.status >= 400:
        raise urllib.error.HTTPError(url, x.status, x.statusText or 'refused', {'Retry-After': x.getResponseHeader('Retry-After')} if x.status == 429 else {}, io.BytesIO(data))
    r = io.BytesIO(data)
    r.status = x.status
    return r


def through_helper(req, service, base):
    """MyAnimeList does not answer web pages, only programs. The helper passes the question on, and keeps nothing."""
    helper = app().helper()
    if not helper:
        raise urllib.error.URLError('no helper')
    q = {'service': service, 'path': req.full_url[len(base):], 'method': req.get_method(), 'token': (req.get_header('Authorization') or '').replace('Bearer ', '', 1)}
    if req.data:
        q['form'] = req.data.decode()
    return ask(helper + '/api/relay', 'POST', json.dumps(q).encode(), [('Content-Type', 'application/json')])


def urlopen(req, data=None, timeout=None):
    req = urllib.request.Request(req) if isinstance(req, str) else req
    if req.full_url.startswith(lists.MAL):
        return through_helper(req, 'mal', lists.MAL)
    try:
        return ask(req.full_url, req.get_method(), req.data, req.header_items())
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError:
        if not req.full_url.startswith(KITSU):
            raise
        return through_helper(req, 'kitsu', KITSU)


class App(L.App):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.settings.update(kodi='false', updates='false')

    def do_upkeep(self):
        for what, fn in self.chores():
            background(self.chore, what, fn)
        return {'dubs': False}

    def chore(self, what, fn):
        if self.attempt(what, fn) and what == 'Dubs':
            self.news = True

    # ----- accounts: the page itself asks, so there is no second device and no page on the home network -----
    def do_connect(self, act='look', names=None, service='', back='', sealed=''):
        if act == 'agree':
            legal.agree(self.folder)
        elif act != 'look' and not legal.agreed(self.folder):
            raise L.api_mod.ApiError('Please agree to the privacy policy first.')
        path = self.folder + 'signin.json'
        if act == 'names':
            for k, v in (names or {}).items():
                if k in ('anilist', 'mal', 'kitsu'):
                    self.put(k, phone.tidy(k, v))
            self.know()
        elif act == 'link':
            sign = L.SignIn(self, self.helper(), [service])
            L.api_mod.write_json(path, {'secret': sign.secret, 'at': time.time()})
            return {'url': sign.link(service, back)}
        elif act == 'finish':
            try:
                secret = L.api_mod.read_json(path)['secret']
            except (OSError, ValueError, KeyError):
                raise L.api_mod.ApiError('Signing in did not finish. Please try again.')
            sign = L.SignIn(self, self.helper(), list(accounts.LABEL))
            sign.secret = secret
            try:
                label, name = sign.finish(sealed)
            except ValueError as e:
                raise L.api_mod.ApiError(str(e))
            L.os.remove(path)
            return {'label': label, 'name': name}
        elif act == 'out':
            L.SignIn(self, self.helper(), [service]).sign_out(service)
            self.know()
        return {'agreed': legal.agreed(self.folder), 'short': legal.SHORT_WEB, 'services': accounts.available(self.helper()) if legal.agreed(self.folder) else [],
                'signed': accounts.Accounts(self.folder).names(), 'names': {k: self.get(k) for k in ('anilist', 'mal', 'kitsu')}}


class Accounts(accounts.Accounts):
    def send_late(self, pause=3, patience=65):
        """One round, and the next goes to the end of the line."""
        self.load()
        before = self.late()
        if before:
            self.flush(late=True)
            if self.late() < before:
                background(self.send_late)


def app():
    return L.app


def start(folder, version, site):
    L.background, urllib.request.urlopen, accounts.Accounts = background, urlopen, Accounts
    catalog.URL = site + 'titles-1.json.gz'
    real = L.api_mod.Api.build_index
    L.api_mod.Api.build_index = lambda self, pages=L.api_mod.KEEP // 50, wait=None: real(self, pages, lambda s: False)      # a handful of requests, and nothing here can wait
    L.app = App(folder, version, js.console.log)


def news():
    """Whether the pictures need their Dub and Sub marks drawn again."""
    got, L.app.news = getattr(L.app, 'news', False), False
    return got


def next_():
    """Runs the first in line. Returns how many are left, or -1 if there was none."""
    if not line:
        return -1
    fn, a = line.pop(0)
    try:
        fn(*a)
    except Exception as e:
        js.console.log('%s: %s' % (type(e).__name__, e))
    return len(line)
