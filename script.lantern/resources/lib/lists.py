"""What the person has watched, from their public lists and from Lantern itself, and what to watch next.

Only account names are used. No passwords are asked for or stored, and nothing is written to the accounts.
No Kodi imports."""
import calendar
import gzip
import io
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
import xml.etree.ElementTree as ET

from . import api as api_mod
from . import smart

DONE, NOW, PAUSED, DROPPED, PLANNED = 'done', 'now', 'paused', 'dropped', 'planned'
RANK = {DONE: 5, NOW: 4, PAUSED: 3, DROPPED: 2, PLANNED: 1}
FRESH = 3600
KITSU = 'https://kitsu.app/api/edge/'
MAL = 'https://api.myanimelist.net/v2/'

HELPER = 'https://raw.githubusercontent.com/bthy5/Lantern/main/helper-address.txt'


def helper_address(folder, now=None):
    """Address of the site that reads MyAnimeList lists by name, or an empty string. Asked for once a day."""
    now, path, old = now or time.time(), os.path.join(folder, 'helper.json'), {}
    try:
        old = api_mod.read_json(path)
        if 0 <= now - old['at'] < (86400 if old['url'] else 600):
            return old['url']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        with urllib.request.urlopen(urllib.request.Request(HELPER, headers={'User-Agent': 'Lantern-Kodi/1.0'}), timeout=5) as r:
            text = r.read(500).decode('utf-8', 'replace').strip()
    except (OSError, ValueError):
        return old.get('url', '')
    m = re.match(r'(https://[A-Za-z0-9.-]+)(?:/|$)', text)
    url = m.group(1) if m else ''
    api_mod.write_json(path, {'url': url, 'at': now})
    return url


def get_json(url, headers=None):
    req = urllib.request.Request(url, headers=dict({'User-Agent': 'Lantern-Kodi/1.0'}, **(headers or {})))
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode('utf-8'))


def pages(url, base, headers, following, limit=60):
    """Every page of a list. Only follows links that stay on the same service."""
    while url and limit:
        page = get_json(url, headers)
        yield page
        url, limit = following(page), limit - 1
        if url and not url.startswith(base):
            return


def entry(status, score=0, progress=0, when='', at=0):
    """when: the month it was finished, as '2026-03', if the service says. at: when the person last changed it."""
    e = {'status': status, 'score': int(score or 0), 'progress': int(progress or 0)}
    if re.match(r'(19|20)\d\d-(0[1-9]|1[0-2])', when or ''):
        e['when'] = when[:7]
    if at:
        e['at'] = int(at)
    return e


def moment(text):
    """'2026-03-04T05:06:07+00:00' as a time, or 0."""
    m = re.match(r'(\d{4})-(\d\d)-(\d\d)', text or '')
    return calendar.timegm((int(m.group(1)), int(m.group(2)), int(m.group(3)), 0, 0, 0)) if m else 0


LEFT = 90 * 86400


def left_behind(m, e, now=None):
    """Whether they tried a few episodes of something that is all there, and have not come back to it in months."""
    return e['status'] == NOW and m.get('status') == 'FINISHED' and 0 < e['progress'] <= 3 and (m.get('episodes') or 0) - e['progress'] >= 4 and 0 < e.get('at', 0) < (now or time.time()) - LEFT


def series(m):
    return {smart.split_season(smart.norm(n))[0] for n in smart.names(m)} - {''}


def dropped(history):
    """What the shows they gave up on are called, without the season."""
    return set().union(*(series(m) for m, e in history if e['status'] == DROPPED))


class NotForMe:
    """Titles the person does not want to see suggested."""

    def __init__(self, folder):
        self.path = os.path.join(folder, 'notforme.json')
        try:
            self.d = api_mod.read_json(self.path)
        except (OSError, ValueError):
            self.d = {}

    def toggle(self, m):
        """True if it is not for them from now on."""
        k = str(m['id'])
        if k in self.d:
            del self.d[k]
        else:
            self.d[k] = {'media': trim(m), 'at': time.time()}
        api_mod.write_json(self.path, self.d)
        return k in self.d


