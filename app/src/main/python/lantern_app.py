"""What the Lantern app knows and does. The screens (assets/web) ask for everything here through call(). Most of the
thinking is in the lantern package, which is the Kodi add-on's own code."""
import base64
import hashlib
import json
import os
import socket
import threading
import time
import traceback
import urllib.error
import urllib.request

from lantern import accounts, ask, choice, dubs, foryou, home, legal, lists, match, people, phone, playing, progress, qr, smart, swap, year
from lantern import api as api_mod

import kodi

FEED = 'https://github.com/bthy5/Lantern/releases/latest/download/'
FORMAT = {'TV': 'TV', 'TV_SHORT': 'Short', 'MOVIE': 'Movie', 'OVA': 'OVA', 'ONA': 'Web', 'SPECIAL': 'Special', 'MUSIC': 'Music'}
RATE = [('Loved it', 95), ('Liked it', 80), ('It was okay', 60), ('Did not like it', 30), ('Skip rating', 0)]
DEFAULTS = {'interface': 'auto', 'size': 'normal', 'updates': 'true', 'kodi': 'true'}
REMEMBERED = {'unseen': 'hide_seen', 'voice': 'voice'}
OWN = ('mylist', 'watched', 'foryou')
SEASONS = ['WINTER', 'SPRING', 'SUMMER', 'FALL']
TRY = ['funny isekai', 'sad romance movie', 'like Death Note', '90s space', 'cooking']


def season_of(away=0):
    now = time.localtime()
    n = now.tm_year * 4 + (now.tm_mon - 1) // 3 + away
    return SEASONS[n % 4], n // 4


def season_name(away=0):
    s, y = season_of(away)
    return '%s %d' % (s.title(), y)


def clock(t):
    return time.strftime('%I:%M %p', t).lstrip('0')


def background(fn, *a):
    threading.Thread(target=fn, args=a, daemon=True).start()


