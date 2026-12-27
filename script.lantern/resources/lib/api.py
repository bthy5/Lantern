"""AniList metadata client with a disk cache. No Kodi imports."""
import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import catalog
from . import smart

URL = 'https://graphql.anilist.co'
KEEP = 300          # best known titles kept on the device. AniList does not allow collecting its data in bulk, so keep this small.
                    # They are the newest and best known. The many come from catalog.py
CARD = '''id idMal title{romaji english native} synonyms format status episodes duration seasonYear averageScore popularity
genres description(asHtml:false) coverImage{extraLarge large medium} bannerImage startDate{year month day}
nextAiringEpisode{airingAt episode} tags{name rank isMediaSpoiler}'''
TYPES = {'page': 'Int', 'sort': '[MediaSort]', 'search': 'String', 'status': 'MediaStatus', 'status_not': 'MediaStatus',
         'format_in': '[MediaFormat]', 'averageScore_greater': 'Int', 'genre_in': '[String]', 'tag_in': '[String]', 'startDate_greater': 'FuzzyDateInt',
         'startDate_lesser': 'FuzzyDateInt', 'episodes_greater': 'Int', 'episodes_lesser': 'Int', 'id_in': '[Int]', 'idMal_in': '[Int]',
         'season': 'MediaSeason', 'seasonYear': 'Int', 'minimumTagRank': 'Int', 'tag_not_in': '[String]'}


class ApiError(Exception):
    pass


