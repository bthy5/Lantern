"""Fake Kodi + fake AniList: drives the real UI code, then draws the real window XML."""
import io, sys, types, os, re, time, json, random, colorsys, shutil, tempfile
import xml.etree.ElementTree as ET
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'script.lantern')
sys.path.insert(0, ROOT)
DATA = tempfile.mkdtemp()
VIS = {}
SET = {'titles': '0', 'anilist': '', 'spoilers': 'false', 'alerts': 'true', 'updates': 'true', 'adult': 'false', 'mal': '', 'malkey': '', 'kitsu': '', 'report': 'true', 'sync': 'false', 'track': 'true', 'view': '0'}
PICK = {}
CMDS, DIALOG, SHOWN, SENT, HEAD, ROWS = [], [], [], [], [], []

class LI:
    def __init__(s, label='', label2='', offscreen=False): s.label, s.p, s.art = label, {}, {}
    def getLabel(s): return s.label
    def setLabel(s, l): s.label = l
    def setArt(s, a): s.art.update(a)
    def setProperties(s, p):
        assert all(isinstance(v, str) for v in p.values()), p
        s.p.update(p)
class Ctl:
    def __init__(s, i): s.id, s.items, s.pos = i, [], 0
    def addItems(s, x): s.items += x
    def addItem(s, x): s.items.append(x)
    def reset(s): s.items, s.pos = [], 0
    def size(s): return len(s.items)
    def removeItem(s, i): del s.items[i]
    def selectItem(s, i): s.pos = i
    def getListItem(s, i): return s.items[i]
    def getSelectedItem(s): return s.items[s.pos]
    def getSelectedPosition(s): return s.pos if s.items else -1
class Win:
    script = None
    def __init__(s, *a): s.xml = a[0] if a else ''; s.props, s.ctl, s.foc = {}, {}, 0
    def getControl(s, i): return s.ctl.setdefault(i, Ctl(i))
    def setProperty(s, k, v): assert isinstance(v, str), (k, v); s.props[k] = v
    def getProperty(s, k): return s.props.get(k, '')
    def clearProperty(s, k): s.props.pop(k, None)
    def setFocusId(s, i): s.foc = i
    def getFocusId(s): return s.foc
    def close(s): s.closed = True
    def doModal(s):
        s.onInit(); time.sleep(.3)
        if Win.script: Win.script(s)
class Dlg:
    def select(s, h, o, preselect=0, useDetails=False):
        SHOWN[:] = [getattr(x, 'label', x) for x in o]; return DIALOG.pop(0)
    def multiselect(s, h, o, preselect=()): return DIALOG.pop(0)
    def input(s, h, d=''): return DIALOG.pop(0)
    def yesno(s, h, m): return DIALOG.pop(0)
    def numeric(s, t, h, d=''): return str(DIALOG.pop(0))
    def ok(s, h, m): CMDS.append(('ok', h, m))
    def textviewer(s, h, t): CMDS.append(('text', h, t))
    def notification(s, *a):
        assert re.search('My list|^Not suggested any more|^It can come up again|Saved to|seen$|^Finished|could not be updated|Sign in to', a[1]), a
        CMDS.append(a)
def choose(heading, rows, pos=0, sub='', poster='', handler=None):
    """Stands in for a pop-out menu. With a handler, presses until -1."""
    SHOWN[:] = [r['label'] for r in rows]; HEAD[:] = [heading, sub]; ROWS[:] = rows
    while handler:
        i = DIALOG.pop(0)
        if i < 0: return -1
        rows = handler(i)
        if rows is None: return i
        assert [r['label'] for r in rows]; ROWS[:] = rows
    return DIALOG.pop(0)
class Prog:
    def create(s, *a): pass
    def update(s, *a): pass
    def close(s): pass
    def iscanceled(s): return False
class Mon:
    def waitForAbort(s, t=0): time.sleep(min(t, .01)); return False
class Add:
    def getAddonInfo(s, k): return ROOT if k == 'path' else DATA + '/'
    def getSetting(s, k): return SET[k]
    def setSetting(s, k, v): SET[k] = v
    def openSettings(s): CMDS.append('settings'); SET.update(PICK)
