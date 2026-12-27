"""Search and category logic. No Kodi imports, so it can be tested anywhere."""
import re
import time
import unicodedata
from difflib import SequenceMatcher

G, T = 'genre', 'tag'
TAG_RANK = 40

# (name, group, [(kind, value), ...]) - a title belongs if it matches ANY entry
CATEGORIES = [
    ('Isekai', 'Worlds', [(T, 'Isekai')]),
    ('Reincarnation', 'Worlds', [(T, 'Reincarnation')]),
    ('Villainess', 'Worlds', [(T, 'Villainess')]),
    ('Game worlds', 'Worlds', [(T, 'Virtual World'), (T, 'Video Games')]),
    ('Dungeons', 'Worlds', [(T, 'Dungeon')]),
    ('Fantasy', 'Worlds', [(G, 'Fantasy')]),
    ('Sci-fi', 'Worlds', [(G, 'Sci-Fi')]),
    ('Space', 'Worlds', [(T, 'Space'), (T, 'Space Opera')]),
    ('Cyberpunk', 'Worlds', [(T, 'Cyberpunk')]),
    ('Post-apocalyptic', 'Worlds', [(T, 'Post-Apocalyptic')]),
    ('Historical', 'Worlds', [(T, 'Historical')]),
    ('Action', 'Action', [(G, 'Action')]),
    ('Adventure', 'Action', [(G, 'Adventure')]),
    ('Super powers', 'Action', [(T, 'Super Power'), (T, 'Superhero')]),
    ('Martial arts', 'Action', [(T, 'Martial Arts')]),
    ('Swordfighting', 'Action', [(T, 'Swordplay'), (T, 'Samurai')]),
    ('Ninja', 'Action', [(T, 'Ninja')]),
    ('Pirates', 'Action', [(T, 'Pirates')]),
    ('Mecha', 'Action', [(G, 'Mecha')]),
    ('Military and war', 'Action', [(T, 'Military'), (T, 'War')]),
    ('Survival games', 'Action', [(T, 'Survival'), (T, 'Death Game')]),
    ('Comedy', 'Feel-good', [(G, 'Comedy')]),
    ('Romance', 'Feel-good', [(G, 'Romance')]),
    ('Slice of life', 'Feel-good', [(G, 'Slice of Life')]),
    ('Cozy and healing', 'Feel-good', [(T, 'Iyashikei')]),
    ('School life', 'Feel-good', [(T, 'School')]),
    ('Found family', 'Feel-good', [(T, 'Found Family')]),
    ('Food', 'Feel-good', [(T, 'Food')]),
    ('Music and idols', 'Feel-good', [(G, 'Music'), (T, 'Idol'), (T, 'Band')]),
    ('Sports', 'Feel-good', [(G, 'Sports')]),
    ('Magical girls', 'Feel-good', [(G, 'Mahou Shoujo')]),
    ('Horror', 'Dark', [(G, 'Horror')]),
    ('Psychological', 'Dark', [(G, 'Psychological')]),
    ('Thriller', 'Dark', [(G, 'Thriller')]),
    ('Mystery', 'Dark', [(G, 'Mystery')]),
    ('Crime', 'Dark', [(T, 'Detective'), (T, 'Crime')]),
    ('Revenge', 'Dark', [(T, 'Revenge')]),
    ('Time travel', 'Dark', [(T, 'Time Manipulation'), (T, 'Time Loop')]),
    ('Vampires', 'Dark', [(T, 'Vampire')]),
    ('Demons', 'Dark', [(T, 'Demons')]),
    ('Zombies', 'Dark', [(T, 'Zombie')]),
    ('Tearjerkers', 'Dark', [(T, 'Tragedy')]),
    ('Drama', 'Dark', [(G, 'Drama')]),
    ('Shounen', 'Made for', [(T, 'Shounen')]),
    ('Shoujo', 'Made for', [(T, 'Shoujo')]),
    ('Seinen', 'Made for', [(T, 'Seinen')]),
    ('Josei', 'Made for', [(T, 'Josei')]),
    ('Adult casts', 'Made for', [(T, 'Primarily Adult Cast')]),
    ('Hentai', 'Adults only', [(G, 'Hentai')]),
]
ADULT = 'Hentai'                        # listed only when the setting is on
NEVER = ('Loli', 'Shota')               # adult titles with these tags are never shown
CAT = {c[0]: c for c in CATEGORIES}

