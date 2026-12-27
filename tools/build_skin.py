"""Writes the window XML and textures. Run after changing the look.

The idea: a lantern in a dark room. Whatever has focus is lit, with an amber halo around it, and its own colours
fall softly on the wall behind. Everything else stays quiet. Only fonts and tags that Kodi's own skin uses."""
import math
import os
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'script.lantern')
XML = os.path.join(ROOT, 'resources/skins/Default/1080i')
MEDIA = os.path.join(ROOT, 'resources/skins/Default/media')
os.makedirs(XML, exist_ok=True)
os.makedirs(MEDIA, exist_ok=True)

BG, RAILBG, PANEL, LINE = 'FF10191C', 'FF0B1214', 'FF1A272B', 'FF2C3D42'
TEXT, SOFT, DIM, GLOW, INK = 'FFF3EEE3', 'FFA9B8B8', 'FF7F9090', 'FFFFB454', 'FF1B1408'


def P(s):
    return '$INFO[Window.Property(%s)]' % s


def LP(s):
    return '$INFO[ListItem.Property(%s)]' % s


def has(cid):
    return 'Control.HasFocus(%d)' % cid


def full(prop, li=True):
    return '!String.IsEmpty(%s.Property(%s))' % ('ListItem' if li else 'Window', prop)


def empty(prop, li=True):
    return full(prop, li)[1:]


def both(*c):
    return ' + '.join(x for x in c if x)


def box(x, y, w, h):
    return '<left>%d</left><top>%d</top><width>%d</width><height>%d</height>' % (x, y, w, h)


