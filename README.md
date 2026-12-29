# Lantern

One place for everything anime: find what to watch next, keep a record of what you have watched, and get to it in one press. It comes as an app for Android TV, Google TV and phones, as an add-on for Kodi 20 or later, and [in the browser](https://bthy5.github.io/Lantern/) for iPhone, iPad and computers.

<img src="docs/home.jpg" width="640" alt="Home on a TV, with Continue watching and New episodes"> <img src="docs/phone.jpg" width="200" alt="Home on a phone">

*Drawn with placeholder artwork. The real thing shows each title's own.*

## What it does

**Finds your next anime.** For you ranks titles you have not seen by what you watch, how you rated it, what other viewers think, and what fans of your favorites suggest, and says why each one is there. Home adds the next seasons of shows you finished. There are also 48 categories you can mix, Surprise me for when you cannot decide, one panel for every filter, and a search you can ask in your own words, such as "a guy writes names in a notebook" or "like Naruto but shorter".

**Keeps your watch history in one place.** Lantern reads your AniList, MyAnimeList and Kitsu lists into one history. It notes the episodes you play in any Kodi add-on, asks what you watched when you come back from a streaming app, and can update AniList and MyAnimeList for you.

**Gets you watching quickly.** Continue watching plays the next episode. Watch opens the title in the add-on or streaming app that worked for that show last time, or lets you choose from everything you have installed. Back returns you to Lantern where you were.

Title information and artwork come from AniList. Which titles there are comes from a catalog of over 20,000, kept on the device. Lantern does not supply video. Titles open from your own Kodi library, in the streaming app that carries them, or in an add-on you have installed.

See [what has changed](CHANGELOG.md) in each version.

## In the browser

Open **[bthy5.github.io/Lantern](https://bthy5.github.io/Lantern/)**. There is nothing to install. You can look up titles, see what fits you, and keep track of what you have watched, as in the other versions. On a large screen it looks like the Kodi add-on, on a phone or tablet like the app, upright or on its side.

- **Your history** is kept in that browser. Sign in to AniList or MyAnimeList under Settings > Accounts, and what you mark goes to your account too, and shows on your other devices.
- **iPhone and iPad:** in Safari, press Share, then Add to Home Screen. Lantern then opens like an app. Safari can delete what a site keeps after a week without a visit, but leaves sites on the Home Screen alone. The one on the Home Screen starts fresh, so sign in there.
- **On a computer** it is made for a mouse. Point at a title for Watch, My list and more, or right-click it. Press / to search from any page, and use your browser's Back to return to where you were. The arrow keys work too. Chrome and Edge can install it from Settings. For a computer with a remote, set Settings > Made for to TV.
- **Watch** opens the streaming service, in its app where the phone has it. When you come back, Lantern asks what you watched. A page cannot see other apps or Kodi, so noticing episodes by itself, Kodi and new episode alerts are only in the other versions.

It needs Safari 16.4, Chrome 111, Edge 111, Firefox 113 or later. The first visit downloads about 7 MB. After that it opens without a connection too, with what it has.

## Install

### The app, for Android TV, Google TV and phones

1. Download [lantern.apk](https://github.com/bthy5/Lantern/releases/latest/download/lantern.apk) on the device, and open it. On a TV, an app such as Downloader can fetch it.
2. Allow installing from that source when Android asks.

It needs Android 7 or later and updates itself. The first update asks for permission. From Android 12, later ones install by themselves when you leave the app, or in the background on Wi-Fi. Settings > Check for an update looks right away.

### The Kodi add-on

Install the Lantern repository once. Kodi then keeps Lantern up to date.

1. Download [lantern.zip](https://github.com/bthy5/Lantern/raw/main/lantern.zip).
2. In Kodi, turn on Settings > System > Add-ons > Unknown sources.
3. Go to Add-ons > Install from zip file and pick `lantern.zip`.
4. Go to Add-ons > Install from repository > Lantern Repository > Program add-ons > Lantern > Install.

Lantern checks for a new version each time it opens. You can turn that off in its settings.

### The Lantern skin

A look for all of Kodi 20, 21 and 22, in the same style: Showcase, Poster grid and List with details for any video list. It is a general Kodi skin based on Estuary.

Go to Add-ons > Install from repository > Lantern Repository > Look and feel > Skin > Lantern Skin > Install.

## The app

The app picks its look by itself: one for the remote on a TV, one for touch on a phone. Settings > Made for changes it. On a phone or tablet it fills the whole screen, and on its side it gives the titles most of the room. Everything below about finding, tracking and picking anime works the same way in both versions.

- **Watch** opens the title in the streaming app on the device, or its website. The service you pick is remembered for that show.
- **Coming back** from a service, Lantern asks what you watched, and one press notes it.
- **Notice episodes by itself**, in Settings, lets Lantern see the name and position of what other apps play. Android calls this notification access. Lantern reads no notifications. When a name matches an anime, it looks up that title at AniList to be sure; anything else stays on the device. It works only where a service shares the show and episode with Android; otherwise Lantern keeps asking. Many TVs have no screen for this permission. From a computer: `adb shell cmd notification allow_listener io.github.bthy5.lantern/io.github.bthy5.lantern.Watcher`
- **Kodi on the same device:** Watch also offers Kodi, which opens the title in your own add-ons through Lantern there, and both share the episodes you have seen. In Kodi, Settings > Services > Control > Allow remote control from applications on this system must be on, which is usual.
- **Your lists** on other devices stay in step through AniList or MyAnimeList, once you have signed in on each.

## Watch

Watch, on a title's page or when you hold OK on a title (where you can also add it to My list), lists the streaming services for a title, its official site when AniList has one, and every video add-on installed in Kodi. Official sites open in a web browser, or Lantern can show the address to open on a phone. Other add-ons holds the program and music ones. Pick an add-on and Lantern opens its Search and types the title, going through New search as well where the add-on has one. If one result is exactly the title, with the same season and year, Lantern opens it. If several could be, or none is, the results stay on screen for you to pick. If an add-on has no Search on its first screen, it opens at the start and Lantern fills in the title when you open a search there.

## Watched and For you

Mark as watched, on a title's page, keeps a history in Lantern and asks how you liked it. Connect accounts, in Watched and For you, shows a QR code: scan it with a phone on the same Wi-Fi to fill in your account names there. The page runs only while the code is on screen. Settings > Watch history has the same names. Lantern reads your public AniList, MyAnimeList and Kitsu lists by name. MyAnimeList also connects by name once the owner has set up the [helper site](helper/README.md). Until then, and for private lists, the phone page takes the file from MyAnimeList's own Export page. MyAnimeList does not allow client IDs to be shared, so do not commit one here. Once the helper site has sign-in set up, the phone page also offers to sign in to AniList and MyAnimeList on their own pages. Then private lists work, Mark as watched updates those accounts, and what you marked before is sent too. Lantern never sees a password, keeps the access only on the device, and changes nothing else on those lists.

For you chooses from the whole catalog, what is popular now, and what fans of your favorites suggest. It ranks the ones you have not seen: 50% how well the genres and themes fit what you watch and rate highly, 40% viewers' ratings on AniList, and 10% how often those fans suggest it.

The picks are kept on the device and worked out again in the background, so the page opens at once. New picks are added after the ones already showing.

Pressing Back in the add-on returns to Lantern, on the same page and title. Streaming apps open over Lantern, so it is still there when they close.

## Episodes, and the rows on Home

While something plays in any Kodi add-on, Lantern works out which title and episode it is, and notes it once 85% has been seen. Home then opens with Continue watching, New episodes and Next seasons you have not seen, above Trending. Pressing OK in Continue watching opens the add-on's own episode list and plays the next one. When a name could be more than one title, nothing is noted. Hold OK there to correct the number, or to take a title off the row. Settings has a switch for all of this, and it is kept on the device.

Watch goes straight to the add-on or app that worked for that show last time. Watch elsewhere, on the title's page or when holding OK, picks another one.

Crunchyroll, HIDIVE and other streaming apps do not tell Kodi what was watched in them. Lantern asks when you come back, and one press notes it.

After signing in, episodes go to AniList and MyAnimeList too. Lantern looks at the list first and only ever moves it forward. Adult titles are never sent.

## Keep my lists matched

Off until you turn it on in Settings, once you have signed in to AniList or MyAnimeList. Lantern reads all your lists, Kitsu included, together with what you watched and saved in Lantern, and shows what is missing on each account. After you agree it fills the gaps in the background, and adds what is new a few times a day. It adds titles, moves them forward and fills in missing ratings. It never removes, sets back or rates over anything. Kitsu itself is only read. AniList may show the changes in your activity.

While it is on, titles you add to My list also go to both accounts as plan to watch.

## Titles you left, and Not for me

A finished show you stopped after one to three episodes and have not touched for three months leaves Continue watching. It stays in My list, marked with the episode you left at, and counts a little against similar picks. Your accounts are not changed.

Hold OK on any title for Not for me. Lantern then stops suggesting it and its other seasons, and marks it as dropped on AniList and MyAnimeList if you have signed in and Update my accounts is on. Searching for it by name still finds it, and Give it another chance undoes it in Lantern. Your accounts keep it as dropped until you watch it again or change it there.

## Surprise me

On Home and For you. Say what you are in the mood for and how much time you have, and Lantern opens one title to try. Another one brings the next. Most come from For you, the rest are well rated by viewers. Titles on your lists, and other seasons of them, never come up.

## Who is watching

Settings > Who is watching adds people. Each has their own lists, history, picks, accounts and settings, and Lantern asks who it is when it opens. There is no lock between them.

## Your year

In Watched. Hours, episodes, titles, genres and favorites, by year or for all time. Years come from the finish dates on your lists and from what Lantern saw you play, so titles without a date count only under All time.

## Filters

Filter opens one panel with everything in it: sorting, categories, type, airing, length, year, rating, and hiding what you have already watched. The page behind it follows along while you choose. Filters in use show as buttons under the heading, and pressing one takes it off. Holding OK on a title opens the panel too, so there is no need to scroll back up. Hiding watched titles and Dub or sub are remembered; the other filters start fresh on each page.

### Dubbed or sub only

Pictures carry a Dub or Sub label, and details say Dubbed, Part dubbed or Sub only. This is about English dubs, wherever they were released, so your streaming app or add-on may not carry the dub. Lantern reads the list kept by the [MAL-Dubs](https://github.com/MAL-Dubs/MAL-Dubs) project once a day.

## Views

Showcase, Poster grid, Large posters, Small posters, Posters with details, Wide cards and List with details. Settings changes every page at once; holding OK on a title changes one page.

## Settings

Press left on the menu and a Settings button slides out.

## Search

One box for everything. Ask for:

- a title, a nickname, or something close to either: "aot season 3", "atack on titen"
- a category, or several: "funny isekai", "90s space, dubbed"
- something like what you know: "like Death Note but funnier", "Monster and Pluto"
- what happens in it: "octopus teacher", "boy with a ninja fox inside him"

Search shows what it understood, and Filter narrows it down further. This is worked out on the device from tags, titles and a list of descriptions for well known shows. It is not an AI chat, so an unusual description can miss. Before you ask, the page suggests titles from what you have watched, new ones each day.

### Voice search

On Android and Google TV, Search has a Speak button. Press it and speak a title, a nickname or a description. It uses Kodi's own voice typing, which needs Google's speech input on the device and microphone permission for Kodi.

## Adults-only category

Settings has a switch for a Hentai category. It is off by default. These titles show only in that category, and in My list if you save one there.

## Release a new version

Raise the version in `script.lantern/addon.xml`, run `python3 tools/build_repo.py`, then commit and push to `main`. Kodi reads the new version from there. GitHub builds the app from the same version, tries it on a pretend phone and publishes it as a release, where the app finds it. It also builds the browser version from the same files, tries it in the engines of Chrome and Safari, and puts it on the `gh-pages` branch. Settings > Pages has to show that branch. To try the browser version with made-up titles: `python3 tools/site_dev.py PYODIDE_FOLDER`.

Publishing the app needs one thing set up once: a repository secret called `SIGNING_PASSWORD`, at least 20 characters, under Settings > Secrets and variables > Actions. The first build after that makes the signing key `app/lantern.p12`, locked with that password. Keep the password somewhere safe. Without it no update can be installed over the app people have.

## Develop

- `script.lantern/` is the add-on.
- `tools/build_skin.py` writes the window layouts and textures (needs Pillow).
- `tools/test.py OUTPUT_FOLDER` runs the checks against a simulated Kodi and draws each screen. It needs Pillow and the Inter font.

- `tools/build_skin_addon.py` makes the skin from Estuary, for each Kodi generation. The zips in `repo/skin.lantern/` hold its full source.
- `script.lantern/resources/lib/legal.py` holds the privacy policy. `tools/build_repo.py` writes `PRIVACY.md` from it. Raise its `VERSION` when what is shared changes, so Lantern asks again. `app/NOTICES.txt` has the licenses of what the app includes.
- `data/titles-1.json.gz` is the catalog. `tools/build_catalog.py` makes it from anime-offline-database, which stopped being updated in July 2026. Newer titles come from AniList: 300 popular ones kept on the device, and its search.
- `app/` is the Android app. Its screens are in `app/src/main/assets/web`, and it uses the add-on's own Python code from `script.lantern/resources/lib`.
- `tools/app_dev.py --fake` shows the app's screens in a browser, and `node tools/test_app.js FOLDER` checks them as a TV and as a phone.
- `tools/test_update.py` checks the updater. Run it from the main folder.

## Privacy

Lantern keeps your lists and history on your own device, with no ads and no tracking. The [privacy policy](PRIVACY.md) says what is sent, and to whom. It is also in Settings, and the connect page asks you to agree to it first.

## Licenses and names

The Lantern add-on is licensed under MIT. The skin keeps Estuary's licences: GPL-2.0 for the code and CC BY-SA 4.0 for the artwork.
The catalog in [data](data) contains information from [anime-offline-database](https://github.com/manami-project/anime-offline-database), which is made available under the [Open Database License (ODbL)](data/LICENSE). The trimmed version here is under the same license.

The Android app also includes other open-source software, listed with its licenses in [NOTICES.txt](app/NOTICES.txt) and in the app under Settings.

Lantern is an independent, free project. It is not made, endorsed or approved by AniList, MyAnimeList, Kitsu, Kodi, Crunchyroll, HIDIVE or any other service it can open. Their names belong to them.
