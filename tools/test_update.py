import harness as H, re, sys, io, time, types
from resources.lib import ui, update
x, g = sys.modules['xbmc'], sys.modules['xbmcgui']
FEED = open('repo/addons.xml').read()
NOW, NEXT = re.search(r'id="script.lantern"[^>]*version="([\d.]+)"', FEED).group(1), '99.0.0'
S = {'v': NOW, 'installs': True, 'repo': True, 'feed': FEED, 'cancel': False}
notes, opened = [], []
x.getInfoLabel = lambda k: S['v']
x.getCondVisibility = lambda c: S['repo']
def builtin(c):
    H.CMDS.append(c)
    if c == 'UpdateAddonRepos' and S['installs']: S['v'] = NEXT
x.executebuiltin = builtin
class Mon:
    def waitForAbort(s, t): time.sleep(.01); return False
    def abortRequested(s): return False
x.Monitor = Mon
class DP:
    def create(s, *a): pass
    def update(s, n): assert 0 <= n <= 100
    def iscanceled(s): return S['cancel']
    def close(s): pass
g.DialogProgress = DP
H.Dlg.notification = lambda s, *a: notes.append(a)
real_open = update.urllib.request.urlopen
def fake(req, timeout=0):
    if S['feed'] is None: raise OSError('offline')
    return io.BytesIO(S['feed'].encode())
update.urllib.request.urlopen = fake
class St:
    def __init__(s): s.d = {}
    def save(s): pass
assert update.latest() == NOW
assert not update.run(St()) and not H.CMDS                      # already current
S['feed'] = S['feed'].replace('version="%s" provider' % NOW, 'version="%s" provider' % NEXT)
assert update.latest() == NEXT
assert update.run(St()) and H.CMDS == ['UpdateAddonRepos']        # updates
assert not update.run(St())                                       # and is then current
S.update(v=NOW, installs=False); st = St()
assert not update.run(st, wait=.3) and notes                      # Kodi refused: open anyway
n = len(H.CMDS); assert not update.run(st, wait=.3) and len(H.CMDS) == n   # and no nagging
for wait_, times in ((601, 2), (3601, 3), (6 * 3600 + 1, 4), (6 * 3600 + 1, 5)):      # tries again, less and less often
    st.d['update']['at'] -= wait_ - 60; n = len(H.CMDS); assert not update.run(st, wait=.1) and len(H.CMDS) == n
    st.d['update']['at'] -= 60; assert not update.run(st, wait=.1) and len(H.CMDS) == n + 1 and st.d['update']['times'] == times
assert 'try again' in notes[-1][1]
S['repo'] = False; assert not update.run(St()) and H.CMDS[-1][0] == 'ok'
S.update(repo=True, feed=None); assert not update.run(St())     # offline
S['feed'] = '<html>nope'; assert not update.run(St())
assert update.number('1.10.0') > update.number('1.9.2')
# full launch: reopens after updating, opens normally otherwise
props = {}
class Home:
    def __init__(s, i): pass
    getProperty = lambda s, k: props.get(k, '')
    setProperty = lambda s, k, v: props.__setitem__(k, v)
    clearProperty = lambda s, k: props.pop(k, None)
g.Window = Home
ui.MainWindow = lambda *a: types.SimpleNamespace(doModal=lambda: opened.append(1), command=None, left=None, restart=False)
ui.update.run = lambda s: True; ui.run(); assert H.CMDS[-1] == 'RunScript(script.lantern)' and not opened and not props
ui.update.run = lambda s: 1 / 0; ui.run(); assert opened == [1] and not props
print('update checks passed')
