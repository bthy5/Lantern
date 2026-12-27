"""Who is watching. Each person has their own lists, history, picks, accounts and settings. No Kodi imports.

The first person's files stay where Lantern always kept them. Kodi has room for one set of settings, so the
others wait in people.json and are swapped in when someone else takes over."""
import os
import shutil
import time

from . import api as api_mod

FRESH = {'anilist': '', 'mal': '', 'malkey': '', 'kitsu': '', 'adult': 'false', 'spoilers': 'false', 'titles': '0', 'view': '0', 'report': 'true', 'alerts': 'true', 'track': 'true', 'sync': 'false'}


class People:
    def __init__(self, base):
        self.base, self.path = base, os.path.join(base, 'people.json')
        try:
            self.d = api_mod.read_json(self.path)
            assert self.d['list'] and self.d['now'] in [p['id'] for p in self.d['list']]
        except (OSError, ValueError, KeyError, TypeError, AssertionError):
            self.d = {'now': '', 'list': [{'id': '', 'name': 'Me'}], 'kept': {}}

    def save(self):
        os.makedirs(self.base, exist_ok=True)
        api_mod.write_json(self.path, self.d)

    @property
    def now(self):
        return next(p for p in self.d['list'] if p['id'] == self.d['now'])

    def folder(self):
        """Where the files of whoever is watching are."""
        return os.path.join(self.base, 'people', self.d['now'], '') if self.d['now'] else self.base

    def switch(self, to, get, put):
        """get(name) and put(name, value) are Kodi's settings."""
        if to == self.d['now']:
            return
        self.d['kept'][self.d['now']] = {k: get(k) for k in FRESH}
        self.d['now'] = to
        mine = dict(FRESH, **self.d['kept'].pop(to, {}))
        os.makedirs(self.folder(), exist_ok=True)
        self.save()
        for k, v in mine.items():
            put(k, v)

    def add(self, name):
        i = 'p%d' % int(time.time() * 1000)
        self.d['list'].append({'id': i, 'name': name[:30]})
        self.save()
        return i

    def rename(self, name):
        self.now['name'] = name[:30]
        self.save()

    def remove(self, i):
        """Deletes a person and their files. Not the first one, and not whoever is watching."""
        if not i or i == self.d['now']:
            return
        self.d['list'] = [p for p in self.d['list'] if p['id'] != i]
        self.d['kept'].pop(i, None)
        self.save()
        shutil.rmtree(os.path.join(self.base, 'people', i), ignore_errors=True)
