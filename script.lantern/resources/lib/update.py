"""Launch-time update check. Kodi does the installing, through the Lantern repository add-on."""
import re
import time
import urllib.request

FEED = 'https://raw.githubusercontent.com/bthy5/Lantern/main/repo/addons.xml'
REPO = 'repository.lantern'
RETRY = (600, 3600, 6 * 3600)       # if Kodi would not install a version, try again this many seconds later, waiting longer each time


def number(v):
    return tuple(int(x) for x in re.findall(r'\d+', v or ''))


def latest(timeout=4):
    req = urllib.request.Request(FEED, headers={'User-Agent': 'Lantern-Kodi'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read(200000).decode('utf-8')
    m = re.search(r'<addon\b[^>]*\bid="script\.lantern"[^>]*>', text)
    v = re.search(r'\bversion="([\d.]+)"', m.group(0)) if m else None
    return v.group(1) if v else ''


def run(store, wait=60):
    """Returns True if a new version was installed and Lantern should reopen."""
    import xbmc
    import xbmcgui
    installed = lambda: xbmc.getInfoLabel('System.AddonVersion(script.lantern)')
    try:
        new = latest()
    except (OSError, ValueError):
        return False        # offline: just open
    here = installed()
    if not new or not here or number(new) <= number(here):
        return False
    tried = store.d.get('update') or {}
    times = tried.get('times', 1) if tried.get('version') == new else 0
    if times and 0 <= time.time() - tried.get('at', 0) < RETRY[min(times, len(RETRY)) - 1]:
        return False
    store.d['update'] = {'version': new, 'at': time.time(), 'times': times + 1}
    store.save()
    if not xbmc.getCondVisibility('System.HasAddon(%s)' % REPO):
        xbmcgui.Dialog().ok('Lantern %s is out' % new, 'To get updates automatically, install the Lantern repository from github.com/bthy5/Lantern')
        return False
    box = xbmcgui.DialogProgress()
    box.create('Updating Lantern', 'Getting version %s' % new)
    xbmc.executebuiltin('UpdateAddonRepos')
    done, mon, end = False, xbmc.Monitor(), time.time() + wait
    try:
        while time.time() < end and not box.iscanceled():
            if number(installed()) >= number(new):
                done = not mon.waitForAbort(1.5)    # let Kodi finish swapping the files
                break
            box.update(int(100 * (1 - (end - time.time()) / wait)))
            if mon.waitForAbort(.5):
                break
    finally:
        box.close()
    if not done and not mon.abortRequested():
        xbmcgui.Dialog().notification('Lantern', 'The update did not finish. It will try again in %s.' % ('10 minutes' if times == 0 else 'an hour' if times == 1 else 'a few hours'))
    return done