# everyday words -> category
WORDS = {
    'isekai': 'Isekai', 'another world': 'Isekai', 'other world': 'Isekai', 'transported': 'Isekai',
    'reincarnated': 'Reincarnation', 'reincarnation': 'Reincarnation', 'reborn': 'Reincarnation',
    'villainess': 'Villainess', 'video game': 'Game worlds', 'video games': 'Game worlds', 'vr': 'Game worlds',
    'mmo': 'Game worlds', 'dungeon': 'Dungeons', 'dungeons': 'Dungeons', 'fantasy': 'Fantasy',
    'magic': 'Fantasy', 'sci fi': 'Sci-fi', 'scifi': 'Sci-fi', 'science fiction': 'Sci-fi',
    'space': 'Space', 'cyberpunk': 'Cyberpunk', 'apocalypse': 'Post-apocalyptic',
    'post apocalyptic': 'Post-apocalyptic', 'historical': 'Historical', 'history': 'Historical',
    'action': 'Action', 'fighting': 'Action', 'adventure': 'Adventure', 'superhero': 'Super powers',
    'superheroes': 'Super powers', 'super power': 'Super powers', 'super powers': 'Super powers',
    'powers': 'Super powers', 'martial arts': 'Martial arts', 'samurai': 'Swordfighting',
    'sword': 'Swordfighting', 'swords': 'Swordfighting', 'ninja': 'Ninja', 'ninjas': 'Ninja',
    'pirate': 'Pirates', 'pirates': 'Pirates', 'mecha': 'Mecha', 'robots': 'Mecha', 'giant robots': 'Mecha',
    'robot': 'Mecha', 'war': 'Military and war', 'military': 'Military and war', 'army': 'Military and war',
    'survival': 'Survival games', 'death game': 'Survival games', 'funny': 'Comedy', 'comedy': 'Comedy',
    'hilarious': 'Comedy', 'romance': 'Romance', 'romantic': 'Romance', 'love story': 'Romance',
    'slice of life': 'Slice of life', 'cozy': 'Cozy and healing', 'relaxing': 'Cozy and healing',
    'wholesome': 'Cozy and healing', 'chill': 'Cozy and healing', 'school': 'School life',
    'high school': 'School life', 'found family': 'Found family', 'cooking': 'Food', 'food': 'Food',
    'chef': 'Food', 'music': 'Music and idols', 'idol': 'Music and idols', 'idols': 'Music and idols',
    'band': 'Music and idols', 'sports': 'Sports', 'sport': 'Sports', 'magical girl': 'Magical girls',
    'magical girls': 'Magical girls', 'scary': 'Horror', 'horror': 'Horror', 'creepy': 'Horror',
    'psychological': 'Psychological', 'mind games': 'Psychological', 'thriller': 'Thriller',
    'suspense': 'Thriller', 'mystery': 'Mystery', 'detective': 'Crime',
    'crime': 'Crime', 'revenge': 'Revenge', 'time travel': 'Time travel',
    'time loop': 'Time travel', 'vampire': 'Vampires', 'vampires': 'Vampires', 'demon': 'Demons',
    'demons': 'Demons', 'zombie': 'Zombies', 'zombies': 'Zombies', 'sad': 'Tearjerkers',
    'tragic': 'Tearjerkers', 'drama': 'Drama', 'shounen': 'Shounen', 'shonen': 'Shounen',
    'shoujo': 'Shoujo', 'shojo': 'Shoujo', 'seinen': 'Seinen', 'josei': 'Josei',
}
NICKNAMES = {
    'aot': 'attack on titan', 'snk': 'attack on titan', 'mha': 'my hero academia', 'bnha': 'my hero academia',
    'jjk': 'jujutsu kaisen', 'fmab': 'fullmetal alchemist brotherhood', 'fma': 'fullmetal alchemist',
    'hxh': 'hunter x hunter', 'sao': 'sword art online', 'dbz': 'dragon ball z', 'dbs': 'dragon ball super',
    'nge': 'neon genesis evangelion', 'eva': 'neon genesis evangelion', 'kny': 'demon slayer',
    'csm': 'chainsaw man', 'opm': 'one punch man', 'tpn': 'the promised neverland',
    'mp100': 'mob psycho 100', 'fmp': 'full metal panic', 'ngnl': 'no game no life',
    'dxd': 'high school dxd', 'jojo': "jojo's bizarre adventure", 'jjba': "jojo's bizarre adventure",
    'cote': 'classroom of the elite', 'ttgl': 'gurren lagann', 'hsr': "haven't you heard i'm sakamoto",
    'oshi': 'oshi no ko', 'slime': 'that time i got reincarnated as a slime',
    'tensura': 'that time i got reincarnated as a slime', 'danmachi': 'is it wrong to try to pick up girls in a dungeon',
    'yyh': 'yu yu hakusho', 'lotgh': 'legend of the galactic heroes', 'gits': 'ghost in the shell',
}
del NICKNAMES['hsr']
STOP = set('a an the of in on with and or anime show shows series about where who that is some to for one guy girl '
           'movie movies film films something i want his her their has gets'.split())
