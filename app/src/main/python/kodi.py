"""Talking to Kodi on the same device, through the port it opens for apps on this system. Lantern in Kodi answers."""
import json
import socket
import time

PORT, ME = 9090, 'script.lantern'


class Line:
    def __init__(self, timeout=1.5):
        self.s, self.text = socket.create_connection(('127.0.0.1', PORT), timeout), ''

    def ask(self, method, **params):
        self.s.sendall(json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}).encode())

    def hear(self, wanted, wait):
        """The first message for which wanted(message) is true, or None. Kodi sends them one after another with nothing between."""
        end = time.time() + wait
        while time.time() < end:
            try:
                got, at = json.JSONDecoder().raw_decode(self.text.lstrip())
                self.text = self.text.lstrip()[at:]
                if wanted(got):
                    return got
                continue
            except ValueError:
                pass
            try:
                self.s.settimeout(max(.05, end - time.time()))
                b = self.s.recv(65536)
            except OSError:
                return None
            if not b:
                return None
            self.text += b.decode('utf-8', 'replace')
        return None

    def close(self):
        self.s.close()


def swap(eps):
    """Sends the episodes seen here and returns those seen in Kodi, or None if Kodi is not running or has no Lantern."""
    try:
        line = Line(.6)
    except OSError:
        return None
    try:
        brief = {i: {k: r.get(k) for k in ('seen', 'at', 'media', 'said') if r.get(k) is not None} for i, r in sorted(eps.items(), key=lambda x: -(x[1].get('at') or 0))[:60] if r.get('media')}
        line.ask('JSONRPC.NotifyAll', sender='lantern.app', message='episodes', data=brief)
        got = line.hear(lambda m: m.get('method', '').endswith('lantern.episodes'), 4)
        return (got.get('params') or {}).get('data') if got else None
    finally:
        line.close()


def merge(mine, theirs):
    """The newer word on each title wins, and nobody loses episodes to an older one."""
    for i, r in (theirs or {}).items():
        have = mine.get(i)
        if not isinstance(r, dict) or not isinstance(r.get('media'), dict) or not str(i).isdigit():
            continue
        if not have:
            mine[i] = dict(r, seen=int(r.get('seen') or 0), at=float(r.get('at') or 0))
        elif (r.get('at') or 0) > (have.get('at') or 0):
            have.update(seen=int(r.get('seen') or 0) if r.get('said') else max(int(r.get('seen') or 0), have.get('seen') or 0), at=r['at'])
            if (have.get('part') or {}).get('ep', 0) <= have['seen']:
                have['part'] = None
        elif (r.get('seen') or 0) > (have.get('seen') or 0) and not have.get('said'):
            have['seen'] = int(r['seen'])


def watch(i, wait=45):
    """Kodi may still be starting. Then Lantern there opens this title in the person's add-on."""
    end = time.time() + wait
    while time.time() < end:
        try:
            line = Line()
        except OSError:
            time.sleep(1)
            continue
        try:
            line.ask('Addons.GetAddonDetails', addonid=ME, properties=['enabled'])
            got = line.hear(lambda m: m.get('id') == 1, 5)
            if not got:
                time.sleep(1)
                continue
            if 'result' not in got:
                return 'missing'
            line.ask('Addons.ExecuteAddon', addonid=ME, params=['watch=%d' % i])
            line.hear(lambda m: m.get('id') == 1, 5)
            return 'sent'
        finally:
            line.close()
    return 'away'
