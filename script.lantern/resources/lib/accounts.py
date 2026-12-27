"""Signed-in AniList and MyAnimeList accounts, and sending them what was watched. No Kodi imports.

The person signs in on the service's own page on their phone. Lantern never sees a password. The access it gets
back is kept only in accounts.json on this device."""
import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import api as api_mod
from . import smart

LABEL = {'anilist': 'AniList', 'mal': 'MyAnimeList'}
MAL = 'https://api.myanimelist.net/v2/'
SAVE = '''mutation($id:Int,$status:MediaListStatus,$score:Int,$seen:Int){
SaveMediaListEntry(mediaId:$id,status:$status,scoreRaw:$score,progress:$seen){id}}'''

HAVE = 'query($id:Int){Media(id:$id){mediaListEntry{status progress}}}'


class SignIn(Exception):
    """The service no longer accepts the saved access."""


def call(url, data=None, token='', method=None, form=False):
    head = {'User-Agent': 'Lantern-Kodi/1.0', 'Accept': 'application/json'}
    if token:
        head['Authorization'] = 'Bearer ' + token
    if data is not None:
        head['Content-Type'] = 'application/x-www-form-urlencoded' if form else 'application/json'
        data = (urllib.parse.urlencode(data) if form else json.dumps(data)).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, head, method=method), timeout=25) as r:
            return json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        text = e.read(2000).decode('utf-8', 'replace') if e.fp else ''
        if e.code == 401 or e.code == 400 and 'nvalid token' in text:
            raise SignIn()
        raise


def new_secret():
    """(secret, fingerprint). Only the fingerprint leaves this device before the last step."""
    secret = secrets.token_urlsafe(32)
    return secret, base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()).decode().rstrip('=')


def available(helper):
    """Which services the helper site can sign in to."""
    try:
        got = call(helper + '/api/login') if helper else {}
        return [s for s in ('anilist', 'mal') if got.get(s) is True]
    except (OSError, ValueError, SignIn, AttributeError):
        return []


