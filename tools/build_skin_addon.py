"""Builds the Lantern skin from Kodi's own Estuary skin, once per Kodi generation.

  python3 tools/build_skin_addon.py KODI_SOURCE OUTPUT
KODI_SOURCE holds Nexus/ and Omega/ folders, each with addons/skin.estuary from that branch of
github.com/xbmc/xbmc. Raise RELEASE for every new version; the last number is the Kodi version.
"""
import glob, os, re, shutil, sys
from PIL import Image

RELEASE = '1.0'
SRC, OUT = sys.argv[1:3]
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(HERE, 'script.lantern/resources/skins/Default/media')
GLOW, INK, PLATE, LINE, SOFT = 'glow', 'ink', 'plate', 'plate_line', 'soft'

COLORS = {'primary_background': 'FF2B444B', 'secondary_background': '00000000', 'dialog_tint': 'FF1A272B', 'background': 'FF10191C',
          'bg_image': 'FF909090', 'bg_overlay': '30FFFFFF', 'black': 'FF000000', 'white': 'FFF3EEE3', 'grey': 'FFA9B8B8', 'blue': 'FFFFC77D',
          'red': 'FFE0603A', 'button_focus': 'FFC47014', 'button_alt_focus': '80C47014', 'text_shadow': '22000000', 'border_alpha': '60FFFFFF',
          'disabled': '40FFFFFF', 'selected': 'FFFFB454', 'invalid': 'FFFF0000',
          'glow': 'FFFFB454', 'ink': 'FF1B1408', 'plate': 'FF1A272B', 'plate_line': 'FF2C3D42', 'soft': 'FFA9B8B8', 'page': 'FF10191C'}
STRINGS = {31990: 'Lantern list', 31991: 'Lantern showcase', 31992: 'Lantern grid', 31993: 'Home shortcut 1', 31994: 'Home shortcut 2',
           31995: 'Home shortcut 3', 31996: 'Browse anime', 31997: 'None'}


def box(x, y, w, h):
    return '<left>%d</left><top>%d</top><width>%d</width><height>%d</height>' % (x, y, w, h)