def img(x, y, w, h, tex, color=None, border=0, diffuse=None, aspect='stretch', vis=None, bg=False, flip=False, anim='', fade=0):
    a = ''.join([' border="%d"' % border if border else '', ' colordiffuse="%s"' % color if color else '',
                 ' diffuse="%s"' % diffuse if diffuse else '', ' flipx="true"' if flip else '', ' background="true"' if bg else ''])
    return '<control type="image">%s%s%s<texture%s>%s</texture><aspectratio>%s</aspectratio>%s</control>\n' % (
        box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', anim, a, tex, aspect, '<fadetime>%d</fadetime>' % fade if fade else '')


def label(x, y, w, h, text, font='font13', color=TEXT, align='left', vis=None, wrap=False, scroll=False, bold=False, lines=False, auto=False):
    """wrap: a text box. lines: a label that may run over several lines."""
    kind = 'textbox' if wrap else 'label'
    extra = '<autoscroll delay="8000" time="4000" repeat="12000">true</autoscroll>' if auto else '' if wrap else '<wrapmultiline>true</wrapmultiline>' if lines else \
        '<aligny>center</aligny>' + ('<scroll>true</scroll>' if scroll else '')
    return '<control type="%s">%s%s<font>%s</font><textcolor>%s</textcolor><align>%s</align>%s<label>%s</label></control>\n' % (
        kind, box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', font, color, align, extra, '[B]%s[/B]' % text if bold else text)


def container(kind, cid, x, y, w, h, iw, ih, item, focus, nav='', vis=None, orient='vertical', extra=''):
    return '''<control type="%s" id="%d">%s%s%s<orientation>%s</orientation><scrolltime tween="cubic" easing="out">220</scrolltime>%s
<itemlayout width="%d" height="%d">%s</itemlayout><focusedlayout width="%d" height="%d">%s</focusedlayout></control>\n''' % (
        kind, cid, box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', nav, orient, extra, iw, ih, item, iw, ih, focus)


def nav(**k):
    return ''.join('<on%s>%s</on%s>' % (d, t, d) for d, t in k.items())


def to_content(d, ids):
    """To whichever of these is on screen. With rows on Home, the first row comes before the posters."""
    return ''.join('<on%s condition="Control.IsVisible(%d)%s">%d</on%s>' % (d, i, ' + !Control.IsVisible(61)' if i == 52 else '', i, d) for i in ids)


def first_of(d, ids, last):
    """To the first of these that is on screen, else to last. Only one condition holds at a time."""
    out, before = '', ''
    for i in ids:
        out += '<on%s condition="%sControl.IsVisible(%d)">%d</on%s>' % (d, before, i, i, d)
        before += '!Control.IsVisible(%d) + ' % i
    return out + '<on%s condition="%s">%d</on%s>' % (d, before[:-3], last, d)


def when(cond, dy=None, ms=220):
    """Moves by dy while cond holds, or fades out without one."""
    what = 'effect="fade" start="100" end="0"' if dy is None else 'effect="slide" end="0,%d" tween="cubic" easing="out"' % dy
    return '<animation %s time="%d" condition="%s">Conditional</animation>' % (what, ms, cond)


def slide(dx, dy=0, ms=200, on='WindowOpen'):
    return '<animation effect="slide" start="%d,%d" end="0,0" time="%d" tween="cubic" easing="out">%s</animation>' % (dx, dy, ms, on)


FADE = '<animation effect="fade" start="0" end="100" time="200">WindowOpen</animation>'


def group(inner, anim='', vis=None):
    return '<control type="group">%s%s%s\n%s</control>\n' % (box(0, 0, 1920, 1080), '<visible>%s</visible>' % vis if vis else '', anim, inner)


def lit(x, y, w, h, cid, pad=16):
    """The light around whatever has focus."""
    return img(x - pad, y - pad, w + 2 * pad, h + 2 * pad, 'halo.png', 'FFFFB454', 44, vis=has(cid)) + \
        img(x - 5, y - 5, w + 10, h + 10, 'round.png', GLOW, 20, vis=has(cid))


def voice(x, y):
    """Dub or Sub, in the corner of a picture."""
    v = 'String.IsEqual(ListItem.Property(dub),%s)'
    return img(x + 8, y + 8, 58, 34, 'round.png', 'E610191C', 14, vis=full('dub')) + label(x + 8, y + 8, 58, 34, 'Dub', 'font10', GLOW, 'center', vis=v % 'Dub', bold=True) + \
        label(x + 8, y + 8, 58, 34, 'Sub', 'font10', SOFT, 'center', vis=v % 'Sub')


def poster(pw, ph, focus, cid, pad=16, lines=2, font='font12'):
    x, y = pad, pad
    s = lit(x, y, pw, ph, cid) if focus else ''
    s += img(x, y, pw, ph, 'round.png', PANEL, 20)
    s += img(x + pw // 2 - 24, y + ph // 2 - 44, 48, 48, LP('glyph'), DIM, vis=full('more'))
    s += label(x, y + ph // 2 + 12, pw, 40, 'Show more', 'font12', SOFT, 'center', vis=full('more'))
    s += img(x, y, pw, ph, '$INFO[ListItem.Art(poster)]', diffuse='postermask.png', aspect='scale', bg=True)
    s += img(x, y + ph - 104, pw, 104, 'foot.png', 'FF070C0E', vis=full('badge'))
    s += label(x + 14, y + ph - 48, pw - 24, 40, LP('badge'), 'font10', GLOW, bold=True)
    s += img(x + pw - 50, y + 8, 42, 42, 'disc.png', 'E610191C', vis=full('mark')) + img(x + pw - 42, y + 16, 26, 26, LP('mark'), GLOW, vis=full('mark'))
    s += voice(x, y)
    h = 67 if lines == 2 else 34
    return s + label(x + 2, y + ph + 12, pw - 2, h, '$INFO[ListItem.Label]', font, TEXT if focus else SOFT, vis=empty('more'), lines=lines == 2, scroll=focus and lines == 1)


def card(cw, ch, focus, cid, pad=16):
    """Wide picture with the name on it."""
    x, y = pad, pad
    s = lit(x, y, cw, ch, cid) if focus else ''
    s += img(x, y, cw, ch, 'round.png', PANEL, 20)
    s += img(x + cw // 2 - 24, y + ch // 2 - 44, 48, 48, LP('glyph'), DIM, vis=full('more')) + label(x, y + ch // 2 + 12, cw, 40, 'Show more', 'font12', SOFT, 'center', vis=full('more'))
    s += img(x, y, cw, ch, '$INFO[ListItem.Art(backdrop)]', diffuse='cardmask.png', aspect='scale', bg=True)
    s += img(x, y + ch - 150, cw, 150, 'foot.png', 'FF070C0E', vis=empty('more'))
    s += label(x + 18, y + ch - 86, cw - 36, 40, '$INFO[ListItem.Label]', 'font13', TEXT, vis=empty('more'), scroll=focus, bold=True)
    s += label(x + 18, y + ch - 46, cw - 36, 34, LP('brief'), 'font10', SOFT, vis=both(empty('more'), empty('badge')))
    s += label(x + 18, y + ch - 46, cw - 36, 34, LP('badge'), 'font10', GLOW, vis=full('badge'), bold=True)
    s += voice(x, y)
    s += img(x + 18, y + ch - 13, cw - 36, 5, 'white.png', '48FFFFFF', vis=full('bar')) + img(x + 18, y + ch - 13, cw - 36, 5, LP('bar'), GLOW, vis=full('bar'))
    return s + img(x + cw - 50, y + 8, 42, 42, 'disc.png', 'E610191C', vis=full('mark')) + img(x + cw - 42, y + 16, 26, 26, LP('mark'), GLOW, vis=full('mark'))


def pill(w, focus, cid, icon=True, align='left', font='font12'):
    """A rounded button. on: chosen. The icon is optional per item."""
    f, text = has(cid), '$INFO[ListItem.Label]'
    W = w - 12
    s = img(0, 4, W, 54, 'pill.png', PANEL, 26) + img(0, 4, W, 54, 'pillring.png', 'FF8A6636', 26, vis=full('on'))
    if focus:
        s += img(0, 4, W, 54, 'pill.png', GLOW, 26, vis=f)

    def words(color, v):
        if not icon:
            return label(18, 4, W - 36, 54, text, font, color, align, vis=v)
        return img(17, 18, 26, 26, LP('glyph'), color if color != TEXT else GLOW, vis=both(full('glyph'), v)) + \
            label(51, 4, W - 63, 54, text, font, color, vis=both(full('glyph'), v), scroll=focus) + \
            label(20, 4, W - 40, 54, text, font, color, 'center', vis=both(empty('glyph'), v))
    return s + (words(INK, f) + words(TEXT, '!' + f) if focus else words(TEXT, None))


def window(controls, default, dialog=False):
    return '''<?xml version="1.0" encoding="UTF-8"?>
<window%s><defaultcontrol always="true">%d</defaultcontrol><backgroundcolor>%s</backgroundcolor>
<coordinates><left>0</left><top>0</top></coordinates><controls>
%s</controls></window>''' % (' type="dialog"' if dialog else '', default, '00000000' if dialog else BG, controls)


def write(name, controls, default, dialog=False):
    with open(os.path.join(XML, name), 'w', encoding='utf-8') as f:
        f.write(window(controls, default, dialog))


def view(v):
    return 'String.IsEqual(Window.Property(view),%s)' % v


VIEWS = (61, 50, 51, 52, 53, 54, 55, 56)     # grid, list, showcase, large, small, details, cards

# ---------------- main window ----------------
c = img(0, 0, 1920, 1080, 'white.png', BG)
# the colours of the title in focus, faintly on the wall
for cid, v in ((50, 'grid'), (51, 'list'), (53, 'large'), (54, 'small'), (55, 'details'), (56, 'cards'), (71, 'search')):
    c += img(270, 0, 1650, 1080, '$INFO[Container(%d).ListItem.Art(ambient)]' % cid, '28FFFFFF', aspect='scale', vis=view(v), bg=True, fade=350)
c += img(270, 0, 1650, 1080, 'vignette.png', BG)
SC = view('showcase')
ROW = {61: full('row1', False), 62: full('row2', False), 63: full('row3', False)}
# whose story is told at the top: the title in focus, or the first row's while the focus is elsewhere
HERO = {61: both(SC, ROW[61], '!' + has(62), '!' + has(63), '!' + has(52)), 62: both(SC, has(62)), 63: both(SC, has(63)), 52: both(SC, '[%s | %s]' % (has(52), empty('row1', False)))}
for cid, v in HERO.items():
    c += img(620, 0, 1300, 700, '$INFO[Container(%d).ListItem.Art(backdrop)]' % cid, aspect='scale', vis=v, bg=True, fade=250)
c += img(620, 0, 800, 700, 'fadeleft.png', BG, vis=SC)
c += img(620, 240, 1300, 462, 'fadeup.png', BG, vis=SC)
c += img(620, 0, 1300, 240, 'fadedown.png', BG, vis=SC)
# menu
c += img(0, 0, 270, 1080, 'white.png', RAILBG)
c += img(30, 40, 44, 56, 'lantern.png') + label(88, 40, 170, 56, 'Lantern', 'font37', TEXT, bold=True)


def rail(focus, cid=9000):
    f, on, off = has(cid), full('on'), empty('on')
    text = lambda col, v, b=False: img(34, 21, 28, 28, LP('glyph'), col, vis=v) + label(80, 0, 172, 70, '$INFO[ListItem.Label]', 'font13', col, vis=v)
    if not focus:
        return img(0, 14, 6, 42, 'white.png', GLOW, vis=on) + text(SOFT, off) + text(TEXT, on)
    return img(0, 14, 6, 42, 'white.png', GLOW, vis=both(on, '!' + f)) + img(14, 6, 244, 58, 'pill.png', GLOW, 26, vis=f) + \
        text(INK, f) + text(TEXT, both(on, '!' + f)) + text(SOFT, both(off, '!' + f))


RIGHT = to_content('right', VIEWS + (70, 74, 73))
c += container('list', 9000, 0, 150, 270, 700, 270, 70, rail(0), rail(1), RIGHT + nav(left=9001, up=9000, down=9000))
c += img(36, 965, 22, 22, 'ic-gear.png', DIM, vis='!' + has(9001)) + label(70, 956, 190, 40, 'Left: Settings', 'font10', DIM, vis='!' + has(9001))
c += img(36, 1005, 22, 22, 'ic-dots.png', DIM) + label(70, 996, 190, 40, 'Hold OK: more', 'font10', DIM)
gear = img(14, 6, 244, 58, 'pill.png', GLOW, 26) + img(34, 21, 28, 28, LP('glyph'), INK) + label(80, 0, 172, 70, '$INFO[ListItem.Label]', 'font13', INK)
c += container('list', 9001, 0, 874, 270, 70, 270, 70, gear, gear, nav(left=9001, right=9000, up=9000, down=9000), has(9001)).replace(
    '<visible>', '<visible allowhiddenfocus="true">', 1).replace('</visible>', '</visible>' + slide(-270, ms=160, on='Visible'), 1)
# heading
c += label(320, 36, 1100, 60, P('title'), 'font45', TEXT, bold=True)
c += label(1420, 40, 460, 56, P('count'), 'font12', SOFT, 'right')
# buttons under the heading: filter, sort and whatever is switched on. Days in the calendar, groups in the categories
CH = 'String.IsEqual(Window.Property(chips),1)'
c += container('list', 73, 320, 112, 1600, 62, 228, 62, pill(228, 0, 73), pill(228, 1, 73),
               nav(left=9000, right=73, up=73) + to_content('down', VIEWS + (74,)), CH, 'horizontal')
c += '<control type="group" id="500">\n'
TOP = 184
to = lambda cid: nav(left=9000, right=cid, up=73, down=cid)
c += container('panel', 50, 304, TOP, 1604, 896, 228, 396, poster(196, 294, 0, 50), poster(196, 294, 1, 50), to(50), view('grid'))
c += container('panel', 53, 304, TOP, 1604, 896, 320, 524, poster(288, 432, 0, 53, font='font13', lines=1), poster(288, 432, 1, 53, font='font13', lines=1), to(53), view('large'))
c += container('panel', 54, 306, TOP, 1604, 896, 160, 262, poster(132, 198, 0, 54, pad=14, lines=1, font='font10'), poster(132, 198, 1, 54, pad=14, lines=1, font='font10'), to(54), view('small'))
c += container('panel', 56, 304, TOP, 1604, 896, 400, 238, card(368, 206, 0, 56), card(368, 206, 1, 56), to(56), view('cards'))
c += container('panel', 55, 304, TOP, 912, 896, 228, 396, poster(196, 294, 0, 55), poster(196, 294, 1, 55), to(55), view('details'))


def row(focus):
    f = has(51)
    s = img(8, 4, 772, 112, 'round.png', PANEL, 20)
    if focus:
        s = img(-6, -10, 800, 140, 'halo.png', '90FFB454', 44, vis=f) + img(3, -1, 782, 122, 'round.png', GLOW, 20, vis=f) + img(8, 4, 772, 112, 'round.png', LINE, 20)
    return s + img(18, 12, 64, 96, '$INFO[ListItem.Art(poster)]', diffuse='thumbmask.png', aspect='scale', bg=True) + \
        label(104, 14, 610, 46, '$INFO[ListItem.Label]', 'font13', TEXT, scroll=bool(focus)) + \
        label(104, 62, 500, 36, LP('meta'), 'font12', SOFT) + label(560, 62, 200, 36, LP('badge'), 'font12', GLOW, 'right') + \
        img(730, 24, 26, 26, LP('mark'), GLOW, vis=full('mark'))


c += container('list', 51, 312, TOP + 6, 800, 886, 800, 124, row(0), row(1), to(51), view('list'))


def info(cid, x, y, w, lines, v, big='font45'):
    i = 'Container(%d).ListItem.' % cid
    return label(x, y, w, 60, '$INFO[%sLabel]' % i, big, TEXT, vis=v, scroll=True, bold=True) + \
        label(x, y + 62, w, 40, '$INFO[%sProperty(meta)]' % i, 'font13', GLOW, vis=v) + \
        label(x, y + 104, w, 40, '$INFO[%sProperty(genres)]' % i, 'font12', SOFT, vis=v) + \
        label(x, y + 158, w, lines * 34, '$INFO[%sProperty(plot)]' % i, 'font12', TEXT, vis=v, wrap=True, auto=True)


for cid, x, w, v in ((51, 1150, 740, 'list'), (55, 1256, 634, 'details')):
    c += img(x, TOP + 14, w, 240, 'round.png', PANEL, 20, vis=view(v))
    c += img(x, TOP + 14, w, 240, '$INFO[Container(%d).ListItem.Art(backdrop)]' % cid, diffuse='widemask.png', aspect='scale', vis=view(v), bg=True, fade=250)
    c += info(cid, x + 4, TOP + 278, w - 8, 13, view(v), 'font37')
c += info(52, 320, 214, 860, 8, both(SC, empty('row1', False))) + info(52, 320, 214, 860, 6, both(SC, ROW[61], has(52)))
for cid in (61, 62, 63):
    c += info(cid, 320, 214, 860, 6, HERO[cid])
# Home: the person's own rows, then the posters. The row in focus moves up under the story
PITCH, WIDE = 290, lambda f, cid: card(368, 206, f, cid)
count = lambda *n: '[%s]' % ' | '.join('String.IsEqual(Window.Property(rows),%d)' % i for i in n)
PAST = {61: '[%s | %s | [%s + %s]]' % (has(62), has(63), has(52), ROW[61]), 62: '[%s | [%s + %s]]' % (has(63), has(52), ROW[62]), 63: '[%s + %s]' % (has(52), ROW[63])}
rows_ = ''
for n, cid in enumerate((61, 62, 63)):
    ways = nav(left=9000, right=cid, up=(73, 61, 62)[n]) + (first_of('down', (cid + 1,), 52) if cid < 63 else nav(down=52))
    rows_ += group(label(320, 604 + n * PITCH, 1200, 40, P('row%d' % (n + 1)), 'font13', TEXT, vis=both(SC, ROW[cid]), bold=True) +
                   container('list', cid, 304, 640 + n * PITCH, 1604, 244, 400, 238, WIDE(0, cid), WIDE(1, cid), ways, both(SC, ROW[cid]), 'horizontal'), when(PAST[cid], ms=140))
rows_ += group(label(320, 618, 1200, 40, 'Trending', 'font13', TEXT, vis=both(SC, ROW[61]), bold=True) +
               container('list', 52, 304, 662, 1604, 400, 228, 396, poster(196, 294, 0, 52), poster(196, 294, 1, 52),
                         nav(left=9000, right=52, down=52) + first_of('up', (63, 62, 61), 73), SC, 'horizontal'), ''.join(when(count(n), n * PITCH, 0) for n in (1, 2, 3)))
c += group(rows_, ''.join(when(PAST[cid], -PITCH) for cid in (61, 62, 63)))


def tile(focus):
    s = lit(12, 12, 290, 146, 74, 12) if focus else ''
    for g, col in (('Worlds', 'FF1F4E5A'), ('Action', 'FF7A3524'), ('Feel-good', 'FF52602A'), ('Dark', 'FF4A2F52'), ('Made for', 'FF35424F'), ('Adults only', 'FF5A2438')):
        s += img(12, 12, 290, 146, 'round.png', col, 20, vis='String.IsEqual(ListItem.Property(group),%s)' % g)
    return s + img(12, 12, 290, 146, '$INFO[ListItem.Art(backdrop)]', 'B0FFFFFF', diffuse='tilemask.png', aspect='scale', bg=True) + \
        img(12, 38, 290, 120, 'foot.png', 'FF070C0E') + label(30, 102, 256, 46, '$INFO[ListItem.Label]', 'font13', TEXT, scroll=bool(focus), bold=True)


c += container('panel', 74, 306, TOP + 2, 1590, 894, 314, 170, tile(0), tile(1), nav(left=9000, right=74, up=73, down=74), view('categories'))
# search: one box to ask in, then things to start from, or what was found
SE, ASKED = view('search'), full('asked', False)
START = both(SE, empty('asked', False))
PW = 1390
prompt = lambda f: img(0, 4, PW - 14, 76, 'pill.png', PANEL, 26) + img(0, 4, PW - 14, 76, 'pillring.png', 'FF8A6636', 26, vis='!' + has(70)) + (img(0, 4, PW - 14, 76, 'pill.png', GLOW, 26, vis=has(70)) if f else '') + ''.join(
    img(28, 26, 32, 32, 'ic-spark.png', INK if on else GLOW, vis=v) + label(80, 4, PW - 130, 76, P('query'), 'font13', INK if on else TEXT, vis=v) + label(80, 4, PW - 130, 76, P('hint'), 'font13', INK if on else DIM, vis=both(v, empty('query', False)))
    for on, v in ((0, '!' + has(70)), (1, has(70))))
below = to_content('down', (72, 77))
c += container('list', 70, 320, 104, PW, 84, PW, 84, prompt(0), prompt(1), nav(left=9000, up=70) + '<onright condition="Control.IsVisible(78)">78</onright>' + below, SE, 'horizontal')
VO = both(SE, full('voice', False))      # Android and Google TV only
c += container('list', 78, 1716, 115, 180, 62, 180, 62, pill(180, 0, 78), pill(180, 1, 78), nav(left=70, right=78, up=78) + below, VO)
c += container('list', 72, 320, 206, 1600, 62, 420, 62, pill(420, 0, 72), pill(420, 1, 72), nav(left=9000, right=72, up=70) + first_of('down', (81,), 72), START, 'horizontal')
c += container('list', 77, 320, 206, 1600, 62, 226, 62, pill(226, 0, 77), pill(226, 1, 77), nav(left=9000, right=77, up=70, down=71), both(SE, ASKED), 'horizontal')
c += label(1000, 206, 890, 62, P('understood'), 'font12', GLOW, 'right', vis=both(SE, ASKED, '!' + has(77)))
c += container('panel', 71, 304, 282, 1604, 798, 228, 396, poster(196, 294, 0, 71), poster(196, 294, 1, 71), nav(left=9000, right=71, up=77, down=71), both(SE, ASKED))
SEEK, STEP, seek = (81, 82, 83, 84, 85), 446, ''
after = lambda n: '[%s]' % ' | '.join(has(i) for i in SEEK[n:])
for n, cid in enumerate(SEEK):
    here = both(START, full('seek%d' % (n + 1), False))
    ways = nav(left=9000, right=cid, up=SEEK[n - 1] if n else 72) + (first_of('down', (SEEK[n + 1],), cid) if n < 4 else nav(down=cid))
    seek += group(label(320, 288 + n * STEP, 1500, 40, P('seek%d' % (n + 1)), 'font13', TEXT, vis=here, bold=True) +
                  container('list', cid, 304, 326 + n * STEP, 1604, 400, 228, 396, poster(196, 294, 0, cid), poster(196, 294, 1, cid), ways, here, 'horizontal'), when(after(n + 1), ms=140) if n < 4 else '')
c += group(seek, ''.join(when(after(n), -STEP) for n in range(1, 5)))
c += '</control>\n'
# waiting, and nothing to show
MSG, BUSY = full('message', False), full('busy', False)
c += img(1061, 430, 72, 72, 'ic-lantern.png', DIM, vis=MSG)
c += label(797, 530, 600, 220, P('message'), 'font13', SOFT, 'center', vis=MSG, wrap=True)
PULSE = '<animation effect="fade" start="35" end="100" time="700" tween="sine" easing="inout" pulse="true" condition="true">Conditional</animation>'
WAIT = both(BUSY, empty('count', False))
c += img(1066, 440, 62, 80, 'lantern.png', vis=WAIT, anim=PULSE) + label(797, 536, 600, 44, 'Loading', 'font12', SOFT, 'center', vis=WAIT)
c += img(1852, 1024, 28, 36, 'lantern.png', vis=both(BUSY, full('count', False)), anim=PULSE)
write('lantern-main.xml', c, 9000)

# ---------------- title page ----------------
d = img(0, 0, 1920, 1080, 'white.png', BG)
d += img(420, 0, 1500, 640, P('backdrop'), aspect='scale', bg=True)
d += img(420, 0, 1100, 640, 'fadeleft.png', BG) + img(420, 200, 1500, 442, 'fadeup.png', BG)
d += img(56, 56, 388, 558, 'halo.png', '60000000', 44) + img(80, 80, 340, 510, 'round.png', PANEL, 20) + img(80, 80, 340, 510, P('poster'), diffuse='postermask.png', aspect='scale', bg=True)
d += label(470, 72, 1360, 66, P('name'), 'font45', TEXT, scroll=True, bold=True)
d += label(470, 138, 1300, 40, P('other'), 'font12', SOFT)
d += label(470, 184, 1300, 44, P('meta'), 'font13', GLOW)
d += label(470, 228, 1300, 40, P('genres'), 'font12', SOFT)
d += label(470, 284, 1080, 170, P('plot'), 'font12', TEXT, wrap=True, auto=True)
d += img(470, 470, 26, 26, P('stateglyph'), GLOW, vis=full('state', False)) + label(508, 462, 1000, 42, P('state'), 'font12', GLOW)
d += container('list', 200, 470, 526, 1420, 62, 272, 62, pill(272, 0, 200), pill(272, 1, 200), nav(left=200, right=200, up=200, down=210), None, 'horizontal')
d += container('list', 210, 80, 624, 1100, 62, 272, 62, pill(272, 0, 210), pill(272, 1, 210), nav(left=210, right=210, up=200, down=211), None, 'horizontal')
d += container('list', 211, 64, 688, 1840, 392, 228, 392, poster(196, 294, 0, 211), poster(196, 294, 1, 211), nav(left=211, right=211, up=210, down=211), None, 'horizontal')
d += label(560, 820, 800, 60, P('rowmessage'), 'font13', SOFT, 'center')
write('lantern-title.xml', d, 200, True)

# ---------------- pop-out menus ----------------
SHADE = group(img(0, 0, 1920, 1080, 'white.png', '66060A0C') + img(620, 0, 1300, 1080, 'fadeleft.png', 'D9060A0C', flip=True), FADE)
X, W = 1190, 730


def line(focus, cid, w, h=88, icon=True, side=210):
    """One choice: picture or icon, name, a note under it, and a value or tick on the right."""
    f, s = has(cid), ''
    if focus:
        s += img(0, 3, w, h - 6, 'round.png', LINE, 20, vis='!' + f) + img(0, 3, w, h - 6, 'round.png', GLOW, 20, vis=f)
    lx = 92 if icon else 24

    def words(main, note, tint, v):
        room = w - lx - 70
        out = label(lx, 0, room, h, '$INFO[ListItem.Label]', 'font13', main, vis=both(empty('note'), empty('value'), v), scroll=bool(focus))
        out += label(lx, 0, room - side, h, '$INFO[ListItem.Label]', 'font13', main, vis=both(empty('note'), full('value'), v), scroll=bool(focus))
        out += label(lx, 9, room, 40, '$INFO[ListItem.Label]', 'font13', main, vis=both(full('note'), v), scroll=bool(focus))
        out += label(lx, 46, room, 32, LP('note'), 'font10', note, vis=both(full('note'), v), scroll=bool(focus))
        out += label(w - side - 84, 0, side + 60, h, LP('value'), 'font12' if icon else 'font10', tint if icon else note, 'right', vis=both(empty('on'), v))
        out += img(w - 56, h // 2 - 15, 30, 30, 'ic-check.png', tint, vis=both(full('on'), v))
        if icon:
            out += img(30, h // 2 - 19, 38, 38, LP('glyph'), tint, vis=v)
        return out
    s += words(INK, 'FF4A3A1C', INK, f) + words(TEXT, SOFT, GLOW, '!' + f) if focus else words(TEXT, SOFT, GLOW, None)
    if icon:
        s += img(24, h // 2 - 25, 50, 50, '$INFO[ListItem.Art(icon)]', aspect='keep')
    return s


p = img(X, 0, W, 1080, 'white.png', 'FF131E22') + img(X, 0, 3, 1080, 'white.png', LINE)
p += img(X + 40, 48, 104, 156, P('poster'), diffuse='thumbmask.png', aspect='scale', vis=full('poster', False), bg=True)
p += label(X + 172, 64, 520, 80, P('heading'), 'font37', TEXT, vis=full('poster', False), scroll=True, bold=True) + label(X + 172, 136, 520, 40, P('sub'), 'font12', GLOW, vis=full('poster', False))
p += label(X + 40, 76, 650, 66, P('heading'), 'font45', TEXT, vis=empty('poster', False), bold=True) + label(X + 40, 144, 650, 60, P('sub'), 'font12', SOFT, vis=empty('poster', False))
p += container('list', 400, X + 24, 236, W - 48, 804, W - 48, 88, line(0, 400, W - 48), line(1, 400, W - 48), nav(left=400, right=400, up=400, down=400))
write('lantern-sheet.xml', SHADE + group(p, slide(W)), 400, True)

# ---------------- filters ----------------
X, W = 1000, 920
p = img(X, 0, W, 1080, 'white.png', 'FF131E22') + img(X, 0, 3, 1080, 'white.png', LINE)
p += label(X + 40, 44, 460, 66, 'Filter and sort', 'font45', TEXT, bold=True) + label(X + 500, 52, 380, 56, P('count'), 'font12', GLOW, 'right')
p += img(X + 416, 132, W - 416, 948, 'white.png', 'FF0E171A')


def kind(focus):
    f = has(410)
    s = (img(0, 3, 376, 84, 'round.png', LINE, 20, vis='!' + f) + img(0, 3, 376, 84, 'round.png', GLOW, 20, vis=f)) if focus else ''
    words = lambda a, b, t, v: img(24, 27, 34, 34, LP('glyph'), t, vis=v) + label(78, 9, 280, 40, '$INFO[ListItem.Label]', 'font13', a, vis=v) + \
        label(78, 46, 280, 32, LP('value'), 'font10', b, vis=both(empty('on'), v)) + label(78, 46, 280, 32, LP('value'), 'font10', t, vis=both(full('on'), v), scroll=bool(focus), bold=True)
    return s + (words(INK, 'FF4A3A1C', INK, f) + words(TEXT, SOFT, GLOW, '!' + f) if focus else words(TEXT, SOFT, GLOW, None))


p += container('list', 410, X + 20, 136, 380, 792, 380, 88, kind(0), kind(1), nav(left=410, right=411, up=412, down=412))
p += label(X + 448, 142, 440, 40, P('help'), 'font12', SOFT)
p += container('list', 411, X + 432, 190, 472, 876, 472, 73, line(0, 411, 472, 73, False, 90), line(1, 411, 472, 73, False, 90), nav(left=410, right=411, up=411, down=411))
p += container('list', 412, X + 24, 976, 380, 66, 190, 66, pill(190, 0, 412, icon=False, align='center'), pill(190, 1, 412, icon=False, align='center'), nav(left=412, right=411, up=410, down=410), None, 'horizontal')
write('lantern-filter.xml', group(img(620, 0, 1300, 1080, 'fadeleft.png', 'B0060A0C', flip=True), FADE) + group(p, slide(W)), 410, True)

# ---------------- connect with a phone ----------------
e = img(0, 0, 1920, 1080, 'white.png', BG) + img(0, 0, 1920, 1080, 'vignette.png', RAILBG)
e += img(130, 170, 760, 760, 'halo.png', '90FFB454', 44) + img(170, 210, 680, 680, 'round.png', 'FFFFFFFF', 20) + img(190, 230, 640, 640, P('qr'), aspect='keep')
e += label(960, 210, 860, 64, 'Connect accounts', 'font45', TEXT, bold=True)
for n, t in enumerate(('Put your phone on the same Wi-Fi as this device.', 'Scan the code with its camera and open the link.', 'Connect AniList, MyAnimeList or Kitsu there.')):
    e += img(960, 312 + n * 76, 48, 48, 'disc.png', PANEL) + label(960, 312 + n * 76, 48, 48, str(n + 1), 'font12', GLOW, 'center', bold=True) + label(1030, 312 + n * 76, 800, 48, t, 'font13', TEXT)
e += img(966, 556, 34, 34, 'ic-lock.png', SOFT) + label(1030, 550, 800, 48, 'Lantern never asks for your password.', 'font12', SOFT)
e += label(960, 636, 860, 36, 'No camera? Type this address in the phone browser:', 'font12', SOFT) + label(960, 676, 900, 44, P('address'), 'font13', TEXT)
e += img(960, 752, 28, 36, 'lantern.png', anim=PULSE) + label(1006, 748, 800, 44, P('status'), 'font13', GLOW)
e += container('list', 300, 960, 826, 272, 62, 272, 62, pill(272, 0, 300), pill(272, 1, 300), nav(left=300, right=300, up=300, down=300))
write('lantern-connect.xml', e, 300, True)


# ---------------- a year in numbers ----------------
y = img(0, 0, 1920, 1080, 'white.png', BG) + img(0, 0, 1920, 1080, 'vignette.png', RAILBG)
y += label(96, 60, 1100, 72, P('heading'), 'font45', TEXT, bold=True)
y += container('list', 500, 96, 146, 1500, 62, 190, 62, pill(190, 0, 500, icon=False, align='center'), pill(190, 1, 500, icon=False, align='center'), nav(left=500, right=500, up=500, down=502), None, 'horizontal')
for n, (k, t) in enumerate((('hours', 'hours'), ('episodes', 'episodes'), ('titles', 'titles'))):
    y += img(96 + n * 272, 246, 252, 176, 'round.png', PANEL, 20) + label(120 + n * 272, 268, 210, 72, P(k), 'font45', GLOW, bold=True) + label(120 + n * 272, 350, 210, 44, t, 'font13', SOFT)
y += label(96, 442, 800, 130, P('note'), 'font13', TEXT, wrap=True)
y += label(980, 240, 800, 44, 'What you watched most', 'font13', TEXT, bold=True)
bar = label(0, 0, 230, 46, '$INFO[ListItem.Label]', 'font12', SOFT) + img(240, 17, 470, 12, 'white.png', '20FFFFFF') + img(240, 17, 470, 12, LP('bar'), GLOW) + label(726, 0, 110, 46, LP('hours'), 'font12', TEXT, 'right')
y += container('list', 501, 980, 292, 850, 276, 850, 46, bar, bar)
y += label(96, 604, 800, 44, 'Your favorites', 'font13', TEXT, bold=True) + label(96, 664, 1000, 44, P('nobest'), 'font13', SOFT, vis=full('nobest', False))
y += container('list', 502, 80, 652, 1824, 400, 228, 396, poster(196, 294, 0, 502), poster(196, 294, 1, 502), nav(left=502, right=502, up=500, down=502), None, 'horizontal')
write('lantern-year.xml', y, 500, True)


# ---------------- textures ----------------
def rounded(w, h, r, name, s=4):
    im = Image.new('L', (w * s, h * s), 0)
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w * s - 1, h * s - 1), r * s, fill=255)
    a = im.resize((w, h), Image.LANCZOS)
    o = Image.new('RGBA', (w, h), (255, 255, 255, 0))
    o.putalpha(a)
    o.save(os.path.join(MEDIA, name))


Image.new('RGBA', (8, 8), 'white').save(os.path.join(MEDIA, 'white.png'))
rounded(64, 64, 14, 'round.png')
rounded(400, 600, 24, 'postermask.png')
rounded(760, 250, 16, 'widemask.png')


def save(a, name):
    o = Image.new('RGBA', a.size, (255, 255, 255, 0))
    o.putalpha(a)
    o.save(os.path.join(MEDIA, name))


rounded(54, 54, 27, 'pill.png')
rounded(42, 42, 21, 'disc.png')
rounded(736, 412, 28, 'cardmask.png')
rounded(580, 292, 28, 'tilemask.png')
rounded(128, 192, 18, 'thumbmask.png')


def ring(size, r, width, name, s=4):
    a = Image.new('L', (size * s, size * s), 0)
    ImageDraw.Draw(a).rounded_rectangle((0, 0, size * s - 1, size * s - 1), r * s, outline=255, width=width * s)
    save(a.resize((size, size), Image.LANCZOS), name)


ring(54, 27, 2, 'pillring.png')
for n_ in range(1, 21):     # how much of a show has been seen
    bar_ = Image.new('L', (200, 5), 0)
    bar_.paste(255, (0, 0, n_ * 10, 5))
    save(bar_, 'bar-%d.png' % n_)


def halo(size=120, inset=20, r=16):
    a = Image.new('L', (size, size), 0)
    ImageDraw.Draw(a).rounded_rectangle((inset, inset, size - inset, size - inset), r, fill=235)
    save(a.filter(ImageFilter.GaussianBlur(9)), 'halo.png')


halo()


def foot(w=400, h=200, r=24):
    """Dark at the bottom so words can be read on a picture, with the picture's round corners."""
    a, m = Image.new('L', (w, h)), Image.new('L', (w * 4, h * 4), 0)
    a.putdata([int(255 * min(1, (y / (h - 1)) ** 1.15)) for y in range(h) for _ in range(w)])
    ImageDraw.Draw(m).rounded_rectangle((0, -200, w * 4 - 1, h * 4 - 1), r * 4, fill=255)
    m = m.resize((w, h), Image.LANCZOS)
    save(Image.composite(a, Image.new('L', (w, h), 0), m), 'foot.png')


foot()


def vignette(w=330, h=216):
    """The wall gets darker away from the light at the top."""
    a = Image.new('L', (w, h))
    a.putdata([int(255 * max(0, min(1, .05 + .95 * (y / h) ** .8 + .25 * abs(x / w - .5)))) for y in range(h) for x in range(w)])
    save(a, 'vignette.png')


vignette()


def icon(name, draw, size=64, s=8):
    """Line icons on a 24 by 24 grid."""
    k = size * s / 24.0
    a = Image.new('L', (size * s, size * s), 0)
    g = ImageDraw.Draw(a)

    class Pen:
        w = 1.9

        def line(self, *pts, w=None, fill=255):
            w = w or self.w
            q = [(x * k, y * k) for x, y in pts]
            g.line(q, fill=fill, width=int(w * k), joint='curve')
            for x, y in q:
                g.ellipse((x - w * k / 2, y - w * k / 2, x + w * k / 2, y + w * k / 2), fill=fill)

        def box(self, x0, y0, x1, y1, r=2, fill=False, erase=False):
            v = 0 if erase else 255
            g.rounded_rectangle((x0 * k, y0 * k, x1 * k, y1 * k), r * k, fill=v if fill or erase else None, outline=v, width=int(self.w * k))

        def oval(self, x, y, r, fill=False, erase=False):
            v = 0 if erase else 255
            g.ellipse(((x - r) * k, (y - r) * k, (x + r) * k, (y + r) * k), fill=v if fill or erase else None, outline=v, width=int(self.w * k))

        def arc(self, x, y, r, a0, a1):
            n = 40
            self.line(*[(x + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), y + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)])

        def shape(self, *pts, fill=255):
            g.polygon([(x * k, y * k) for x, y in pts], fill=fill)
    draw(Pen())
    save(a.resize((size, size), Image.LANCZOS), 'ic-%s.png' % name)


def star(p, x, y, r, inner=.45, n=5, fill=True):
    pts = [(x + (r if i % 2 == 0 else r * inner) * math.sin(math.pi * i / n), y - (r if i % 2 == 0 else r * inner) * math.cos(math.pi * i / n)) for i in range(2 * n)]
    p.shape(*pts) if fill else p.line(*(pts + pts[:1]))


def draw_gear(p):
    for i in range(8):
        t = math.pi * i / 4
        p.line((12 + 6.5 * math.cos(t), 12 + 6.5 * math.sin(t)), (12 + 8.8 * math.cos(t), 12 + 8.8 * math.sin(t)), w=3)
    p.oval(12, 12, 6.8, fill=True)
    p.oval(12, 12, 2.9, erase=True)


def draw_layout(*boxes):
    def d(p):
        p.w = 1.4
        p.box(1.5, 4, 22.5, 20, 2)
        for b in boxes:
            p.box(*b, r=.7, fill=True)
    return d


ICONS = {
    'home': lambda p: (p.line((3.5, 11.5), (12, 4), (20.5, 11.5)), p.line((6, 10), (6, 20), (18, 20), (18, 10)), p.line((12, 20), (12, 15))),
    'spark': lambda p: (star(p, 10, 13, 8, .3, 4), star(p, 19, 5, 3.6, .3, 4)),
    'leaf': lambda p: (p.arc(20, 20, 15.5, 180, 270), p.arc(4.5, 4.5, 15.5, 0, 90), p.line((4, 20), (13, 11))),
    'tiles': lambda p: [p.box(x, y, x + 7, y + 7, 1.6) for x in (3.5, 13.5) for y in (3.5, 13.5)],
    'calendar': lambda p: (p.box(3.5, 5, 20.5, 20.5, 2.4), p.line((3.5, 10), (20.5, 10)), p.line((8, 3), (8, 6)), p.line((16, 3), (16, 6)), p.oval(8.2, 15, 1.4, True), p.oval(12.6, 15, 1.4, True)),
    'bookmark': lambda p: p.line((6, 3.5), (18, 3.5), (18, 20.5), (12, 15.5), (6, 20.5), (6, 3.5)),
    'bookmarked': lambda p: (p.shape((6, 3.5), (18, 3.5), (18, 20.5), (12, 15.5), (6, 20.5)), p.line((6, 3.5), (18, 3.5), (18, 20.5), (12, 15.5), (6, 20.5), (6, 3.5))),
    'check': lambda p: p.line((4.5, 12.5), (10, 18), (20, 6.5), w=2.6),
    'eye': lambda p: (p.arc(12, 20, 12.4, 220, 320), p.arc(12, 4, 12.4, 40, 140), p.oval(12, 12, 3, True)),
    'search': lambda p: (p.oval(10.5, 10.5, 6.8), p.line((15.5, 15.5), (20.5, 20.5), w=2.4)),
    'gear': draw_gear,
    'dots': lambda p: [p.oval(x, 12, 2, True) for x in (5, 12, 19)],
    'filter': lambda p: [(p.line((3.5, y), (20.5, y)), p.oval(x, y, 2.9, True), p.oval(x, y, 1.2, erase=True)) for x, y in ((15.5, 6), (8, 12), (14, 18))],
    'sort': lambda p: (p.line((4, 6), (13, 6)), p.line((4, 12), (11, 12)), p.line((4, 18), (9, 18)), p.line((18, 5), (18, 19)), p.line((14.6, 15.6), (18, 19), (21.4, 15.6))),
    'play': lambda p: (p.shape((7, 4.5), (19.5, 12), (7, 19.5)), p.line((7, 4.5), (19.5, 12), (7, 19.5), (7, 4.5))),
    'plus': lambda p: (p.line((12, 4.5), (12, 19.5), w=2.4), p.line((4.5, 12), (19.5, 12), w=2.4)),
    'minus': lambda p: p.line((4.5, 12), (19.5, 12), w=2.4),
    'close': lambda p: (p.line((6, 6), (18, 18), w=2.4), p.line((18, 6), (6, 18), w=2.4)),
    'film': lambda p: (p.box(3, 5, 21, 19, 2), p.line((8, 5), (8, 19)), p.line((16, 5), (16, 19)), p.line((3, 12), (8, 12)), p.line((16, 12), (21, 12))),
    'shelf': lambda p: (p.box(4, 4, 8.5, 20, 1), p.box(8.5, 4, 13, 20, 1), p.line((15.2, 5.4), (19.8, 19.4), w=3.6)),
    'star': lambda p: (star(p, 12, 12.6, 9.4), p.oval(12, 12.8, 3)),
    'clock': lambda p: (p.oval(12, 12, 9), p.line((12, 7), (12, 12.4), (15.8, 14.4))),
    'tv': lambda p: (p.box(3, 4.5, 21, 16.5, 2), p.line((8, 20), (16, 20))),
    'globe': lambda p: (p.oval(12, 12, 9), p.line((3, 12), (21, 12)), p.arc(4.5, 12, 11.6, -51, 51), p.arc(19.5, 12, 11.6, 129, 231)),
    'puzzle': lambda p: (p.box(3.5, 8, 16.5, 20.5, 1.6, True), p.oval(10, 6.6, 3, True), p.oval(17.8, 14.2, 3, True)),
    'link': lambda p: (p.arc(8, 16, 4.6, 45, 315), p.arc(16, 8, 4.6, -135, 135), p.line((9, 15), (15, 9))),
    'bell': lambda p: (p.arc(12, 10.5, 6, 180, 360), p.line((6, 10.5), (6, 15), (4, 17.5), (20, 17.5), (18, 15), (18, 10.5)), p.line((10.5, 20.8), (13.5, 20.8))),
    'refresh': lambda p: (p.arc(12, 12, 8, 0, 285), p.line((11.2, .9), (14.5, 4.2), (11.2, 7.5))),
    'lock': lambda p: (p.box(5, 10.5, 19, 20.5, 2, True), p.arc(12, 9.5, 4.4, 180, 360), p.line((7.6, 9.5), (7.6, 11)), p.line((16.4, 9.5), (16.4, 11))),
    'text': lambda p: (p.line((4, 6), (14, 6), w=2.3), p.line((9, 6), (9, 19), w=2.3), p.line((15, 12), (21, 12)), p.line((18, 12), (18, 19))),
    'hide': lambda p: (p.arc(12, 20, 12.4, 220, 320), p.arc(12, 4, 12.4, 40, 140), p.oval(12, 12, 3, True), p.line((5, 20), (19, 4), w=2.4)),
    'send': lambda p: (p.line((12, 16), (12, 4), w=2.2), p.line((7, 8.6), (12, 3.8), (17, 8.6), w=2.2), p.line((4.5, 15), (4.5, 20), (19.5, 20), (19.5, 15))),
    'length': lambda p: (p.line((3, 12), (21, 12)), p.line((3, 7.5), (3, 16.5)), p.line((21, 7.5), (21, 16.5)), p.line((9, 9.8), (9, 14.2)), p.line((15, 9.8), (15, 14.2))),
    'lantern': lambda p: (p.line((12, 1.5), (12, 4)), p.line((8.5, 4.4), (15.5, 4.4)), p.box(4.5, 6, 19.5, 18.6, 6.2), p.line((4.8, 12.3), (19.2, 12.3)), p.line((8.5, 20.2), (15.5, 20.2)), p.line((12, 20.4), (12, 22.6))),
    'heart': lambda p: (p.oval(8, 9, 4.6, True), p.oval(16, 9, 4.6, True), p.shape((3.9, 11.2), (20.1, 11.2), (12, 20.6)), p.shape((7, 7), (17, 7), (17, 12), (7, 12))),
    'up': lambda p: p.line((5, 15.5), (12, 8.5), (19, 15.5), w=2.6),
    'level': lambda p: (p.line((5, 9.5), (19, 9.5), w=2.6), p.line((5, 14.5), (19, 14.5), w=2.6)),
    'down': lambda p: p.line((5, 8.5), (12, 15.5), (19, 8.5), w=2.6),
    'v-auto': lambda p: (star(p, 11, 13, 8.4, .3, 4), star(p, 19.4, 5, 3.4, .3, 4)),
    'v-showcase': draw_layout((4, 6.4, 13, 8), (4, 9.2, 10, 10.4), *[(3.8 + i * 4.3, 13.4, 7 + i * 4.3, 18) for i in range(4)]),
    'v-grid': draw_layout(*[(3.8 + i * 4.3, y, 7 + i * 4.3, y + 5) for i in range(4) for y in (6.2, 12.8)]),
    'v-large': draw_layout(*[(4 + i * 5.8, 6.4, 8.4 + i * 5.8, 17.6) for i in range(3)]),
    'v-small': draw_layout(*[(3.7 + i * 2.9, y, 5.6 + i * 2.9, y + 2.9) for i in range(6) for y in (6, 10.5, 15)]),
    'v-details': draw_layout(*[(3.8 + i * 3.6, y, 6.5 + i * 3.6, y + 5) for i in range(3) for y in (6.2, 12.8)], (15.2, 6.2, 20.4, 10.4), (15.2, 12.2, 20.4, 13.2), (15.2, 15, 18.8, 16)),
    'v-cards': draw_layout(*[(3.8 + i * 5.8, y, 8.8 + i * 5.8, y + 4.6) for i in range(3) for y in (6.6, 12.8)]),
    'v-list': draw_layout(*[(4, y, 12, y + 2.3) for y in (6.4, 10.2, 14)], (14, 6.4, 20.4, 11), (14, 12.8, 20.4, 13.8), (14, 15.4, 18, 16.4)),
}
for n_, d_ in ICONS.items():
    icon(n_, d_, size=96 if n_.startswith('v-') else 64)


def dice(p):
    p.box(4, 4, 20, 20, 3.4)
    for x, y in ((8.4, 8.4), (15.6, 8.4), (12, 12), (8.4, 15.6), (15.6, 15.6)):
        p.oval(x, y, 1.1, True)


MORE = {
    'dice': dice,
    'person': lambda p: (p.oval(12, 8, 4.2, True), p.shape(*[(12 + 8 * math.cos(math.radians(a)), 21 + 8 * math.sin(math.radians(a))) for a in range(180, 361, 6)])),
    'smile': lambda p: (p.oval(12, 12, 9), p.oval(8.6, 9.6, 1.1, True), p.oval(15.4, 9.6, 1.1, True), p.arc(12, 12, 4.8, 20, 160)),
    'bolt': lambda p: p.shape((13.6, 2.5), (5, 13.6), (11, 13.6), (9.8, 21.5), (19, 9.8), (12.6, 9.8)),
    'drop': lambda p: (p.oval(12, 14.6, 6.4, True), p.shape((12, 2.6), (17.6, 11.6), (6.4, 11.6))),
}
for n_, d_ in MORE.items():
    icon(n_, d_)


def mic(size=64, s=4):
    im = Image.new('L', (size * s, size * s), 0)
    g, k = ImageDraw.Draw(im), size * s / 64
    b = lambda *v: tuple(int(x * k) for x in v)
    g.rounded_rectangle(b(22, 2, 42, 38), int(10 * k), fill=255)
    g.arc(b(12, 10, 52, 50), 0, 180, fill=255, width=int(5 * k))
    g.rectangle(b(29.5, 48, 34.5, 58), fill=255)
    g.rounded_rectangle(b(20, 56, 44, 61), int(2 * k), fill=255)
    o = Image.new('RGBA', (size, size), (255, 255, 255, 0))
    o.putalpha(im.resize((size, size), Image.LANCZOS))
    o.save(os.path.join(MEDIA, 'ic-mic.png'))


mic()


def fade(name, w, h, fn):
    o = Image.new('RGBA', (w, h), (255, 255, 255, 0))
    a = Image.new('L', (w, h))
    a.putdata([int(255 * max(0, min(1, fn(x / (w - 1), y / (h - 1)))) ** 1.4) for y in range(h) for x in range(w)])
    o.putalpha(a)
    o.save(os.path.join(MEDIA, name))


fade('fadeleft.png', 256, 4, lambda x, y: 1 - x)
fade('fadeup.png', 4, 256, lambda x, y: y)
fade('fadedown.png', 4, 256, lambda x, y: 1 - y)


def lantern(size, bg=None):
    """Paper lantern mark, drawn large then reduced."""
    W, H = 880, 1120
    im = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    g = ImageDraw.Draw(im)
    g.rounded_rectangle((410, 0, 470, 150), 30, fill='#A9B8B8')
    g.rounded_rectangle((270, 120, 610, 200), 30, fill='#F3EEE3')
    g.rounded_rectangle((60, 190, 820, 940), 330, fill='#FFB454')
    for y in (380, 565, 750):
        g.rectangle((60, y - 12, 820, y + 12), fill='#D98A2B')
    g.rounded_rectangle((270, 930, 610, 1010), 30, fill='#F3EEE3')
    g.rounded_rectangle((420, 1000, 460, 1120), 20, fill='#A9B8B8')
    if not bg:
        return im.resize((size, size * H // W), Image.LANCZOS)
    o = Image.new('RGBA', bg, '#10191C')
    halo = Image.new('RGBA', bg, (0, 0, 0, 0))
    cx, cy = bg[0] // 2, bg[1] // 2
    ImageDraw.Draw(halo).ellipse((cx - size, cy - size, cx + size, cy + size), fill=(255, 180, 84, 70))
    o.alpha_composite(halo.filter(ImageFilter.GaussianBlur(size // 3)))
    k = lantern(size)
    o.alpha_composite(k, (cx - k.width // 2, cy - k.height // 2))
    return o.convert('RGB')


lantern(176).save(os.path.join(MEDIA, 'lantern.png'))
lantern(230, (512, 512)).save(os.path.join(ROOT, 'icon.png'))
lantern(260, (1920, 1080)).save(os.path.join(ROOT, 'fanart.jpg'), quality=88)
print('skin written')
