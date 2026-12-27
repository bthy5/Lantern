"""Notices which episode is playing in any add-on, and notes it once most of it has been seen.

Add-ons tell Kodi what they play in different ways. A name that matches is trusted most. Without one, the title
Lantern sent the person off with is used. When it is not clear what is playing, nothing is noted."""
import json
import time

import xbmc
import xbmcgui

from . import addons
from . import playing
from . import progress
from . import smart

ENOUGH, who, number, whole = playing.ENOUGH, playing.who, playing.number, playing.whole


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

    def __init__(self, folder, pool, told, log=lambda text: None, more=lambda name: ()):
        """folder(): where the person's own files are. pool(): titles to recognise. told(media, episode, finished): after noting one.
        more(name): what the catalog has by that name."""
        self.more = more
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
            hit = who(info, media, self.pool, self.more)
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
