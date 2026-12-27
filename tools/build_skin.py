"""Writes the window XML and textures. Run after changing the look."""
import os
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'script.lantern')
XML = os.path.join(ROOT, 'resources/skins/Default/1080i')
MEDIA = os.path.join(ROOT, 'resources/skins/Default/media')
os.makedirs(XML, exist_ok=True)
os.makedirs(MEDIA, exist_ok=True)

BG, PANEL, LINE = 'FF10191C', 'FF1A272B', 'FF2C3D42'
TEXT, SOFT, GLOW, INK = 'FFF3EEE3', 'FFA9B8B8', 'FFFFB454', 'FF1B1408'


def P(s):
    return '$INFO[Window.Property(%s)]' % s


def box(x, y, w, h):
    return '<left>%d</left><top>%d</top><width>%d</width><height>%d</height>' % (x, y, w, h)


def img(x, y, w, h, tex, color=None, border=0, diffuse=None, aspect='stretch', vis=None, bg=False):
    a = ''.join([' border="%d"' % border if border else '', ' colordiffuse="%s"' % color if color else '',
                 ' diffuse="%s"' % diffuse if diffuse else '', ' background="true"' if bg else ''])
    return '<control type="image">%s%s<texture%s>%s</texture><aspectratio>%s</aspectratio></control>\n' % (
        box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', a, tex, aspect)


def label(x, y, w, h, text, font='font13', color=TEXT, align='left', vis=None, wrap=False, scroll=False):
    kind = 'textbox' if wrap else 'label'
    extra = '' if wrap else '<aligny>center</aligny>' + ('<scroll>true</scroll>' if scroll else '')
    return '<control type="%s">%s%s<font>%s</font><textcolor>%s</textcolor><align>%s</align>%s<label>%s</label></control>\n' % (
        kind, box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', font, color, align, extra, text)


def container(kind, cid, x, y, w, h, iw, ih, item, focus, nav='', vis=None, orient='vertical', extra=''):
    return '''<control type="%s" id="%d">%s%s%s<orientation>%s</orientation><scrolltime tween="cubic" easing="out">220</scrolltime>%s
<itemlayout width="%d" height="%d">%s</itemlayout><focusedlayout width="%d" height="%d">%s</focusedlayout></control>\n''' % (
        kind, cid, box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', nav, orient, extra, iw, ih, item, iw, ih, focus)


def nav(**k):
    return ''.join('<on%s>%s</on%s>' % (d, t, d) for d, t in k.items())


def poster(pw, ph, focus, cid):
    pad, L = 8, 'ListItem.'
    has = 'Control.HasFocus(%d)' % cid
    s = ''
    if focus:
        s += img(0, 0, pw + 16, ph + 16, 'round.png', GLOW, 20, vis=has)
    s += img(pad, pad, pw, ph, 'round.png', PANEL, 20)
    s += img(pad, pad, pw, ph, '$INFO[ListItem.Art(poster)]', diffuse='postermask.png', aspect='scale', bg=True)
    s += img(pad + 8, pad + 8, pw - 16, 38, 'round.png', 'E610191C', 18, vis='!String.IsEmpty(ListItem.Property(badge))')
    s += label(pad + 16, pad + 8, pw - 32, 38, '$INFO[ListItem.Property(badge)]', 'font10', GLOW, 'center')
    s += label(pad + 2, ph + 20, pw - 4, 36, '$INFO[ListItem.Label]', 'font12', TEXT if focus else SOFT, scroll=focus)
    return s


def pill(w, focus, cid, text='$INFO[ListItem.Label]', align='center'):
    has = 'Control.HasFocus(%d)' % cid
    s = img(0, 4, w - 12, 50, 'round.png', PANEL, 20)
    if focus:
        s += img(0, 4, w - 12, 50, 'round.png', GLOW, 20, vis=has)
        return s + label(16, 4, w - 44, 50, text, 'font12', INK, align, vis=has) + \
            label(16, 4, w - 44, 50, text, 'font12', TEXT, align, vis='!' + has)
    s += img(0, 4, w - 12, 50, 'round.png', LINE, 20, vis='!String.IsEmpty(ListItem.Property(on))')
    return s + label(16, 4, w - 44, 50, text, 'font12', TEXT, align)


def window(controls, default, dialog=False):
    return '''<?xml version="1.0" encoding="UTF-8"?>
<window%s><defaultcontrol always="true">%d</defaultcontrol><backgroundcolor>FF10191C</backgroundcolor>
<coordinates><left>0</left><top>0</top></coordinates><controls>
%s</controls></window>''' % (' type="dialog"' if dialog else '', default, controls)


def view(v):
    return 'String.IsEqual(Window.Property(view),%s)' % v


# ---------------- main window ----------------
c = img(0, 0, 1920, 1080, 'white.png', BG)
# showcase backdrop
SC = view('showcase')
c += img(620, 0, 1300, 640, '$INFO[Container(52).ListItem.Art(backdrop)]', aspect='scale', vis=SC, bg=True)
c += img(620, 0, 700, 640, 'fadeleft.png', BG, vis=SC)
c += img(620, 240, 1300, 402, 'fadeup.png', BG, vis=SC)
c += img(620, 0, 1300, 220, 'fadedown.png', BG, vis=SC)
# rail
c += img(0, 0, 270, 1080, 'white.png', 'FF0B1214')
c += img(34, 40, 44, 56, 'lantern.png')
c += label(92, 40, 170, 56, 'Lantern', 'font37', TEXT)
RI = label(36, 0, 222, 70, '$INFO[ListItem.Label]', 'font13', SOFT, vis='String.IsEmpty(ListItem.Property(on))') + \
    img(0, 16, 6, 38, 'white.png', GLOW, vis='!String.IsEmpty(ListItem.Property(on))') + \
    label(36, 0, 222, 70, '$INFO[ListItem.Label]', 'font13', TEXT, vis='!String.IsEmpty(ListItem.Property(on))')
RF = img(0, 16, 6, 38, 'white.png', GLOW, vis='!String.IsEmpty(ListItem.Property(on)) + !Control.HasFocus(9000)') + \
    img(20, 6, 236, 58, 'round.png', GLOW, 20, vis='Control.HasFocus(9000)') + \
    label(36, 0, 212, 70, '$INFO[ListItem.Label]', 'font13', INK, vis='Control.HasFocus(9000)') + \
    label(36, 0, 212, 70, '$INFO[ListItem.Label]', 'font13', TEXT, vis='!Control.HasFocus(9000)')
def to_content(d, ids):
    return ''.join('<on%s condition="Control.IsVisible(%d)">%d</on%s>' % (d, i, i, d) for i in ids)


RIGHT = to_content('right', (50, 51, 52, 78, 70, 74))
c += container('list', 9000, 0, 150, 270, 770, 270, 70, RI, RF, RIGHT + nav(left=9001, up=9000, down=9000))
c += label(36, 960, 220, 40, 'Left: settings', 'font10', 'FF6F8080', vis='!Control.HasFocus(9001)')
c += label(36, 1000, 220, 40, 'Hold OK: options', 'font10', 'FF6F8080')
gear = img(20, 6, 236, 58, 'round.png', GLOW, 20) + label(36, 0, 212, 70, '$INFO[ListItem.Label]', 'font13', INK)
c += container('list', 9001, 0, 890, 270, 70, 270, 70, gear, gear, nav(left=9001, right=9000, up=9000, down=9000), 'Control.HasFocus(9001)').replace(
    '<visible>Control.HasFocus(9001)</visible>', '<visible allowhiddenfocus="true">Control.HasFocus(9001)</visible><animation effect="slide" start="-270,0" end="0,0" time="160">Visible</animation>', 1)
# header
c += label(320, 40, 1100, 56, P('title'), 'font45', TEXT)
c += label(1420, 40, 460, 56, P('count'), 'font12', SOFT, 'right')
# chips: filters, or days in the calendar
CH = 'String.IsEqual(Window.Property(chips),1)'
c += container('list', 73, 320, 116, 1580, 60, 262, 60, pill(262, 0, 73), pill(262, 1, 73),
               nav(left=9000, right=73, up=73) + to_content('down', (50, 51, 52)), CH, 'horizontal')
c += '<control type="group" id="500">\n'
c += container('panel', 50, 312, 200, 1600, 880, 226, 372, poster(200, 300, 0, 50), poster(200, 300, 1, 50),
               nav(left=9000, right=50, up=73, down=50), view('grid'))
# list view
row = lambda f: (img(0, 4, 780, 116, 'round.png', GLOW, 20, vis='Control.HasFocus(51)') if f else '') + \
    img(4, 8, 772, 108, 'round.png', LINE if f else PANEL, 20) + \
    img(14, 16, 62, 92, '$INFO[ListItem.Art(poster)]', aspect='scale', bg=True) + \
    label(94, 16, 660, 44, '$INFO[ListItem.Label]', 'font13', TEXT, scroll=bool(f)) + \
    label(94, 62, 660, 36, '$INFO[ListItem.Property(meta)]', 'font12', SOFT) + \
    label(500, 62, 260, 36, '$INFO[ListItem.Property(badge)]', 'font12', GLOW, 'right')
c += container('list', 51, 320, 200, 780, 868, 780, 124, row(0), row(1), nav(left=9000, right=51, up=73, down=51), view('list'))


def info(cid, x, y, w, lines, v):
    i = 'Container(%d).ListItem.' % cid
    return label(x, y, w, 60, '$INFO[%sLabel]' % i, 'font45', TEXT, vis=v, scroll=True) + \
        label(x, y + 66, w, 40, '$INFO[%sProperty(meta)]' % i, 'font13', GLOW, vis=v) + \
        label(x, y + 106, w, 40, '$INFO[%sProperty(genres)]' % i, 'font12', SOFT, vis=v) + \
        label(x, y + 160, w, lines * 36, '$INFO[%sProperty(plot)]' % i, 'font12', TEXT, vis=v, wrap=True)


c += img(1130, 204, 760, 250, '$INFO[Container(51).ListItem.Art(backdrop)]', diffuse='widemask.png', aspect='scale', vis=view('list'), bg=True)
c += info(51, 1134, 474, 750, 11, view('list'))
c += info(52, 320, 216, 860, 6, SC)
c += container('list', 52, 312, 680, 1600, 390, 226, 390, poster(200, 300, 0, 52), poster(200, 300, 1, 52),
               nav(left=9000, right=52, up=73, down=52), SC, 'horizontal')
# category tiles
tile_i = {}
for f in (0, 1):   # one plate per group: Kodi can't read a texture colour from an item property
    s = img(0, 0, 306, 114, 'round.png', GLOW, 20, vis='Control.HasFocus(74)') if f else ''
    for g, col in (('Worlds', 'FF1F4E5A'), ('Action', 'FF7A3524'), ('Feel-good', 'FF52602A'), ('Dark', 'FF4A2F52'), ('Made for', 'FF35424F')):
        s += img(7, 7, 292, 100, 'round.png', col, 20, vis='String.IsEqual(ListItem.Property(group),%s)' % g)
    tile_i[f] = s + label(28, 16, 256, 46, '$INFO[ListItem.Label]', 'font13', TEXT, scroll=bool(f)) + \
        label(28, 58, 256, 34, '$INFO[ListItem.Property(group)]', 'font10', 'CCF3EEE3')
c += container('panel', 74, 314, 130, 1590, 940, 316, 118, tile_i[0], tile_i[1], nav(left=9000, right=74, up=74, down=74), view('categories'))
# search
SE = view('search')
c += img(320, 120, 1570, 70, 'round.png', PANEL, 20, vis=SE)
c += label(348, 120, 1050, 70, P('query'), 'font37', TEXT, vis=SE)
c += label(348, 120, 1200, 70, 'A title, a nickname, or what it is about', 'font13', SOFT, vis=SE + ' + String.IsEmpty(Window.Property(query))')
c += label(1300, 120, 565, 70, P('understood'), 'font12', GLOW, 'right', vis=SE)
key = lambda f: img(3, 3, 64, 58, 'round.png', PANEL, 20) + \
    (img(3, 3, 64, 58, 'round.png', GLOW, 20, vis='Control.HasFocus(70)') +
     label(3, 3, 64, 58, '$INFO[ListItem.Label]', 'font13', INK, 'center', vis='Control.HasFocus(70)') +
     label(3, 3, 64, 58, '$INFO[ListItem.Label]', 'font13', TEXT, 'center', vis='!Control.HasFocus(70)')
     if f else label(3, 3, 64, 58, '$INFO[ListItem.Label]', 'font13', TEXT, 'center'))
VO = SE + ' + !String.IsEmpty(Window.Property(voice))'      # Android and Google TV only
mic = lambda f: pill(426, f, 78) + img(74, 13, 32, 32, 'mic.png', GLOW, vis='!Control.HasFocus(78)') + \
    (img(74, 13, 32, 32, 'mic.png', INK, vis='Control.HasFocus(78)') if f else '')
c += container('list', 78, 320, 204, 420, 58, 426, 58, mic(0), mic(1), nav(left=9000, right=71, up=78, down=70), VO)
c += container('panel', 70, 317, 272, 430, 384, 70, 64, key(0), key(1), nav(left=9000, right=71, up=78, down=76), SE)
wide = lambda f: pill(426, f, 76, align='left')
c += container('list', 76, 320, 664, 420, 116, 426, 58, wide(0), wide(1), nav(left=9000, right=71, up=70, down=72), SE)
c += label(324, 794, 400, 36, P('hint'), 'font12', SOFT, vis=SE)
sug = lambda f: pill(426, f, 72, align='left')
c += container('list', 72, 320, 832, 420, 232, 426, 58, sug(0), sug(1), nav(left=9000, right=71, up=76, down=72), SE)
c += container('panel', 71, 772, 266, 1140, 810, 226, 372, poster(200, 300, 0, 71), poster(200, 300, 1, 71),
               nav(left=70, right=71, up=77, down=71), SE)
c += container('list', 77, 780, 202, 1130, 60, 262, 60, pill(262, 0, 77), pill(262, 1, 77),
               nav(left=70, right=77, up=77, down=71), SE, 'horizontal')
c += '</control>\n'
MSG = '!String.IsEmpty(Window.Property(message))'
c += label(780, 560, 1000, 200, P('message'), 'font13', SOFT, 'center', vis=MSG, wrap=True)
c += img(1840, 1020, 40, 40, 'lantern.png', vis='!String.IsEmpty(Window.Property(busy))')
c += label(1500, 1016, 330, 48, 'Loading', 'font12', GLOW, 'right', vis='!String.IsEmpty(Window.Property(busy))')
open(os.path.join(XML, 'lantern-main.xml'), 'w').write(window(c, 9000))

# ---------------- title page ----------------
d = img(0, 0, 1920, 1080, 'white.png', BG)
d += img(420, 0, 1500, 620, P('backdrop'), aspect='scale', bg=True)
d += img(420, 0, 800, 620, 'fadeleft.png', BG) + img(420, 220, 1500, 402, 'fadeup.png', BG)
d += img(80, 80, 340, 510, 'round.png', PANEL, 20) + img(80, 80, 340, 510, P('poster'), diffuse='postermask.png', aspect='scale', bg=True)
d += label(470, 80, 1340, 64, P('name'), 'font45', TEXT, scroll=True)
d += label(470, 146, 1300, 40, P('other'), 'font12', SOFT)
d += label(470, 190, 1300, 44, P('meta'), 'font13', GLOW)
d += label(470, 234, 1300, 40, P('genres'), 'font12', SOFT)
d += label(470, 290, 1100, 216, P('plot'), 'font12', TEXT, wrap=True)
b = lambda f: pill(272, f, 200)
d += container('list', 200, 470, 530, 1400, 60, 272, 60, b(0), b(1), nav(left=200, right=200, up=200, down=210), None, 'horizontal')
t = lambda f: pill(272, f, 210)
d += container('list', 210, 80, 624, 1100, 60, 272, 60, t(0), t(1), nav(left=210, right=210, up=200, down=211), None, 'horizontal')
d += container('list', 211, 72, 696, 1800, 380, 226, 380, poster(200, 300, 0, 211), poster(200, 300, 1, 211),
               nav(left=211, right=211, up=210, down=211), None, 'horizontal')
d += label(560, 820, 800, 60, P('rowmessage'), 'font13', SOFT, 'center')
open(os.path.join(XML, 'lantern-title.xml'), 'w').write(window(d, 200, True))


# ---------------- connect with a phone ----------------
e = img(0, 0, 1920, 1080, 'white.png', BG)
e += img(180, 200, 660, 660, 'round.png', 'FFFFFFFF', 20) + img(200, 220, 620, 620, P('qr'), aspect='keep')
e += label(920, 200, 860, 64, 'Connect accounts', 'font45', TEXT)
e += label(920, 290, 860, 330, '1.  Put your phone on the same Wi-Fi as this device.[CR]2.  Scan the code with its camera and open the link.[CR]'
           '3.  Connect AniList, MyAnimeList or Kitsu there.[CR][CR]Lantern never asks for your password.', 'font13', TEXT, wrap=True)
e += label(920, 640, 860, 36, 'No camera? Type this address in the phone browser:', 'font12', SOFT)
e += label(920, 680, 860, 44, P('address'), 'font13', TEXT)
e += label(920, 740, 860, 44, P('status'), 'font13', GLOW)
q = lambda f: pill(272, f, 300)
e += container('list', 300, 920, 804, 272, 60, 272, 60, q(0), q(1), nav(left=300, right=300, up=300, down=300))
open(os.path.join(XML, 'lantern-connect.xml'), 'w').write(window(e, 300, True))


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
    o.save(os.path.join(MEDIA, 'mic.png'))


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