def img(x, y, w, h, tex, color=None, border=0, diffuse=None, aspect='stretch', vis=None, bg=False, fade=0):
    a = ''.join([' border="%d"' % border if border else '', ' colordiffuse="%s"' % color if color else '',
                 ' diffuse="%s"' % diffuse if diffuse else '', ' background="true"' if bg else ''])
    return '<control type="image">%s%s%s<aspectratio>%s</aspectratio><texture%s>%s</texture></control>\n' % (
        box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', '<fadetime>%d</fadetime>' % fade if fade else '', aspect, a, tex)


def label(x, y, w, h, text, font='font13', color='white', align='left', vis=None, wrap=False, scroll=False):
    extra = '<autoscroll delay="7000" time="3000" repeat="7000">Skin.HasSetting(autoscroll)</autoscroll>' if wrap else \
        '<aligny>center</aligny>' + ('<scroll>true</scroll>' if scroll else '')
    return '<control type="%s">%s%s<font>%s</font><textcolor>%s</textcolor><align>%s</align>%s<label>%s</label></control>\n' % (
        'textbox' if wrap else 'label', box(x, y, w, h), '<visible>%s</visible>' % vis if vis else '', font, color, align, extra, text)


R = 'lantern/round.png'
HAS_ART = '![String.IsEmpty(ListItem.Art(poster)) + String.IsEmpty(ListItem.Art(tvshow.poster)) + String.IsEmpty(ListItem.Art(thumb))]'
NO_ART = 'String.IsEmpty(ListItem.Art(poster)) + String.IsEmpty(ListItem.Art(tvshow.poster)) + String.IsEmpty(ListItem.Art(thumb))'


def poster(pw, ph, focus, cid):
    s = img(0, 0, pw + 16, ph + 16, R, GLOW, 20, vis='Control.HasFocus(%d)' % cid) if focus else ''
    s += img(8, 8, pw, ph, R, PLATE, 20)
    s += img(8, 8, pw, ph, '$VAR[LanternPosterVar]', diffuse='lantern/postermask.png', aspect='scale', vis=HAS_ART, bg=True, fade=150)
    s += img(8 + pw // 5, 8 + ph // 5, pw * 3 // 5, ph * 3 // 5, '$INFO[ListItem.Icon]', aspect='keep', vis=NO_ART, bg=True)
    s += img(pw - 40, 16, 40, 40, R, 'E610191C', 14, vis='!String.IsEmpty(ListItem.Overlay) + !ListItem.IsFolder')
    s += img(pw - 34, 22, 28, 28, '$INFO[ListItem.Overlay]', aspect='keep', vis='!String.IsEmpty(ListItem.Overlay) + !ListItem.IsFolder')
    return s + label(10, ph + 20, pw - 4, 38, '$INFO[ListItem.Label]', 'font12', 'white' if focus else SOFT, scroll=bool(focus))


def container(kind, cid, geo, iw, ih, item, focus, nav, name, vtype, orient='vertical', extra=''):
    return '''<control type="%s" id="%d">%s%s<orientation>%s</orientation><scrolltime tween="cubic" easing="out">250</scrolltime>
<preloaditems>1</preloaditems><viewtype label="%d">%s</viewtype>%s
<itemlayout width="%d" height="%d">%s</itemlayout>
<focusedlayout width="%d" height="%d">%s</focusedlayout></control>\n''' % (
        kind, cid, box(*geo), ''.join('<on%s>%s</on%s>' % (k, v, k) for k, v in nav.items()), orient, name, vtype, extra, iw, ih, item, iw, ih, focus)


def info(x, y, w, lines):
    return label(x, y, w, 60, '$INFO[ListItem.Label]', 'font45_title', scroll=True) + \
        label(x, y + 66, w, 42, '$VAR[LanternMetaVar]', 'font13', GLOW) + \
        label(x, y + 108, w, 40, '$INFO[ListItem.Genre]', 'font12', SOFT) + \
        label(x, y + 164, w, lines * 36, '$VAR[PlotTextBoxVar]', 'font12', wrap=True)


def include(name, cid, body):
    return '<include name="%s"><control type="group"><visible>Control.IsVisible(%d)</visible><include>OpenClose_Right</include><include>Visible_Right</include>\n%s</control></include>\n' % (name, cid, body)


def views():
    row = lambda f: (img(0, 4, 800, 116, R, GLOW, 20, vis='Control.HasFocus(50)') if f else '') + \
        img(4, 8, 792, 108, R, LINE if f else PLATE, 20) + \
        img(14, 16, 62, 92, '$VAR[LanternPosterVar]', aspect='scale', vis=HAS_ART, bg=True) + \
        img(16, 32, 58, 58, '$INFO[ListItem.Icon]', aspect='keep', vis=NO_ART, bg=True) + \
        label(94, 16, 640, 44, '$INFO[ListItem.Label]', 'font13', scroll=bool(f)) + \
        label(94, 62, 640, 36, '$VAR[LanternMetaVar]', 'font12', SOFT) + \
        img(748, 46, 30, 30, '$VAR[ListWatchedIconVar]', aspect='keep')
    a = container('list', 50, (90, 120, 800, 868), 800, 124, row(0), row(1), {'left': 9000, 'right': 50601, 'up': 50, 'down': 50}, 31990, 'list',
                  extra='<pagecontrol>50601</pagecontrol>')
    a += '<control type="scrollbar" id="50601">%s<orientation>vertical</orientation><onleft>50</onleft><onright>50</onright><showonepage>false</showonepage></control>\n' % box(906, 124, 10, 860)
    a += img(950, 124, 900, 300, '$VAR[LanternFanartVar]', diffuse='lantern/widemask.png', aspect='scale', bg=True, fade=200)
    a += info(954, 444, 890, 10)
    b = img(0, 0, 2400, 1440, 'lantern/white.png', 'page')      # so the fades meet a flat colour
    b += img(620, 0, 1300, 660, '$VAR[LanternFanartVar]', aspect='scale', bg=True, fade=300)
    b += img(620, 0, 700, 660, 'lantern/fadeleft.png', 'page') + img(620, 260, 1300, 402, 'lantern/fadeup.png', 'page')
    b += info(98, 190, 860, 7)
    b += container('list', 51, (90, 616, 1830, 384), 226, 384, poster(200, 300, 0, 51), poster(200, 300, 1, 51),
                   {'left': 51, 'right': 51, 'up': 9000, 'down': 5199}, 31991, 'icon', 'horizontal', '<pagecontrol>5199</pagecontrol>')
    c = container('panel', 500, (90, 120, 1770, 880), 252, 420, poster(226, 339, 0, 500), poster(226, 339, 1, 500),
                  {'left': 9000, 'right': 531, 'up': 500, 'down': 500}, 31992, 'icon', extra='<pagecontrol>531</pagecontrol>')
    variables = '''<variable name="LanternPosterVar">
<value condition="ListItem.IsParentFolder">DefaultFolderBackPoster.png</value>
<value condition="!String.IsEmpty(ListItem.Art(poster))">$INFO[ListItem.Art(poster)]</value>
<value condition="!String.IsEmpty(ListItem.Art(tvshow.poster))">$INFO[ListItem.Art(tvshow.poster)]</value>
<value>$INFO[ListItem.Art(thumb)]</value></variable>
<variable name="LanternFanartVar">
<value condition="!String.IsEmpty(ListItem.Art(fanart))">$INFO[ListItem.Art(fanart)]</value>
<value condition="!String.IsEmpty(ListItem.Art(tvshow.fanart))">$INFO[ListItem.Art(tvshow.fanart)]</value>
<value condition="!String.IsEmpty(Container.Art(fanart))">$INFO[Container.Art(fanart)]</value>
<value condition="!String.IsEmpty(ListItem.Art(poster))">$INFO[ListItem.Art(poster)]</value>
<value>lantern/blank.png</value></variable>
<variable name="LanternMetaVar">
<value condition="!String.IsEmpty(ListItem.Year)">$INFO[ListItem.Year]$INFO[ListItem.Property(TotalEpisodes),   ·   , eps]$INFO[ListItem.Duration,   ·   ]$INFO[ListItem.Rating,   ·   ★ ]</value>
<value condition="!String.IsEmpty(ListItem.Rating)">★ $INFO[ListItem.Rating]$INFO[ListItem.Duration,   ·   ]</value>
<value condition="!String.IsEmpty(ListItem.Duration)">$INFO[ListItem.Duration]</value>
<value>$INFO[ListItem.Label2]</value></variable>\n'''
    return '<?xml version="1.0" encoding="UTF-8"?>\n<includes>\n<!-- Written by tools/build_skin_addon.py -->\n' + variables + \
        include('Lantern_List', 50, a) + include('Lantern_Showcase', 51, b) + include('Lantern_Grid', 500, c) + '</includes>\n'


def once(s, old, new, what, count=1):
    n = s.count(old)
    assert n == count, '%s: expected %d, found %d' % (what, count, n)
    return s.replace(old, new)


def build(branch, version, gui):
    src, d = os.path.join(SRC, branch, 'addons/skin.estuary'), os.path.join(OUT, version, 'skin.lantern')
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(src, d, ignore=shutil.ignore_patterns('themes', 'screenshot*', '*.markdown'))
    X = d + '/xml/'
    read = lambda f: open(X + f, encoding='utf-8').read()

    def write(f, s):
        open(X + f, 'w', encoding='utf-8').write(s)
    # look
    for f in glob.glob(d + '/colors/*.xml'):
        os.remove(f)
    open(d + '/colors/defaults.xml', 'w').write('<?xml version="1.0" encoding="UTF-8"?>\n<colors>\n%s</colors>\n' % ''.join(
        '\t<color name="%s">%s</color>\n' % c for c in COLORS.items()))
    known = set(re.findall(r'color name="(\w+)"', open(src + '/colors/defaults.xml').read()))
    assert known <= set(COLORS), known - set(COLORS)
    for f in ('lists/panel.png', 'lists/panel-mediamenu.png', 'dialogs/dialog-bg.png', 'dialogs/dialog-bg-nobo.png'):
        im = Image.open(d + '/media/' + f).convert('RGBA')      # neutral grey panels become ink-green
        r, g, b, al = im.split()
        Image.merge('RGBA', (r.point(lambda v: v * 7 // 10), g.point(lambda v: v * 11 // 10), b.point(lambda v: v * 125 // 100), al)).save(d + '/media/' + f)
    os.makedirs(d + '/media/lantern', exist_ok=True)
    for f in ('round', 'postermask', 'widemask', 'fadeleft', 'fadeup', 'lantern', 'white'):
        shutil.copy('%s/%s.png' % (ART, f), d + '/media/lantern/')
    Image.new('RGBA', (8, 8), (0, 0, 0, 0)).save(d + '/media/lantern/blank.png')
    for f in glob.glob(X + '*.xml'):
        s = open(f, encoding='utf-8').read()
        t = re.sub(r'colordiffuse="button_focus"([^>]*>buttons/thumbnail_focused\.png)', r'colordiffuse="glow"\1', s)
        t = re.sub(r'(<texture[^>]*)colordiffuse="button_focus"([^>]*>buttons/thumbnail_focused\.png)', r'\1colordiffuse="glow"\2', t)
        t = t.replace('<textcolor>button_focus</textcolor>', '<textcolor>glow</textcolor>')
        if t != s:
            open(f, 'w', encoding='utf-8').write(t)
    # views
    write('Includes_Lantern.xml', views())
    write('Includes.xml', once(read('Includes.xml'), '<include file="Variables.xml" />', '<include file="Variables.xml" />\n\t<include file="Includes_Lantern.xml" />', 'include list'))
    s = read('MyVideoNav.xml')
    for old, new in (('View_50_List', 'Lantern_List'), ('View_51_Poster', 'Lantern_Showcase'), ('View_500_Wall', 'Lantern_Grid')):
        s = once(s, '<include>%s</include>' % old, '<include>%s</include>' % new, old)
    write('MyVideoNav.xml', once(s, 'Control.IsVisible(50) | ', '', 'side panel'))
    # home
    s = read('Home.xml')
    a = s.index('<control type="fixedlist" id="9000">')
    b = s.index('</itemlayout>', a) + len('</itemlayout>')
    m = s[a:b]
    m = m[:m.index('<focusedlayout')]
    m = once(m, '<movement>7</movement>', '<movement>9</movement>', 'home movement')
    icon, text = '$INFO[ListItem.Art(thumb)]', '$INFO[ListItem.Label]'
    on = '[Control.HasFocus(9000) | ControlGroup(700).HasFocus]'
    m += '<focusedlayout height="74">\n' + img(22, 4, 420, 66, R, GLOW, 20, vis=on) + img(22, 4, 420, 66, R, LINE, 20, vis='!' + on) + \
        img(34, 7, 60, 60, icon, INK, vis=on, aspect='keep') + img(34, 7, 60, 60, icon, GLOW, vis='!' + on, aspect='keep') + \
        label(104, 0, 326, 74, text, 'font37', INK, vis=on, scroll=True) + label(104, 0, 326, 74, text, 'font37', 'white', vis='!' + on) + '</focusedlayout>\n'
    m += '<itemlayout height="74">\n' + img(34, 7, 60, 60, icon, '66FFFFFF', aspect='keep') + label(104, 0, 326, 74, text, 'font37', SOFT) + '</itemlayout>'
    s = s[:a] + m + s[b:]
    item = '''<item>
<label>%s</label><onclick>%s</onclick><property name="menu_id">$NUMBER[8000]</property><thumb>%s</thumb><property name="id">addons</property>
<visible>%s</visible></item>\n'''
    extra = item % ('$LOCALIZE[31996]', 'RunScript(script.lantern)', 'icons/sidemenu/tv.png', 'System.HasAddon(script.lantern)')
    for i in (1, 2, 3):
        k = 'Skin.String(LanternShortcut%d)' % i
        extra += item % ('$INFO[System.AddonTitle(%s)]' % k, 'RunAddon($INFO[%s])' % k, 'icons/sidemenu/addons.png', '!String.IsEmpty(%s)' % k)
    c = s.index('<content>', s.index('id="9000"')) + len('<content>')
    s = s[:c] + '\n' + extra + s[c:]
    n = s.index('<texture>special://xbmc/media/vendor_logo.png</texture>')
    n0, n1 = s.rindex('<control type="image">', 0, n), s.index('</control>', n) + len('</control>')
    s = s[:n0] + img(0, 0, 44, 56, 'lantern/lantern.png', aspect='keep') + label(60, 0, 300, 56, 'Lantern', 'font37') + s[n1:]
    write('Home.xml', s)
    # settings page: choose what the home shortcuts open
    s = read('SkinSettings.xml')
    n = s.index('Skin.ToggleSetting(HomeMenuNoWeatherButton)')
    n = s.index('</control>', n) + len('</control>')
    btn = ''.join('''\n<control type="button" id="%d"><label>$LOCALIZE[%d]</label><include>DefaultSettingButton</include>
<label2>$VAR[LanternShortcut%dVar]</label2><onclick>Skin.SetAddon(LanternShortcut%d,xbmc.addon.video,xbmc.addon.executable,xbmc.addon.audio,xbmc.addon.image)</onclick></control>''' % (
        6990 + i, 31992 + i, i, i) for i in (1, 2, 3))
    write('SkinSettings.xml', s[:n] + btn + s[n:])
    s = read('Includes_Lantern.xml')
    write('Includes_Lantern.xml', s.replace('</includes>', ''.join('''<variable name="LanternShortcut%dVar"><value condition="String.IsEmpty(Skin.String(LanternShortcut%d))">$LOCALIZE[31997]</value>
<value>$INFO[System.AddonTitle(Skin.String(LanternShortcut%d))]</value></variable>\n''' % (i, i, i) for i in (1, 2, 3)) + '</includes>'))
    po = d + '/language/resource.language.en_gb/strings.po'
    old = open(po, encoding='utf-8').read()
    assert not any('"#%d"' % k in old for k in STRINGS)
    open(po, 'a', encoding='utf-8').write(''.join('\nmsgctxt "#%d"\nmsgid "%s"\nmsgstr ""\n' % x for x in STRINGS.items()))
    # identity
    res = '\n'.join('\t\t' + r for r in re.findall(r'<res [^>]*/>', open(d + '/addon.xml', encoding='utf-8').read()))
    v = '%s.%s' % (RELEASE, version)
    open(d + '/addon.xml', 'w', encoding='utf-8').write('''<?xml version="1.0" encoding="UTF-8"?>
<addon id="skin.lantern" version="%s" name="Lantern Skin" provider-name="Lantern, based on Estuary by phil65 and Ichabod Fletchman">
	<requires>
		<import addon="xbmc.gui" version="%s"/>
	</requires>
	<extension point="xbmc.gui.skin" debugging="false">
%s
	</extension>
	<extension point="xbmc.addon.metadata">
		<platform>all</platform>
		<license>CC BY-SA 4.0, GPL-2.0-only</license>
		<source>https://github.com/bthy5/Lantern</source>
		<assets>
			<icon>resources/icon.png</icon>
			<fanart>resources/fanart.jpg</fanart>
		</assets>
		<summary lang="en_GB">The Lantern look for all of Kodi</summary>
		<description lang="en_GB">Dark ink and lantern amber, with a showcase, a poster grid and a list with details for any video list. Based on Estuary, Kodi's own skin.</description>
	</extension>
</addon>
''' % (v, gui, res))
    open(d + '/LICENSE.txt', 'a').write('\n\nLantern Skin is a modified version of Estuary: new colours, home menu and video views,\nrecoloured panels. The changes carry the same licences.\n')
    open(d + '/changelog.txt', 'w').write('%s\n- First version\n' % v)
    shutil.copy(HERE + '/script.lantern/icon.png', d + '/resources/icon.png')
    shutil.copy(HERE + '/script.lantern/fanart.jpg', d + '/resources/fanart.jpg')
    return d


for args in (('Nexus', '20', '5.16.0'), ('Omega', '21', '5.17.0')):
    print(build(*args))