class Api:
    def __init__(self, folder):
        self.folder = folder
        self.cache = os.path.join(folder, 'cache')
        os.makedirs(self.cache, exist_ok=True)
        self.lock = threading.Lock()
        self.catalog = catalog.Catalog(folder)

    def _post(self, query, variables, token=''):
        body = json.dumps({'query': query, 'variables': variables}).encode()
        req = urllib.request.Request(URL, body, {'Content-Type': 'application/json', 'Accept': 'application/json',
                                                 'User-Agent': 'Lantern-Kodi/1.0'})
        if token:
            req.add_header('Authorization', 'Bearer ' + token)
        for attempt in range(2):
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = json.loads(r.read().decode('utf-8'))
                if data.get('errors') and not data.get('data'):
                    raise ApiError(data['errors'][0].get('message', 'AniList returned an error'))
                return data['data']
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:
                    time.sleep(min(10, int(e.headers.get('Retry-After') or 5)))
                    continue
                raise ApiError('AniList is busy. Try again in a minute.' if e.code == 429 else 'AniList error %d' % e.code)
            except (OSError, ValueError) as e:
                raise ApiError("Can't reach AniList. Check your connection.") from e

    def gql(self, query, variables=None, ttl=3600):
        variables = variables or {}
        key = hashlib.sha1((query + json.dumps(variables, sort_keys=True)).encode()).hexdigest()
        path = os.path.join(self.cache, key + '.json')
        try:
            if time.time() - os.path.getmtime(path) < ttl:
                return read_json(path)
        except (OSError, ValueError):
            pass
        data = self._post(query, variables)
        write_json(path, data)
        return data

    def page(self, ttl=3600, adult=False, **args):
        """Returns (media list, has more)."""
        args = {k: v for k, v in args.items() if v is not None}
        args.setdefault('page', 1)
        if adult:
            args['tag_not_in'] = list(smart.NEVER)
        decl = ', '.join('$%s: %s' % (k, TYPES[k]) for k in args)
        use = ', '.join('%s: $%s' % (k, k) for k in args if k != 'page')
        q = 'query(%s){Page(page:$page, perPage:50){pageInfo{hasNextPage} media(type:ANIME, isAdult:%s, %s){%s}}}' % (decl, 'true' if adult else 'false', use, CARD)
        p = self.gql(q, args, ttl)['Page']
        return [m for m in p['media'] if not smart.barred(m)], p['pageInfo']['hasNextPage']

    def browse(self, page, cats=(), filters=None, sort='TRENDING_DESC', season=None, drop=(), only=None, ttl=3600):
        """One screenful of titles, without the ids in drop, and with only(title) true. Reads extra pages when that or mixed categories thin the results."""
        f = filters or {}
        a = {'sort': [sort], 'status': f.get('status'), 'format_in': list(f['type']) if f.get('type') else None}
        if f.get('score'):
            a['averageScore_greater'] = f['score'] - 1
        if not f.get('status') and not season:
            a['status_not'] = 'NOT_YET_RELEASED'
        if f.get('year'):
            a['startDate_greater'] = f['year'][0] * 10000
            a['startDate_lesser'] = (f['year'][1] + 1) * 10000
        if f.get('length'):
            a['episodes_greater'], a['episodes_lesser'] = f['length'][0] - 1, f['length'][1] + 1
        if season:
            a['season'], a['seasonYear'] = season
        adult = smart.ADULT in cats
        if cats:
            # ask AniList for the narrowest category, check the rest here
            lead = next((c for c in cats if all(k == smart.T for k, _ in smart.CAT[c][2])), cats[0])
            lead = smart.ADULT if adult else lead
            kinds = {k for k, _ in smart.CAT[lead][2]}
            if kinds == {smart.T}:
                a['tag_in'], a['minimumTagRank'] = [v for _, v in smart.CAT[lead][2]], smart.TAG_RANK
            else:
                a['genre_in'] = [v for k, v in smart.CAT[lead][2] if k == smart.G]
        got, more = [], True
        for _ in range(8 if only else 4):
            media, more = self.page(page=page, adult=adult, ttl=ttl, **a)
            got += [m for m in media if m['id'] not in drop and (not only or only(m)) and all(smart.in_category(m, c) for c in cats)]
            page += 1
            if len(got) >= 21 or not more:
                break
        return got, page, more

    def search(self, text):
        return self.page(search=text, sort=['SEARCH_MATCH'], ttl=86400)[0]

    def details(self, ids, ttl=86400):
        """These titles as AniList has them, in the same order. Adult ones are left out."""
        got, ids = {}, list(dict.fromkeys(ids))
        for n in range(0, len(ids), 50):
            got.update((m['id'], m) for m in self.page(ttl=ttl, id_in=sorted(ids[n:n + 50]))[0])
        return [got[i] for i in ids if i in got]

    def called(self, name):
        """Titles in the catalog that go by exactly this name, from smart.same_name."""
        ids = self.catalog.called_(name)
        try:
            return self.details(ids, 2 * 86400) if 0 < len(ids) < 9 else []
        except ApiError:
            return []

    def look_up(self, parsed):
        """What AniList has for something typed in search. parsed: from smart.parse."""
        words = (parsed['like'] or parsed['title']) + (' season %d' % parsed['season'] if parsed['season'] else '')
        out = self.search(words) if words.strip() else []
        found = self.catalog.find(parsed)
        if found:
            have = {m['id'] for m in out}
            out += self.details([i for i in found if i not in have])
        elif parsed['like']:
            if out:         # what its fans suggest, and more of its most telling category
                out += self.suggested_by_fans(out[:1])[0]
                cats = sorted((c for c, _, _ in smart.categories() if smart.in_category(out[0], c)), key=lambda c: any(k == smart.G for k, _ in smart.CAT[c][2]))
                out += self.browse(1, cats[:1], {}, 'POPULARITY_DESC', ttl=86400)[0] if cats else []
        elif parsed['cats']:
            out += self.browse(1, parsed['cats'], {'year': parsed['years'], 'type': [parsed['format']] if parsed['format'] else None}, 'POPULARITY_DESC')[0]
        return out

    def calendar(self, start, end):
        out, page = [], 1
        q = '''query($a:Int,$b:Int,$p:Int){Page(page:$p,perPage:50){pageInfo{hasNextPage}
        airingSchedules(airingAt_greater:$a,airingAt_lesser:$b,sort:TIME){airingAt episode media{isAdult %s}}}}''' % CARD
        while page < 5:
            p = self.gql(q, {'a': start - 1, 'b': end, 'p': page}, 3600)['Page']
            out += [s for s in p['airingSchedules'] if s.get('media') and not s['media'].get('isAdult')]
            if not p['pageInfo']['hasNextPage']:
                break
            page += 1
        return out

    def detail(self, mid):
        q = '''query($id:Int){Media(id:$id){%s trailer{id site} externalLinks{site url type language isDisabled}
        studios(isMain:true){nodes{name}} recommendations(sort:RATING_DESC,perPage:12){nodes{mediaRecommendation{isAdult type %s}}}}}''' % (CARD, CARD)
        return self.gql(q, {'id': mid}, 43200)['Media']

    def watch_order(self, mid, adult=False):
        """Follow sequels, prequels and side stories; oldest release first."""
        q = '''query($ids:[Int]){Page(perPage:50){media(id_in:$ids,type:ANIME){isAdult %s
        relations{edges{relationType node{id type}}}}}}''' % CARD
        links = {'PREQUEL', 'SEQUEL', 'PARENT', 'SIDE_STORY'}
        found, todo = {}, [mid]
        for _ in range(8):
            if not todo or len(found) > 45:
                break
            media = self.gql(q, {'ids': sorted(todo)[:50]}, 86400)['Page']['media']
            seen, todo = set(todo), set()
            for m in media:
                found[m['id']] = m
                for e in m['relations']['edges']:
                    if e['relationType'] in links and e['node']['type'] == 'ANIME':
                        todo.add(e['node']['id'])
            todo = [i for i in todo if i not in found and i not in seen]
        date = lambda m: tuple((m.get('startDate') or {}).get(k) or 99999 for k in ('year', 'month', 'day'))
        return sorted((m for m in found.values() if (adult or not m.get('isAdult')) and not smart.barred(m)), key=date)

    def anilist_all(self, user, token=''):
        q = '''query($u:String){MediaListCollection(userName:$u,type:ANIME,sort:UPDATED_TIME_DESC){
        lists{isCustomList entries{progress status score(format:POINT_100) completedAt{year month} updatedAt media{isAdult %s}}}}}''' % CARD
        data = self._post(q, {'u': user}, token)['MediaListCollection']
        return [e for l in data['lists'] if not l.get('isCustomList') for e in l['entries']]

    def sequels(self, ids):
        """{id: the ids that come right after it}."""
        q, out = '''query($ids:[Int]){Page(perPage:50){media(id_in:$ids,type:ANIME){id relations{edges{relationType node{id type}}}}}}''', {}
        for n in range(0, len(ids), 50):
            for m in self.gql(q, {'ids': ids[n:n + 50]}, 2 * 86400)['Page']['media']:
                out[m['id']] = [e['node']['id'] for e in m['relations']['edges'] if e['relationType'] == 'SEQUEL' and e['node']['type'] == 'ANIME']
        return out

    def suggested_by_fans(self, media):
        """Titles that viewers of these recommend: (list of media, {id: weight})."""
        cards, votes = {}, {}
        for m in media:
            for n in ((self.detail(m['id']).get('recommendations') or {}).get('nodes')) or []:
                r = n.get('mediaRecommendation')
                if r and r.get('type') == 'ANIME' and not r.get('isAdult'):
                    cards[r['id']] = r
                    votes[r['id']] = votes.get(r['id'], 0) + 1
        return list(cards.values()), votes

    # ----- local title index -----
    @property
    def index_path(self):
        return os.path.join(self.folder, 'titles.json')

    def load_index(self):
        try:
            media = read_json(self.index_path)
            if len(media) > KEEP:       # from before 2.5.1
                media, at = media[:KEEP], os.path.getmtime(self.index_path)
                write_json(self.index_path, media)
                os.utime(self.index_path, (at, at))
            return media
        except (OSError, ValueError):
            return []

    def index_stale(self):
        try:
            return time.time() - os.path.getmtime(self.index_path) > 14 * 86400
        except OSError:
            return True

    def build_index(self, pages=KEEP // 50, wait=time.sleep):
        """Most popular titles, fetched gently in the background. wait() returns True to stop."""
        out = {}
        for p in range(1, pages + 1):
            media, more = self.page(page=p, sort=['POPULARITY_DESC'], ttl=0)
            out.update((m['id'], m) for m in media)
            if p % 5 == 0 or not more:
                if len(out) >= len(self.load_index()) or not more or p == pages:
                    write_json(self.index_path, list(out.values()))
            if not more or wait(2.5):
                break
        return len(out)

    def tidy(self):
        for n in os.listdir(self.cache):
            p = os.path.join(self.cache, n)
            if time.time() - os.path.getmtime(p) > 2 * 86400:
                try:
                    os.remove(p)
                except OSError:
                    pass


def read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def write_json(path, data):
    tmp = '%s.%d.tmp' % (path, threading.get_ident())
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def clean(text):
    text = re.sub(r'~!.*?!~', '', text or '', flags=re.S)
    text = re.sub(r'<br ?/?>', '\n', text)
    text = re.sub(r'<[^>]+>|[*_]{2}', '', text)
    return re.sub(r'\n\s*\n+', '\n', text).strip()