x = types.ModuleType('xbmc'); x.LOGINFO = 1; x.log = lambda m, l=0: print(m); x.sleep = lambda n: None
x.getCondVisibility = lambda c: True; x.executebuiltin = CMDS.append
ADDONS = [('plugin.video.alpha', 'Alpha', 'pluginsource', 'video'), ('plugin.video.zed', '[COLOR red]Zed[/COLOR]', 'pluginsource', 'video'), ('script.lantern', 'Lantern', 'script', 'video'),
          ('script.vid', 'Vid script', 'script', 'video'), ('plugin.program.tool', 'Tool', 'pluginsource', 'executable'), ('plugin.video.alpha', 'Alpha', 'pluginsource', 'executable')]
MENU, INFO = [], {}
def jsonrpc(q):
    q = json.loads(q); p, m = q['params'], q['method']
    if m == 'Addons.GetAddons': r = {'addons': [{'addonid': i, 'name': n, 'type': p['type'], 'thumbnail': ''} for i, n, t, c in ADDONS if p['type'] == 'xbmc.python.' + t and p['content'] == c]}
    elif m == 'Files.GetDirectory': r = {'files': MENU}
    elif m == 'Input.SendText': SENT.append((p['text'], p['done'])); r = 'OK'
    else: r = {'tvshows': [{'title': 'Frieren: Beyond Journey\u2019s End', 'originaltitle': '', 'tvshowid': 7}]}
    return json.dumps({'result': r})
x.getIPAddress = lambda: '192.168.1.23'
x.Keyboard = lambda *a: None
x.executeJSONRPC, x.Monitor, x.getInfoLabel = jsonrpc, Mon, lambda k: INFO.get(k, '')
g = types.ModuleType('xbmcgui'); g.NOTIFICATION_INFO = 'info'
g.getCurrentWindowId = lambda: 10000
g.ListItem, g.WindowXML, g.WindowXMLDialog, g.Dialog, g.Window, g.DialogProgress = LI, Win, Win, Dlg, Win, Prog
a = types.ModuleType('xbmcaddon'); a.Addon = Add
v = types.ModuleType('xbmcvfs'); v.translatePath = lambda p: p
sys.modules.update(xbmc=x, xbmcgui=g, xbmcaddon=a, xbmcvfs=v)

