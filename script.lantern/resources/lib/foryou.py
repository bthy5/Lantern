"""Works out For you and keeps the result on disk, so the page can open at once. Used by the window and by the
background service. No Kodi imports: settings come in through get(name)."""
import math
import os
import random
import time

from . import accounts
from . import api as api_mod
from . import lists
from . import smart

FRESH = 3600


def mal_file(folder):
    return os.path.join(folder, 'mal-export.json')


def sent_file(folder):
    """A stamp of the uploaded MyAnimeList list, or an empty string."""
    try:
        return str(os.path.getmtime(mal_file(folder)))
    except OSError:
        return ''


def sources(folder, get, log=lambda text: None):
    """(where to read each list from, the signed-in accounts)."""
    use = {s: (get(s).strip(), '') for s in ('anilist', 'mal', 'kitsu')}
    helper = lists.helper_address(folder)
    if use['mal'][0]:
        use['mal'] = (use['mal'][0], get('malkey').strip() or helper)
    acc = accounts.Accounts(folder, helper)
    for s, name in acc.names().items():
        if use[s][0] == name:
            try:
                token = acc.use(s, lambda t: t)
                use[s] = (name, token if s == 'anilist' else 'Bearer ' + token)
            except (OSError, ValueError, KeyError, accounts.SignIn) as e:
                log('%s access: %s' % (s, type(e).__name__))      # the public list may still be readable
    use['malfile'] = (sent_file(folder), mal_file(folder))
    return use, acc


def work_out(api, history, pool=(), log=lambda text: None):
    """[(media, match percent)], best first. history: [(media, entry)]."""
    history = [(m, e) for m, e in history if not smart.is_adult(m)]
    if not any(e['status'] != lists.PLANNED for _, e in history):
        return []
    pool = list(pool)
    if len(pool) < 200:
        pool += api.load_index()
    if len(pool) < 200:         # the title index is still being built
        for p in (1, 2, 3):
            pool += api.page(page=p, sort=['POPULARITY_DESC'])[0]
    try:
        extra, votes = api.suggested_by_fans(lists.liked(history))
    except api_mod.ApiError as e:
        log(str(e))
        extra, votes = [], {}
    try:
        extra += from_catalog(api, history) or to_taste(api, history, pool)
    except api_mod.ApiError as e:
        log(str(e))
    return lists.recommend(history, extra + pool, votes)


def from_catalog(api, history, count=150):
    """The best of the whole catalog for this person, as AniList has them."""
    worth = api.catalog.worth()
    return api.details([m['id'] for m, _ in lists.recommend(history, worth, limit=count)], 2 * 86400) if worth else []


def to_taste(api, history, pool, count=4):
    """While the catalog is not there yet. Well rated titles from the categories this person likes more than most do. A few small requests every other day."""
    fans, names = lists.liked(history, 20), [c for c, _, _ in smart.categories()]
    share = lambda media, c: sum(smart.in_category(m, c) for m in media) / float(len(media) or 1)
    weight = {c: share(fans, c) * math.log(2 + 1 / (share(pool, c) + .02)) for c in names}
    out = []
    for c in sorted((c for c in names if weight[c]), key=lambda c: -weight[c])[:count]:
        out += api.browse(1, [c], {'score': 70}, 'POPULARITY_DESC', ttl=2 * 86400)[0]
    return out


