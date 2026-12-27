"""What a year of anime adds up to. No Kodi imports."""
import time

from . import lists

MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']


def parts(entries, log, year=None):
    """[(media, entry, episodes watched, month or '')]. year None: everything."""
    out, said = [], {}
    for month, count in (log or {}).items():
        for i, n in count.items():
            said.setdefault(i, {})[month] = n
    for m, e in entries:
        i, when, whole = str(m['id']), e.get('when', ''), m.get('episodes') or (1 if m.get('format') == 'MOVIE' else 0)
        if e['status'] == lists.PLANNED:
            continue
        if year is None:
            n = (whole or e['progress']) if e['status'] == lists.DONE else e['progress']
            if n:
                out.append((m, e, n, when))
        elif when[:4] == str(year):
            out.append((m, e, whole or e['progress'], when))
        elif not when:      # still going: what Lantern saw being played
            for month, n in said.get(i, {}).items():
                if month[:4] == str(year):
                    out.append((m, e, n, month))
    return out


def years(entries, log):
    """The years there is something to tell about, newest first."""
    found = {e['when'][:4] for _, e in entries if e.get('when')} | {k[:4] for k, v in (log or {}).items() if v}
    return sorted((int(y) for y in found), reverse=True)


def tally(entries, log, year=None):
    rows, genres, months, titles = parts(entries, log, year), {}, {}, {}
    minutes = episodes = 0
    for m, e, n, month in rows:
        t = n * (m.get('duration') or (100 if m.get('format') == 'MOVIE' else 24))
        minutes, episodes = minutes + t, episodes + n
        titles[m['id']] = (m, e)
        for g in m.get('genres') or []:
            genres[g] = genres.get(g, 0) + t
        if month:
            months[month[5:7]] = months.get(month[5:7], 0) + t
    best = sorted((x for x in titles.values() if x[1]['score'] >= 70), key=lambda x: (-x[1]['score'], -(x[0].get('averageScore') or 0)))
    top = sorted(genres.items(), key=lambda x: -x[1])[:6]
    busy = max(months, key=months.get) if months and year else ''
    return {'titles': len(titles), 'finished': sum(e['status'] == lists.DONE for _, e in titles.values()), 'episodes': episodes, 'hours': int(round(minutes / 60.0)),
            'genres': [(g, t, t / float(top[0][1])) for g, t in top], 'best': [m for m, _ in best[:12]],
            'busiest': MONTHS[int(busy) - 1] if busy else ''}


def usual(entries, log, now=None):
    """The year to open with: this one if there is enough in it, else everything."""
    this = time.localtime(now or time.time()).tm_year
    return this if tally(entries, log, this)['episodes'] >= 12 else None