# ----- each reader returns {(kind of id, id): entry} and any title details that came along -----
def read_anilist(api, name, key=''):
    names = {'COMPLETED': DONE, 'REPEATING': DONE, 'CURRENT': NOW, 'PAUSED': PAUSED, 'DROPPED': DROPPED, 'PLANNING': PLANNED}
    out, cards = {}, {}
    for e in api.anilist_all(name, key):
        m, at = e['media'], e.get('completedAt') or {}
        if not m.get('isAdult') and e.get('status') in names:
            out['anilist', m['id']] = entry(names[e['status']], e.get('score'), e.get('progress'), '%s-%02d' % (at['year'], at['month']) if at.get('year') and at.get('month') else '', e.get('updatedAt'))
            cards[m['id']] = m
    return out, cards


def read_mal(api, name, key=''):
    """key: the person's own client ID, or the address of Lantern's helper site, which has one,
    or 'Bearer ...' when signed in, which also reads private lists."""
    if not key:
        raise api_mod.ApiError('reading it by name is not available right now. Choose Connect accounts to send your list as a file instead.')
    names = {'completed': DONE, 'watching': NOW, 'on_hold': PAUSED, 'dropped': DROPPED, 'plan_to_watch': PLANNED}
    if key.startswith('https://'):
        got = get_json(key + '/api/mal?' + urllib.parse.urlencode({'user': name, 'dates': 1}), {'Authorization': 'none'})       # Vercel never caches the answer to a request with this header
        return {('mal', int(x[0])): entry(names[x[1]], x[2] * 10, x[3], x[4] if len(x) > 4 else '') for x in got['entries'] if x[1] in names}, {}
    signed = key.startswith('Bearer ')
    url = MAL + 'users/%s/animelist?fields=list_status&limit=500' % ('@me' if signed else urllib.parse.quote(name, safe=''))
    out = {}
    for page in pages(url, MAL, {'Authorization': key} if signed else {'X-MAL-CLIENT-ID': key}, lambda p: (p.get('paging') or {}).get('next')):
        for x in page.get('data') or []:
            s = x.get('list_status') or {}
            if s.get('status') in names:
                out['mal', x['node']['id']] = entry(names[s['status']], (s.get('score') or 0) * 10, s.get('num_episodes_watched') or s.get('num_watched_episodes'), s.get('finish_date'), moment(s.get('updated_at')))
    return out, {}


def read_kitsu(api, name, key=''):
    names = {'completed': DONE, 'current': NOW, 'on_hold': PAUSED, 'dropped': DROPPED, 'planned': PLANNED}
    head = {'Accept': 'application/vnd.api+json'}
    user = None
    for field in ('slug', 'name'):
        found = get_json(KITSU + 'users?' + urllib.parse.urlencode({'filter[%s]' % field: name}), head).get('data')
        if found:
            user = found[0]['id']
            break
    if not user:
        raise api_mod.ApiError('no account called %s.' % name)
    url = KITSU + 'library-entries?' + urllib.parse.urlencode({
        'filter[userId]': user, 'filter[kind]': 'anime', 'include': 'anime,anime.mappings', 'page[limit]': 100})
    out = {}
    for page in pages(url, KITSU, head, lambda p: ((p.get('links') or {}).get('next') or '').replace('https://kitsu.io/', 'https://kitsu.app/')):     # its old address
        more = {(x['type'], x['id']): x for x in page.get('included') or []}
        for x in page.get('data') or []:
            a = x['attributes']
            show = ((x.get('relationships') or {}).get('anime') or {}).get('data')
            if a.get('status') not in names or not show:
                continue
            links = ((more.get(('anime', show['id'])) or {}).get('relationships') or {}).get('mappings') or {}
            ids = {}
            for ref in links.get('data') or []:
                m = (more.get(('mappings', ref['id'])) or {}).get('attributes') or {}
                if str(m.get('externalId', '')).isdigit():
                    ids[m.get('externalSite')] = int(m['externalId'])
            key = ('anilist', ids['anilist/anime']) if 'anilist/anime' in ids else \
                ('mal', ids['myanimelist/anime']) if 'myanimelist/anime' in ids else None
            if key:
                out[key] = entry(names[a['status']], (a.get('ratingTwenty') or 0) * 5, a.get('progress'), a.get('finishedAt'), moment(a.get('progressedAt') or a.get('updatedAt')))
    return out, {}