RAW = '''Frieren: Beyond Journey's End|Sousou no Frieren|TV|2023|28|91|Adventure,Drama,Fantasy|Magic,Demons,Iyashikei|An elf mage outlives her companions and travels north to understand people.
Attack on Titan|Shingeki no Kyojin|TV|2013|25|85|Action,Drama,Fantasy,Mystery|Military,Survival,Tragedy,Revenge,Shounen|Humanity hides behind walls from man-eating giants.
Attack on Titan Season 2|Shingeki no Kyojin 2|TV|2017|12|84|Action,Drama,Fantasy|Military,Tragedy|The titans are inside the wall.
Attack on Titan Season 3|Shingeki no Kyojin 3|TV|2018|12|85|Action,Drama,Fantasy|Military,Tragedy|The Scouts face a new enemy.
KONOSUBA -God's blessing on this wonderful world!|Kono Subarashii Sekai ni Shukufuku wo!|TV|2016|10|80|Adventure,Comedy,Fantasy|Isekai,Magic,Reincarnation|A shut-in dies and picks a useless goddess as his companion.
Re:ZERO -Starting Life in Another World-|Re:Zero kara Hajimeru Isekai Seikatsu|TV|2016|25|81|Drama,Fantasy,Psychological|Isekai,Time Loop,Magic|Each death sends Subaru back in time.
That Time I Got Reincarnated as a Slime|Tensei Shitara Slime Datta Ken|TV|2018|24|81|Action,Comedy,Fantasy|Isekai,Reincarnation,Magic|A salaryman wakes as a slime and builds a nation of monsters.
Overlord|Overlord|TV|2015|13|77|Action,Adventure,Fantasy|Isekai,Magic,Video Games|A player is trapped in his game as a skeleton king.
The Rising of the Shield Hero|Tate no Yuusha no Nariagari|TV|2019|25|78|Action,Adventure,Drama,Fantasy|Isekai,Revenge|A betrayed hero can only defend.
Death Note|Death Note|TV|2006|37|84|Mystery,Psychological,Supernatural,Thriller|Detective,Crime,Anti-Hero,Shounen|A student finds a notebook that kills anyone whose name is written in it.
Code Geass: Lelouch of the Rebellion|Code Geass: Hangyaku no Lelouch|TV|2006|25|85|Action,Drama,Mecha,Sci-Fi,Thriller|Military,Anti-Hero,Crime,Detective|An exiled prince gains the power of absolute command.
MONSTER|MONSTER|TV|2004|74|88|Drama,Mystery,Psychological,Thriller|Detective,Crime,Seinen,Primarily Adult Cast|A surgeon hunts the killer whose life he saved.
Cowboy Bebop|Cowboy Bebop|TV|1998|26|86|Action,Adventure,Drama,Sci-Fi|Space,Crime,Found Family,Primarily Adult Cast|Bounty hunters drift through space chasing their next meal.
Trigun|Trigun|TV|1998|26|79|Action,Adventure,Comedy,Drama,Sci-Fi|Space,Post-Apocalyptic|A gunman with a bounty tries never to kill.
A Silent Voice|Koe no Katachi|MOVIE|2016|1|88|Drama,Romance,Slice of Life|School,Tragedy,Shounen|A former bully learns sign language to make amends.
Your Name.|Kimi no Na wa.|MOVIE|2016|1|85|Drama,Romance,Supernatural|Time Manipulation,School,Tragedy|Two strangers begin swapping bodies.
Food Wars! Shokugeki no Soma|Shokugeki no Souma|TV|2015|24|81|Comedy,Ecchi|Food,School,Shounen|A diner cook enters an elite cooking academy.
Haikyu!!|Haikyuu!!|TV|2014|25|83|Comedy,Drama,Sports|Volleyball,School,Shounen|A short player chases the top of high school volleyball.
SPY x FAMILY|SPY x FAMILY|TV|2022|12|84|Action,Comedy,Slice of Life|Found Family,Shounen|A spy, an assassin and a telepath pretend to be a family.
Laid-Back Camp|Yuru Camp|TV|2018|12|82|Slice of Life|Iyashikei,School|Girls camp near Mount Fuji.
Jujutsu Kaisen|Jujutsu Kaisen|TV|2020|24|85|Action,Drama,Supernatural|Demons,Super Power,School,Shounen|A boy swallows a cursed finger.
Demon Slayer: Kimetsu no Yaiba|Kimetsu no Yaiba|TV|2019|26|83|Action,Adventure,Drama,Fantasy|Demons,Swordplay,Historical,Shounen|A boy hunts demons to cure his sister.'''
M = []
for i, line in enumerate(RAW.split('\n')):
    e, r, f, y, ep, sc, ge, ta, d = line.split('|')
    M.append({'id': i + 1, 'idMal': 5000 + i, 'title': {'english': e, 'romaji': r, 'native': None}, 'synonyms': [], 'format': f, 'status': 'FINISHED', 'episodes': int(ep), 'duration': 24 if f == 'TV' else 110,
      'seasonYear': int(y), 'averageScore': int(sc), 'popularity': 700000 - i * 20000, 'genres': ge.split(','), 'description': d + '<br><br>~!secret ending!~', 'coverImage': {'extraLarge': 'p:%d' % (i + 1), 'large': '', 'medium': 'p:%d' % (i + 1)},
      'bannerImage': 'b:%d' % (i + 1), 'startDate': {'year': int(y), 'month': 4, 'day': 1}, 'nextAiringEpisode': None, 'tags': [{'name': t, 'rank': 85, 'isMediaSpoiler': False} for t in ta.split(',')]})