FORMATS = {'movie': 'MOVIE', 'movies': 'MOVIE', 'film': 'MOVIE', 'films': 'MOVIE', 'ova': 'OVA'}


def norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c)).lower().replace("'", '').replace('\u2019', '')
    return re.sub(r'[\W_]+', ' ', s).strip()


ROMAN = {'ii': 2, 'iii': 3, 'iv': 4}


def split_season(n):
    """Normalised text -> (text without the season, season number or None)."""
    for pat in (r'\b(?:season|s|part) ?(\d{1,2})\b', r'\b(\d)(?:st|nd|rd|th) season\b'):
        m = re.search(pat, n)
        if m and n[:m.start()].strip():
            return re.sub(r'\s+', ' ', n[:m.start()] + ' ' + n[m.end():]).strip(), int(m.group(1))
    m = re.search(r' (ii|iii|iv)$', n)
    if m:
        return n[:m.start()], ROMAN[m.group(1)]
    m = re.search(r' ([2-9])$', n)
    if m:
        return n[:m.start()], int(m.group(1))
    return n, None


def grams(s):
    s = ' %s ' % s
    return {s[i:i + 3] for i in range(len(s) - 2)}


def year_of(m):
    return m.get('seasonYear') or (m.get('startDate') or {}).get('year') or 0


def names(m):
    t = m.get('title') or {}
    out = [t.get('english'), t.get('romaji'), t.get('native')] + list(m.get('synonyms') or [])
    return [x for x in out if x]


def plain(label):
    """Label without Kodi's [B] and [COLOR] marks."""
    return re.sub(r'\[/?(?:B|I|LIGHT|UPPERCASE|LOWERCASE|CAPITALIZE|COLOR|CR)[^\]]*\]', '', label or '').strip()


EXTRA = re.compile(r'[\[(](?:19|20)\d\d[\])]|[\[(](?:tv|movie|film|ova|ona|special|sub|dub|subbed|dubbed|sub ?[/&|+] ?dub|dual audio|hd|uncensored|'
                   r'\d+ ?(?:eps?|episodes?))[\])]', re.I)


def same_name(label):
    """What must agree for two names to be one title: the words, the season, and whether it is a part."""
    name = norm(EXTRA.sub(' ', plain(label)))
    base, season = split_season(name)
    return (base, season or 1, ' part ' in ' %s ' % name) if base else None


def in_category(m, name):
    tags = {t['name'] for t in m.get('tags') or [] if (t.get('rank') or 0) >= TAG_RANK}
    genres = set(m.get('genres') or [])
    return any(v in (genres if k == G else tags) for k, v in CAT[name][2])


def parse(query):
    """Turn free text into what the person probably means."""
    q = norm(query)
    out = {'raw': q, 'cats': [], 'years': None, 'format': None, 'like': None, 'season': None, 'words': []}
    m = re.match(r'(?:(?:anime|shows?|something|movies?) )?(?:like|similar to) (.{2,})', q)
    if m:
        out['like'] = NICKNAMES.get(m.group(1), m.group(1))
    base, out['season'] = split_season(q)
    parts = base.split()
    out['title'] = NICKNAMES.get(base) or ' '.join(NICKNAMES.get(p, p) if i == 0 else p for i, p in enumerate(parts))
    rest = ' %s ' % q
    m = re.search(r' (?:(19|20)(\d)0s|(\d)0s) ', rest)
    if m:
        d = int(m.group(1) + m.group(2) + '0') if m.group(1) else (1900 if int(m.group(3)) > 3 else 2000) + int(m.group(3)) * 10
        out['years'] = (d, d + 9)
        rest = rest.replace(m.group(0), ' ')
    else:
        m = re.search(r' ((?:19|20)\d\d) ', rest)
        if m:
            out['years'] = (int(m.group(1)),) * 2
            rest = rest.replace(m.group(0), ' ')
    for phrase in sorted(WORDS, key=len, reverse=True):
        if ' %s ' % phrase in rest:
            rest = rest.replace(' %s ' % phrase, '  ')
            if WORDS[phrase] not in out['cats']:
                out['cats'].append(WORDS[phrase])
    for w in rest.split():
        if w in FORMATS:
            out['format'] = FORMATS[w]
        elif w not in STOP and len(w) > 2:
            out['words'].append(w)
    return out


