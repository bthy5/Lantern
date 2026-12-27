"""Episodes seen, as noticed while they play, and which add-on worked for a show. No Kodi imports.

The background service writes here while something plays and the window reads it, so every change reads the
file again first."""
import os
import time

from . import api as api_mod
from . import lists
from . import smart

WEEK = 7 * 86400


def aired(m, now=None):
    """How many episodes are out. Details kept from last month still work: new ones come weekly."""
    now, nxt, total = now or time.time(), m.get('nextAiringEpisode') or {}, m.get('episodes') or 0
    if m.get('status') == 'NOT_YET_RELEASED' and not (nxt.get('airingAt') and nxt['airingAt'] <= now):
        return 0
    if nxt.get('episode'):
        at = nxt.get('airingAt') or 0
        n = nxt['episode'] - 1 if at > now else nxt['episode'] + int((now - at) // WEEK) if at else nxt['episode'] - 1
        return min(n, total) if total else n
    return total or 9999


def last_aired(m, now=None):
    """When the newest episode came out, for titles that are still airing, or 0."""
    now, at = now or time.time(), (m.get('nextAiringEpisode') or {}).get('airingAt') or 0
    if not at:
        return 0
    return at - WEEK if at > now else at + int((now - at) // WEEK) * WEEK


def series(m):
    """One name for every season of a show, so an add-on that worked for one is tried for the next."""
    for n in smart.names(m):
        base = smart.split_season(smart.norm(n))[0]
        if base:
            return base
    return str(m['id'])


class Progress:
    def __init__(self, folder):
        self.path = os.path.join(folder, 'progress.json')
        self.load()

    def load(self):
        try:
            self.d = api_mod.read_json(self.path)
        except (OSError, ValueError):
            self.d = {}
        for k in ('eps', 'ways', 'log'):
            self.d.setdefault(k, {})
        return self

    def change(self, fn):
        self.load()
        out = fn(self.d)
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        api_mod.write_json(self.path, self.d)
        return out

    def get(self, m):
        return self.d['eps'].get(str(m['id'])) or {}

    def touch(self, d, m, addon, folder, now):
        r = d['eps'].setdefault(str(m['id']), {'seen': 0})
        r.update(media=lists.trim(m), at=now, hide=False)
        if addon:       # watched in a streaming app, the way back to the add-on stays
            r['addon'] = addon
        if folder:
            r['folder'] = folder
        return r

    def record(self, m, ep, addon='', folder='', now=None):
        """An episode was watched to the end. Returns (whether that is news, whether the title is finished)."""
        now = now or time.time()

        def do(d):
            r = self.touch(d, m, addon, folder, now)
            news = ep > r['seen']
            r['seen'], r['part'] = max(ep, r['seen']), None
            month = d['log'].setdefault(time.strftime('%Y-%m', time.localtime(now)), {})
            month[str(m['id'])] = month.get(str(m['id']), 0) + 1
            whole = m.get('episodes') or (1 if m.get('format') == 'MOVIE' else 0)
            done = bool(news and whole and r['seen'] >= whole)
            if done:
                d['ask'] = m['id']
            return news, done
        return self.change(do)

    def partly(self, m, ep, left, addon='', folder='', now=None):
        """Stopped in the middle. left: minutes to go."""
        def do(d):
            self.touch(d, m, addon, folder, now or time.time())['part'] = {'ep': ep, 'left': max(1, int(round(left)))}
        self.change(do)

    def set_seen(self, m, seen):
        """The person says how many episodes they have seen."""
        def do(d):
            r = d['eps'].setdefault(str(m['id']), {'at': time.time()})
            r.update(media=lists.trim(m), seen=int(seen), part=None, hide=False, said=True)
        self.change(do)

    def hide(self, m):
        def do(d):
            r = d['eps'].setdefault(str(m['id']), {'at': 0, 'seen': 0, 'media': lists.trim(m)})
            r['hide'] = True
        self.change(do)

    def forget(self, m):
        self.change(lambda d: d['eps'].pop(str(m['id']), None))

    def asked(self):
        """The title that was just finished, once, so Lantern can ask how it was."""
        i = self.d.get('ask')
        if i:
            self.change(lambda d: d.pop('ask', None))
        return (self.d['eps'].get(str(i)) or {}).get('media') if i else None

    # ----- what worked -----
    def way(self, m):
        return self.d['ways'].get(series(m)) or {}

    def set_way(self, m, **way):
        if self.way(m) != way:
            self.change(lambda d: d['ways'].__setitem__(series(m), way))


def after(r, seen):
    """The episode to go on with."""
    part = r.get('part') or {}
    return part['ep'] if part.get('ep', 0) > seen else seen + 1
