"""Keeps the title index fresh and announces new episodes of saved titles."""
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from resources.lib import api as api_mod


def saved(folder):
    try:
        return api_mod.read_json(folder + 'store.json').get('saved', {})
    except (OSError, ValueError):
        return {}


def main():
    folder = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo('profile'))
    api, mon = api_mod.Api(folder), xbmc.Monitor()
    last = time.time()
    if mon.waitForAbort(20):
        return
    api.tidy()
    while True:
        try:
            if api.index_stale():
                api.build_index(wait=mon.waitForAbort)
            now, mine = time.time(), saved(folder)
            if mine and xbmcaddon.Addon().getSetting('alerts') == 'true':
                for s in api.calendar(int(now // 86400 * 86400), int(now // 86400 * 86400) + 2 * 86400):
                    if last < s['airingAt'] <= now and str(s['media']['id']) in mine:
                        t = s['media']['title']
                        xbmcgui.Dialog().notification(t.get('english') or t.get('romaji') or 'New episode',
                                                      'Episode %d has aired' % s['episode'], xbmcgui.NOTIFICATION_INFO, 8000)
            last = now
        except api_mod.ApiError as e:
            xbmc.log('[Lantern] ' + str(e), xbmc.LOGINFO)
        if mon.waitForAbort(900):
            return


main()
