"""Voice search. On Android and Google TV, Kodi's keyboard can take text from Google's speech input.

Kodi only listens while its own keyboard is open, so Lantern opens that, starts listening, and presses
OK once the spoken words are in. If speech is not available the keyboard is still there to type on.
"""
import re
import threading

import xbmc

from .addons import plain, rpc

POLL, SETTLE = .2, 5        # seconds between looks, and looks without a change before pressing OK


def available():
    return bool(xbmc.getCondVisibility('System.Platform.Android'))


def tidy(text):
    """'Search for one piece.' becomes 'one piece'."""
    text = re.sub(r'\s+', ' ', text or '').strip()
    text = re.sub(r'^(?:please )?(?:search(?: for)?|look for|find me|show me) (?=\S)', '', text, flags=re.I)
    return re.sub(r'(?<=\w)[.,]$', '', text)


def start_listening(over):
    mon = xbmc.Monitor()
    is_open = lambda: xbmc.getCondVisibility('Window.IsActive(virtualkeyboard)')
    words = lambda: plain(xbmc.getInfoLabel('Control.GetLabel(312)'))
    for _ in range(25):
        if over.is_set() or mon.waitForAbort(POLL):
            return
        if is_open():
            break
    else:
        return
    if mon.waitForAbort(.4) or over.is_set():
        return
    last, spoken, still = words(), False, 0
    xbmc.executebuiltin('Action(VoiceRecognizer)')
    while not over.is_set() and not mon.waitForAbort(POLL):
        if not is_open():       # Google's listening screen can cover it, so keep waiting
            continue
        now = words()
        if now != last:
            # Speech adds several letters at once, the on-screen keys one. Never press OK on someone typing.
            spoken, last, still = abs(len(now) - len(last)) > 1 and len(now) > 1, now, 0
        elif spoken:
            still += 1
            if still >= SETTLE:
                rpc('Input.SendText', text=now, done=True)
                return


def ask():
    """Returns what was said, or an empty string if the user backed out."""
    over = threading.Event()
    box = xbmc.Keyboard('', 'Say what you want to watch')
    threading.Thread(target=start_listening, args=(over,), daemon=True).start()
    try:
        box.doModal()
    finally:
        over.set()
    return tidy(box.getText()) if box.isConfirmed() else ''
