# Lantern

A remote-friendly anime browser for Kodi 20 or later: 48 categories you can mix, three views, a weekly calendar, watch order, and search that understands nicknames, typos and descriptions.

Title information and artwork come from AniList. Lantern does not supply video. Titles open from your own Kodi library or in the streaming app that carries them.

## Install

1. Download [script.lantern-1.0.0.zip](https://github.com/bthy5/lantern/raw/main/script.lantern-1.0.0.zip).
2. In Kodi, turn on Settings > System > Add-ons > Unknown sources.
3. Go to Add-ons > Install from zip file and pick the zip.

## Develop

- `script.lantern/` is the add-on.
- `tools/build_skin.py` writes the window layouts and textures (needs Pillow).
- `tools/test.py OUTPUT_FOLDER` runs the checks against a simulated Kodi and draws each screen. It needs Pillow and the Inter font.

Licensed under MIT.
