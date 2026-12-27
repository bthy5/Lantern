"""Lantern's pop-out menus: a list to choose from, and the filters."""
import os

import xbmcaddon
import xbmcgui
import xbmcvfs

from . import choice as choice_mod

PATH = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo('path'))
BACK, MENU = (9, 10, 92), 117


def glyph(name):
    return os.path.join(PATH, 'resources', 'skins', 'Default', 'media', 'ic-%s.png' % name) if name else ''


def row(label, icon='', note='', value='', on=False, art=''):
    """icon: one of Lantern's own. art: any picture, such as an add-on's icon."""
    return {'label': label, 'glyph': glyph(icon), 'note': note, 'value': value, 'on': '1' if on else '', 'art': art}


def dress(li, r):
    li.setLabel(r['label'])
    li.setProperties({k: r[k] for k in ('glyph', 'note', 'value', 'on')})
    li.setArt({'icon': r['art']})
    return li


class Sheet(xbmcgui.WindowXMLDialog):
    """rows to pick from. handler(index), if set, runs on each press and returns new rows, or None to close."""
    rows, heading, sub, poster, pos, picked, handler = (), '', '', '', 0, -1, None

    def onInit(self):
        if getattr(self, 'ready', False):
            return
        self.ready = True
        for k in ('heading', 'sub', 'poster'):
            self.setProperty(k, getattr(self, k))
        c = self.getControl(400)
        c.reset()
        c.addItems([dress(xbmcgui.ListItem('', offscreen=True), r) for r in self.rows])
        c.selectItem(max(0, min(self.pos, len(self.rows) - 1)))
        self.setFocusId(400)

    def onClick(self, cid):
        if cid != 400:
            return
        c = self.getControl(400)
        i = c.getSelectedPosition()
        if not 0 <= i < len(self.rows):
            return
        if self.handler:
            rows = self.handler(i)
            if rows:
                self.rows = rows
                for n, r in enumerate(rows[:c.size()]):
                    dress(c.getListItem(n), r)
                return
        self.picked = i
        self.close()

    def onAction(self, action):
        if action.getId() in BACK or action.getId() == MENU:
            self.close()


def choose(heading, rows, pos=0, sub='', poster='', handler=None):
    """Which row was picked, or -1."""
    w = Sheet('lantern-sheet.xml', PATH, 'Default', '1080i')
    w.heading, w.rows, w.pos, w.sub, w.poster, w.handler = heading, rows, pos, sub, poster, handler
    w.doModal()
    picked = w.picked
    del w
    return picked


class FilterPanel(xbmcgui.WindowXMLDialog):
    """Every filter in one place. The page behind follows along while choosing."""
    choice, changed, kind, start = None, None, '', ''

    def onInit(self):
        if getattr(self, 'ready', False):
            return
        self.ready = True
        self.kinds = self.choice.kinds()
        a, b = self.getControl(410), self.getControl(412)
        a.addItems([self.kind_item(xbmcgui.ListItem('', offscreen=True), k) for k in self.kinds])
        b.addItems([xbmcgui.ListItem(t, offscreen=True) for t in ('Clear all', 'Done')])
        a.selectItem(max(0, [k for k, _, _ in self.kinds].index(self.start) if self.start else 0))
        self.setFocusId(410)
        self.follow()

    def kind_item(self, li, k):
        li.setLabel(k[1])
        li.setProperties({'glyph': glyph(k[2]), 'value': self.choice.text(k[0]), 'on': '1' if self.choice.is_on(k[0]) else ''})
        return li

    def follow(self):
        """Shows the choices that belong to the filter in focus."""
        i = self.getControl(410).getSelectedPosition()
        if not 0 <= i < len(self.kinds) or self.kinds[i][0] == self.kind:
            return
        self.kind = self.kinds[i][0]
        self.setProperty('help', choice_mod.HELP[self.kind])
        c = self.getControl(411)
        c.reset()
        rows = self.choice.options(self.kind)
        ticks = [self.choice.has(self.kind, v) for _, v, _ in rows]
        c.addItems([dress(xbmcgui.ListItem('', offscreen=True), row(n, value='' if t else note, on=t)) for (n, _, note), t in zip(rows, ticks)])
        c.selectItem(ticks.index(True) if True in ticks else 0)

    def tick(self):
        """Updates the ticks and the summaries without moving anything."""
        c = self.getControl(411)
        for n, (_, v, note) in enumerate(self.choice.options(self.kind)):
            t = self.choice.has(self.kind, v)
            c.getListItem(n).setProperties({'on': '1' if t else '', 'value': '' if t else note})
        for n, k in enumerate(self.kinds):
            self.kind_item(self.getControl(410).getListItem(n), k)

    def onClick(self, cid):
        if cid == 410:
            self.follow()
            self.setFocusId(411)
        elif cid == 411:
            self.follow()
            rows, i = self.choice.options(self.kind), self.getControl(411).getSelectedPosition()
            if 0 <= i < len(rows):
                self.choice.pick(self.kind, rows[i][1])
                self.tick()
                self.changed()
        elif cid == 412:
            if self.getControl(412).getSelectedPosition() == 1:
                return self.close()
            self.choice.clear()
            self.tick()
            self.changed()

    def onFocus(self, cid):
        if getattr(self, 'ready', False) and cid == 411:
            self.follow()

    def onAction(self, action):
        a = action.getId()
        if a in BACK and self.getFocusId() == 411:
            self.setFocusId(410)
        elif a in BACK or a == MENU:
            self.close()
        elif self.getFocusId() == 410:
            self.follow()
