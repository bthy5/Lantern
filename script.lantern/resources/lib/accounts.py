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

HAVE = 'query($ids:[Int]){Page(perPage:50){media(id_in:$ids){id mediaListEntry{status progress score(format:POINT_100)}}}}'
STATUS = {'done': ('COMPLETED', 'completed'), 'now': ('CURRENT', 'watching'), 'paused': ('PAUSED', 'on_hold'), 'dropped': ('DROPPED', 'dropped'), 'planned': ('PLANNING', 'plan_to_watch')}
SAYS = dict({w: k for k, both in STATUS.items() for w in both}, REPEATING='done')
NONE = {'status': None, 'progress': 0, 'score': 0, 'again': False}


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
    lock, busy = threading.RLock(), threading.Lock()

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

    def queue(self, changes):
        """Adds changes from match.py, in place of older ones for the same titles."""
        with self.lock:
            self.load()
            new = {(c['service'], c['id']) for c in changes}
            self.d['waiting'] = [w for w in self.d['waiting'] if not w.get('late') or (w['service'], w['id']) not in new] + list(changes)
            self.save()

    def plan_to_watch(self, m):
        """Queues a title from My list. One that is on a list already stays as it is there."""
        with self.lock:
            self.load()
            for service in self.d['signed']:
                mid = m['id'] if service == 'anilist' else m.get('idMal')
                if mid and not smart.is_adult(m) and not any((w['service'], w['id']) == (service, mid) for w in self.d['waiting']):
                    self.d['waiting'].append({'service': service, 'id': int(mid), 'as': 'planned', 'done': False, 'score': 0, 'seen': 0, 'careful': True})
            self.save()

    def drop(self, m, seen):
        """Queues a title the person has said is not for them."""
        with self.lock:
            self.load()
            for service in self.d['signed']:
                mid = m['id'] if service == 'anilist' else m.get('idMal')
                if mid and not smart.is_adult(m):
                    self.d['waiting'] = [w for w in self.d['waiting'] if (w['service'], w['id']) != (service, mid)]
                    self.d['waiting'].append({'service': service, 'id': int(mid), 'as': 'dropped', 'done': False, 'score': 0, 'seen': int(seen or 0), 'careful': True, 'sure': True})
            self.save()

    def stop_matching(self):
        """Leaves out what match.py queued and has not been sent yet."""
        with self.lock:
            self.load()
            self.d['waiting'] = [w for w in self.d['waiting'] if not (w.get('late') and w.get('as'))]
            self.save()

    def late(self):
        return sum(1 for w in self.d['waiting'] if w.get('late') and w['service'] in self.d['signed'] and not self.ended(w['service']))

    def send_late(self, pause=3, patience=65):
        """Sends those a few at a time, for a thread of its own. One at a time does this."""
        if not self.busy.acquire(False):
            return
        try:
            stuck = 0
            while True:
                self.load()
                before = self.late()
                if not before:
                    return
                self.flush(late=True)
                stuck = stuck + 1 if self.late() >= before else 0
                if stuck > 4:
                    return      # not getting through: they go along with a later round
                time.sleep(patience if stuck else pause)
        finally:
            self.busy.release()

    def flush_late(self):
        """A handful for each service. What the service refuses is dropped, what did not get through waits."""
        for s in [s for s in self.d['signed'] if not self.ended(s) and any(w.get('late') and w['service'] == s for w in self.d['waiting'])]:
            for some in ([[w for w in self.d['waiting'] if w.get('late') and w['service'] == s][:20]] if s == 'anilist' else [[w] for w in self.d['waiting'] if w.get('late') and w['service'] == s][:6]):
                try:
                    self.use(s, lambda token: self.send_many(some, token) if s == 'anilist' else self.send(some[0], token))
                    self.d['signed'][s].pop('ended', None)
                except SignIn:
                    self.d['signed'][s]['ended'] = True
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 429 or e.code >= 500:
                        break
                except (OSError, ValueError, KeyError, TypeError):
                    break
                self.d['waiting'] = [w for w in self.d['waiting'] if w not in some]
        self.save()

    def flush(self, late=False):
        """Sends what is waiting. late: instead a few of the many that can take their time. Returns (services updated, problems). What could not be sent waits for next time."""
        with self.lock:
            self.load()
            if late:
                return self.flush_late()
            sent, problems, left = [], [], []
            for w in self.d['waiting']:
                s = w['service']
                if s in problems or w.get('late'):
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
                self.d['waiting'] = left[-5000:]
                self.save()
            return sent, problems

    def ended(self, service):
        return bool(self.d['signed'].get(service, {}).get('ended'))

    @staticmethod
    def have(service, ids, token):
        """{id: {status, progress, score, again}} for titles as they are on the list right now."""
        if service == 'anilist':
            got = call(api_mod.URL, {'query': HAVE, 'variables': {'ids': ids}}, token)
            if not got.get('data'):
                raise ValueError('AniList said no')
            on = {m['id']: m.get('mediaListEntry') or {} for m in got['data']['Page']['media']}
            return {i: {'status': SAYS.get(x.get('status')), 'progress': x.get('progress') or 0, 'score': x.get('score') or 0, 'again': x.get('status') == 'REPEATING'} for i, x in on.items()}
        out = {}
        for i in ids:
            x = call(MAL + 'anime/%d?fields=my_list_status' % i, token=token).get('my_list_status') or {}
            out[i] = {'status': SAYS.get(x.get('status')), 'progress': x.get('num_episodes_watched') or 0, 'score': x.get('score') or 0, 'again': bool(x.get('is_rewatching'))}
        return out

    @staticmethod
    def ahead(w, have):
        """Whether the list needs nothing: it only ever fills gaps and moves forward."""
        now, as_ = have['status'], w.get('as')
        if as_ == 'score':
            return now != 'done' or bool(have['score'])
        if as_ == 'planned':
            return bool(now)
        if as_ in ('paused', 'dropped'):
            return now in ('done', 'dropped') if w.get('sure') else now not in (None, 'planned')       # sure: the person said so themselves
        if now == 'done' or have['again']:
            return True
        if now in (None, 'planned') and as_ or w.get('late') and w['done']:
            return False
        return have['progress'] >= w['seen']

    @staticmethod
    def values(w):
        """What to send. MyAnimeList rates from 1 to 10, AniList from 1 to 100."""
        anilist, as_ = w['service'] == 'anilist', w.get('as') or ('done' if w['done'] else 'now')
        v = {} if as_ == 'score' else {'status': STATUS[as_][0 if anilist else 1]}
        if w['score']:
            v['score'] = w['score'] if anilist else max(1, min(10, int(w['score'] / 10.0 + .5)))
        if w['seen'] and as_ not in ('score', 'planned'):
            v['seen' if anilist else 'num_watched_episodes'] = w['seen']
        return v

    @classmethod
    def send(cls, w, token):
        if w.get('careful'):
            have = cls.have(w['service'], [w['id']], token).get(w['id']) or NONE
            if cls.ahead(w, have):
                return
            w = dict(w, score=0) if w.get('late') and have['score'] else w         # their own rating there stays
            w = dict(w, seen=0) if have['progress'] >= w['seen'] and w.get('sure') else w       # and so do the episodes they have there
        v = cls.values(w)
        if w['service'] == 'anilist':
            got = call(api_mod.URL, {'query': SAVE, 'variables': dict(v, id=w['id'])}, token)
            if got.get('errors'):
                raise ValueError('AniList said no')
        else:
            call(MAL + 'anime/%d/my_list_status' % w['id'], v, token, 'PATCH', form=True)

    @classmethod
    def send_many(cls, some, token):
        """Up to 20 titles for AniList in two requests."""
        have, parts = cls.have('anilist', [w['id'] for w in some], token), []
        for n, w in enumerate(some):
            if w['id'] not in have or cls.ahead(w, have[w['id']]):
                continue
            v = cls.values(dict(w, score=0) if have[w['id']]['score'] else w)
            bits = ['mediaId:%d' % w['id']] + (['status:' + v['status']] if 'status' in v else []) + (['scoreRaw:%d' % v['score']] if 'score' in v else []) + (['progress:%d' % v['seen']] if 'seen' in v else [])
            when = re.match(r'(\d{4})-(\d\d)$', w.get('when') or '')
            if when:
                bits.append('completedAt:{year:%d,month:%d}' % (int(when.group(1)), int(when.group(2))))
            parts.append('m%d:SaveMediaListEntry(%s){id}' % (n, ','.join(bits)))
        if parts and not call(api_mod.URL, {'query': 'mutation{%s}' % ' '.join(parts)}, token).get('data'):
            raise ValueError('AniList said no')


def lan_link(helper, service, print_, back):
    return helper + '/api/login?' + urllib.parse.urlencode({'service': service, 'print': print_, 'back': back})


def looks_sealed(text):
    return bool(re.match(r'^(?:mal|anilist)\.[A-Za-z0-9_-]{40,12000}$', text or ''))