ADULT = [dict(M[0], id=900 + i, title={'english': 'Adult title %d' % i, 'romaji': None, 'native': None}, genres=['Hentai'], tags=[{'name': t, 'rank': 10, 'isMediaSpoiler': False}]) for i, t in enumerate(['Office Lady', 'Loli', 'Shota'])]

def fake_post(self, q, v, token=''):
    assert q.count('{') == q.count('}') and q.count('(') == q.count(')'), q
    if 'MediaListCollection' in q:
        row = lambda i, s, n, p=0: {'status': s, 'score': n, 'progress': p, 'media': dict(M[i - 1], isAdult=False)}
        return {'MediaListCollection': {'lists': [{'isCustomList': False, 'entries': [row(5, 'COMPLETED', 95), row(6, 'COMPLETED', 90), row(12, 'DROPPED', 30, 3), row(1, 'PLANNING', 0), row(19, 'CURRENT', 0, 4)]},
                                                  {'isCustomList': True, 'entries': [row(5, 'COMPLETED', 95)]}]}}
    if 'idMal_in' in v: return {'Page': {'pageInfo': {'hasNextPage': False}, 'media': [m for m in M if m['idMal'] in v['idMal_in']]}}
    if 'id_in' in v: return {'Page': {'pageInfo': {'hasNextPage': False}, 'media': [m for m in M if m['id'] in v['id_in']]}}
    if 'airingSchedules' in q:
        return {'Page': {'pageInfo': {'hasNextPage': False}, 'airingSchedules': [{'airingAt': v['a'] + 1 + 86400 * (i % 7) + 3600 * 20, 'episode': i + 1, 'media': M[i]} for i in range(20)]}}
    if 'Media(id' in q:
        m = M[v['id'] - 1]
        return {'Media': dict(m, trailer={'id': 'abc-1', 'site': 'youtube'}, externalLinks=[{'site': 'Crunchyroll', 'url': 'https://www.crunchyroll.com/x', 'type': 'STREAMING'}], studios={'nodes': [{'name': 'Studio'}]},
                recommendations={'nodes': [{'mediaRecommendation': dict(x, type='ANIME', isAdult=False)} for x in M[4:9]] + [{'mediaRecommendation': None}]})}
    if 'relations' in q:
        ch = {2: [3], 3: [2, 4], 4: [3]}
        return {'Page': {'media': [dict(M[i - 1], isAdult=False, relations={'edges': [{'relationType': 'SEQUEL', 'node': {'id': j, 'type': 'ANIME'}} for j in ch.get(i, [])]}) for i in v['ids']]}}
    if 'isAdult:true' in q:
        assert v['genre_in'] == ['Hentai'] and v['tag_not_in'] == ['Loli', 'Shota']; return {'Page': {'pageInfo': {'hasNextPage': False}, 'media': ADULT}}
    out = [m for m in M if (not v.get('genre_in') or set(v['genre_in']) & set(m['genres'])) and (not v.get('tag_in') or set(v['tag_in']) & {t['name'] for t in m['tags']})]
    if v.get('format_in'): out = [m for m in out if m['format'] in v['format_in']]
    if v.get('averageScore_greater'): out = [m for m in out if m['averageScore'] > v['averageScore_greater']]
    if v.get('search'): out = [m for m in M if v['search'].lower() in m['title']['english'].lower()]
    return {'Page': {'pageInfo': {'hasNextPage': False}, 'media': out}}

# ---------- drawing ----------
FD = '/usr/share/fonts/opentype/inter/'
SIZE = {'font10': 23, 'font12': 25, 'font13': 30, 'font37': 37, 'font45': 45}
def font(name, n):
    try: return ImageFont.truetype(FD + name, n)
    except OSError: return None     # only needed to draw Kodi's screens
FONT = {k: font('Inter-Regular.otf', n) for k, n in SIZE.items()}
BOLD = {k: font('Inter-SemiBold.otf', n) for k, n in SIZE.items()}
MEDIA = ROOT + '/resources/skins/Default/media/'