def parse_mal_export(data):
    """The file MyAnimeList makes under Export, as downloaded (.xml.gz) or unpacked. Returns {id: entry}."""
    names = {'completed': DONE, 'watching': NOW, 'on-hold': PAUSED, 'dropped': DROPPED, 'plan to watch': PLANNED}
    try:
        if data[:2] == b'\x1f\x8b':
            data = gzip.GzipFile(fileobj=io.BytesIO(data)).read(60000001)
        if len(data) > 60000000 or b'<!ENTITY' in data or b'<!DOCTYPE' in data:
            raise ValueError
        root = ET.fromstring(data)
    except (OSError, EOFError, ValueError, ET.ParseError, zlib.error):
        raise ValueError('That is not a MyAnimeList export file.')
    whole = lambda x, k: int(x.findtext(k) or 0) if (x.findtext(k) or '').strip().isdigit() else 0
    out = {}
    for x in root.findall('anime'):
        status = names.get((x.findtext('my_status') or '').strip().lower())
        if status and whole(x, 'series_animedb_id'):
            out[whole(x, 'series_animedb_id')] = entry(status, whole(x, 'my_score') * 10, whole(x, 'my_watched_episodes'), x.findtext('my_finish_date'))
    if not out:
        raise ValueError('There is no anime list in that file. Choose Anime List when you export.')
    return out


def read_mal_file(api, name, key=''):
    return {('mal', int(i)): e for i, e in api_mod.read_json(key).items()}, {}


SERVICES = {'malfile': ('MyAnimeList file', read_mal_file), 'anilist': ('AniList', read_anilist), 'mal': ('MyAnimeList', read_mal), 'kitsu': ('Kitsu', read_kitsu)}


def merge(a, b):
    """The same title on two lists: keep the furthest status and progress, and a score if either has one."""
    if not a or not b:
        return a or b
    best = a if RANK[a['status']] >= RANK[b['status']] else b
    when, at = a.get('when') or b.get('when'), max(a.get('at', 0), b.get('at', 0))
    return dict({'status': best['status'], 'score': a['score'] or b['score'], 'progress': max(a['progress'], b['progress'])}, **dict({'when': when} if when else {}, **({'at': at} if at else {})))


