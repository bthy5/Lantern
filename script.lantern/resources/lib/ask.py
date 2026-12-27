"""Understands what someone asks for in their own words, and finds titles for it. No Kodi imports, and no service
behind it: it works from the catalog on the device, what people remember about well-known titles, and the person's own history."""
import math
import random
import re
import time

from . import api as api_mod
from . import catalog as cat
from . import lists
from . import smart
from .clues import CLUES

ID, NAMES, EPISODES, MINUTES, YEAR, SCORE, KNOWN, STATUS, TAGS = cat.ID, cat.NAMES, cat.EPISODES, cat.MINUTES, cat.YEAR, cat.SCORE, cat.KNOWN, cat.STATUS, cat.TAGS
STOP = set('''a an the of in on with and or but anime show shows series season about where who whom that is are was were be been some to for from one ones guy guys girl girls boy boys man men woman women
    want wants watch watching see find me my i im ive his her him she he it its their they them there this these has have had having gets get got goes going go does do did doing not something anything thing
    what whats which when while into onto as at by than then so just really very like kind sort type give show recommend suggest suggestion please good great best nice cool any all character characters main
    people person someone somebody called name named remember think looking look can cant could would should lot lots other another each every you your we our us up down out off over after before until
    title titles movie movies film films tonight now today day time story stories set plot scene scenes only also too more less most much many first last because if how why turns out ends starts make makes made
    tries try trying wants needs need takes take comes come lives live living life world people puts put says say tells tell becomes become being gives'''.split())
SAME = {'guy': 'boy', 'mage': 'magic', 'mages': 'magic', 'wizard': 'magic', 'wizards': 'magic', 'sorcerer': 'magic', 'magician': 'magic', 'spell': 'magic', 'spells': 'magic', 'kid': 'child', 'kids': 'child', 'children': 'child',
        'murder': 'kill', 'murders': 'kill', 'murderer': 'kill', 'book': 'book', 'journal': 'notebook', 'diaries': 'diary', 'chef': 'cook', 'chefs': 'cook', 'cooking': 'cook', 'baker': 'bakery', 'mech': 'robot', 'mechs': 'robot',
        'mecha': 'robot', 'kitty': 'cat', 'cats': 'cat', 'spirit': 'ghost', 'spirits': 'ghost', 'sensei': 'teacher', 'professor': 'teacher', 'football': 'soccer', 'cycling': 'bike', 'bicycle': 'bike', 'cop': 'police',
        'cops': 'police', 'satan': 'devil', 'katana': 'sword', 'swords': 'sword', 'samurais': 'samurai', 'goddess': 'god', 'gods': 'god', 'aliens': 'alien', 'butler': 'butler', 'gamer': 'game', 'gaming': 'game', 'games': 'game',
        'zombies': 'zombie', 'vampires': 'vampire', 'dead': 'death', 'dies': 'death', 'die': 'death', 'dying': 'death', 'reborn': 'reincarn', 'reincarnated': 'reincarn', 'reincarnation': 'reincarn', 'reincarnates': 'reincarn', 'tentacles': 'octopus',
        'doctor': 'doctor', 'surgeon': 'doctor', 'singer': 'sing', 'singing': 'sing', 'idols': 'idol', 'warship': 'ship', 'boat': 'ship', 'gigantic': 'giant', 'huge': 'giant', 'titans': 'titan', 'giants': 'giant', 'siblings': 'brother'}
