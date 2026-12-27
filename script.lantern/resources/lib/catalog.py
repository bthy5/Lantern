"""Over 20,000 titles by name, kind and theme, kept on the device. No Kodi imports.

It comes from the open anime-offline-database (github.com/manami-project/anime-offline-database, ODbL 1.0), trimmed by
tools/build_catalog.py. That project ended in July 2026, so newer titles come from the 300 kept from AniList and from
AniList's own search. This only finds which titles to show: what is shown about them is asked from AniList."""
import gzip
import json
import math
import os
import random
import re
import threading
import urllib.request

from . import smart

NAME = 'titles-1.json.gz'
URL = 'https://raw.githubusercontent.com/bthy5/Lantern/main/data/' + NAME
ID, MAL, TITLE, NAMES, FORMAT, EPISODES, MINUTES, YEAR, SCORE, KNOWN, STATUS, TAGS = range(12)
# what AniList calls it: what the catalog calls it, where that is not simply the same word
ALSO = {'Sci-Fi': ('sci-fi', 'sci fi', 'science fiction', 'science-fiction'), 'Mahou Shoujo': ('mahou shoujo', 'magical girl', 'magical girls'), 'School': ('school', 'school life', 'high school'),
        'Super Power': ('super power', 'superpowers'), 'Superhero': ('superheroes', 'superhero'), 'Time Manipulation': ('time travel', 'time manipulation'), 'Time Loop': ('time loop', 'time loops'),
        'Demons': ('demons', 'demon'), 'Vampire': ('vampire', 'vampires'), 'Zombie': ('zombie', 'zombies'), 'Pirates': ('pirates', 'pirate'), 'Food': ('food', 'gourmet', 'cooking', 'food and beverage'),
        'Post-Apocalyptic': ('post-apocalyptic', 'post apocalyptic', 'post-apocalypse'), 'Death Game': ('death game', 'high stakes games', 'survival game'), 'Video Games': ('video games', 'video game'),
        'Virtual World': ('virtual world', 'virtual reality'), 'Idol': ('idol', 'idols (female)', 'idols (male)'), 'Band': ('band', 'bands'), 'Swordplay': ('swordplay', 'swordfighting'),
        'Dungeon': ('dungeon', 'dungeons'), 'Villainess': ('villainess', 'otome game villainess'), 'Military': ('military',), 'Robots': ('robots', 'robot'), 'Iyashikei': ('iyashikei', 'healing')}
GENRES = {'Action', 'Adventure', 'Comedy', 'Drama', 'Ecchi', 'Fantasy', 'Horror', 'Mahou Shoujo', 'Mecha', 'Music', 'Mystery', 'Psychological', 'Romance', 'Sci-Fi', 'Slice of Life', 'Sports', 'Supernatural', 'Thriller'}


