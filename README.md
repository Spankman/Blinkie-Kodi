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

## v0.3.1 owner test candidate

Download **skin.blinkie-0.3.1.zip** from the GitHub Actions candidate artifact.
On a test device, back up Kodi userdata, then select **Settings → Add-ons →
Install from zip file** and choose the skin ZIP. Keep Estuary available. The
package leaves installed add-ons, sources and Kodi databases outside the skin.

Choose **Themes** on Home to switch between Blinkie Kodi, Monty Racing and
Helios Gate. Existing saved Monty and Blinkie values resolve to the renamed
themes. Use **Home** to open the Watch next panel and **Edit Shortcuts** to
assign existing add-ons such as The Crew or Daddy Live.

For rollback switch to Estuary, disable automatic updates for Blinkie and
select the [v0.2.0 ZIP](https://spankman.github.io/Blinkie-Kodi/skin.blinkie/skin.blinkie-0.2.0.zip).
Keep the userdata backup available if Kodi declines the downgrade. The
v0.3.1 draft is for physical testing. Updating from the live repository is
part of release acceptance.