MOODS = {'cry': 'Tearjerkers', 'crying': 'Tearjerkers', 'tears': 'Tearjerkers', 'heartbreaking': 'Tearjerkers', 'emotional': 'Tearjerkers', 'depressing': 'Tearjerkers', 'sad': 'Tearjerkers', 'laugh': 'Comedy', 'funny': 'Comedy', 'funnier': 'Comedy',
         'hilarious': 'Comedy', 'silly': 'Comedy', 'goofy': 'Comedy', 'lighthearted': 'Comedy', 'dark': 'Psychological', 'darker': 'Psychological', 'twisted': 'Psychological', 'disturbing': 'Psychological', 'mindbending': 'Psychological',
         'smart': 'Psychological', 'clever': 'Psychological', 'scarier': 'Horror', 'scary': 'Horror', 'spooky': 'Horror', 'romantic': 'Romance', 'love': 'Romance', 'wholesome': 'Slice of life', 'relaxing': 'Slice of life', 'calm': 'Slice of life',
         'calmer': 'Slice of life', 'cozy': 'Cozy and healing', 'cosy': 'Cozy and healing', 'chill': 'Slice of life', 'comfy': 'Slice of life', 'soothing': 'Cozy and healing', 'epic': 'Adventure', 'hype': 'Action', 'intense': 'Thriller', 'tense': 'Thriller',
         'gripping': 'Thriller', 'exciting': 'Action', 'violent': 'Action', 'fights': 'Action', 'magical': 'Fantasy', 'futuristic': 'Sci-fi'}
NUMBERS = {'one': 1, 'two': 2, 'three': 3, 'ten': 10, 'twelve': 12, 'thirteen': 13, 'twenty': 20}
OPENERS = re.compile(r'^(?:(?:hey|hi|ok|please|can you|could you|help me|i want|i would like|id like|im looking for|looking for|find me|find|show me|give me|recommend|recommend me|suggest|what is|whats|what was|the one|that one|an|a|the|some|something|anything|anime|show|to watch|to|me) )+')
WORD = lambda w: SAME.get(w, w)


def stem(w):
    w = WORD(w)
    for end, new in (('ies', 'y'), ('ings', ''), ('ing', ''), ('ers', ''), ('ed', ''), ('es', ''), ('s', '')):
        if w.endswith(end) and len(w) - len(end) > 2 and not w.endswith('ss'):
            w = w[:-len(end)] + new
            break
    return w[:-1] if len(w) > 4 and w[-1] == 'e' else w


class Ask:
    """What was understood."""

    def __init__(self, text):
        self.text, self.likes, self.cats, self.no, self.years, self.length, self.format, self.voice, self.status = text, [], [], [], None, None, None, None, None
        self.gems = self.top = self.mine = self.new = False
        self.words, self.title, self.said = [], '', []

    @property
    def plain(self):
        """Whether it could simply be a title."""
        return not (self.likes or self.no or self.gems or self.top or self.mine or self.length or self.voice or self.status)


