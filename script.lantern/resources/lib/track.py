"""Notices which episode is playing in any add-on, and notes it once most of it has been seen.

Add-ons tell Kodi what they play in different ways. A name that matches is trusted most. Without one, the title
Lantern sent the person off with is used. When it is not clear what is playing, nothing is noted."""
import json
import re
import threading
import time

import xbmc
import xbmcgui

from . import addons
from . import progress
from . import smart

ENOUGH = .85        # the rest is credits
NUMBER = [re.compile(p, re.I) for p in (r'\bs\d{1,2}\s*[ex]\s*(\d{1,4})\b', r'\b\d{1,2}x(\d{1,4})\b', r'\b(?:episode|epis\u00f3dio|episodio|folge|ep|e)\.?\s*#?(\d{1,4})\b', r'^\s*#?(\d{1,4})\s*(?:[.:\-\u2013]|$)')]


def number(text):
    text = addons.plain(text)
    for p in NUMBER:
        m = p.search(text)
        if m:
            return int(m.group(1))
    return 0


def whole(text):
    return int(text) if str(text or '').isdigit() else 0


def named(m):
    return {addons.same_name(n) for n in smart.names(m)} - {None}


def fits(m, ep, now=None):
    """Whether this title has that episode. A number past the end belongs to another season."""
    if m.get('format') == 'MOVIE':
        return ep == 1
    return 0 < ep <= (m.get('episodes') or progress.aired(m, now) + 1)


def who(info, sent=None, pool=lambda: ()):
    """(title, episode) for what is playing, or None. info: show, season, episode, title, label, ep, length in minutes.
    sent: the title Lantern opened this add-on with. pool(): other titles it could be."""
    ep = whole(info.get('episode')) or number(info.get('title')) or whole(info.get('ep')) or number(info.get('label'))
    show, season = addons.plain(info.get('show')), whole(info.get('season'))
    said = addons.same_name(show or info.get('title') or '')
    about = lambda m: not info.get('length') or not m.get('duration') or .4 < info['length'] / float(m['duration']) < 2.5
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
        if len(found) == 1 and info.get('length') and about(list(found.values())[0]):
            return list(found.values())[0], 1
    return None


def send_off(media, addon, ep=0):
    """Remembers which title Lantern opened an add-on with. media None: something else, such as a trailer."""
    home = xbmcgui.Window(10000)
    if media:
        from . import lists
        home.setProperty('lantern.sent', json.dumps({'media': lists.trim(media), 'addon': addon, 'ep': ep, 'at': time.time()}))
    else:
        home.clearProperty('lantern.sent')


def sent_off(now=None):
    try:
        d = json.loads(xbmcgui.Window(10000).getProperty('lantern.sent') or '{}')
        return d if 0 <= (now or time.time()) - d.get('at', 0) < 6 * 3600 else {}
    except (ValueError, TypeError):
        return {}


class Tracker:
    """tick() looks at the player every couple of seconds."""

    def __init__(self, folder, pool, told, log=lambda text: None):
        """folder(): where the person's own files are. pool(): titles to recognise. told(media, episode, finished): after noting one."""
        self.folder, self.pool, self.told, self.log = folder, pool, told, log
        self.file, self.labels, self.hit, self.noted, self.pos, self.total = '', None, None, False, 0, 0
        self.listing, self.where, self.sent = ('', '', '', 0, 0), ('', ''), {}

    def tick(self, now=None):
        now = now or time.time()
        if not xbmc.getCondVisibility('Player.HasVideo'):
            self.stop(now)
            win, folder = addons.where()
            if folder.startswith('plugin://'):
                self.listing = (folder, xbmc.getInfoLabel('Container.PluginName'), xbmc.getInfoLabel('ListItem.Label'), whole(xbmc.getInfoLabel('ListItem.Episode')), now)
            return
        try:
            p = xbmc.Player()
            pos, total, file = p.getTime(), p.getTotalTime(), p.getPlayingFile()
        except RuntimeError:        # it stopped just now
            return
        if total < 180:             # a trailer, a clip or live television
            return
        if file != self.file:
            self.stop(now)
            self.file, self.sent = file, sent_off(now)
            self.begun = self.listing if now - self.listing[4] < 15 else ('', '', '', 0, 0)
        get = lambda k: xbmc.getInfoLabel('VideoPlayer.' + k)
        labels = {'show': get('TVShowTitle'), 'season': get('Season'), 'episode': get('Episode'), 'title': get('Title') or xbmc.getInfoLabel('Player.Title')}
        if labels != self.labels and not self.noted:        # names can come in after the picture
            self.labels = labels
            self.hit = self.recognise(dict(labels, length=total / 60.0))
        self.pos, self.total = pos, total
        if self.hit and not self.noted and pos > 60 and pos >= ENOUGH * total:
            self.noted = True
            media, ep = self.hit
            news, done = progress.Progress(self.folder()).record(media, ep, *self.where, now=now)
            self.worked()
            self.log('Episode %d of %s' % (ep, smart.names(media)[0]))
            if news:
                self.told(media, ep, done)

    def recognise(self, info):
        folder, plugin, label, ep, at = self.begun
        sent, media = self.sent, None
        if sent and (not plugin or plugin == sent.get('addon')):
            media = sent['media']
        if plugin:
            info.update(label=label, ep=ep)
        if media and sent.get('ep') and not info.get('show'):
            info['ep'] = sent['ep']         # Lantern started this episode itself
        try:
            hit = who(info, media, self.pool)
        except Exception as e:
            self.log('Not recognised: %s' % type(e).__name__)
            return None
        self.where = (plugin or (sent.get('addon') or '' if hit and media and hit[0]['id'] == media['id'] else ''), folder)
        return hit

    def worked(self):
        if self.where[0]:
            progress.Progress(self.folder()).set_way(self.hit[0], addon=self.where[0])

    def stop(self, now):
        if self.hit and not self.noted and self.pos > 90:
            media, ep = self.hit
            progress.Progress(self.folder()).partly(media, ep, (self.total - self.pos) / 60.0, *self.where, now=now)
            self.worked()
        if self.file and self.sent.get('ep'):
            d = sent_off(now)
            if d.get('at') == self.sent['at']:      # the next one is not that episode any more
                xbmcgui.Window(10000).setProperty('lantern.sent', json.dumps(dict(d, ep=0)))
        self.file, self.labels, self.hit, self.noted, self.pos, self.total = '', None, None, False, 0, 0
