# Android Omega prototype acceptance

Before release, confirm Actions build passes and download the blinkie-omega-prototype artifact. Inspect ZIP roots, addon metadata, upstream licenses and assets. Do not publish until license review and package checks pass.

On Android box first: back up Kodi userdata, leave Estuary installed, install skin ZIP from local storage, accept skin change only if interface renders. Verify Settings, Home, Movies, TV, Add-ons, Favourites, playback and back navigation. In Settings > Interface > Skin > Colours, test Monty, Helios Gate and Blinkie. Verify readable focus states and no clipping. Return to Estuary via Settings > Interface > Skin. Repeat on Android TV. Do not clear app data or uninstall Kodi to recover without a backup.

Prototype is an Estuary derivative with palette and label changes, not the approved cinematic mockups. Artwork, layout, configurable shortcuts and Pages distribution remain pending.

## Theme acceptance (Omega 21.2)

- With all six approved assets installed, select each named artwork option in Skin settings. Confirm matching wallpaper and logo, and that a previous custom wallpaper is cleared.
- Select the corresponding colour palette in Kodi's Interface skin colour settings. This remains a separate step until unified switching is verified.
- Restart Kodi and confirm the selected artwork and palette persist.
- Check upper-right logo placement against home widgets, clock and notifications on both Android targets.
- Confirm D-pad navigation, Back, playback and existing add-ons remain functional.
- Do not mark unified switching or Android compatibility as passed without device evidence.

## Existing add-on preservation

Before installing Blinkie, record installed add-ons and favourites. Switch from Estuary to Blinkie and verify native Add-ons and Favourites menus remain accessible. Launch a user-selected installed add-on, return Home, restart Kodi, and confirm its settings persist. Switch back to Estuary and confirm no add-ons were removed or modified. Test without installing external repositories or changing dependency versions.