def art(key, w, h):
    kind, n = key.split(':'); n = int(n); R = random.Random(n); hue = R.random()
    c = lambda l, s=.45, o=0: tuple(int(255 * z) for z in colorsys.hls_to_rgb((hue + o) % 1, l, s))
    im = Image.new('RGB', (w, h), c(.28)); d = ImageDraw.Draw(im)
    d.ellipse((w * .45, -h * .1, w * 1.1, h * .55), fill=c(.62, .6, .1))
    for k in range(4):
        y = h * (.55 + k * .12); d.polygon([(0, h), (0, y + R.random() * h * .1), (w * R.random(), y - h * .12), (w, y + R.random() * h * .1), (w, h)], fill=c(.24 - k * .05, .4, .04 * k))
    return im.convert('RGBA')

def draw(win, focus, path, items=None, under=None):
    T = ET.parse(ROOT + '/resources/skins/Default/1080i/' + win.xml).getroot()
    im = Image.open(under).convert('RGBA') if under else Image.new('RGBA', (1920, 1080), 'black')
    def val(s, li):
        def one(m):
            k = m.group(1)
            q = re.match(r'Container\((\d+)\)\.(.*)', k); it = li
            if q:
                c = win.getControl(int(q.group(1))); it = c.items[c.pos] if c.items else None; k = q.group(2)
            r = re.match(r'(Window|ListItem)\.(\w+)(?:\((\w+)\))?', k); w, f, x_ = r.groups()
            if w == 'Window': return win.getProperty(x_)
            if not it: return ''
            return it.label if f == 'Label' else it.art.get(x_, '') if f == 'Art' else it.p.get(x_, '')
        return re.sub(r'\$INFO\[(.*?)\]', one, s or '')
    def parts(s, by):
        out, depth, cur = [], 0, ''
        for w in re.split(r'( \+ | \| )', s):
            if depth == 0 and w == by: out.append(cur); cur = ''; continue
            cur += w; depth += w.count('[') - w.count(']') - (len(re.findall(r'\$INFO\[', w)) * 0)
        return out + [cur]
    def cond(s, li):
        s = s.strip()
        if len(parts(s, ' | ')) > 1: return any(cond(p, li) for p in parts(s, ' | '))
        if len(parts(s, ' + ')) == 1 and s.startswith('['): return cond(s[1:-1], li)
        for t in parts(s, ' + '):
            if t.startswith('['):
                if not cond(t, li): return False
                continue
            neg = t.startswith('!'); t = t.lstrip('!')
            f, arg = re.match(r'([\w.]+)\((.*)\)$', t).groups()
            if f == 'Control.HasFocus': r = int(arg) == focus
            elif f == 'String.IsEmpty': r = not val('$INFO[%s]' % arg, li)
            elif f == 'String.IsEqual': k, z = arg.rsplit(',', 1); r = val('$INFO[%s]' % k, li) == z
            else: raise Exception(t)
            if r == neg: return False
        return True
    n = lambda e, k: int(e.findtext(k) or 0)
    col = lambda s: tuple(int(s[i:i + 2], 16) for i in (2, 4, 6, 0))
    def ctl(e, ox, oy, li, clip):
        if e.findtext('visible') and not cond(e.findtext('visible'), li): return
        x0, y0, w, h, k = ox + n(e, 'left'), oy + n(e, 'top'), n(e, 'width'), n(e, 'height'), e.get('type')
        if k == 'group':
            gone = False
            for a_ in e.findall('animation'):
                if a_.text == 'Conditional' and cond(a_.get('condition'), li):
                    if a_.get('effect') == 'fade': gone = True
                    else: y0 += int(a_.get('end').split(',')[1])
            if gone: return
            for c in e.findall('control'): ctl(c, x0, y0, li, clip)
        elif k == 'image':
            t = e.find('texture'); src = val(t.text, li)
            if not src: return
            if re.match(r'[pb]:\d', src):
                p = art(src, w, h) if w < 1500 or h > w or 'b:' in src else art(src, 100, 142).resize((w, w * 142 // 100), Image.BILINEAR).crop((0, w // 3, w, w // 3 + h))      # the small cover, stretched as Kodi does
            else:
                p = Image.open(src if os.path.isabs(src) else MEDIA + src).convert('RGBA'); b = int(t.get('border') or 0)
                if b:
                    b = min(b, w // 2, h // 2); q = Image.new('RGBA', (w, h)); W, H = p.size
                    X, Y, sx, sy = (0, b, w - b, w), (0, b, h - b, h), (0, b, W - b, W), (0, b, H - b, H)
                    for i in range(3):
                        for j in range(3):
                            if X[i + 1] > X[i] and Y[j + 1] > Y[j]: q.paste(p.crop((sx[i], sy[j], sx[i + 1], sy[j + 1])).resize((X[i + 1] - X[i], Y[j + 1] - Y[j])), (X[i], Y[j]))
                    p = q
                else: p = p.resize((w, h))
            from PIL import ImageChops
            if t.get('flipx'): p = p.transpose(Image.FLIP_LEFT_RIGHT)
            if t.get('diffuse'): p.putalpha(ImageChops.multiply(p.getchannel('A'), Image.open(MEDIA + t.get('diffuse')).resize((w, h)).getchannel('A')))
            if t.get('colordiffuse'): p = ImageChops.multiply(p, Image.new('RGBA', p.size, col(t.get('colordiffuse'))))
            put(p, x0, y0, clip)
        elif k in ('label', 'textbox'):
            s = val(e.findtext('label'), li)
            b = s.startswith('[B]'); s = s.replace('[B]', '').replace('[/B]', '')
            if not s: return
            F = (BOLD if b else FONT)[e.findtext('font')]; many = e.findtext('wrapmultiline'); p = Image.new('RGBA', (w, h)); d = ImageDraw.Draw(p); C = col(e.findtext('textcolor')); al = e.findtext('align')
            if k == 'label' and not many:
                if F.getlength(s) > w:
                    while F.getlength(s + '...') > w: s = s[:-1]
                    s += '...'
                L = [s]; y = (h - SIZE[e.findtext('font')] * 1.2) / 2
            else:
                L, y = [], 0
                for para in s.replace('[CR]', '\n').split('\n'):
                    cur = ''
                    for wd in para.split():
                        if F.getlength(cur + ' ' + wd) > w: L.append(cur); cur = wd
                        else: cur = (cur + ' ' + wd).strip()
                    L.append(cur)
                L = [x for x in L if x or not many]
                if many and len(L) > 2:
                    L = L[:2]; L[1] += '...'
            for ln in L:
                lw = F.getlength(ln); d.text(({'left': 0, 'center': (w - lw) / 2, 'right': w - lw}[al], y), ln, font=F, fill=C); y += SIZE[e.findtext('font')] * 1.35
            put(p, x0, y0, clip)
        elif k in ('list', 'panel'):
            c = win.getControl(int(e.get('id'))); I, Fo = e.find('itemlayout'), e.find('focusedlayout')
            iw, ih = int(I.get('width')), int(I.get('height')); cols = w // iw if k == 'panel' else 1
            for i, it in enumerate(c.items):
                if k == 'panel': px, py = (i % cols) * iw, (i // cols) * ih
                elif e.findtext('orientation') == 'horizontal': px, py = i * iw, 0
                else: px, py = 0, i * ih
                if px >= w or py >= h: continue
                for q in (Fo if i == c.pos else I): ctl(q, x0 + px, y0 + py, it, (x0, y0, x0 + w, y0 + h))
        else: raise Exception(k)
    def put(p, x0, y0, clip):
        c = clip or (0, 0, 1920, 1080); a0, b0 = max(x0, c[0], 0), max(y0, c[1], 0); a1, b1 = min(x0 + p.width, c[2], 1920), min(y0 + p.height, c[3], 1080)
        if a1 > a0 and b1 > b0: im.alpha_composite(p.crop((a0 - x0, b0 - y0, a1 - x0, b1 - y0)), (a0, b0))
    for e in T.find('controls'): ctl(e, 0, 0, None, None)
    im.convert('RGB').save(path, quality=88)