def understood(p):
    if p['like']:
        return 'Similar to ' + p['like'].title()
    bits = list(p['cats'])
    if p['format']:
        bits.append('Movies' if p['format'] == 'MOVIE' else p['format'])
    if p['years']:
        a, b = p['years']
        bits.append(str(a) if a == b else '%ds' % a)
    return '  +  '.join(bits)


class Index:
    """Local copy of title metadata, searched instantly as the person types."""

    def __init__(self, media=()):
        self.media, self.keys = {}, {}
        self.add(media)

    def add(self, media):
        for m in media:
            ks, seen = [], set()
            for n in names(m):
                full = norm(n)
                if not full or full in seen:
                    continue
                seen.add(full)
                base, season = split_season(full)
                ks.append((full, base, season, base.split(), ''.join(w[0] for w in base.split()), grams(base)))
            self.keys[m['id']] = ks
            self.media[m['id']] = m

    def _title_scores(self, p):
        q = p['title']
        full, qt = p['raw'], q.split()
        scores, qg = {}, grams(q)
        near = []
        for mid, ks in list(self.keys.items()):
            best, dice_best, near_key = 0, 0, None
            for name, base, season, toks, initials, g in ks:
                if name == full or name == q:
                    s = 1.0
                elif base == q:
                    s = .97
                elif base.startswith(q):
                    s = .90 + .05 * len(q) / len(base)
                elif all(any(w.startswith(x) for w in toks) for x in qt):
                    s = .80 + .08 * len(q) / max(len(base), len(q))
                elif len(q) > 2 and initials == q:
                    s = .86
                else:
                    s = 0
                    d = len(qg & g) / float(len(qg))
                    if d > dice_best:
                        dice_best, near_key = d, base
                if s and p['season']:
                    s += .06 if season == p['season'] else -.12
                best = max(best, s)
            if best:
                scores[mid] = best
            elif dice_best > .25:
                near.append((dice_best, mid, near_key))
        if len(q) > 3:
            for d, mid, base in sorted(near, key=lambda x: -x[0])[:60]:
                r = max(SequenceMatcher(None, q, base).ratio(), SequenceMatcher(None, q, base[:len(q) + 1]).ratio())
                if len(qt) == 1 and r < .8:
                    r = max([r] + [SequenceMatcher(None, q, w).ratio() * .95 for w in base.split() if len(w) > 3])
                if r > .74:
                    s = r * .85
                    if p['season']:
                        seasons = [k[2] for k in self.keys[mid]]
                        s += .06 if p['season'] in seasons else -.12
                    scores[mid] = s
        return scores

    def similar(self, title, limit=60):
        src = self._title_scores(dict(parse(title), like=None))
        if not src:
            return []
        seed = self.media[max(src, key=lambda i: (round(src[i], 2), self.media[i].get('popularity') or 0))]
        want = {t['name']: t.get('rank') or 0 for t in seed.get('tags') or []}
        genres = set(seed.get('genres') or [])
        root = split_season(norm(names(seed)[0]))[0]
        size = sum(v * v for v in want.values()) ** .5 or 1
        out = []
        for m in list(self.media.values()):
            if m['id'] == seed['id'] or any(k[1].startswith(root) for k in self.keys[m['id']]):
                continue
            have = {t['name']: t.get('rank') or 0 for t in m.get('tags') or []}
            dot = sum(v * have.get(k, 0) for k, v in want.items())
            cos = dot / (size * (sum(v * v for v in have.values()) ** .5 or 1))
            g = set(m.get('genres') or [])
            s = cos + .4 * len(g & genres) / (len(g | genres) or 1) + (m.get('averageScore') or 0) / 500.0
            out.append((s, m))
        out.sort(key=lambda x: -x[0])
        return [m for _, m in out[:limit]]

    def search(self, query, limit=60):
        p = parse(query)
        if not p['raw']:
            return []
        if p['like']:
            return self.similar(p['like'], limit)
        titles = self._title_scores(p)
        facets = len(p['cats']) + len(p['words']) + bool(p['years']) + bool(p['format'])
        out = []
        for mid, m in list(self.media.items()):
            s = titles.get(mid, 0)
            if facets and (p['cats'] or p['years'] or len(p['words']) > 1 or not titles):
                # years and format are firm; themes and plot words add up
                y = year_of(m)
                ok = (not p['years'] or p['years'][0] <= y <= p['years'][1]) and \
                     (not p['format'] or m.get('format') == p['format'])
                if ok:
                    hit = bool(p['years']) + bool(p['format']) + sum(in_category(m, c) for c in p['cats'])
                    if p['words']:
                        text = ' ' + norm((m.get('description') or '') + ' ' + ' '.join(t['name'] for t in m.get('tags') or []))
                        hit += sum((' ' + (w[:-1] if w.endswith('s') else w)) in text for w in p['words'])
                    cover = hit / float(facets)
                    if cover >= .6 and hit > 0:
                        s = max(s, .78 * cover)
            if s > .45:
                pop = min(1, (m.get('popularity') or 0) / 400000.0)
                out.append((s + .06 * pop, m))
        out.sort(key=lambda x: -x[0])
        return [m for _, m in out[:limit]]