def understand(text, now=None):
    """Turns a sentence into what to look for."""
    this, a = time.localtime(now).tm_year, Ask(text)
    q = ' %s ' % smart.norm(text.replace('-ish', ' '))

    def take(pattern):
        nonlocal q
        m = re.search(pattern, q)
        if m:
            q = q[:m.start()] + ' ' + q[m.end():]
        return m
    m = re.search(r' (?:like|similar to|in the style of|reminds me of|fans of|(?:cross|mix|blend) (?:of|between)) (.+)$', q)
    if m and len(m.group(1).strip()) > 1 and not re.match(r'(?:a|an|the one|when|how|to) ', m.group(1)):
        rest = re.split(r' (?:but|just|only|thats|that is|that are|which|except|without|with no|under|from the|from \d|in under|dubbed|subbed|for) ', m.group(1) + ' ', maxsplit=1)
        tail = m.group(1)[len(rest[0]):]
        a.likes = [smart.NICKNAMES.get(x.strip(), x.strip()) for x in re.split(r' (?:and|meets|x|mixed with|or|plus|with) ', ' %s ' % rest[0].strip()) if len(x.strip()) > 1]
        a.whole = smart.NICKNAMES.get(rest[0].strip(), rest[0].strip())      # "spice and wolf" is one title
        q = q[:m.start()] + ' ' + tail + ' '
    for m in list(re.finditer(r' (?:no|not|without|minus|nothing|less|non|isnt|zero|dont want) (?:any |too |a |so |very |much |more )*([a-z]+(?: [a-z]+)?)', q)):
        one, two = m.group(1).split()[0], m.group(1)
        for w in (two, one):
            c = MOODS.get(w) or smart.WORDS.get(w) or next((k for k in smart.CAT if k.lower() == w), None)
            if c:
                a.no.append(c)
                q = q.replace(m.group(0)[:m.group(0).index(w) + len(w)], ' ', 1)
                break
        if one in ('seen', 'watched') or two.startswith('seen'):
            q = q.replace(m.group(0), ' ', 1)
    m = take(r' (?:under|less than|fewer than|below|at most|max|up to|no more than|within) (\d+|%s) (?:eps?|episodes?) ' % '|'.join(NUMBERS))
    if m:
        a.length = (1, int(NUMBERS.get(m.group(1), m.group(1)) if not m.group(1).isdigit() else m.group(1)))
    m = take(r' (?:over|more than|at least) (\d+) (?:eps?|episodes?) ')
    if m:
        a.length = (int(m.group(1)), 9999)
    m = take(r' (\d+) (?:eps?|episodes?) ')
    if m and not a.length:
        a.length = (max(1, int(m.group(1)) - 2), int(m.group(1)) + 2)
    if not a.length and take(r' (?:short|shorter|quick|one season|single season|bite sized|weekend|binge in a (?:day|weekend)) '):
        a.length = (1, 13)
    elif not a.length and take(r' (?:long|longer|long running|hundreds of episodes) '):
        a.length = (40, 9999)
    m = take(r' (?:the )?(?:early |late |mid )?(?:(19|20)(\d)0s|(\d)0s) ')
    if m:
        d = int(m.group(1) + m.group(2) + '0') if m.group(1) else (1900 if int(m.group(3)) > 3 else 2000) + int(m.group(3)) * 10
        a.years = (d, d + 9)
    m = not a.years and take(r' (after|since|from after|before|until|from|in|of)? ?((?:19|20)\d\d) ')
    if m:
        y = int(m.group(2))
        a.years = (y, this + 1) if m.group(1) in ('after', 'since', 'from after') else (1900, y - (m.group(1) == 'before')) if m.group(1) in ('before', 'until') else (y, y)
    if not a.years and take(r' (?:this year) '):
        a.years = (this, this)
    if not a.years and take(r' (?:new|newer|newest|recent|latest|modern|just came out) '):
        a.years, a.new = (this - 1, this + 1), True
    if not a.years and take(r' (?:old|older|classic|classics|retro|vintage|old school) '):
        a.years = (1900, 2003)
    if take(r' (?:movie|movies|film|films) '):
        a.format = 'MOVIE'
    elif take(r' (?:ova|ovas) '):
        a.format = 'OVA'
    if take(r' (?:dubbed|dub|in english|english dub|with a dub) '):
        a.voice = 'dub'
    elif take(r' (?:subbed|sub only|in japanese) '):
        a.voice = 'sub'
    if take(r' (?:finished|completed|complete|fully aired|ended) '):
        a.status = 'FINISHED'
    elif take(r' (?:airing|ongoing|still running|currently airing) '):
        a.status = 'RELEASING'
    a.gems = bool(take(r' (?:underrated|hidden gems?|hidden|overlooked|obscure|lesser known|unknown|nobody talks about|slept on|gems?) '))
    a.top = bool(take(r' (?:best|top|top rated|highest rated|highly rated|masterpieces?|must see|must watch|acclaimed) '))
    a.mine = bool(re.search(r' (?:for me|my taste|id like|i would like|i might like|i would love|surprise me|what should i|bored|anything good|something good|my kind|i havent seen|unseen) ', q))
    q = re.sub(r' (?:for me|my taste|surprise me|what should i watch|what should i|im bored|bored|my kind of|i havent seen|unseen|to my taste) ', ' ', q)
    a.title = smart.split_season(re.sub(r'\s+', ' ', OPENERS.sub('', q.strip() + ' ')).strip())[0]
    a.title = smart.NICKNAMES.get(a.title, a.title)
    for phrase in sorted(smart.WORDS, key=len, reverse=True):
        if ' %s ' % phrase in q:
            q = q.replace(' %s ' % phrase, '  ')
            if smart.WORDS[phrase] not in a.cats + a.no:
                a.cats.append(smart.WORDS[phrase])
            a.words += [(phrase, False)]
    for w in q.split():
        if w in MOODS and MOODS[w] not in a.cats + a.no:
            a.cats.append(MOODS[w])
        elif w not in MOODS and w not in STOP and len(w) > 2 and not w.isdigit():
            a.words.append((w, True))
    a.cats = [c for c in a.cats if c not in a.no and c != smart.ADULT]
    return a


