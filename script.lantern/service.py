"""Keeps the title index and Home fresh, announces new episodes of saved titles, and notes episodes as they are watched."""
import json
import threading
import time
import traceback

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib import accounts
from resources.lib import api as api_mod
from resources.lib import ask
from resources.lib import dubs
from resources.lib import foryou
from resources.lib import home
from resources.lib import lists
from resources.lib import match
from resources.lib import people
from resources.lib import progress
from resources.lib import smart
from resources.lib import swap
from resources.lib import track

LOOK, ROUND = 2, 900        # seconds between looks at the player, and between rounds of upkeep


def setting(name):
    return xbmcaddon.Addon().getSetting(name)


def base():
    return xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo('profile'))


def mine():
    """Where the files of whoever is watching are."""
    return people.People(base()).folder()


def saved(folder, what='saved'):
    try:
        return api_mod.read_json(folder + 'store.json').get(what, {})
    except (OSError, ValueError):
        return {}


def log(text):
    xbmc.log('[Lantern] ' + text, xbmc.LOGINFO)


def attempt(what, fn, *a):
    """Trouble here waits for the next round."""
    try:
        return fn(*a)
    except api_mod.ApiError as e:
        log(str(e))
    except Exception as e:
        log('%s: %s' % (what, type(e).__name__))


def prepare(folder, api):
    """Has For you and Home ready before they are opened."""
    marked = saved(folder, 'watched')
    if attempt('For you', foryou.prepare, folder, api, setting, marked, log):
        log('For you is ready')

    def rows():
        if mine() != folder:
            return      # someone else took over meanwhile
        history = lists.History(folder, api)
        history.refresh(foryou.sources(folder, setting, log)[0])
        everything = history.all(marked, progress.Progress(folder).d['eps'])
        home.prepare(folder, api, everything, saved(folder))
        finder = ask.Finder(api, dubs.Dubs(base()))
        finder.learn(everything)
        ask.Page(folder).refresh(finder)
        match.keep(history, everything, saved(folder), folder, setting)
    attempt('Home', rows)
    if setting('report') != 'false' and not xbmcgui.Window(10000).getProperty('lantern.sending'):
        threading.Thread(target=attempt, args=('Accounts', accounts.Accounts(folder, lists.helper_address(base())).send_late), daemon=True).start()


def announce(folder, api, last, now):
    listed = saved(folder)
    if listed and setting('alerts') == 'true':
        for s in api.calendar(int(now // 86400 * 86400), int(now // 86400 * 86400) + 2 * 86400):
            if last < s['airingAt'] <= now and str(s['media']['id']) in listed:
                t = s['media']['title']
                xbmcgui.Dialog().notification(t.get('english') or t.get('romaji') or 'New episode',
                                              'Episode %d has aired' % s['episode'], xbmcgui.NOTIFICATION_INFO, 8000)


def upkeep(api, last):
    attempt('Dubs', lambda: dubs.Dubs(base()).refresh())
    if attempt('Catalog', api.catalog.refresh):
        log('The catalog is here')
    if api.index_stale():
        attempt('Titles', lambda: api.build_index(wait=xbmc.Monitor().waitForAbort))
    folder = mine()
    prepare(folder, api)
    attempt('Alerts', announce, folder, api, last, time.time())


def pool():
    """Titles that something playing could be."""
    folder = mine()
    out = [r['media'] for r in progress.Progress(folder).d['eps'].values() if r.get('media')]
    out += [x['media'] for x in saved(folder, 'watched').values()] + list(saved(folder).values())
    out += list(lists.History(folder, None).d['cards'].values())
    return out + api_mod.Api(base()).load_index()


def told(media, ep, done):
    """An episode was watched: say so, and update the accounts."""
    name = media['title'].get('english') or media['title'].get('romaji') or 'Lantern'
    xbmcgui.Dialog().notification(name, 'Finished' if done else 'Episode %d seen' % ep, xbmcgui.NOTIFICATION_INFO, 3000, False)
    if setting('report') == 'false' or smart.is_adult(media):
        return
    folder = mine()

    def send():
        acc = accounts.Accounts(folder, lists.helper_address(base()))
        if acc.names():
            acc.report_episode(media, ep, done)
            sent, problems = acc.flush()
            log('Accounts: sent %s, waiting %s' % (sent, problems))
    threading.Thread(target=attempt, args=('Accounts', send), daemon=True).start()


class Ear(xbmc.Monitor):
    """Hears the Lantern app on this device say what was watched there, and answers with what was watched here."""

    def onNotification(self, sender, method, data):
        if sender != 'lantern.app' or not method.endswith('lantern.seen'):
            return
        attempt('App', self.answer, data)

    @staticmethod
    def answer(data):
        folder, everyone, told = mine(), people.People(base()), json.loads(data)
        p, same = progress.Progress(folder), swap.same_person(everyone, told)
        said = swap.brief(everyone, p.d['eps'] if same else {})
        xbmc.executeJSONRPC(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'JSONRPC.NotifyAll', 'params': {'sender': 'lantern', 'message': 'lantern.answer', 'data': said}}))
        if same:
            p.change(lambda d: swap.merge(d['eps'], told.get('eps')))


def main():
    api, mon = api_mod.Api(base()), Ear()
    tracker, begun, last, busy = track.Tracker(mine, pool, told, log, lambda name: api_mod.Api(base()).called(name)), time.time(), time.time(), None
    due = begun + 20
    api.tidy()
    while not mon.waitForAbort(LOOK):
        now = time.time()
        if setting('track') != 'false':
            try:
                tracker.tick(now)
            except Exception:
                log(traceback.format_exc())
        if now >= due and not (busy and busy.is_alive()):
            busy = threading.Thread(target=upkeep, args=(api, last), daemon=True)
            busy.start()
            last, due = now, now + ROUND


if __name__ == '__main__':
    main()
