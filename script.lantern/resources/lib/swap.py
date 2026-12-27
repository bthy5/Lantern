"""Lantern in Kodi and the Lantern app on the same device tell each other which episodes have been seen. No Kodi imports."""

LIMIT = 60


def brief(everyone, eps):
    """What to tell: who is watching, and the titles that moved last."""
    last = sorted((x for x in eps.items() if x[1].get('media')), key=lambda x: -(x[1].get('at') or 0))[:LIMIT]
    return {'who': everyone.now['name'], 'alone': len(everyone.d['list']) == 1,
            'eps': {i: {k: r[k] for k in ('seen', 'at', 'media', 'said') if r.get(k) is not None} for i, r in last}}


def same_person(everyone, told):
    """Two people's histories are never mixed."""
    return bool(told.get('alone')) and len(everyone.d['list']) == 1 or str(told.get('who', '')).casefold() == everyone.now['name'].casefold()


def merge(mine, theirs):
    """The newer word on each title counts, and nobody loses episodes to an older one. Returns whether anything changed."""
    changed = False
    for i, r in (theirs or {}).items():
        if not isinstance(r, dict) or not isinstance(r.get('media'), dict) or not str(i).isdigit() or str(r['media'].get('id')) != str(i):
            continue
        seen, at, have = int(r.get('seen') or 0), float(r.get('at') or 0), mine.get(i)
        if not have:
            mine[i] = dict({'media': r['media'], 'seen': seen, 'at': at}, **({'said': True} if r.get('said') else {}))
            changed = True
            continue
        newer, had = at > (have.get('at') or 0), have.get('seen') or 0
        now = seen if newer and r.get('said') else max(seen, had) if newer or not have.get('said') else had
        if now != had or newer:
            changed = changed or now != had
            have['seen'] = now
            if newer:
                have['at'] = at
            if (have.get('part') or {}).get('ep', 0) <= now:
                have['part'] = None
    return changed