def for_mood(api, cats, length, log=lambda text: None):
    """Well rated titles to choose a surprise from."""
    today = api.catalog.mood(cats, length, seed='%d %s %s' % (time.time() // 86400, cats, length))
    f, out = {'score': 72, 'type': ['MOVIE'] if length == 'movie' else None, 'length': length if length and length != 'movie' else None}, []
    try:
        if today:
            return api.details(today)
        for c in cats[:2] or [None]:
            out += api.browse(1, [c] if c else (), f, 'POPULARITY_DESC', ttl=86400)[0]
    except api_mod.ApiError as e:
        log(str(e))
    return out


class Saved:
    def __init__(self, folder, get):
        self.path = os.path.join(folder, 'foryou.json')
        self.who = [get(s).strip().lower() for s in ('anilist', 'mal', 'kitsu')] + [sent_file(folder)]
        try:
            self.d = api_mod.read_json(self.path)
            if self.d['who'] != self.who:       # other accounts, other taste
                raise ValueError
            self.rows = [(m, p) for m, p in self.d['rows']]
        except (OSError, ValueError, KeyError, TypeError):
            self.d, self.rows = {}, []

    @staticmethod
    def marks(marked):
        return sorted([i, x.get('score') or 0] for i, x in marked.items())

    def current(self, marked, age=FRESH, now=None):
        return bool(self.d) and 0 <= (now or time.time()) - self.d['at'] < age and self.d['marks'] == self.marks(marked)

    def write(self, rows, marked):
        self.rows = rows
        self.d = {'who': self.who, 'marks': self.marks(marked), 'at': time.time(), 'rows': rows}
        api_mod.write_json(self.path, self.d)


def prepare(folder, api, get, marked, log=lambda text: None):
    """Called in the background. Returns True if the page was worked out again."""
    saved = Saved(folder, get)
    if saved.current(marked, 6 * FRESH) or not (marked or any(saved.who)):
        return False
    history = lists.History(folder, api)
    history.refresh(sources(folder, get, log)[0])
    rows = work_out(api, history.all(marked), log=log)
    if rows:
        saved.write(rows, marked)
    return bool(rows)


MOODS = [('Anything', '', ()), ('Make me laugh', 'Comedy', ('Comedy',)), ('Something exciting', 'Action and adventure', ('Action', 'Adventure', 'Super powers')),
         ('Cozy and warm', 'Slice of life, found family', ('Slice of life', 'Cozy and healing', 'Found family')), ('Love', 'Romance', ('Romance',)),
         ('Another world', 'Isekai and fantasy', ('Isekai', 'Fantasy', 'Reincarnation')), ('Dark and twisted', 'Thrillers, horror, mind games', ('Psychological', 'Thriller', 'Horror', 'Crime')),
         ('Make me cry', 'Drama and tragedy', ('Tearjerkers', 'Drama'))]
TIMES = [('Any length', '', None), ('One evening', 'A movie', 'movie'), ('A few evenings', 'Up to 13 episodes', (1, 13)), ('A couple of weeks', '14 to 26 episodes', (14, 26)), ('A long journey', 'Over 26 episodes', (27, 9999))]


def series(m):
    return {smart.split_season(smart.norm(n))[0] for n in smart.names(m)} - {''}


def surprise(rows, pool, entries, cats=(), length=None, had=(), pick=None):
    """One title the person has not seen, mostly from their own picks. rows: For you, [(media, match)]. had: ones shown already.
    entries: everything on the person's lists. Neither those nor other seasons of them come up. Returns None when nothing fits."""
    pick = pick or random.random
    known, shows = {m['id'] for m, _ in entries}, set().union(*(series(m) for m, _ in entries))

    def ok(m):
        n = m.get('episodes') or 0
        if m['id'] in known or m['id'] in had or smart.is_adult(m) or m.get('status') not in ('FINISHED', 'RELEASING') or m.get('format') in ('MUSIC', 'SPECIAL'):
            return False
        if max(smart.split_season(smart.norm(x))[1] or 1 for x in smart.names(m) or ['x']) > 1:
            return False        # nobody wants to start with a second season
        if series(m) & shows:
            return False
        if length and (m.get('format') != 'MOVIE' if length == 'movie' else m.get('format') == 'MOVIE' or not length[0] <= n <= length[1]):
            return False
        return not cats or any(smart.in_category(m, c) for c in cats)
    bag = {m['id']: (m, (p / 100.0) ** 4) for m, p in rows if ok(m)}
    for m in pool:
        if m['id'] not in bag and (m.get('averageScore') or 0) >= 72 and ok(m):
            bag[m['id']] = (dict(m, why='Viewers rate this %d%%.' % m['averageScore']), .12 if rows else (m['averageScore'] / 100.0) ** 4)
    at = pick() * sum(w for _, w in bag.values())
    for m, w in bag.values():
        at -= w
        if at <= 0:
            return m
    return None