# ---------- sorting and filtering, shared by every screen ----------
SORTS = [('Trending', 'TRENDING_DESC'), ('Popular', 'POPULARITY_DESC'), ('Top rated', 'SCORE_DESC'),
         ('Newest first', 'START_DATE_DESC'), ('Oldest first', 'START_DATE'), ('A to Z', 'TITLE_ENGLISH')]
TYPES = [('Any type', None), ('TV series', 'TV'), ('Movies', 'MOVIE'), ('OVAs', 'OVA'), ('Web series', 'ONA'), ('Shorts', 'TV_SHORT')]
LENGTHS = [('Any length', None), ('Up to 13 episodes', (1, 13)), ('14 to 26 episodes', (14, 26)), ('27 to 60 episodes', (27, 60)), ('Over 60 episodes', (61, 9999))]
STATUSES = [('Airing or finished', None), ('Finished', 'FINISHED'), ('Airing now', 'RELEASING'), ('Coming soon', 'NOT_YET_RELEASED')]


def year_choices(now=None):
    y = time.localtime(now).tm_year
    out = [('Any year', None)] + [(str(i), (i, i)) for i in range(y, y - 6, -1)]
    return out + [('%ds' % d, (d, d + 9)) for d in range(y // 10 * 10, 1979, -10)] + [('Before 1980', (1900, 1979))]


def is_adult(m):
    return bool(m.get('isAdult')) or ADULT in (m.get('genres') or [])


def barred(m):
    return is_adult(m) and any(t['name'] in NEVER for t in m.get('tags') or [])


def categories(adult=False):
    return [c for c in CATEGORIES if adult or c[0] != ADULT]


def keep(m, f, cats=()):
    if f.get('type') and m.get('format') not in f['type']:
        return False
    if f.get('score') and (m.get('averageScore') or 0) < f['score']:
        return False
    if f.get('year') and not f['year'][0] <= year_of(m) <= f['year'][1]:
        return False
    if f.get('status') and m.get('status') != f['status']:
        return False
    if f.get('length') and not f['length'][0] <= (m.get('episodes') or 0) <= f['length'][1]:
        return False
    return all(in_category(m, c) for c in cats)


def order(items, sort):
    d = lambda m: ((m.get('startDate') or {}).get('year') or year_of(m), (m.get('startDate') or {}).get('month') or 0)
    keys = {'POPULARITY_DESC': (lambda m: m.get('popularity') or 0, True), 'SCORE_DESC': (lambda m: m.get('averageScore') or 0, True),
            'START_DATE_DESC': (d, True), 'START_DATE': (lambda m: (d(m)[0] or 9999, d(m)[1]), False),
            'TITLE_ENGLISH': (lambda m: norm(names(m)[0]) if names(m) else '', False)}
    if sort not in keys:
        return list(items)
    k, rev = keys[sort]
    return sorted(items, key=k, reverse=rev)
