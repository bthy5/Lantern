"""Working out which title and episode is playing from the names a player gives. No Kodi imports."""
import re

from . import progress
from . import smart

ENOUGH = .85        # the rest is credits
NUMBER = [re.compile(p, re.I) for p in (r'\bs\d{1,2}\s*[ex]\s*(\d{1,4})\b', r'\b\d{1,2}x(\d{1,4})\b', r'\b(?:episode|epis\u00f3dio|episodio|folge|ep|e)\.?\s*#?(\d{1,4})\b', r'^\s*#?(\d{1,4})\s*(?:[.:\-\u2013]|$)')]


def number(text):
    text = smart.plain(text)
    for p in NUMBER:
        m = p.search(text)
        if m:
            return int(m.group(1))
    return 0


def whole(text):
    return int(text) if str(text or '').isdigit() else 0


def named(m):
    return {smart.same_name(n) for n in smart.names(m)} - {None}


def fits(m, ep, now=None):
    """Whether this title has that episode. A number past the end belongs to another season."""
    if m.get('format') == 'MOVIE':
        return ep == 1
    return 0 < ep <= (m.get('episodes') or progress.aired(m, now) + 1)


def who(info, sent=None, pool=lambda: (), more=lambda name: ()):
    """(title, episode) for what is playing, or None. info: show, season, episode, title, label, ep, length in minutes.
    sent: the title Lantern opened this add-on with. pool(): other titles it could be.
    more(name): what the big catalog has by a name, asked last. It knows so many that the length must agree well too."""
    ep = whole(info.get('episode')) or number(info.get('title')) or whole(info.get('ep')) or number(info.get('label'))
    show, season = smart.plain(info.get('show')), whole(info.get('season'))
    said = smart.same_name(show or info.get('title') or '')
    about = lambda m: not info.get('length') or not m.get('duration') or .4 < info['length'] / float(m['duration']) < 2.5
    close = lambda m: info.get('length') and m.get('duration') and .8 < info['length'] / float(m['duration']) < 1.25
    if show and said:
        key = said if said[1] > 1 else (said[0], season or 1, said[2])
        ep = ep or (1 if sent and sent.get('format') == 'MOVIE' else 0)
        if sent:
            mine = named(sent)
            near = lambda: any(k[1] == key[1] and k[2] == key[2] and smart.SequenceMatcher(None, k[0], key[0]).ratio() >= .88 for k in mine)
            later = lambda: season > 1 and not any(k[0] == said[0] for k in mine) and any(k[0].startswith(said[0] + ' ') for k in mine)       # "... Final Season"
            loose = lambda: not season and any(k[0] == said[0] for k in mine)
            if key in mine or near() or later() or loose():
                return (sent, ep) if ep and fits(sent, ep) and about(sent) else None
        found = {m['id']: m for m in pool() if key in named(m)}
        if not found and (ep or (info.get('length') or 0) > 40):
            found = {m['id']: m for m in more(key) if key in named(m) and close(m)}
        hit = list(found.values())[0] if len(found) == 1 else None
        if hit and not ep and hit.get('format') == 'MOVIE':
            ep = 1
        return (hit, ep) if hit and ep and fits(hit, ep) and about(hit) else None
    if sent and about(sent):
        if sent.get('format') == 'MOVIE':
            return (sent, 1)
        return (sent, ep) if ep and fits(sent, ep) else None
    if said and not ep:         # a film, by its name alone
        found = {m['id']: m for m in pool() if m.get('format') == 'MOVIE' and said in named(m)}
        if not found and (info.get('length') or 0) > 40:
            found = {m['id']: m for m in more(said) if m.get('format') == 'MOVIE' and said in named(m) and .95 < info['length'] / float(m.get('duration') or 1) < 1.05}
        if len(found) == 1 and info.get('length') and about(list(found.values())[0]):
            return list(found.values())[0], 1
    return None