class App:
    def __init__(self, folder, version='0', log=print):
        self.base, self.version, self.log = os.path.join(folder, ''), version, log
        os.makedirs(self.base, exist_ok=True)
        self.lock, self.reading, self.updating = threading.RLock(), threading.RLock(), threading.Lock()
        self.changes = None
        self.settings = dict(DEFAULTS, **people.FRESH)
        try:
            self.settings.update(api_mod.read_json(self.base + 'settings.json'))
        except (OSError, ValueError):
            pass
        self.api, self.dubs, self.known = api_mod.Api(self.base), dubs.Dubs(self.base), {}
        self.index, self.page, self.sign, self.heard = smart.Index(), None, None, {}
        self.move_in()

    # ----- people, settings and what is kept -----
    def get(self, k):
        return self.settings.get(k, '')

    def put(self, k, v):
        with self.lock:
            self.settings[k] = str(v)
            api_mod.write_json(self.base + 'settings.json', self.settings)

    def move_in(self):
        self.folder = people.People(self.base).folder()
        os.makedirs(self.folder, exist_ok=True)
        try:
            self.d = api_mod.read_json(self.folder + 'store.json')
        except (OSError, ValueError):
            self.d = {}
        for k, v in (('saved', {}), ('watched', {}), ('recent', [])):
            self.d.setdefault(k, v)
        self.history = lists.History(self.folder, self.api)
        self.finder = ask.Finder(self.api, self.dubs)
        self.know()

    def save(self):
        api_mod.write_json(self.folder + 'store.json', self.d)

    @property
    def progress(self):
        return progress.Progress(self.folder)

    adults = property(lambda self: self.get('adult') == 'true')

    def know(self):
        eps = self.progress.d['eps']
        hidden = lambda m: smart.is_adult(m) and not self.adults
        self.entries = self.history.all({i: x for i, x in self.d['watched'].items() if not hidden(x['media'])}, {i: r for i, r in eps.items() if not hidden(r.get('media') or {})})
        self.state = {m['id']: e for m, e in self.entries}
        self.done = {i for i, e in self.state.items() if e['status'] == lists.DONE}
        for m, _ in self.entries:
            self.known.setdefault(m['id'], m)
        for m in self.d['saved'].values():
            self.known.setdefault(m['id'], m)

    def seen(self):
        """Reads the lists again if they are over an hour old. Returns what went wrong."""
        with self.reading:
            use, acc = foryou.sources(self.folder, self.get, self.log)
            if acc.d['waiting']:
                acc.flush()
            self.history.refresh(use)
            self.know()
            return list(self.history.problems)

    def helper(self):
        return lists.helper_address(self.base)

    # ----- how a title looks -----
    def name(self, m):
        t = m.get('title') or {}
        a, b = ('romaji', 'english') if self.get('titles') == '1' else ('english', 'romaji')
        return t.get(a) or t.get(b) or t.get('native') or 'Untitled'

    def meta(self, m):
        out = [FORMAT.get(m.get('format'), ''), str(smart.year_of(m) or '')]
        if m.get('format') == 'MOVIE':
            out.append('%d min' % m['duration'] if m.get('duration') else '')
        elif m.get('episodes'):
            out.append('%d eps' % m['episodes'])
        out.append('%d%%' % m['averageScore'] if m.get('averageScore') else '')
        return [x for x in out if x]

    def card(self, m, badge='', bar=0):
        self.known[m['id']] = dict(self.known.get(m['id'], {}), **m)
        cover, voice = m.get('coverImage') or {}, self.dubs.state(m)
        big = cover.get('extraLarge') or cover.get('large') or ''
        return {'id': m['id'], 'name': self.name(m), 'meta': self.meta(m), 'genres': (m.get('genres') or [])[:5], 'why': m.get('why', ''),
                'plot': '' if self.get('spoilers') == 'true' else api_mod.clean(m.get('description')) or 'No synopsis yet.',
                'poster': big, 'small': cover.get('large') or big, 'back': m.get('bannerImage') or '', 'dub': dubs.SHORT[voice], 'voice': dubs.LONG[voice],
                'badge': badge, 'bar': round(bar, 3), 'saved': str(m['id']) in self.d['saved'], 'off': (self.state.get(m['id']) or {}).get('status') == lists.DROPPED, 'watched': m['id'] in self.done}

    def media(self, i):
        i = int(i)
        if i not in self.known:
            for adult in (False, True) if self.adults else (False,):
                for m in self.api.page(ttl=86400, id_in=[i], adult=adult)[0]:
                    self.known[i] = m
        if i not in self.known:
            raise api_mod.ApiError('That title could not be found.')
        return self.known[i]

    # ----- starting -----
    def do_boot(self):
        everyone = people.People(self.base)
        return {'version': self.version, 'settings': {k: v for k, v in self.settings.items() if k != 'malkey'}, 'person': everyone.now, 'people': everyone.d['list'],
                'recent': self.d['recent'] or TRY, 'fresh': not self.d['recent'], 'rate': RATE, 'connected': self.connected(), 'moods': [[n, x] for n, x, _ in foryou.MOODS], 'times': [[n, x] for n, x, _ in foryou.TIMES]}

    def connected(self):
        out = [{'service': s, 'label': n, 'name': self.get(s)} for s, n in (('anilist', 'AniList'), ('mal', 'MyAnimeList'), ('kitsu', 'Kitsu')) if self.get(s).strip()]
        signed = accounts.Accounts(self.folder).names()
        for x in out:
            x['signed'] = x['service'] in signed
        return out + ([{'service': 'file', 'label': 'MyAnimeList file', 'name': '', 'signed': False}] if os.path.exists(foryou.mal_file(self.folder)) else [])

    def chores(self):
        """[(what, function)]: what brings everything up to date, in order."""
        folder = self.folder

        def catalog():
            if self.api.catalog.refresh():
                self.log('The catalog is here')

        def titles():
            if self.api.index_stale() and not getattr(self, 'building', False):
                self.building = True

                def build():
                    try:
                        self.api.build_index(wait=lambda s: time.sleep(s))
                    except Exception as e:
                        self.log('Titles: %s %s' % (type(e).__name__, e))
                    self.building = False
                    self.load_index()
                background(build)
        here = lambda fn: lambda: fn() if folder == self.folder else None       # unless someone else took over meanwhile
        return [('Dubs', self.dubs.refresh), ('Tidying', self.api.tidy), ('Catalog', catalog), ('Titles', lambda: self.index.media or self.load_index()), ('Lists', self.seen),
                ('Matching', here(lambda: match.keep(self.history, self.entries, self.d['saved'], folder, self.get, self.helper()))),
                ('Sending', lambda: background(accounts.Accounts(folder, self.helper()).send_late)), ('Kodi', lambda: self.get('kodi') == 'true' and self.with_kodi()), ('Titles', titles),
                ('Search', here(lambda: self.do_discover(True))), ('For you', here(lambda: foryou.prepare(folder, self.api, self.get, self.d['watched'], self.log)))]

    def attempt(self, what, fn):
        try:
            return fn()
        except Exception as e:
            self.log('%s: %s %s' % (what, type(e).__name__, e))

    def do_upkeep(self):
        """Quietly brings everything up to date. Called when the app opens and now and then after."""
        done = [self.attempt(what, fn) for what, fn in self.chores()]
        return {'dubs': bool(done[0])}

    def load_index(self):
        self.index.add(self.api.load_index())

    def do_setting(self, key, value):
        if key in self.settings:
            self.put(key, value)
            self.know()
        return self.do_boot()

    # ----- pages -----
    def chosen(self, section, d):
        own = section in OWN
        first = {'mylist': 'Last added', 'watched': 'Last added', 'foryou': 'Best match', 'search': 'Best match'}.get(section)
        c = choice.Choice(first, None, (), self.adults, ('unseen',) if own else ()) if first else choice.Choice(sort='TRENDING_DESC' if section == 'home' else 'POPULARITY_DESC', adult=self.adults)
        for k, kept in REMEMBERED.items():
            if self.d.get(kept) and (not first or k == 'voice' and section == 'foryou'):
                c.d[k] = self.d[kept]
        if d:
            for k, v in d.items():
                if k in c.d:
                    c.d[k] = [tuple(x) if isinstance(x, list) else x for x in v] if k in choice.MANY else tuple(v) if isinstance(v, list) else v
            for k, kept in REMEMBERED.items():
                if section not in ('mylist', 'watched', 'search') and k not in c.fixed and (c.d[k] or False) != (self.d.get(kept) or False):
                    self.d[kept] = c.d[k] or False
                    self.save()
        return c

    @staticmethod
    def told(c):
        return {'d': c.d, 'sort': c.text('sort'), 'tokens': [[k, v, n] for k, v, n in c.tokens()]}

    def suits(self, c):
        return lambda m: self.dubs.suits(m, c.d['voice']) and not (c.d['unseen'] and m['id'] in self.done)

    def do_page(self, section, choice_=None, page=1, when=0, day=0):
        c = self.chosen(section, choice_)
        out = {'choice': self.told(c), 'next': 0, 'message': '', 'note': ''}
        nothing = 'Nothing fits all of that. Take off a filter.'
        if section in OWN:
            rows = getattr(self, 'rows_' + section)()
            keep = [(m, b) for m, b in rows if smart.keep(m, c.filters, c.d['cats']) and self.suits(c)(m)]
            badge = {m['id']: b for m, b in keep}
            out['items'] = [self.card(m, badge[m['id']]) for m in smart.order([m for m, _ in keep], c.d['sort'])]
            if not out['items']:
                out['message'] = nothing if rows else {'mylist': 'Nothing here yet. Add titles with Add to my list, or connect your accounts.', 'watched': 'Nothing here yet. Mark titles as watched, or connect your accounts to bring in your lists.',
                                                       'foryou': 'Lantern needs to know what you have watched. Mark a few titles, or connect your accounts.'}[section]
        elif section == 'calendar':
            t = time.localtime()
            midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
            that = time.localtime(midnight + day * 86400 + 43200)
            out['items'] = []
            for s in self.api.calendar(int(midnight), int(midnight + 7 * 86400)):
                at = time.localtime(s['airingAt'])
                if (at.tm_year, at.tm_yday) == (that.tm_year, that.tm_yday) and self.dubs.suits(s['media'], c.d['voice']):
                    out['items'].append(self.card(s['media'], '%s  Ep %d' % (clock(at), s['episode'])))
            days = [time.localtime(midnight + n * 86400 + 43200) for n in range(7)]
            out['days'] = ['Today' if not n else 'Tomorrow' if n == 1 else time.strftime('%a ', x) + str(x.tm_mday) for n, x in enumerate(days)]
            out['message'] = '' if out['items'] else 'Nothing airs on this day.'
        else:
            season, only = season_of(when) if section == 'season' else None, self.suits(c)
            got, nxt, more = self.api.browse(page, c.d['cats'], c.filters, c.d['sort'], season, (), only if c.d['voice'] or c.d['unseen'] else None)
            out['items'], out['next'] = [self.card(m) for m in got], nxt if more else 0
            if section == 'season':
                out['season'], out['seasons'] = season_name(when), [[n, season_name(n)] for n in range(1, -8, -1)]
            if section == 'home' and page == 1:
                out['rows'] = [] if any(k not in REMEMBERED for k, _, _ in c.tokens()) else self.home_rows()
            if not got and page == 1:
                out['message'] = nothing if c.tokens() else 'Nothing here right now.'
        return out

    def do_gone(self, section, choice_, ids):
        """Which of the titles on a page no longer belong there, because the person has watched them since."""
        out = self.state if section == 'foryou' else self.done if section != 'calendar' and self.chosen(section, choice_).d['unseen'] else ()
        return [i for i in ids if i in out]

    def rows_mylist(self):
        out = [(m, '') for m in reversed(list(self.d['saved'].values())) if self.adults or not smart.is_adult(m)]
        have = {m['id'] for m, _ in out}
        return out + [(m, 'Left at episode %d' % e['progress'] if e.get('left') else 'Seen %d' % e['progress'] if e['progress'] else 'Planned' if e['status'] == lists.PLANNED else '') for m, e in self.entries if m['id'] not in have and e['status'] in (lists.NOW, lists.PLANNED)]

    def rows_watched(self):
        out = []
        for m, e in self.entries:
            if e['status'] != lists.PLANNED:
                state = {lists.DONE: 'Watched', lists.NOW: 'Seen %d' % e['progress'], lists.PAUSED: 'On hold', lists.DROPPED: 'Dropped'}[e['status']]
                out.append((m, '%s  %d%%' % (state, e['score']) if e['score'] else state))
        return out

    def rows_foryou(self):
        over = lists.dropped(self.entries)
        return [(m, '%d%% match' % p) for m, p in foryou.Saved(self.folder, self.get).rows if m['id'] not in self.state and not lists.series(m) & over]

    def do_foryou(self):
        """Works the picks out again if they are old. True if there are new ones."""
        saved = foryou.Saved(self.folder, self.get)
        if saved.current(self.d['watched']):
            return False
        self.seen()
        fresh = foryou.work_out(self.api, self.entries, self.index.media.values(), self.log)
        if fresh:
            saved.write(fresh, self.d['watched'])
        return bool(fresh)

    def home_rows(self):
        mine = home.Home(self.folder).rows(self.entries, self.progress.d['eps'], self.d['saved'], self.adults)
        return [{'key': k, 'name': n, 'items': [self.card(m, b, bar) for m, b, bar in mine[k]]} for k, n in home.ROWS if mine[k]]

    def do_home(self):
        """Asks what is out by now, then returns the rows again."""
        folder = self.folder
        self.seen()
        home.Home(folder).refresh(self.api, self.entries, self.d['saved'])
        return self.home_rows()

    def do_categories(self):
        art, used = {}, set()
        for m in sorted((m for m in self.index.media.values() if m.get('bannerImage') and not smart.is_adult(m)), key=lambda m: -(m.get('popularity') or 0)):
            for name, _, _ in smart.categories():
                if name not in art and m['id'] not in used and smart.in_category(m, name):
                    art[name] = m['bannerImage']
                    used.add(m['id'])
        return [{'name': n, 'group': g, 'back': art.get(n, '')} for n, g, _ in smart.categories(self.adults)]

    def do_filters(self, section, choice_=None):
        c = self.chosen(section, choice_)
        return [{'kind': k, 'name': n, 'icon': i, 'many': k in choice.MANY, 'on': c.is_on(k), 'text': c.text(k), 'options': [{'name': o, 'value': v, 'note': note, 'on': c.has(k, v)} for o, v, note in c.options(k)]} for k, n, i in c.kinds()]

    def do_search(self, text, choice_=None, online=False):
        """First titles on this device by name. online: what the whole sentence asks for."""
        c, text = self.chosen('search', choice_), text.strip()
        cats, message, heard, more, why = c.d['cats'], '', [], None, {}
        found = self.index.search(text) if len(text) > 1 and not online else []
        if online and (len(text) > 1 or cats):
            self.finder.learn(self.entries)
            try:
                r = self.finder.search(text, cats)
                found, heard, more, why = [m for m, _ in r['items']], r['heard'], r['more'], {m['id']: w for m, w in r['items'] if w}
                self.index.add(found)
            except api_mod.ApiError as e:
                message, found = str(e), self.index.search(text)
        rows = smart.order([m for m in found if smart.keep(m, c.filters) and self.suits(c)(m)], c.d['sort'])
        return {'items': [self.found(m, why.get(m['id'], '')) for m in rows], 'heard': heard, 'choice': self.told(c), 'more': {'name': more[0], 'items': [self.found(m) for m in more[1]]} if more and rows else None,
                'message': '' if rows or not (text or cats) else message or ('Nothing fits that. Try fewer words, or say it another way.' if online else '')}

    def found(self, m, why=''):
        """A title in search, with how well it fits the person when they have not seen it."""
        n = self.finder.match(m) if m['id'] not in self.finder.seen else 0
        return dict(self.card(m, '%d%% for you' % n if n else ''), fits=why)

    def do_discover(self, fresh=False):
        """The search page before anything is asked: ideas, categories and rows. fresh: works them out first."""
        self.finder.learn(self.entries)
        page = ask.Page(self.folder)
        if fresh and not page.refresh(self.finder):
            return None
        seen, over = self.finder.seen, self.finder.over
        return {'rows': [{'key': r['key'], 'name': r['name'], 'items': [self.found(m) for m in r['items'] if m['id'] not in seen and not lists.series(m) & over]} for r in page.d.get('rows') or []],
                'ideas': page.d.get('ideas') or self.finder.ideas(), 'cats': [n for n, _, _ in smart.categories()], 'recent': self.d['recent'][:6]}

    def do_remember(self, text):
        text = text.strip()
        if len(text) > 2:
            self.d['recent'] = ([text] + [r for r in self.d['recent'] if r.lower() != text.lower()])[:6]
            self.save()
        return self.d['recent']

    # ----- one title -----
    def do_title(self, id, full=False):
        m = self.media(id)
        if full:
            m = dict(m, **self.api.detail(m['id']))
            self.known[m['id']] = m
        e, now, p = self.state.get(m['id']), time.time(), self.progress
        nxt, t, state = m.get('nextAiringEpisode') or {}, m.get('title') or {}, ''
        seen, total = e['progress'] if e else 0, m.get('episodes')
        if nxt.get('airingAt', 0) > now:
            at = time.localtime(nxt['airingAt'])
            state = 'Episode %d airs %s at %s.' % (nxt['episode'], time.strftime('%A' if nxt['airingAt'] - now < 6 * 86400 else '%A, %B ', at) + ('' if nxt['airingAt'] - now < 6 * 86400 else str(at.tm_mday)), clock(at))
        if m['id'] in self.done:
            state = 'You have watched this.' + (' ' + state if state else '')
        elif seen:
            state = 'You have seen %d%s.' % (seen, ' of %d episodes' % total if total else ' episodes' if seen > 1 else ' episode') + (' ' + state if state else '')
        mine = self.d['watched'].get(str(m['id'])) or {}
        links = [x for x in m.get('externalLinks') or [] if x.get('url', '').startswith('https://') and not x.get('isDisabled')]
        trailer = m.get('trailer') or {}
        return dict(self.card(m), full=full, state=state, seen=seen, next=self.next_episode(m, e), movie=m.get('format') == 'MOVIE',
                    other=[x for x in (t.get('english'), t.get('romaji'), t.get('native')) if x and x != self.name(m)],
                    studio=', '.join(s['name'] for s in ((m.get('studios') or {}).get('nodes') or [])[:2]), score=mine.get('score', e['score'] if e else 0),
                    links=[{'site': x['site'], 'url': x['url'], 'color': x.get('color') or ''} for x in links if x.get('type') == 'STREAMING'],
                    official=[{'site': 'Official site' + (' (%s)' % x['language'] if x.get('language') else ''), 'url': x['url']} for x in links if x.get('type') != 'STREAMING' and (x.get('site') or '').lower() == 'official site'],
                    trailer='https://www.youtube.com/watch?v=' + trailer['id'] if trailer.get('site') == 'youtube' and str(trailer.get('id', '')).replace('-', '').replace('_', '').isalnum() else '',
                    way=p.way(m), now=bool(e and e['status'] == lists.NOW))

    @staticmethod
    def next_episode(m, e):
        if m.get('format') == 'MOVIE' or e and e['status'] == lists.DONE:
            return 0
        n = (e['progress'] if e else 0) + 1
        return n if n <= progress.aired(m) else 0

    def do_order(self, id):
        m = self.media(id)
        rows = self.api.watch_order(m['id'], smart.is_adult(m))
        return [self.card(x, '%d%s' % (n + 1, '  This one' if x['id'] == m['id'] else '')) for n, x in enumerate(rows)] if len(rows) > 1 else []

    def do_alike(self, id):
        nodes = ((self.api.detail(int(id)).get('recommendations') or {}).get('nodes')) or []
        return [self.card(n['mediaRecommendation']) for n in nodes if (n.get('mediaRecommendation') or {}).get('type') == 'ANIME' and not n['mediaRecommendation'].get('isAdult')]

    def do_save(self, id):
        m, k = self.media(id), str(id)
        if k in self.d['saved']:
            del self.d['saved'][k]
        else:
            self.d['saved'][k] = lists.trim(m)
        self.save()
        on = k in self.d['saved']
        if on and self.get('sync') == 'true':
            background(lambda: self.report(lambda acc: acc.plan_to_watch(m), m))
        still = not on and (self.state.get(m['id']) or {}).get('status') == lists.PLANNED
        return {'on': on, 'said': 'Removed here. It is still planned on your account' if still else ''}

    def do_rate(self, id, score):
        """Marks a title as watched. A score of None takes that back."""
        m = self.media(id)
        self.d['watched'].pop(str(id), None)
        if score is None:
            self.progress.forget(m)
        else:
            self.d['watched'][str(id)] = {'media': lists.trim(m), 'score': score, 'at': time.time()}
        self.save()
        self.know()
        return (self.report(lambda acc: acc.report(m, score), m) or self.only_here(m)) if score is not None else ''

    def do_seen(self, id, n, played=False):
        """How far the person is. played: they watched it just now, rather than correcting a number."""
        m = self.media(id)
        n, before = max(0, min(int(n), progress.aired(m))), (self.state.get(m['id']) or {}).get('progress', 0)
        done = False
        if played:
            for k in range(min(before + 1, n), n + 1):
                done = self.progress.record(m, k)[1] or done
            self.progress.change(lambda d: d.pop('ask', None))
        else:
            self.progress.set_seen(m, n)
        self.know()
        whole = bool(m.get('episodes')) and n >= m['episodes'] or m.get('format') == 'MOVIE'
        return {'finished': done, 'said': self.report(lambda acc: acc.report_episode(m, n, whole), m)}

    def do_notforme(self, id):
        """Not for me, or taking that back."""
        m = self.media(id)
        seen, off = (self.state.get(m['id']) or {}).get('progress', 0), lists.NotForMe(self.folder).toggle(m)
        self.know()
        said = self.report(lambda acc: acc.drop(m, seen), m) if off else ''
        return {'off': off, 'said': ('Not suggested any more. ' + said).strip() if off else 'It can come up again'}

    def do_hide(self, id):
        self.progress.hide(self.media(id))
        return True

    def only_here(self, m):
        """What to say when an account is connected by name, which only allows reading it."""
        named = [accounts.LABEL[s] for s in ('anilist', 'mal') if self.get(s).strip()]
        if not named or smart.is_adult(m) or accounts.Accounts(self.folder).names():
            return ''
        return 'Saved in Lantern only. To update %s too, sign in under Accounts.' % ' and '.join(named)

    def report(self, fn, m):
        """Queues something for the signed-in accounts and sends it. Returns what to say."""
        if self.get('report') == 'false' or smart.is_adult(m):
            return ''
        acc = accounts.Accounts(self.folder, self.helper())
        if not acc.names():
            return ''
        fn(acc)
        sent, problems = acc.flush()
        names = lambda which: ' and '.join(accounts.LABEL[s] for s in which)
        ended = [s for s in problems if acc.ended(s)]
        return 'Sign in to %s again under Accounts.' % names(ended) if ended else '%s could not be updated right now.' % names(problems) if problems else 'Saved to %s.' % names(sent) if sent else ''

    # ----- watching -----
    def do_going(self, id, site, kodi_addon=''):
        """The person is off to a streaming service with this title."""
        m = self.media(id)
        if site:
            self.progress.set_way(m, site=site)
        api_mod.write_json(self.base + 'sent.json', {'media': lists.trim(m), 'site': site, 'at': time.time()})
        self.heard.pop('noted', None)
        return True

    def do_back(self):
        """Back from a service: what could have been watched, or what was noticed there by itself."""
        try:
            sent = api_mod.read_json(self.base + 'sent.json')
            os.remove(self.base + 'sent.json')
        except (OSError, ValueError):
            return None
        if time.time() - sent['at'] > 12 * 3600 or time.time() - sent['at'] < 20:       # changed their mind
            return None
        m, noted = sent['media'], self.heard.pop('noted', None)
        self.known.setdefault(m['id'], m)
        self.know()
        if noted and noted[0] == m['id']:
            return {'id': m['id'], 'name': self.name(m), 'noted': noted[1]}
        e, movie = self.state.get(m['id']), m.get('format') == 'MOVIE'
        first, out = 1 if movie else (e['progress'] if e and e['status'] != lists.DONE else 0) + 1, progress.aired(m)
        if first > out or movie and m['id'] in self.done:
            return None
        return {'id': m['id'], 'name': self.name(m), 'poster': self.card(m)['small'], 'site': sent['site'], 'movie': movie, 'first': first, 'last': 1 if movie else min(out, first + 5), 'most': min(out, 9999)}

    def pool(self):
        return [m for m, _ in self.entries] + list(self.d['saved'].values()) + (list(self.index.media.values()) or self.api.load_index())

    def do_playing(self, app, title='', artist='', album='', length=0, position=0, playing_=True):
        """What a player on this device says it is showing, every few seconds. Notes the episode once most of it has been seen."""
        key = (app, title, artist, album)
        h = self.heard.get(app)
        now = time.time()
        if not h or h['key'] != key:
            h = self.heard[app] = {'key': key, 'spent': 0, 'last': now, 'hit': None, 'noted': False}
            try:
                sent = api_mod.read_json(self.base + 'sent.json')
            except (OSError, ValueError):
                sent = {}
            h['hit'] = self.recognise(title, artist, album, length / 60.0, sent)
        if playing_:
            h['spent'] += min(15, now - h['last'])
        h['last'] = now
        if h['hit'] and not h['noted']:
            m, ep = h['hit']
            total = length or (m.get('duration') or 24) * 60
            if h['spent'] > 60 and max(position, 0 if length else h['spent']) >= playing.ENOUGH * total:
                h['noted'] = True
                self.known.setdefault(m['id'], m)
                before = (self.state.get(m['id']) or {}).get('progress', 0)
                if m['id'] in self.done or ep <= before:
                    return None
                self.do_seen(m['id'], ep, True) if ep == before + 1 else (self.progress.record(m, ep), self.know(), self.report(lambda acc: acc.report_episode(m, ep, False), m))
                self.heard['noted'] = (m['id'], ep)
                return {'name': self.name(m), 'episode': ep}
        return None

    def recognise(self, title, artist, album, minutes, sent):
        """Services put the show in the title, the artist or the album, and the episode in another."""
        media = sent.get('media') if sent and time.time() - sent.get('at', 0) < 6 * 3600 else None
        for show, episode in ((album, title), (artist, title), (title, artist), (title, album), ('', title)):
            if not episode and show != title:
                continue
            number, season = playing.number(episode) or (playing.number(show) if show == title else 0), 0
            found = smart.re.search(r'\bs(?:eason)?\s*(\d{1,2})\b', ' '.join((artist, album, title)), smart.re.I)
            season = int(found.group(1)) if found else 0
            name = smart.re.sub(r'\s*[-|:,]?\s*\b(?:s\d+\s*)?(?:e|ep|episode)\.?\s*\d+.*$', '', show, flags=smart.re.I) if show else ''
            hit = playing.who({'show': name, 'season': season or '', 'episode': number or '', 'title': episode, 'length': minutes}, media, self.pool, self.api.called)
            if hit:
                return hit
        return None

    # ----- picking something -----
    def do_surprise(self, mood, length, had=(), choice_=None):
        if not had:
            try:
                self.seen()
            except api_mod.ApiError:
                pass
        c = self.chosen('home', choice_)
        rows, pool = [x for x in foryou.Saved(self.folder, self.get).rows if self.dubs.suits(x[0], c.d['voice'])], [m for m in self.index.media.values() if self.dubs.suits(m, c.d['voice'])]
        pool += [m for m in foryou.for_mood(self.api, foryou.MOODS[mood][2], foryou.TIMES[length][2], self.log) if self.dubs.suits(m, c.d['voice'])]
        m = foryou.surprise(rows, pool, self.entries, foryou.MOODS[mood][2], foryou.TIMES[length][2], had)
        return self.card(m) if m else None

    def do_year(self, year_='usual'):
        entries, log = [(m, e) for m, e in self.entries if not smart.is_adult(m)], self.progress.d['log']
        all_ = year.years(entries, log)[:5]
        y = year.usual(entries, log) if year_ == 'usual' else year_
        y = y if y in all_ else None
        t = year.tally(entries, log, y)
        score = {m['id']: e['score'] for m, e in entries}
        return dict(t, best=[self.card(m, '%d%%' % score[m['id']]) for m in t['best']], year=y, years=all_ + [None])

    # ----- people -----
    def do_people(self, act, id='', name=''):
        everyone = people.People(self.base)
        if act == 'add' and name.strip():
            id, act = everyone.add(name.strip()), 'switch'
        if act == 'rename' and name.strip():
            everyone.rename(name.strip())
        elif act == 'remove':
            everyone.remove(id)
        elif act == 'switch':
            with self.reading:
                everyone.switch(id, self.get, self.put)
                self.move_in()
        return self.do_boot()

    # ----- accounts -----
    def do_connect(self, act):
        """start: opens a page on the home network that a phone can fill in. poll, stop."""
        if act == 'start':
            self.do_connect('stop')
            address = phone.local_address(own_address())
            if not address:
                return {'error': 'This device is not on a home network.'}
            helper = self.helper()
            services = accounts.available(helper)
            self.sign = SignIn(self, helper, services) if services else None

            def keep(names, sent, forget):
                note, path = '', foryou.mal_file(self.folder)
                if sent:
                    found = lists.parse_mal_export(sent)
                    api_mod.write_json(path, found)
                    note = 'Got %d titles from MyAnimeList.' % len(found)
                elif forget and os.path.exists(path):
                    os.remove(path)
                for k, v in names.items():
                    self.put(k, v)
                return note
            self.page = phone.Page(address, {k: self.get(k) for k, _ in phone.FIELDS}, keep, os.path.exists(foryou.mal_file(self.folder)), bool(helper), self.sign, self.folder)
            path = self.base + 'connect.png'
            qr.png(self.page.url, path)
            with open(path, 'rb') as f:
                code = 'data:image/png;base64,' + base64.b64encode(f.read()).decode()
            os.remove(path)
            return {'url': self.page.url, 'qr': code, 'signin': [accounts.LABEL[s] for s in services]}
        done = bool(self.page and self.page.done.is_set())
        changed = bool(self.page and self.page.changed)
        if act == 'stop' and self.page:
            background(self.page.close)
            self.page = None
            if done or changed:
                self.seen()
        return {'done': done, 'changed': changed, 'connected': self.connected()}

    def do_lists(self):
        """Reads the lists now, for just after connecting."""
        for l in self.history.d['lists'].values():
            l['at'] = 0
        return {'problems': self.seen(), 'titles': len(self.entries), 'connected': self.connected()}

    def do_match(self, act='plan'):
        """plan: what would change on AniList and MyAnimeList. go: does that and keeps them matched from then on. off: stops. left: how many are still to be sent."""
        acc = accounts.Accounts(self.folder, self.helper())
        if act == 'left':
            return acc.late()
        if act == 'go':
            self.put('sync', 'true')
            match.told(self.folder)
            changes = self.changes or {}
            acc.queue([c for rows in changes.values() for _, _, c in rows])
            self.changes = None
            background(acc.send_late)
            return acc.late()
        if act == 'off':
            self.put('sync', 'false')
            return acc.stop_matching()
        for l in self.history.d['lists'].values():
            l['at'] = 0
        self.seen()
        changes, lost, instead = match.work_out(self.history, self.entries, self.d['saved'], self.folder, self.get, self.helper())
        self.changes = changes
        return {'instead': instead, 'same': instead == match.SAME, 'lines': match.summary(changes), 'text': match.details(changes, lost) if changes else '', 'total': sum(len(r) for r in changes.values())}

    # ----- Kodi on the same device -----
    def with_kodi(self):
        """Swaps episodes seen with Lantern in Kodi, if Kodi is running here."""
        everyone = people.People(self.base)
        told = kodi.swap(swap.brief(everyone, self.progress.d['eps']))
        if not isinstance(told, dict) or not swap.same_person(everyone, told):
            return False
        changed = self.progress.change(lambda d: swap.merge(d['eps'], told.get('eps')))
        self.know()
        return changed

    def do_kodi(self, id):
        """Kodi has been opened: hands it the title. False if it could not be reached."""
        return kodi.watch(int(id))

    def do_legal(self, what):
        if what == 'privacy':
            return legal.text()
        import pkgutil
        return pkgutil.get_data('lantern', 'NOTICES.txt').decode('utf-8')

    # ----- keeping the app itself up to date -----
    def do_update(self, act='check'):
        """check: whether there is a newer version. get: also downloads it. auto: the same for the background, if the person wants that."""
        if act == 'auto' and self.get('updates') != 'true':
            return None
        ask = lambda name, t: urllib.request.urlopen(urllib.request.Request(FEED + name, headers={'User-Agent': 'Lantern-Android/1.0'}), timeout=t)
        with ask('lantern.json', 15) as r:
            new = json.loads(r.read(20000).decode())
        number = lambda v: tuple(int(x) for x in str(v).split('.'))
        path = self.base + 'update.apk'
        if number(new['version']) <= number(self.version):
            if os.path.exists(path):        # installed by now
                os.remove(path)
            return None
        if act == 'check':
            return {'version': new['version'], 'notes': new.get('notes', '')}
        with self.updating:
            if not (os.path.exists(path) and self.sum(path) == new['sha256']):
                with ask('lantern.apk', 30) as r, open(path + '.part', 'wb') as f:
                    got = 0
                    while True:
                        b = r.read(1 << 17)
                        if not b:
                            break
                        f.write(b)
                        got += len(b)
                        self.heard['update'] = got / float(new.get('size') or 30e6)
                if self.sum(path + '.part') != new['sha256']:
                    os.remove(path + '.part')
                    raise api_mod.ApiError('The update did not arrive in one piece. Try again.')
                os.replace(path + '.part', path)
        return {'version': new['version'], 'path': path}

    @staticmethod
    def sum(path):
        h = hashlib.sha256()
        with open(path, 'rb') as f:
            for b in iter(lambda: f.read(1 << 17), b''):
                h.update(b)
        return h.hexdigest()

    def do_updating(self):
        return min(1, self.heard.get('update', 0))

    def do_alerts(self):
        """New episodes of titles in My list or being watched since last asked. For the phone's notifications."""
        if self.get('alerts') != 'true':
            return []
        now, last = time.time(), float(self.d.get('alerted') or 0)
        self.d['alerted'] = now
        self.save()
        if not last:
            return []
        ids = {int(i) for i in self.d['saved']} | {m['id'] for m, e in self.entries if e['status'] == lists.NOW}
        day = int(now // 86400 * 86400)
        return [{'id': s['media']['id'], 'name': self.name(s['media']), 'text': 'Episode %d is out' % s['episode']} for s in (self.api.calendar(day - 86400, day + 86400) if ids else [])
                if max(last, now - 86400) < s['airingAt'] <= now and s['media']['id'] in ids]


class SignIn:
    """What the phone page needs to sign in to AniList and MyAnimeList."""

    def __init__(self, app, helper, services):
        self.app, self.acc = app, accounts.Accounts(app.folder, helper)
        self.secret, self.print = accounts.new_secret()
        self.services, self.names = {s: accounts.LABEL[s] for s in services}, self.acc.names

    def link(self, service, back):
        return accounts.lan_link(self.acc.helper, service, self.print, back)

    def finish(self, sealed):
        try:
            if not accounts.looks_sealed(sealed):
                raise ValueError
            service, name = self.acc.finish(sealed, self.secret)
        except (OSError, ValueError, KeyError, TypeError, accounts.SignIn) as e:
            self.app.log('Sign-in did not finish: ' + type(e).__name__)
            raise ValueError('Signing in did not finish. Please try again.')
        self.app.put(service, name)
        if self.app.get('report') != 'false':
            self.acc.catch_up(service, self.app.d['watched'], self.app.progress.d['eps'])
            background(self.acc.send_late)
        return accounts.LABEL[service], name

    def sign_out(self, service):
        self.acc.sign_out(service)
        self.app.put(service, '')


def own_address():
    """This device's address on the home network. Nothing is sent."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))
        return s.getsockname()[0]
    except OSError:
        return ''
    finally:
        s.close()


app, making = None, threading.Lock()


def start(folder, version):
    global app
    with making:
        if app is None:
            app = App(folder, version)
    return True


def call(method, args='{}'):
    """The one way in. Returns JSON: {"ok": result} or {"error": words for the person}."""
    try:
        return json.dumps({'ok': getattr(app, 'do_' + method)(**json.loads(args or '{}'))})
    except api_mod.ApiError as e:
        return json.dumps({'error': str(e)})
    except (urllib.error.URLError, OSError) as e:
        app.log('%s: %s' % (method, e))
        return json.dumps({'error': "Can't connect right now. Check your connection."})
    except Exception:
        app.log(traceback.format_exc())
        return json.dumps({'error': 'Something went wrong. Please try again.'})