class History:
    """Watch history on disk: entries per service by AniList id, and details of those titles."""

    def __init__(self, folder, api):
        self.path, self.api, self.folder = os.path.join(folder, 'history.json'), api, folder
        try:
            self.d = api_mod.read_json(self.path)
        except (OSError, ValueError):
            self.d = {}
        self.d.setdefault('lists', {})
        self.d.setdefault('cards', {})
        self.problems = []

    def refresh(self, accounts, now=None):
        """accounts: {service: (name, key)}. A service that can't be read keeps what it had."""
        now, self.problems, changed = now or time.time(), [], False
        for service in list(self.d['lists']):
            if not accounts.get(service, ('',))[0]:
                del self.d['lists'][service]
                changed = True
        for service, (name, key) in accounts.items():
            if not name:
                continue
            label, read = SERVICES[service]
            old = self.d['lists'].get(service) or {}
            if old.get('name') == name and 0 <= now - old.get('at', 0) < FRESH:
                continue
            try:
                found, cards = read(self.api, name, key)
                self.d['cards'].update({str(i): trim(m) for i, m in cards.items()})
                ids = self.resolve([k for k in found])
                self.d['lists'][service] = {'name': name, 'at': now, 'entries': {str(ids[k]): e for k, e in found.items() if k in ids}}
                changed = True
            except (OSError, ValueError, KeyError, TypeError, api_mod.ApiError) as e:
                if old and old.get('name') != name:
                    del self.d['lists'][service]
                    changed = True
                self.problems.append('%s: %s' % (label, explain(e, name)))
        if changed:
            keep = {i for l in self.d['lists'].values() for i in l['entries']}
            self.d['cards'] = {i: m for i, m in self.d['cards'].items() if i in keep}
            api_mod.write_json(self.path, self.d)

    def resolve(self, keys):
        """Service ids to AniList ids, loading details for titles not seen before."""
        cards = self.d['cards']
        by_mal = {m.get('idMal'): int(i) for i, m in cards.items() if m.get('idMal')}
        for kind, arg in (('anilist', 'id_in'), ('mal', 'idMal_in')):
            need = sorted(i for k, i in keys if k == kind and (str(i) not in cards if kind == 'anilist' else i not in by_mal))
            for n in range(0, len(need), 50):
                for m in self.api.page(ttl=86400, **{arg: need[n:n + 50]})[0]:
                    cards[str(m['id'])] = trim(m)
                    if m.get('idMal'):
                        by_mal[m['idMal']] = m['id']
        return {(k, i): i if k == 'anilist' else by_mal[i] for k, i in keys if (str(i) in cards if k == 'anilist' else i in by_mal)}

    def all(self, marked=None, eps=None):
        """[(media, entry)], newest marks first. marked: titles marked as watched inside Lantern.
        eps: episodes Lantern saw being played."""
        out, cards = {}, dict(self.d['cards'])
        for l in self.d['lists'].values():
            for i, e in l['entries'].items():
                out[i] = merge(out.get(i), e)
        for i, r in sorted((eps or {}).items(), key=lambda x: x[1].get('at') or 0):
            m = r.get('media')
            if not m or not r.get('seen') and not r.get('part') and not (i in out and r.get('said')):
                continue
            cards.setdefault(i, m)
            whole = m.get('episodes') or (1 if m.get('format') == 'MOVIE' else 0)
            mine_ = entry(DONE if whole and r['seen'] >= whole else NOW, 0, r['seen'], time.strftime('%Y-%m', time.localtime(r['at'])) if whole and r['seen'] >= whole and not r.get('said') else '', r.get('at') or 0)
            old = out.pop(i, None)
            if r.get('said') and old and old['status'] != DONE:      # the number the person gave counts
                old = dict(old, progress=0)
            out = dict([(i, merge(mine_, old))] + list(out.items()))       # the last one played first
        mine = {}
        for i, x in reversed(list((marked or {}).items())):
            cards[i] = x['media']
            at = x.get('at')
            e = merge(entry(DONE, x.get('score'), 0, time.strftime('%Y-%m', time.localtime(at)) if at else ''), out.pop(i, None))
            mine[i] = dict(e, score=x.get('score') or e['score'])       # a rating given here wins
        mine.update(out)
        for i, x in NotForMe(self.folder).d.items():
            cards.setdefault(i, x['media'])
            if (marked or {}).get(i) or ((eps or {}).get(i) or {}).get('at', 0) > x['at']:
                continue        # they changed their mind
            mine[i] = dict(mine.get(i) or entry(DROPPED), status=DROPPED)
        return [(cards[i], dict(e, left=True) if left_behind(cards[i], e) else e) for i, e in mine.items() if i in cards]


def trim(m):
    return {k: v for k, v in m.items() if k not in ('relations', 'recommendations', 'externalLinks', 'why')}


def explain(e, name):
    code = getattr(e, 'code', None)
    if code == 404 or '404' in str(e):
        return 'no public list found for %s.' % name
    if code in (400, 401, 403) or '403' in str(e):
        return 'the list is private. Make it public, or send it as a file from Connect accounts.'
    if code == 429:
        return 'busy. Try again in a few minutes.'
    return str(e) if isinstance(e, api_mod.ApiError) else "can't be read right now."


# ---------- recommendations ----------
STATUS_WEIGHT = {DONE: 1.0, NOW: .8, PAUSED: .2, DROPPED: -.7}


def liking(e, usual=70):
    """How much a watched title says about taste, from about -1.5 to 2. Scores count against the person's own average."""
    if e['status'] == PLANNED:
        return 0
    w = -.25 if e.get('left') else STATUS_WEIGHT[e['status']]
    if e['score']:
        w = (.8 if w > 0 else w) + max(-1.5, min(1.2, (e['score'] - usual) / 20.0))
    return w


