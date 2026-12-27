"""Works out what is on one of the person's lists and missing on another. No Kodi imports.
It only fills gaps and moves things forward. Nothing is taken off a list, set back, or rated over."""
import os
import time

from . import accounts
from . import lists
from . import smart

SAME = 'Your lists already match.'
AGAIN = 6 * 3600
ADD, FORWARD, RATE = 'add', 'forward', 'rate'
WORDS = {lists.DONE: 'watched', lists.NOW: 'watching', lists.PAUSED: 'on hold', lists.DROPPED: 'dropped', lists.PLANNED: 'plan to watch'}


def plan(history, everything, saved, signed):
    """{service: [(why, media, change)]} and how many titles MyAnimeList has no number for.
    everything: [(media, entry)] from all lists and Lantern itself. saved: My list, {id: media}. signed: services that can be updated."""
    known = {m['id'] for m, _ in everything}
    rows = list(everything) + [(m, lists.entry(lists.PLANNED)) for m in saved.values() if m['id'] not in known]
    out, lost = {s: [] for s in signed}, 0
    for m, e in rows:
        if smart.is_adult(m):
            continue
        done, total = e['status'] == lists.DONE, m.get('episodes') or 0
        seen = max(e['progress'], total) if done else min(e['progress'], total) if total else e['progress']
        for s in signed:
            mid = m['id'] if s == 'anilist' else m.get('idMal')
            have = history.d['lists'][s]['entries'].get(str(m['id']))
            if not mid:
                lost += 1
                continue
            change = {'service': s, 'id': int(mid), 'as': e['status'], 'done': done, 'seen': int(seen), 'score': int(e['score'] or 0), 'careful': True, 'late': True}
            if e.get('when') and done:
                change['when'] = e['when']
            if not have:
                out[s].append((ADD, m, change))
            elif have['status'] != lists.DONE and (done or lists.RANK[e['status']] > lists.RANK[have['status']] == 1 or e['status'] == lists.NOW and seen > have['progress']):
                out[s].append((FORWARD, m, dict(change, score=0) if have['score'] else change))
            elif have['status'] == lists.DONE and e['score'] and not have['score']:
                out[s].append((RATE, m, dict(change, **{'as': 'score'})))
    return out, lost


def summary(changes):
    """One line for each service."""
    say = lambda n, one, many: '%d %s' % (n, one if n == 1 else many) if n else ''
    out = []
    for s, rows in changes.items():
        n = lambda why: sum(1 for r in rows if r[0] == why)
        bits = [x for x in (say(n(ADD), 'title to add', 'titles to add'), say(n(FORWARD), 'to move forward', 'to move forward'), say(n(RATE), 'rating to fill in', 'ratings to fill in')) if x]
        out.append('%s: %s' % (accounts.LABEL[s], ', '.join(bits) or 'nothing to change'))
    return out


def details(changes, lost=0):
    """Every change, to read through first."""
    out = []
    for s, rows in changes.items():
        out.append('%s (%d)\n' % (accounts.LABEL[s].upper(), len(rows)) + ('\n'.join('- %s: %s' % (smart.names(m)[0], tell(why, c)) for why, m, c in rows) or 'Nothing to change.'))
    if lost:
        out.append('%d of your titles have no page on MyAnimeList, so they stay where they are.' % lost)
    return '\n\n'.join(out) + '\n'


def tell(why, c):
    rate = 'rating %d%%' % c['score'] if c['score'] else ''
    if why == RATE:
        return rate
    what = WORDS[c['as']] + (', %d seen' % c['seen'] if c['as'] in (lists.NOW, lists.PAUSED, lists.DROPPED) and c['seen'] else '')
    return ('add as ' if why == ADD else 'change to ') + what + (', ' + rate if rate else '')


def work_out(history, everything, saved, folder, get, helper=''):
    """(changes, lost, what to say instead). The lists must have been read just now."""
    acc = accounts.Accounts(folder, helper)
    signed = [s for s in ('anilist', 'mal') if s in acc.names()]
    if not signed:
        return {}, 0, 'Sign in to AniList or MyAnimeList first, under Accounts.'
    if get('report') == 'false':
        return {}, 0, 'Turn on Update my accounts first.'
    if history.problems or any(s not in history.d['lists'] for s in signed):       # a list that was not read would look empty
        return {}, 0, (history.problems or ['One of your lists could not be read right now.'])[0]
    changes, lost = plan(history, everything, saved, signed)
    if not any(changes.values()):
        return {}, lost, SAME
    return changes, lost, ''


def told(folder, now=None):
    """Notes when the lists were last compared."""
    with open(os.path.join(folder, 'matched.txt'), 'w') as f:
        f.write(str(now or time.time()))


def keep(history, everything, saved, folder, get, helper='', now=None):
    """With Keep my lists matched on: a few times a day, queues what is new on one list for the other. True if there was something."""
    now = now or time.time()
    try:
        with open(os.path.join(folder, 'matched.txt')) as f:
            last = float(f.read())
    except (OSError, ValueError):
        last = 0
    if get('sync') != 'true' or 0 <= now - last < AGAIN or any(now - l.get('at', 0) > lists.FRESH for l in history.d['lists'].values()):
        return False
    changes = work_out(history, everything, saved, folder, get, helper)[0]
    told(folder, now)
    accounts.Accounts(folder, helper).queue([c for rows in changes.values() for _, _, c in rows])
    return bool(changes)
