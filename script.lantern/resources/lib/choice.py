"""What the person asked to see: sorting, categories and filters, for any page. No Kodi imports."""
from . import smart

KINDS = [('sort', 'Sort by', 'sort'), ('cats', 'Categories', 'tiles'), ('voice', 'Dub or sub', 'mic'), ('type', 'Type', 'film'), ('status', 'Airing', 'clock'), ('length', 'Length', 'length'),
         ('year', 'Year', 'calendar'), ('score', 'Rating', 'star'), ('unseen', 'Already watched', 'eye')]
VOICES = [('Either', None), ('Dubbed in English', 'dub'), ('Sub only', 'sub')]
HELP = {'voice': 'Remembered from page to page', 'sort': 'Pick one', 'cats': 'Titles must fit every one you tick', 'type': 'Tick as many as you like', 'status': 'Pick one', 'length': 'Pick one', 'year': 'Pick one',
        'score': 'What AniList viewers think', 'unseen': 'From Watched and your accounts'}
MANY = ('cats', 'type')
TYPES = [t for t in smart.TYPES if t[1]] + [('Specials', 'SPECIAL')]
SCORES = [('Any rating', None), ('60% and up', 60), ('70% and up', 70), ('75% and up', 75), ('80% and up', 80), ('85% and up', 85)]
UNSEEN = [('Show them', None), ('Hide them', True)]


class Choice:
    def __init__(self, first='Trending', sort='TRENDING_DESC', cats=(), adult=False, fixed=(), sorts=None):
        """first: what no sorting is called, on pages that have an order of their own. fixed: kinds this page does not offer."""
        self.sorts = sorts or ([(first, None)] + [s for s in smart.SORTS if s[1] != 'TRENDING_DESC'] if sort is None else list(smart.SORTS))
        self.usual, self.adult, self.fixed = sort, adult, fixed
        self.d = {'sort': sort, 'cats': list(cats), 'type': [], 'status': None, 'length': None, 'year': None, 'score': None, 'unseen': None, 'voice': None}

    def kinds(self):
        return [k for k in KINDS if k[0] not in self.fixed]

    def options(self, kind):
        """[(label, value, note)]"""
        if kind == 'cats':
            return [(n, n, g) for n, g, _ in smart.categories(self.adult or smart.ADULT in self.d['cats'])]
        rows = {'sort': self.sorts, 'type': TYPES, 'status': smart.STATUSES, 'length': smart.LENGTHS, 'year': smart.year_choices(), 'score': SCORES, 'unseen': UNSEEN, 'voice': VOICES}[kind]
        return [(n, v, '') for n, v in rows]

    def has(self, kind, value):
        return value in self.d[kind] if kind in MANY else self.d[kind] == value

    def pick(self, kind, value):
        if kind in MANY:
            mine = self.d[kind]
            mine.remove(value) if value in mine else mine.append(value)
        else:
            self.d[kind] = value

    def is_on(self, kind):
        return self.d[kind] != self.usual if kind == 'sort' else bool(self.d[kind])

    def text(self, kind):
        names = [n for n, v, _ in self.options(kind) if self.has(kind, v)]
        return ', '.join(names) or 'Any'

    def tokens(self):
        """The filters in use, one by one: [(kind, value, label)]."""
        out = []
        for kind, _, _ in self.kinds():
            if kind != 'sort' and self.is_on(kind):
                for n, v, _ in self.options(kind):
                    if v is not None and self.has(kind, v):
                        out.append((kind, v, 'Not watched' if kind == 'unseen' else 'Dubbed' if v == 'dub' else n.replace(' episodes', ' eps').replace(' and up', '+')))
        return out

    def drop(self, kind, value):
        if kind in MANY:
            self.d[kind] = [v for v in self.d[kind] if v != value]
        else:
            self.d[kind] = None

    def clear(self, keep_sort=False):
        for k in self.d:
            if k != 'sort':
                self.d[k] = [] if k in MANY else None
            elif not keep_sort:
                self.d[k] = self.usual

    @property
    def filters(self):
        return {k: self.d[k] for k in ('type', 'status', 'length', 'year', 'score')}
