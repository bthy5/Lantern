# Lantern helper

A tiny site that lets Lantern read a public MyAnimeList list from just a name. It holds one MyAnimeList client ID in private settings, so the people using Lantern never need their own. It stores nothing, and its answers are marked so that Vercel keeps no copy either.

Only the owner of Lantern sets this up, once.

1. Create a client ID at [myanimelist.net/apiconfig](https://myanimelist.net/apiconfig). Choose app type "web" and keep the page open. Do not put the ID in this repository.
2. [Deploy to Vercel](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fbthy5%2FLantern%2Ftree%2Fmain%2Fhelper&project-name=lantern-helper&repository-name=lantern-helper&env=MAL_CLIENT_ID&envDescription=The%20Client%20ID%20from%20MyAnimeList%2C%20not%20the%20secret&envLink=https%3A%2F%2Fmyanimelist.net%2Fapiconfig). Sign in with GitHub and paste the client ID into MAL_CLIENT_ID.
3. Open the site Vercel gives you. It says Ready and shows its address.
4. Put that address in [helper-address.txt](https://github.com/bthy5/Lantern/edit/main/helper-address.txt) in the Lantern repository and commit. Every Lantern picks it up by itself, no new version needed.

## Sign-in, so Mark as watched updates AniList and MyAnimeList

1. On MyAnimeList, edit the app and set App Redirect URL to `https://lantern-helper.vercel.app/api/callback`.
2. On AniList, create a client at [anilist.co/settings/developer](https://anilist.co/settings/developer) with the same redirect URL.
3. In Vercel, under Settings > Environment Variables, add `MAL_CLIENT_SECRET`, `ANILIST_CLIENT_ID` and `ANILIST_CLIENT_SECRET`, then redeploy.

The site's front page shows which sign-ins are ready. With another address, use that one in both redirect URLs. Tokens are kept only on the person's own device.

## The browser version

MyAnimeList does not answer web pages, so Lantern in the browser asks it through `/api/relay`, with the person's own access. Only Lantern's page at `https://bthy5.github.io` may use it, and only for reading and updating that person's list. Nothing is stored or logged. If the page moves, change `WEB` in `lib/signin.js`.

To stop using the helper, empty that file. Lantern goes back to asking for an export file.
