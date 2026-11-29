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
