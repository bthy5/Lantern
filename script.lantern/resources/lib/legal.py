"""The privacy policy, and whether the person has agreed to it. No Kodi imports.
tools/build_repo.py writes PRIVACY.md from this, so change it here."""
import os

VERSION = 3         # raise it when what is shared changes, and Lantern asks again
SHORT = ('To show your lists, Lantern reads them from the services you connect, and keeps a copy only on the TV, box or phone Lantern runs on. '
         'If you sign in, it can also update them with what you watch. There are no ads and no tracking.')
SHORT_WEB = SHORT.replace('only on the TV, box or phone Lantern runs on', 'only in this browser')
POLICY = [
    ('', ['In effect from 27 December 2026. Lantern is a free, open-source hobby project. This covers the Lantern app for Android, the Lantern add-on for Kodi, Lantern in the browser and the Lantern helper site.']),
    ('In short', ['Lantern keeps what it knows about you on your own device. It has no ads, no tracking and no accounts of its own, and nothing is sold.']),
    ('What stays on your device', [
        'The account names you connect, a copy of those lists, your My list, ratings and settings.',
        'The titles and episodes you played, if keeping track is on. In the app, seeing what other apps play is off until you allow it in Android.',
        'If you sign in to AniList or MyAnimeList, the access they give Lantern. Lantern never sees your password.',
        'If you send a MyAnimeList export file, the list that was in it.',
        'In the browser version, all of this is kept in that browser\'s storage for the Lantern page. Lantern\'s page itself comes from GitHub, and Lantern receives nothing from it.']),
    ('What is sent, and to whom', [
        'AniList: the titles you search for and open, those on your lists and in your history, and those Lantern recognizes while something plays, to get their details and pictures. If you connect it, also your name or your access.',
        'MyAnimeList and Kitsu: your name or your access, only if you connect them.',
        'The Lantern helper: if you connect MyAnimeList by name, that name, which it passes to MyAnimeList. If you sign in, it passes along the one-time code and access between your device and the service. In the browser version, everything between you and MyAnimeList goes through it, as MyAnimeList does not answer web pages, and so may requests to Kitsu. That includes your access, your list and changes to it. It has no database and keeps no lists, codes or access.',
        'What you watched and how you rated it: to AniList and MyAnimeList, only after you sign in, and only while Update my accounts is on. That includes what you marked in Lantern before signing in, and titles you mark as Not for me, as dropped. Keep my lists matched is off until you turn it on. It then copies what is on one of your lists to the others, starting with changes you have seen and agreed to, and sends titles you add to My list as plan to watch. Adult titles are never sent.',
        'GitHub: requests for new versions, for the browser version\'s own files, for the address of the helper, for the catalog of titles and for the list of dubbed ones. They say nothing about you or what you watch.',
        'Voice search uses the speech service on your device, and trailers open in YouTube. Titles you watch open in the app, site or Kodi add-on you pick. Their own policies apply there.',
        'As with any website, each of these can see your internet address. The helper runs on Vercel, which keeps short-lived technical records of requests. For MyAnimeList by name, those can include the name.']),
    ('How long it is kept', [
        'Lists are read again about once an hour while Lantern is in use, and the old copy is replaced.',
        'Everything stays on the device until you remove it.']),
    ('Your choices', [
        'Remove an account: Settings, then Accounts. Lantern deletes its access and its copy of that list. To end the access on their side too, use the settings of AniList or MyAnimeList.',
        'Remove a person: Settings, then Who is watching.',
        'Remove everything: clear the app\'s storage or uninstall it. In Kodi, uninstall the add-on and let Kodi delete its data. In a browser, delete the data of the Lantern page in its settings.',
        'You can use Lantern without connecting anything.']),
    ('Changes and questions', [
        'If what is shared changes, Lantern asks you again before you next connect an account.',
        'Ask at https://github.com/bthy5/Lantern/issues. That page is public, so leave out anything private.',
        'Lantern is not made, endorsed or approved by AniList, MyAnimeList, Kitsu, Kodi, Crunchyroll, HIDIVE or any other service it can open. Their names belong to them.']),
]


def text(mark='- ', head='%s\n'):
    out = []
    for title, lines in POLICY:
        out.append(((head % title.upper() if head == '%s\n' else head % title) if title else '') + '\n'.join((mark if len(lines) > 1 else '') + x for x in lines))
    return '\n\n'.join(out) + '\n'


def markdown():
    return '# Privacy policy\n\n' + text(head='## %s\n\n')


def page():
    """For the phone's connect page."""
    esc = lambda s: s.replace('&', '&amp;').replace('<', '&lt;')
    return ''.join(('<h2>%s</h2>' % esc(t) if t else '') + ('<ul>%s</ul>' % ''.join('<li>%s</li>' % esc(x) for x in l) if len(l) > 1 else '<p>%s</p>' % esc(l[0])) for t, l in POLICY)


def _path(folder):
    return os.path.join(folder, 'agreed.txt')


def agreed(folder):
    try:
        with open(_path(folder), encoding='utf-8') as f:
            return int(f.read()) >= VERSION
    except (OSError, ValueError):
        return False


def agree(folder):
    os.makedirs(folder, exist_ok=True)
    with open(_path(folder), 'w', encoding='utf-8') as f:
        f.write(str(VERSION))
