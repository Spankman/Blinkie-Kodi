# Blinkie Kodi

Blinkie Media Centre is an Estuary-derived skin for Kodi 21.2 Omega themed
around Blinkie, Scooter and Chilli, under the Monty Vision badge. It changes
how Kodi looks; it does not install or bundle any add-ons. Add-ons you already
run, such as The Crew, keep working and pick up the Blinkie colours and
backgrounds when you browse them.

## What's on Home

- **Menu on the left, dogs on the right.** Each category has its own backdrop:
  Blinkie for Movies, Live TV and Settings, Scooter for TV Shows and Add-ons,
  Chilli for Sports and Music, the illustrated trio for Favourites, and the
  approved master for Home.
- **Gold icons** on every tile, and a gold emblem with the category name on
  each backdrop.
- **The Crew shortcut.** The first tile opens The Crew automatically if it is
  installed (`plugin.video.thecrew`). Change it any time in
  **Edit Shortcuts → Shortcut 1**; **Use default destination** brings The Crew back.
- **Shortcut 2** and **Sports** can be pointed at any installed video add-on.
- **Home** opens Watch next (continue watching and recently watched).
- Blinkie Kodi logo top-left, Monty Vision badge bottom-right.

## Live TV preview (optional)

In **Settings → Interface → Configure skin → General**, enable **Live TV
video preview**. Start a PVR TV channel, then press Back and browse TV Channels
or TV Guide. Channels shows the preview in the upper-right information panel;
the Guide shows it below the grid at the right, alongside programme details.
The caption identifies the currently playing channel, not the highlighted one.
In full-screen live TV, open playback controls and select the calendar icon
for the full guide, or remote-control icon for the full channel list. When
preview is enabled these open the main PVR windows instead of the small
single-channel dialogs. The preview is off by default; switching it off restores the original background
video and layout. No IPTV Merge or PVR configuration is changed.

## Optional Live TV Back button

If Back already returns to the EPG when you start a channel from the EPG,
no extra change is necessary. For Back to open the full TV Guide directly
even when you started playback elsewhere, install the optional
[Live TV keymap](extras/keymaps/blinkie-live-tv-back.xml) in the active Kodi
profile's `special://profile/keymaps/` directory. Restart Kodi. Android Back
maps to Backspace in Kodi; remote Back, browser Back and Escape are also
covered. The mapping applies only to FullscreenLiveTV. Movies, episodes,
Stop, and navigation within the OSD retain their existing mappings.

Kodi loads keymaps from userdata, not the skin ZIP. Back up any existing
custom keymaps, and remove this file and restart to undo. Device remote
acceptance is required; a conflicting user keymap may override this one.

## Country channel groups

In TV Channels or TV Guide, open the left Options menu and select **Manage
channel groups**. Make a new group (e.g. Australia or New Zealand), select
channels to add, and confirm OK. Use the existing **Group** selector to view
the chosen country in either screen. All channels remains available.

This is Kodi's native group manager, not an automatic country classifier.
Samsung TV Plus's merged playlist uses the provider's category per channel;
the skin cannot identify every channel's country from the PVR metadata alone.
IPTV Merge's own channel overrides can also maintain group membership across
merges. Check custom group persistence after the next automatic merge.

## Install the test ZIP

1. Back up Kodi userdata. Leave Estuary installed so you can switch back.
2. **Settings → Add-ons → Install from zip file** and pick
   `skin.blinkie-0.4.2.zip`. Allow Unknown sources if Kodi asks.
3. Accept the skin change.

If an earlier Blinkie version is installed, this installs over it as an update.

## Rollback

**Settings → Interface → Skin → Estuary**. Your library, favourites and add-ons
are untouched. To remove Blinkie: **Settings → Add-ons → My add-ons → Look and
feel → Skin → Blinkie Media Centre → Uninstall**.

## Repository (after release)

Add the source `https://spankman.github.io/Blinkie-Kodi/`, install the
`repository.blinkie` ZIP from it, then install **Blinkie Media Centre** from
**Install from repository → Blinkie Repository → Look and feel → Skin**.
Repository 0.2.1 is unchanged, so existing installs see 0.4.2 as an update
once it is published.

## Build

```
git clone --depth 1 --filter=blob:none --sparse --branch 21.2-Omega https://github.com/xbmc/xbmc.git upstream
git -C upstream sparse-checkout set addons/skin.estuary
python -m pip install Pillow
python tools/build.py upstream/addons/skin.estuary
python tools/validate.py --publish
```

All category backdrops, icons and tile textures are generated from the two
approved Blinkie masters by `tools/artwork.py`; nothing is hand-edited.
Labels use Poppins Bold (SIL OFL, `artwork/fonts/`).
