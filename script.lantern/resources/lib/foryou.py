"""Works out For you and keeps the result on disk, so the page can open at once. Used by the window and by the
background service. No Kodi imports: settings come in through get(name)."""
import os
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
    return lists.recommend(history, extra + pool, votes)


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