def features(m):
    f = {('g', g): 1.0 for g in m.get('genres') or []}
    f.update({('t', t['name']): t['rank'] / 100.0 for t in m.get('tags') or [] if (t.get('rank') or 0) >= 40})
    return f


def rating(m):
    """Viewers' average score from 0 to 1. Few viewers pull it towards an ordinary 68."""
    pop = float(m.get('popularity') or 0)
    score = ((m.get('averageScore') or 60) * pop + 68 * 4000) / (pop + 4000)
    return max(0.0, min(1.0, (score - 50) / 40))


def liked(history, limit=8):
    """The titles that best stand for this person's taste."""
    scores = [e['score'] for _, e in history if e['score']]
    usual = sum(scores) / float(len(scores)) if len(scores) > 4 else 70
    weighed = [(liking(e, usual), n, m) for n, (m, e) in enumerate(history)]
    weighed = sorted((x for x in weighed if x[0] > 0), key=lambda x: (-x[0], x[1]))
    return [m for _, _, m in weighed[:limit]]


def recommend(history, pool, suggested=None, limit=100):
    """Half taste, a bit under half viewers' ratings, and a little for what fans of the same shows suggest.

    history: [(media, entry)]. pool: titles to choose from. suggested: {media id: how often fans suggest it}.
    Returns [(media, match percent)], each media with a 'why'."""
    suggested = suggested or {}
    scores = [e['score'] for _, e in history if e['score']]
    usual = sum(scores) / float(len(scores)) if len(scores) > 4 else 70
    seen = {m['id'] for m, _ in history}
    roots = {smart.split_season(smart.norm(n))[0] for m, _ in history for n in ((m.get('title') or {}).get('english'), (m.get('title') or {}).get('romaji')) if n}
    roots = {r for r in roots if len(r) > 4}
    pool = {m['id']: m for m in pool}

    count = {}      # things nearly every title has say little about taste
    for m in pool.values():
        for k in features(m):
            count[k] = count.get(k, 0) + 1
    rare = lambda k: math.log(1 + (len(pool) + 1.0) / (count.get(k, 0) + 1))

    def vector(m):
        v = {k: x * rare(k) for k, x in features(m).items()}
        size = math.sqrt(sum(x * x for x in v.values())) or 1
        return {k: x / size for k, x in v.items()}
    taste, fans = {}, []
    for m, e in history:
        w = liking(e, usual)
        if w:
            v = vector(m)
            for k, x in v.items():
                taste[k] = taste.get(k, 0) + w * x
            if w > .7:
                fans.append((w, m, v))
    if not any(x > 0 for x in taste.values()):
        return []

    def same_series(m):
        for n in ((m.get('title') or {}).get('english'), (m.get('title') or {}).get('romaji')):
            base, season = smart.split_season(smart.norm(n))
            if (season or 1) > 1 or base in roots or any(base.startswith(r + ' ') for r in roots):
                return True
        return False
    rows = []
    for m in pool.values():
        if m['id'] in seen or smart.is_adult(m) or m.get('status') == 'NOT_YET_RELEASED' or m.get('format') == 'MUSIC' or same_series(m):
            continue
        v = vector(m)
        fit = sum(x * taste.get(k, 0) for k, x in v.items())
        if fit > 0:
            rows.append((fit, m, v))
    if not rows:
        return []
    top = max(r[0] for r in rows)
    most = float(max(suggested.values())) if suggested else 1.0
    out = []
    for fit, m, v in rows:
        score = .5 * fit / top + .4 * rating(m) + .1 * suggested.get(m['id'], 0) / most
        out.append((score, m, v))
    out.sort(key=lambda x: -x[0])
    # The number compares the picks with each other: the best one gets 98%
    out = out[:limit]
    high, low = (out[0][0], out[-1][0]) if out else (0, 0)
    done = []
    for score, m, v in out:
        near = sorted(fans, key=lambda f: -f[0] ** .5 * sum(x * f[2].get(k, 0) for k, x in v.items()))[:2]
        why = ' and '.join(smart.names(f[1])[0] for f in near if smart.names(f[1]))
        done.append((dict(m, why='Because you watched %s.' % why if why else ''), int(round(60 + 38 * (score - low) / (high - low))) if high > low else 98))
    return done
