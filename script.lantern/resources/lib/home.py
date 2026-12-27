"""The rows that are about the person: what to go on with, what is newly out, and seasons they missed.
Works from what is on the device, and refresh() brings that up to date. No Kodi imports."""
import json
import os
import time

from . import api as api_mod
from . import lists
from . import progress
from . import smart

LIMIT = 20
ROWS = [('continue', 'Continue watching'), ('new', 'New episodes'), ('sequels', 'Next seasons you have not seen')]


class Home:
    def __init__(self, folder):
        self.path = os.path.join(folder, 'home.json')
        try:
            self.d = api_mod.read_json(self.path)
        except (OSError, ValueError):
            self.d = {}
        for k, v in (('cards', {}), ('sequels', []), ('done', []), ('at', 0)):
            self.d.setdefault(k, v)

    @staticmethod
    def watching(entries, saved):
        """Titles whose next episode matters: being watched, or in My list and not started."""
        state = {str(m['id']): e['status'] for m, e in entries}
        return [str(m['id']) for m, e in entries if e['status'] == lists.NOW] + [i for i in saved if state.get(i) in (None, lists.PLANNED)]

    def refresh(self, api, entries, saved, now=None):
        """Asks AniList what is out by now. True if something changed."""
        now, before = now or time.time(), json.dumps([self.d['cards'], self.d['sequels']], sort_keys=True)
        ids, cards = sorted({int(i) for i in self.watching(entries, saved)})[:200], {}
        for n in range(0, len(ids), 50):
            cards.update((str(m['id']), lists.trim(m)) for m in api.page(ttl=1500, id_in=ids[n:n + 50])[0])
        self.d['cards'] = cards
        done = sorted(m['id'] for m, e in entries if e['status'] == lists.DONE and not smart.is_adult(m))
        if done != self.d['done'] or now - self.d['at'] > 86400:
            self.d['sequels'], self.d['done'], self.d['at'] = missed(api, entries, done), done, now
        changed = json.dumps([self.d['cards'], self.d['sequels']], sort_keys=True) != before
        if changed or self.d['at'] == now:
            api_mod.write_json(self.path, self.d)
        return changed

    def rows(self, entries, eps, saved, adult=False, now=None):
        """{'continue', 'new', 'sequels'}, each [(media, badge, how much of it has been seen from 0 to 1)]."""
        now, go_on, new = now or time.time(), [], []
        known = {str(m['id']) for m, _ in entries}
        fresh = lambda i, m: dict(m, **self.d['cards'].get(i, {}))
        for n, (m, e) in enumerate(entries):
            i = str(m['id'])
            if e['status'] != lists.NOW or e.get('left') or not adult and smart.is_adult(m):
                continue
            m, r = fresh(i, m), eps.get(i) or {}
            out, nxt, part = progress.aired(m, now), progress.after(r, e['progress']), r.get('part') or {}
            if nxt > out:
                continue        # up to date: nothing to watch yet
            half = part.get('ep') == nxt
            when = progress.last_aired(m, now)
            if not half and nxt == out and now - when < progress.WEEK:
                new.append((when, m, 'Episode %d is out' % nxt, 0))
            elif not r.get('hide'):
                name = 'Movie' if m.get('format') == 'MOVIE' else 'Episode %d' % nxt
                total = m.get('episodes') or (out if out < 9999 else 0)
                go_on.append((-(r.get('at') or 0), n, m, name + ('  \u00b7  %d min left' % part['left'] if half else '  \u00b7  %d of %d seen' % (e['progress'], total) if total > 1 and e['progress'] else ''),
                              min(1.0, e['progress'] / float(total)) if total else 0))
        state = {str(m['id']): e['status'] for m, e in entries}
        for i, m in saved.items():
            m = fresh(i, m)
            when, out = progress.last_aired(m, now), progress.aired(m, now)
            if state.get(i) in (None, lists.PLANNED) and out and now - when < progress.WEEK and (adult or not smart.is_adult(m)):
                new.append((when, m, 'Episode %d is out' % out, 0))
        go_on.sort(key=lambda x: x[:2])
        new.sort(key=lambda x: -x[0])
        later = [(m, b, 0) for m, b in self.d['sequels'] if str(m['id']) not in known and str(m['id']) not in saved]
        return {'continue': [x[2:] for x in go_on[:LIMIT]], 'new': [x[1:] for x in new[:LIMIT]], 'sequels': later[:LIMIT]}


def missed(api, entries, done):
    """[(media, badge)]: what follows titles the person finished and is not on any of their lists. Newest first."""
    known, name = {m['id'] for m, _ in entries}, {m['id']: smart.names(m)[0] for m, _ in entries if smart.names(m)}
    after = {}
    for i, following in api.sequels(done).items():
        for j in following:
            if j not in known:
                after.setdefault(j, i)
    ids, out = sorted(after), []
    for n in range(0, len(ids), 50):
        out += api.page(ttl=86400, id_in=ids[n:n + 50])[0]
    out = [m for m in out if m.get('status') in ('FINISHED', 'RELEASING') and m.get('format') != 'MUSIC']
    date = lambda m: tuple((m.get('startDate') or {}).get(k) or 0 for k in ('year', 'month', 'day'))
    rows = []
    for m in sorted(out, key=date, reverse=True):
        season = max([smart.split_season(smart.norm(n))[1] or 1 for n in smart.names(m)] or [1])
        badge = 'Movie' if m.get('format') == 'MOVIE' else 'Season %d' % season if season > 1 else 'Sequel'
        rows.append((dict(lists.trim(m), why='Comes after %s, which you finished.' % name[after[m['id']]] if after[m['id']] in name else ''), badge))
    return rows


def prepare(folder, api, entries, saved):
    """Called in the background, so that Home opens with this already known."""
    return Home(folder).refresh(api, entries, saved)
