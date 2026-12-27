"""Which titles have an English dub. No Kodi imports.

From the MAL-Dubs project's list (github.com/MAL-Dubs/MAL-Dubs), read on this device once a day. The list goes by
MyAnimeList's numbers. Everything released that is not on it is taken to be sub only."""
import json
import os
import time
import urllib.request

from . import api as api_mod

LIST = 'https://raw.githubusercontent.com/MAL-Dubs/MAL-Dubs/main/data/dubInfo.json'
SHORT = {'dub': 'Dub', 'part': 'Dub', 'sub': 'Sub', '': ''}
LONG = {'dub': 'Dubbed', 'part': 'Part dubbed', 'sub': 'Sub only', '': ''}


class Dubs:
    def __init__(self, folder):
        self.path = os.path.join(folder, 'dubs.json')
        self.at, self.dub, self.part = 0, frozenset(), frozenset()
        self.load()

    def load(self):
        try:
            d = api_mod.read_json(self.path)
            self.at, self.dub, self.part = d['at'], frozenset(d['dub']), frozenset(d['part'])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return self

    def refresh(self, now=None):
        """True if there is something new. Keeps the old list when the new one can't be had."""
        now = now or time.time()
        if self.dub and 0 <= now - self.at < 86400:
            return False
        try:
            with urllib.request.urlopen(urllib.request.Request(LIST, headers={'User-Agent': 'Lantern-Kodi/1.0'}), timeout=10) as r:
                d = json.loads(r.read(3000000).decode('utf-8'))
            dub, part = [sorted({int(i) for i in d.get(k) or []}) for k in ('dubbed', 'incomplete')]
        except (OSError, ValueError, TypeError, AttributeError):
            return False
        if len(dub) < 1000:
            return False        # not the list we know
        new = (frozenset(dub), frozenset(part)) != (self.dub, self.part)
        api_mod.write_json(self.path, {'at': now, 'dub': dub, 'part': part})
        self.load()
        return new

    def state(self, m):
        """'dub', 'part' for some episodes, 'sub', or '' when there is no telling."""
        i = m.get('idMal')
        if not self.dub or not i or m.get('status') == 'NOT_YET_RELEASED':
            return ''
        return 'part' if i in self.part else 'dub' if i in self.dub else 'sub'

    def suits(self, m, voice):
        """voice: 'dub', 'sub' or None for either."""
        return not voice or not self.dub or self.state(m) in {'dub': ('dub', 'part'), 'sub': ('sub',)}[voice]
