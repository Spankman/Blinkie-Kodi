# Blinkie Kodi

Blinkie Media Centre is one Estuary-derived skin for Kodi 21.2 Omega. Home includes the Monty, Helios Gate and Blinkie themes, a Sports shortcut and two additional video add-on shortcuts.

## Android preview

Use the versioned **skin.blinkie** ZIP from the build artifact. In Kodi open **Settings → Add-ons → Install from zip file**. Browse to the ZIP and accept the skin change when prompted. Kodi may ask you to enable Unknown sources first. Keep Estuary installed so you can switch back. The preview has all three backgrounds, Monty's horse-head M, and the individual Blinkie mark in the approved banner. The standalone Helios Gate and shared Monty Vision marks are pending.

From **Home → Themes**, select the theme. The wallpaper and colours change together. From **Home → Edit shortcuts**, choose a video add-on for Sports, Shortcut 1 or Shortcut 2. Each shortcut opens the selected add-on. **Live TV** opens Kodi's PVR channels and requires a configured PVR client. **Add-ons** and **Favourites** open Kodi's native screens.

## Repository installation after deployment

1. In **Settings → File manager → Add source**, enter [https://spankman.github.io/Blinkie-Kodi/](https://spankman.github.io/Blinkie-Kodi/) and name it **Blinkie Kodi**.
2. Open **Settings → Add-ons → Install from zip file**, select **Blinkie Kodi** and choose the versioned **repository.blinkie** ZIP.
3. Open **Install from repository → Blinkie Repository → Look and feel → Skin → Blinkie Media Centre** and choose **Install**.
4. Accept the skin change, then select **Themes** and configure **Edit shortcuts** on Home.

Kodi discovers subsequent published skin versions through the repository. Live distribution is pending release acceptance.

## Rollback

Choose **Home → Settings → Interface → Skin → Estuary** and confirm. To remove Blinkie afterward, open **Settings → Add-ons → My add-ons → Look and feel → Skin → Blinkie Media Centre → Uninstall**. Leave the Kodi app and its userdata in place. This procedure preserves the Kodi library, favourites and independently installed add-ons.

## Build

Use the upstream [Kodi 21.2 Omega](https://github.com/xbmc/xbmc/tree/21.2-Omega/addons/skin.estuary) Estuary tree. Run `python tools/build.py /path/to/skin.estuary` and `python tools/validate.py`. The release check is `python tools/validate.py --release`. The workflow packages the preview on pull requests. Pages deployment is manually dispatched after release acceptance.

## v0.3.0 development candidate

Install Pillow with `python -m pip install Pillow` before running the package validator.

**Home → Edit Shortcuts** configures Movies, TV Shows, Sports, Live TV, Music and
the two shortcuts. Main destinations can open an installed add-on, Kodi
Favourites or their Kodi default. The shortcut name follows the assigned add-on
unless you choose **Rename shortcut**. Renaming and reassignment are independent.

The themed artwork applies in skin-controlled Kodi browsing windows. If you
prefer Kodi and add-on fanart in those windows, use **Toggle Kodi browsing
fanart**. Posters, thumbnails, playback and screens drawn independently by
add-ons or external players retain their own content and styling.

The update keeps the `skin.blinkie` and `repository.blinkie` identifiers and
the existing 0.2.1 catalogue URL, so an installed repository can discover the
new skin version. The future publication retains the 0.2.0 ZIP at
`skin.blinkie/skin.blinkie-0.2.0.zip`. For rollback, back up Kodi userdata,
switch to Estuary and disable automatic updates for Blinkie before installing
the previous ZIP. If Kodi declines the older version, keep Estuary active
while restoring the backup or manually reinstalling the old version.

Deployment requires a manual release from main after artwork and device
acceptance. The development PR does not update the public catalogue.

## v0.3.1 owner test

On Kodi 21.2, open **Add-ons**, press Left to open the side menu and choose
**Check for updates**. Open **Available updates → Blinkie Media Centre**
and install **0.3.1**. Check the version on the add-on information screen.
Existing installations use repository 0.2.1 at the same Pages URL.

Choose **Themes** on Home to switch between Blinkie Kodi, Monty Racing and
Helios Gate. Use **Home** to open Watch next and **Edit Shortcuts** to assign
existing add-ons. This deployment is for owner testing on Android box and
Android TV.

For rollback, switch to Estuary, disable automatic updates for Blinkie, and
use the [v0.2.0 ZIP](https://spankman.github.io/Blinkie-Kodi/skin.blinkie/skin.blinkie-0.2.0.zip).
Keep your Kodi userdata backup available if Kodi declines the downgrade.