class Accounts:
    lock = threading.RLock()

    def __init__(self, folder, helper=''):
        self.path, self.helper = os.path.join(folder, 'accounts.json'), helper
        self.load()

    def load(self):
        try:
            self.d = api_mod.read_json(self.path)
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault('signed', {})
        self.d.setdefault('waiting', [])

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        api_mod.write_json(self.path, self.d)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def names(self):
        return {s: x['name'] for s, x in self.d['signed'].items()}

    def finish(self, signed, secret):
        """Swaps what the phone brought back for access. Returns (service, account name)."""
        got = call(self.helper + '/api/token', {'signed': signed, 'secret': secret})
        service, token = got['service'], got['access']
        if service == 'mal':
            name = call(MAL + 'users/@me?fields=name', token=token)['name']
        else:
            name = call(api_mod.URL, {'query': '{Viewer{name}}'}, token)['data']['Viewer']['name']
        with self.lock:
            self.load()
            self.d['signed'][service] = {'name': name, 'access': token, 'refresh': got.get('refresh') or '',
                                         'until': time.time() + got['expires'] if got.get('expires') else 0}
            self.save()
        return service, name

    def sign_out(self, service):
        with self.lock:
            self.load()
            self.d['signed'].pop(service, None)
            self.d['waiting'] = [w for w in self.d['waiting'] if w['service'] != service]
            self.save()

    def renew(self, service):
        with self.lock:
            x = self.d['signed'][service]
            if service != 'mal' or not x.get('refresh') or not self.helper:
                raise SignIn()
            got = call(self.helper + '/api/token', {'service': 'mal', 'refresh': x['refresh']})
            x.update(access=got['access'], refresh=got.get('refresh') or x['refresh'], until=time.time() + got['expires'] if got.get('expires') else 0)
            self.save()

    def use(self, service, fn):
        """Runs fn(access), renewing the access first or once more if the service asks."""
        with self.lock:
            until = self.d['signed'][service].get('until')
            fresh = bool(until) and until - time.time() < 300
            if fresh:
                self.renew(service)
            try:
                return fn(self.d['signed'][service]['access'])
            except SignIn:
                if fresh:
                    raise
                self.renew(service)
                return fn(self.d['signed'][service]['access'])

    # ----- marking as watched -----
    def report(self, m, score):
        """Queues a watched title for every signed-in account. score: 0 to 100, 0 for no rating."""
        with self.lock:
            self.load()
            finished = m.get('status') in ('FINISHED', None)
            if finished:
                seen = m.get('episodes') or 0
            else:       # still airing: everything out so far
                seen = max(0, ((m.get('nextAiringEpisode') or {}).get('episode') or 1) - 1)
            for service in self.d['signed']:
                mid = m['id'] if service == 'anilist' else m.get('idMal')
                if mid:
                    self.d['waiting'] = [w for w in self.d['waiting'] if (w['service'], w['id']) != (service, mid)]
                    self.d['waiting'].append({'service': service, 'id': int(mid), 'done': finished, 'score': int(score or 0), 'seen': int(seen)})
            self.save()

    def report_episode(self, m, seen, done):
        """Queues the number of episodes seen. It only ever moves a list forward."""
        with self.lock:
            self.load()
            for service in self.d['signed']:
                mid = m['id'] if service == 'anilist' else m.get('idMal')
                same = [w for w in self.d['waiting'] if (w['service'], w['id']) == (service, mid)]
                if mid and not any(w['done'] or w['seen'] >= seen for w in same):
                    self.d['waiting'] = [w for w in self.d['waiting'] if w not in same]
                    self.d['waiting'].append({'service': service, 'id': int(mid), 'done': bool(done), 'score': 0, 'seen': int(seen), 'careful': True})
            self.save()

    def catch_up(self, service, watched, eps):
        """Queues what was watched before signing in. Lists only move forward, and titles already finished there stay as they are.
        watched: {id: {media, score}} marked in Lantern. eps: {id: {media, seen}} episodes seen."""
        with self.lock:
            self.load()
            have = {(w['service'], w['id']) for w in self.d['waiting']}
            for i, x in list(watched.items()) + [(i, r) for i, r in eps.items() if i not in watched and r.get('seen')]:
                m = x.get('media') or {}
                mid = m.get('id') if service == 'anilist' else m.get('idMal')
                if not mid or (service, mid) in have or smart.is_adult(m):
                    continue
                airing, all_ = m.get('status') not in ('FINISHED', None), m.get('episodes') or (1 if m.get('format') == 'MOVIE' else 0)
                seen = x['seen'] if i not in watched else max(0, ((m.get('nextAiringEpisode') or {}).get('episode') or 1) - 1) if airing else all_
                self.d['waiting'].append({'service': service, 'id': int(mid), 'done': not airing and (i in watched or bool(all_) and seen >= all_), 'score': int(x.get('score') or 0) if i in watched else 0,
                                          'seen': int(seen), 'careful': True, 'late': True})
            self.save()

    def send_late(self, pause=2):
        """Sends those a few at a time, for a thread of its own."""
        while True:
            self.load()
            before = sum(1 for w in self.d['waiting'] if w.get('late'))
            if not before:
                return
            self.flush()
            if sum(1 for w in self.d['waiting'] if w.get('late')) >= before:
                return      # not getting through: they go along with the next round
            time.sleep(pause)

    def flush(self, late=10):
        """Sends what is waiting, and at most this many of what was watched before signing in. Returns (services updated, problems). What could not be sent waits for next time."""
        with self.lock:
            self.load()
            sent, problems, left = [], [], []
            for w in self.d['waiting']:
                s = w['service']
                late -= bool(w.get('late'))
                if s in problems or w.get('late') and late < 0:
                    left.append(w)
                    continue
                try:
                    if s in self.d['signed']:
                        self.use(s, lambda token: self.send(w, token))
                        self.d['signed'][s].pop('ended', None)
                        if s not in sent:
                            sent.append(s)
                except SignIn:
                    problems.append(s)
                    left.append(w)
                    self.d['signed'][s]['ended'] = True
                except urllib.error.HTTPError as e:
                    if e.code == 429 or e.code >= 500:
                        problems.append(s)
                        left.append(w)      # busy, not refused
                    else:
                        problems.append(s)
                except (OSError, ValueError, KeyError):
                    problems.append(s)
                    left.append(w)
            if self.d['waiting'] or left:
                self.d['waiting'] = left[-500:]
                self.save()
            return sent, problems

    def ended(self, service):
        return bool(self.d['signed'].get(service, {}).get('ended'))

    @staticmethod
    def ahead(w, token):
        """Whether the list already has this many episodes, or the whole title."""
        if w['service'] == 'anilist':
            got = call(api_mod.URL, {'query': HAVE, 'variables': {'id': w['id']}}, token)
            if got.get('errors') and not got.get('data'):
                raise ValueError('AniList said no')
            have = got['data']['Media'].get('mediaListEntry') or {}
        else:
            have = call(MAL + 'anime/%d?fields=my_list_status' % w['id'], token=token).get('my_list_status') or {}
        if have.get('status') in ('COMPLETED', 'REPEATING', 'completed') or have.get('is_rewatching'):
            return True
        if w.get('late') and w['done']:
            return False
        return (have.get('progress') or have.get('num_episodes_watched') or 0) >= w['seen']

    @staticmethod
    def send(w, token):
        if w.get('careful') and Accounts.ahead(w, token):
            return
        if w['service'] == 'anilist':
            v = {'id': w['id'], 'status': 'COMPLETED' if w['done'] else 'CURRENT'}
            if w['score']:
                v['score'] = w['score']
            if w['seen']:
                v['seen'] = w['seen']
            got = call(api_mod.URL, {'query': SAVE, 'variables': v}, token)
            if got.get('errors'):
                raise ValueError('AniList said no')
        else:
            v = {'status': 'completed' if w['done'] else 'watching'}
            if w['score']:
                v['score'] = max(1, min(10, int(w['score'] / 10.0 + .5)))
            if w['seen']:
                v['num_watched_episodes'] = w['seen']
            call(MAL + 'anime/%d/my_list_status' % w['id'], v, token, 'PATCH', form=True)


def lan_link(helper, service, print_, back):
    return helper + '/api/login?' + urllib.parse.urlencode({'service': service, 'print': print_, 'back': back})


def looks_sealed(text):
    return bool(re.match(r'^(?:mal|anilist)\.[A-Za-z0-9_-]{40,12000}$', text or ''))