def heard(a, likes=()):
    """The same in a few words, to show the person."""
    out = ['Like ' + ' and '.join(re.sub(r'\b[a-z]', lambda m: m.group(0).upper(), x) for x in likes)] if likes else []
    out += a.cats
    out += ['No ' + c.lower() for c in a.no]
    if a.format:
        out.append({'MOVIE': 'Movies', 'OVA': 'OVAs'}[a.format])
    if a.length:
        lo, hi = a.length
        out.append('Up to %d episodes' % hi if lo <= 1 else 'Over %d episodes' % (lo - 1) if hi > 999 else 'About %d episodes' % ((lo + hi) // 2))
    if a.years:
        lo, hi = a.years
        out.append('New' if a.new else str(lo) if lo == hi else 'Before %d' % (hi + 1) if lo <= 1900 else 'Since %d' % lo if hi > time.localtime().tm_year else '%ds' % lo)
    out += [t for t, on in (('Dubbed', a.voice == 'dub'), ('Sub only', a.voice == 'sub'), ('Finished', a.status == 'FINISHED'), ('Airing', a.status == 'RELEASING'), ('Hidden gems', a.gems), ('Top rated', a.top), ('For you', a.mine)) if on]
    return out


class Finder:
    """Finds titles for a sentence. One for each person, because it knows what they like."""

    def __init__(self, api, dubs=None):
        self.api, self.catalog, self.dubs = api, api.catalog, dubs
        self.ready, self.taste, self.seen, self.liked, self.who = False, {}, set(), [], None
        self.over, self.off = set(), set()       # shows given up on: their names, and their ids with other seasons

    # ----- getting to know the catalog and the person -----
    def prepare(self):
        rows = self.catalog.load()
        if self.ready or not rows:
            return bool(rows)
        n, count = len(rows), {}
        for r in rows:
            for t in r[TAGS]:
                count[t] = count.get(t, 0) + 1
        self.rare = {t: math.log(n / (1.0 + c)) for t, c in count.items()}
        self.by_id = {r[ID]: r for r in rows}
        self.stems = {}         # a word: the marks of the tags it is in
        for name, sign in self.catalog.sign.items():
            for w in re.findall(r'[a-z]+', name):
                if w not in STOP or w == name:
                    self.stems.setdefault(stem(w), set()).add(sign)
        self.told = {i: {stem(w) for w in c.split()} for i, c in CLUES.items() if i in self.by_id}
        used = {}
        for words in self.told.values():
            for w in words:
                used[w] = used.get(w, 0) + 1
        self.told_rare = {w: math.log((len(self.told) + 1.0) / c) for w, c in used.items()}
        self.ready = True
        return True

    def row_of(self, m):
        """A title that is not in the catalog, as if it were."""
        r = self.by_id.get(m['id'])
        if r:
            return r[TAGS]
        names = [g for g in m.get('genres') or []] + [t['name'] for t in m.get('tags') or [] if (t.get('rank') or 0) >= 50]
        return ''.join({self.catalog.sign[w] for n in names for w in cat.ALSO.get(n, (n.lower(),)) if w in self.catalog.sign})

    def learn(self, history):
        """history: [(media, entry)], everything on the person's lists."""
        who = (len(history), sum(e['progress'] + e['score'] for _, e in history), sum(e['status'] == lists.DROPPED for _, e in history))
        self.seen, self.over = {m['id'] for m, e in history if e['status'] != lists.PLANNED}, lists.dropped(history)
        if who == self.who or not self.prepare():
            return
        taste, scores = {}, [e['score'] for _, e in history if e['score']]
        usual = sum(scores) / float(len(scores)) if len(scores) > 4 else 70
        for m, e in history:
            w = 0 if smart.is_adult(m) else lists.liking(e, usual)
            tags = self.row_of(m) if w else ''
            size = sum(self.rare.get(t, 0) ** 2 for t in tags) ** .5 or 1
            for t in tags:
                taste[t] = taste.get(t, 0) + w * self.rare.get(t, 0) / size
        self.taste = taste
        words = {n.split(' ')[0] for n in self.over}
        self.off = {r[ID] for r in self.catalog.load() if any(n in self.over or smart.split_season(n)[0] in self.over for n in r[NAMES].split('|') if n and n.split(' ', 1)[0] in words)} if words else set()
        self.liked = [m for m in lists.liked(history, 24) if not smart.is_adult(m)]
        worth = [r for r in self.catalog.load() if r[KNOWN] > 6 and r[SCORE]]
        self.scale = sorted(self.fit(r[TAGS]) for r in worth[::5]) if taste else []
        self.who = who

    def fit(self, tags):
        return sum(self.taste.get(t, 0) for t in tags) / (len(tags) + 10) ** .5

    def match(self, m):
        """How well a title fits the person, from 40 to 99, or 0 when Lantern does not know them yet."""
        if not self.scale if self.taste else True:
            return 0
        x, lo, hi = self.fit(self.row_of(m)), 0, len(self.scale)
        while lo < hi:
            mid = (lo + hi) // 2
            lo, hi = (mid + 1, hi) if self.scale[mid] < x else (lo, mid)
        return int(40 + 59 * (lo / float(len(self.scale))) ** 1.3)

    # ----- finding -----
    def concepts(self, a):
        """[(weight, test(row))] for the words that are not categories."""
        out = []
        for w, free in a.words:
            for x in (w.split() if not free else [w]):
                s = stem(x)
                signs, known = self.stems.get(s) or set(), self.told_rare.get(s)
                if not signs and known is None:
                    continue
                weight = max([min(4.5, self.rare[t]) for t in signs] + [known or 0])
                out.append((weight if free else weight * .5, s, signs))
        return out

    def seeds(self, a):
        """The titles named after "like", as rows. Also when one title has an "and" in it."""
        best = lambda name: (self.catalog.by_name(smart.split_season(name)[0], 1) or [(0, None)])[0]
        whole = best(a.whole) if a.likes else (0, None)
        if whole[0] >= 2 or len(a.likes) < 2:
            return [whole[1]] if whole[1] else []
        return [r for r in (best(x)[1] for x in a.likes) if r]

    def suits(self, r, a):
        f = self.catalog.formats[r[cat.FORMAT]]
        if a.years and not a.years[0] <= r[YEAR] <= a.years[1] or a.format and f != a.format or a.status and r[STATUS] != a.status:
            return False
        if a.length and (f == 'MOVIE' and not a.format or not a.length[0] <= r[EPISODES] <= a.length[1]):
            return False
        if any(t in r[TAGS] for c in a.no for t in self.catalog.signs(c)):
            return False
        return not a.voice or not self.dubs or not self.dubs.dub or self.dubs.suits({'idMal': r[cat.MAL], 'status': r[STATUS]}, a.voice)

    def rank(self, a, seeds, limit=48):
        """The rows that fit best: how much of what was said they have, how well they are liked, and the person's taste."""
        cats, said = [(c, self.catalog.signs(c)) for c in a.cats], self.concepts(a)
        want = {}
        for r in seeds:
            for t in r[TAGS]:
                want[t] = want.get(t, 0) + self.rare[t] ** 2 / len(seeds) * (1 + (sum(t in s[TAGS] for s in seeds) > 1))
        full = sum(w for w, _, _ in said) + 2.5 * len(cats)
        firsts, roots = self.catalog.firsts(), ['|' + smart.split_season(r[NAMES].split('|')[1])[0] for r in seeds]
        out = []
        for r in self.catalog.load():
            told = self.told.get(r[ID], ())
            if r[KNOWN] < 4 and not told or any(x in r[NAMES] for x in roots) or r[ID] in self.off or not self.suits(r, a):
                continue
            tags, score, sure = r[TAGS], 0.0, 0
            if full:
                got = sum(2.5 for _, signs in cats if any(t in tags for t in signs))
                for w, s, signs in said:
                    if s in told:
                        got += w
                        sure += w * (1.1 if any(t in tags for t in signs) else 1)
                    elif any(t in tags for t in signs):
                        got += w * .75
                part = got / full
                if part < (.5 if seeds or len(said) + len(cats) > 2 else .74) and sure < 4:
                    continue
                score += 3 * part + .5 * min(sure, 12)
            if want:
                score += 9 * sum(want[t] for t in tags if t in want) / (sum(want.values()) * (len(tags) + 14) / 40.0)
            if sure < 4 and (r[ID] not in firsts or self.catalog.formats[r[cat.FORMAT]] == 'SPECIAL' or r[MINUTES] < 5):
                continue        # each series once, from where it begins
            if a.gems and not (r[KNOWN] <= 7 and r[SCORE] >= 71):
                continue
            score += (1.6 if a.top else .7) * r[SCORE] / 100.0 + (0 if a.gems else .4) * r[KNOWN] / 10.0
            if self.scale if self.taste else False:
                score += (1.6 if a.mine else .5) * max(-1, min(1, self.fit(tags) / (abs(self.scale[-1]) or 1)))
            out.append((score, r))
        out.sort(key=lambda x: -x[0])
        return [r for _, r in out[:limit]]

    def search(self, text, cats=(), online=True):
        """{items: [(media, why)], heard: [...], more: (name, [media]) or None}. Titles the person has seen come up only when they are asked for by name."""
        a = understand(text)
        a.cats += [c for c in cats if c not in a.cats and c != smart.ADULT]
        if not self.prepare():      # the catalog is not here yet
            p = smart.parse(text)
            return {'items': [(m, '') for m in self.api.look_up(p)], 'heard': [smart.understood(p)] if smart.understood(p) else [], 'more': None}
        seeds = self.seeds(a)
        words, named, firsts = a.title.split(), [], self.catalog.firsts()
        if a.title and not a.likes and not a.mine:
            named = [(s, r) for s, r in self.catalog.by_name(a.title, 40, len(words) < 5) if (s >= 1 or s > .8) and (a.plain and not (a.years or a.format) or self.suits(r, a))]
            named.sort(key=lambda x: (-round(x[0], 1), x[1][ID] not in firsts, -self.catalog.weight(x[1])))
        theme = bool(a.cats) or a.title in self.catalog.sign        # "robots" asks for a kind, unless a title is called just that
        sure = bool(named) and (named[0][0] == 3 or named[0][0] >= 2 and len(a.title) > 3 and not theme)
        fixed = (a.years, a.format, a.length, a.status, a.voice)
        only = sure and a.plain and not cats and (len(words) > 1 or not a.cats and not self.stems.get(stem(a.title)))
        found = [] if only else self.rank(a, seeds) if seeds or a.cats or self.concepts(a) or any(fixed) or a.gems or a.top or a.mine or a.no else []
        by_clue = [r for r in found if sum(self.told_rare.get(s, 0) for _, s, _ in self.concepts(a) if s in self.told.get(r[ID], ())) > 5]
        ids = ([r[ID] for _, r in named[:24]] if sure or not found else []) + [r[ID] for r in by_clue] + [r[ID] for r in found if r[ID] not in self.seen]
        if named and not sure:
            ids += [r[ID] for _, r in named[:12]]
        extra, problem = [], None
        try:
            if a.title and not a.likes and a.plain and len(words) < 6 and not by_clue:      # newer titles than the catalog has
                extra = self.api.search(a.title)
            elif a.new or a.years and a.years[1] > 2025:
                extra = [m for m in self.api.browse(1, a.cats[:2], {'year': a.years, 'type': [a.format] if a.format else None, 'length': a.length}, 'POPULARITY_DESC')[0] if m['id'] not in self.seen]
            got = self.api.details(list(dict.fromkeys(ids))[:60])
        except api_mod.ApiError as e:
            if not extra:
                raise
            got, problem = [], e
        names = {m['id'] for m in extra}
        exact = [m for m in extra if a.title and any(smart.norm(n) == a.title or smart.split_season(smart.norm(n))[0] == a.title for n in smart.names(m))]
        rest = [m for m in extra if m not in exact]
        order = exact + (rest + got if a.new or not found else got + rest)
        out, have = [], set()
        for m in order:
            if m['id'] not in have and not smart.is_adult(m) and (m['id'] in names or a.format is None or m.get('format') == a.format):
                have.add(m['id'])
                out.append((m, self.why(m, a, seeds)))
        return {'items': out[:60], 'heard': heard(a, ([a.whole] if len(seeds) == 1 else a.likes) if seeds else ()), 'more': self.more(out[0][0]['id'], a, out) if out and (sure or by_clue) else None, 'problem': problem}

    def why(self, m, a, seeds):
        """What of the question this title answers."""
        r, bits = self.by_id.get(m['id']), []
        if not r:
            return ''
        told = self.told.get(m['id'], ())
        for _, s, signs in self.concepts(a):
            w = next((x for x, _ in a.words if stem(x.split()[-1]) == s), s)
            if (s in told or any(t in r[TAGS] for t in signs)) and w not in bits:
                bits.append(w)
        if seeds:
            both = sorted((t for t in r[TAGS] if any(t in s[TAGS] for s in seeds)), key=lambda t: -self.rare[t])
            bits += [n for n in (self.catalog.tags[ord(t) - 0x100] for t in both[:9]) if len(n) < 26 and re.match(r'[a-z -]+$', n)][:3]
        return ', '.join(bits[:4])

    def more(self, i, a, out):
        """After a search by name: titles related to the first one that also fit this person."""
        r = self.by_id.get(i)
        if not r:
            return None
        b, have = Ask(''), {m['id'] for m, _ in out}
        ids = [x[ID] for x in self.rank(b, [r], 40) if x[ID] not in self.seen and x[ID] not in have][:18]
        try:
            return ('If you like %s' % smart.names(out[0][0])[0], self.api.details(ids)) if ids else None
        except api_mod.ApiError:
            return None

    # ----- something to start from -----
    def ideas(self, day=None):
        """Things to ask, from what the person likes. Others each day."""
        pick, out = random.Random('%s %s' % (day or time.strftime('%Y%j'), self.who)), []
        short = lambda m: re.split(r': | - | -|- | Season| \(', smart.names(m)[0])[0].strip()
        liked = [short(m) for m in self.liked[:14] if smart.names(m) and len(short(m)) < 26]
        pick.shuffle(liked)
        if len(liked) > 2:
            fans = [c for c, _, _ in smart.categories() if sum(smart.in_category(m, c) for m in self.liked) > len(self.liked) * .3 and c not in ('Shounen', 'Seinen', 'Shoujo', 'Josei', 'Adult casts', 'Action', 'Drama')]
            pick.shuffle(fans)
            out = ['Like %s but %s' % (liked[0], pick.choice(['funnier', 'darker', 'shorter', 'calmer', 'more romantic'])), '%s meets %s' % (liked[1], liked[2]), 'Hidden gems for me']
            out[1] = 'Like %s and %s' % (liked[1], liked[2])
            if fans:
                out.append('%s from the %s' % (fans[0], pick.choice(['90s', '2000s', '2010s'])))
                out.append('New %s, dubbed' % fans[-1].lower())
        out += pick.sample(['The one with the octopus teacher', 'A guy writes names in a notebook', 'Short and cozy', 'A movie that will make me cry', 'Brothers who lost their bodies to alchemy', 'Mind games without romance',
                            'Boy with a ninja fox inside him', 'Funny isekai under 13 episodes', 'Classic space adventure', 'Volleyball'], 8 - len(out[:5]))
        return out[:8]

    def discover(self):
        """[{key, name, items: [(media, why)]}] for the page before anything is asked."""
        if not self.prepare():
            return []
        day, rows, used = time.strftime('%Y%j'), [], set(self.seen)
        pick, seeds = random.Random('%s %s' % (day, self.who)), [self.by_id[m['id']] for m in self.liked if m['id'] in self.by_id]

        def add(key, name, found, count=16):
            ids = [r[ID] for r in found if r[ID] not in used][:count]
            if len(ids) > 4:
                used.update(ids)
                rows.append((key, name, ids))
        named = {m['id']: smart.names(m)[0] for m in self.liked}
        for r in pick.sample(seeds[:10], min(2, len(seeds))):
            add('because', 'Because you liked %s' % named[r[ID]], self.rank(Ask(''), [r], 40))
        a = Ask('')
        a.gems = a.mine = True
        add('gems', 'Hidden gems for you' if seeds else 'Hidden gems', self.rank(a, []) if not seeds else sorted(self.rank(a, [], 90), key=lambda r: -self.fit(r[TAGS])))
        a = Ask('')
        a.length, a.mine, a.top = (1, 13), True, True
        weekend = self.rank(a, [], 70)
        pick.shuffle(weekend)
        add('weekend', 'Finish it this weekend', sorted(weekend[:36], key=lambda r: -self.fit(r[TAGS])))
        if seeds:
            rare = sorted((c for c, _, _ in smart.categories() if c not in ('Adult casts', 'Josei', 'Shounen', 'Seinen', 'Shoujo')), key=lambda c: sum(self.taste.get(t, 0) for t in self.catalog.signs(c)))
            c = pick.choice(rare[:12])
            a = Ask('')
            a.cats, a.top = [c], True
            add('away', 'Something different: %s' % c.lower(), self.rank(a, []))
        else:
            a = Ask('')
            a.top = True
            add('top', 'Loved by almost everyone', self.rank(a, []))
        details = {m['id']: m for m in self.api.details([i for _, _, ids in rows for i in ids], 2 * 86400)}
        out = [{'key': k, 'name': n, 'items': [lists.trim(details[i]) for i in ids if i in details]} for k, n, ids in rows]
        season = [m for m in self.api.browse(1, (), {}, 'POPULARITY_DESC', season=season_now())[0] if m['id'] not in used and not lists.series(m) & self.over]
        season.sort(key=lambda m: -(self.match(m) or (m.get('popularity') or 0) / 1e4))
        out.insert(min(1, len(out)), {'key': 'season', 'name': 'This season, your kind of thing' if seeds else 'This season', 'items': [lists.trim(m) for m in season[:16]]})
        return [r for r in out if r['items']]


def season_now(now=None):
    t = time.localtime(now)
    return ['WINTER', 'SPRING', 'SUMMER', 'FALL'][(t.tm_mon - 1) // 3], t.tm_year


class Page:
    """The rows and ideas on disk, so that the page opens at once. Worked out again each day, and when the lists changed."""

    def __init__(self, folder):
        self.path = folder.rstrip('/') + '/discover.json'
        try:
            self.d = api_mod.read_json(self.path)
        except (OSError, ValueError):
            self.d = {}

    def fresh(self, finder):
        return self.d.get('day') == time.strftime('%Y%j') and self.d.get('who') == list(finder.who or ()) and bool(self.d.get('rows'))

    def refresh(self, finder):
        """True if there is something new."""
        if self.fresh(finder):
            return False
        rows = finder.discover()
        if rows:
            self.d = {'day': time.strftime('%Y%j'), 'who': list(finder.who or ()), 'rows': rows, 'ideas': finder.ideas()}
            api_mod.write_json(self.path, self.d)
        return bool(rows)
