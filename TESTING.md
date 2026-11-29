# Kodi 21.2 Omega acceptance

The build validates ZIP integrity and root directories, XML, the repository index and checksum, the Omega GUI dependency, preserved upstream licence, the Home focus targets, and theme and shortcut wiring. The Pages workflow also requires the approved artwork and branding to appear in the packaged Home layout.

Record Kodi version, device, theme and outcome in the [Final Delivery Register](https://github.com/Spankman/Blinkie-Kodi/issues/1). Run these checks on both the Android box and Android TV.

1. Back up Kodi userdata and record existing add-ons and favourites. Leave Estuary installed.
2. Install the skin ZIP and accept the skin switch. Verify Movies, TV Shows, Live TV with a configured PVR client, Music, Add-ons, Favourites, Settings and test playback.
3. Use the remote only. Traverse Home in all four directions. Open both custom dialogs, Back out without changing settings, then reopen them.
4. Choose each theme from Home. Confirm wallpaper, individual logo, shared Monty Vision logo, focus colour and navigation contrast. Check the corners on a TV with overscan.
5. Set Sports and both shortcuts to installed video add-ons. Launch each, return Home, change theme, and launch again. Check the clear and cancel actions.
6. Quit and reopen Kodi. Check the selected theme, shortcut assignments, existing favourites and add-on settings.
7. Switch to Estuary and confirm the original library, favourites, add-ons and their settings. Switch back to Blinkie and verify its preferences.
8. After Pages deployment, install using the public file-manager source. Verify the repository index, skin installation, and an upgrade from the preceding installed version.

The automated package checks and physical device acceptance are recorded independently. See [README.md](README.md) for installation and rollback.