class Catalog:
    def __init__(self, folder):
        self.path, self.lock, self.rows = os.path.join(folder, NAME), threading.Lock(), None
        self.begins = None

    def refresh(self):
        """Downloads it once. True if it just came in."""
        if os.path.exists(self.path):
            return False
        with urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'Lantern-Kodi/1.0'}), timeout=30) as r:
            data = r.read(8000000)
        if len(json.loads(gzip.decompress(data).decode('utf-8'))['rows']) < 1000:
            raise ValueError('not the catalog')
        tmp = self.path + '.tmp'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, self.path)
        self.rows = self.begins = None
        return True

    def load(self):
        """The rows, or an empty list while it has not been downloaded."""
        with self.lock:
            if self.rows is None:
                if not os.path.exists(self.path):
                    return []
                try:
                    with gzip.open(self.path, 'rb') as f:
                        d = json.loads(f.read().decode('utf-8'))
                    self.formats, self.tags = d['formats'], d['tags']
                    self.sign = {t: chr(0x100 + n) for n, t in enumerate(self.tags)}
                    self.rows = d['rows']
                    means = {w: k for k, words in ALSO.items() for w in words}
                    self.called = [means.get(t) or next((g for g in GENRES if g.lower() == t), t.title()) for t in self.tags]
                except (OSError, EOFError, ValueError, KeyError):
                    os.remove(self.path)        # damaged: it is downloaded again
                    return []
            return self.rows

    def signs(self, cat):
        """The marks of every tag that puts a title in one of Lantern's categories."""
        want = [w for _, v in smart.CAT[cat][2] for w in ALSO.get(v, (v.lower(),))]
        return {self.sign[w] for w in want if w in self.sign}

    def firsts(self):
        """Ids of where each series begins, so that picks don't fill up with its seasons and films."""
        if self.begins is None:
            best = {}
            for r in self.load():
                if r[KNOWN] < 4:
                    continue
                name = re.split(r':| - | Movie\b| the Movie\b| Gekijouban\b', re.sub(r'^(Eiga|Gekijouban) ', '', r[TITLE]))[0]
                key = smart.split_season(smart.norm(name))[0]
                rank = (self.formats[r[FORMAT]] != 'TV', smart.split_season(r[NAMES].split('|')[1])[1] or 1, r[YEAR] or 9999, -r[KNOWN])
                if key not in best or rank < best[key][0]:
                    best[key] = (rank, r[ID])
            first = lambda k: any(k[:n] in best and ' ' in k[:n] for n, c in enumerate(k) if c == ' ')     # "non non biyori repeat" after "non non biyori"
            self.begins = {i for k, (_, i) in best.items() if not first(k)}
        return self.begins

    @staticmethod
    def weight(r):
        """Well known and well liked first."""
        return r[KNOWN] / 10.0 + r[SCORE] / 100.0

    # ----- searching -----
    def by_name(self, text, limit=30, typos=True):
        """[(how well it fits, row)], best first. text: normalised, without the season."""
        if len(text) < 2:
            return []
        out, words = [], text.split()
        whole, start = '|%s|' % text, '|' + text
        for r in self.load():
            n = r[NAMES]
            if start in n:
                out.append((3 if whole in n else 2, r))
            elif all('|' + w in n or ' ' + w in n for w in words) and any(all(w in x for w in words) for x in n.split('|')):
                out.append((1, r))
        if not out and typos and len(text) > 4:       # a typing mistake
            g = [text[i:i + 3] for i in range(len(text) - 2)]
            near = []
            for r in self.load():
                hits = sum(x in r[NAMES] for x in g)
                if hits * 2 >= len(g):
                    near.append((hits, r[KNOWN], r))
            near.sort(key=lambda x: (-x[0], -x[1]))
            for _, _, r in near[:120]:
                best = max(smart.SequenceMatcher(None, text, x[:len(text) + 2]).ratio() for x in r[NAMES].split('|') if x)
                if best > .78:
                    out.append((best, r))
        out.sort(key=lambda x: (-x[0], -self.weight(x[1])))
        return out[:limit]

    def similar(self, text, limit=40):
        seed = self.by_name(text, 1)
        if not seed:
            return []
        seed, rows = seed[0][1], self.load()
        count = {t: 0 for t in seed[TAGS]}
        for r in rows:
            for t in seed[TAGS]:
                if t in r[TAGS]:
                    count[t] += 1
        rare = {t: math.log(len(rows) / (1.0 + n)) ** 2 for t, n in count.items()}
        root = smart.split_season(seed[NAMES].split('|')[1])[0]
        out, firsts = [], self.firsts()
        for r in rows:
            if r[ID] in firsts and '|' + root not in r[NAMES]:
                fit = sum(rare[t] for t in seed[TAGS] if t in r[TAGS])
                out.append((fit / (len(r[TAGS]) + 12) ** .5 * (.6 + r[SCORE] / 200.0), r))
        out.sort(key=lambda x: -x[0])
        return [seed] + [r for _, r in out[:limit - 1]]

    def find(self, parsed, limit=40):
        """Ids of titles for something typed in search. parsed: from smart.parse."""
        if not self.load() or not parsed['raw']:
            return []
        if parsed['like']:
            return [r[ID] for r in self.similar(parsed['like'], limit)]
        out = [r[ID] for _, r in self.by_name(parsed['title'], limit // 2)]
        cats, years, words = [self.signs(c) for c in parsed['cats']], parsed['years'], [self.sign[w] for w in parsed['words'] if w in self.sign]
        if cats or words:
            fits = [r for r in self.load() if r[KNOWN] > 2 and all(any(t in r[TAGS] for t in c) for c in cats) and all(w in r[TAGS] for w in words)
                    and (not years or years[0] <= r[YEAR] <= years[1]) and (not parsed['format'] or self.formats[r[FORMAT]] == parsed['format'])]
            fits.sort(key=lambda r: -self.weight(r))
            out += [r[ID] for r in fits[:limit]]
        return list(dict.fromkeys(out))[:limit]

    def called_(self, name):
        """Ids of the titles that go by exactly this name. For recognising what is playing."""
        base, season, _ = name
        return [r[ID] for r in self.load() if '|' + base in r[NAMES] and any(smart.split_season(n)[0] == base and (smart.split_season(n)[1] or 1) == season for n in r[NAMES].split('|'))]

    # ----- choosing -----
    def light(self, r):
        """A row in the shape of AniList's titles, good enough to weigh against someone's taste."""
        names = [self.called[ord(t) - 0x100] for t in r[TAGS]]
        return {'id': r[ID], 'idMal': r[MAL] or None, 'title': {'english': None, 'romaji': r[TITLE], 'native': None}, 'format': self.formats[r[FORMAT]], 'status': r[STATUS], 'episodes': r[EPISODES],
                'duration': r[MINUTES], 'seasonYear': r[YEAR], 'averageScore': r[SCORE], 'popularity': r[KNOWN] * 5000, 'genres': [n for n in dict.fromkeys(names) if n in GENRES],
                'tags': [{'name': n, 'rank': 60} for n in dict.fromkeys(names) if n not in GENRES]}

    def worth(self, score=66):
        """Titles worth weighing for someone's picks."""
        firsts = self.firsts()
        return [self.light(r) for r in self.load() if r[ID] in firsts and r[SCORE] >= score and r[KNOWN] > 4 and r[STATUS] != 'NOT_YET_RELEASED' and r[MINUTES] > 3]

    def mood(self, cats, length=None, count=50, seed=None):
        """Ids of well rated titles in any of these categories. length: 'movie', (fewest, most) episodes, or None. The same seed gives the same ones."""
        signs = set().union(*(self.signs(c) for c in cats)) if cats and self.load() else set()
        firsts = self.firsts()
        fits = [r for r in self.load() if r[ID] in firsts and r[SCORE] >= 73 and r[KNOWN] > 5 and r[MINUTES] > 3 and r[STATUS] in ('FINISHED', 'RELEASING') and (not signs or any(t in r[TAGS] for t in signs))
                and (self.formats[r[FORMAT]] == 'MOVIE' if length == 'movie' else self.formats[r[FORMAT]] in ('TV', 'ONA', 'OVA') and length[0] <= r[EPISODES] <= length[1] if length else self.formats[r[FORMAT]] != 'SPECIAL')]
        return [r[ID] for r in random.Random(seed).sample(fits, min(count, len(fits)))]
