# Kodi 21.2 Omega acceptance

The build validates ZIP integrity and root directories, XML, the repository index and checksum, the Omega GUI dependency, preserved upstream licence, the Home focus targets, and shortcut wiring (including the default The Crew shortcut). The Pages workflow also requires the approved artwork and branding to appear in the packaged Home layout.

Record Kodi version, device, theme and outcome in the [Final Delivery Register](https://github.com/Spankman/Blinkie-Kodi/issues/1). Run these checks on both the Android box and Android TV.

1. Back up Kodi userdata and record existing add-ons and favourites. Leave Estuary installed.
2. Install the skin ZIP and accept the skin switch. Verify Movies, TV Shows, Live TV with a configured PVR client, Music, Add-ons, Favourites, Settings and test playback.
3. Use the remote only. Traverse Home in all four directions. Open both custom dialogs, Back out without changing settings, then reopen them.
4. Move focus across every Home tile. Confirm each category shows its own dog backdrop, the Blinkie logo top-left and the Monty Vision badge bottom-right, and that gold focus and text stay readable. Check the corners on a TV with overscan.
5. Set Sports and both shortcuts to installed video add-ons. With The Crew installed and Shortcut 1 unset, confirm the tile reads The Crew and opens it. Launch each shortcut, return Home, and launch again. Check the clear and cancel actions.
6. Quit and reopen Kodi. Check shortcut assignments, existing favourites and add-on settings.
7. Switch to Estuary and confirm the original library, favourites, add-ons and their settings. Switch back to Blinkie and verify its preferences.
8. After Pages deployment, install using the public file-manager source. Verify the repository index, skin installation, and an upgrade from the preceding installed version.

The automated package checks and physical device acceptance are recorded independently. See [README.md](README.md) for installation and rollback.

## v0.3.0 update acceptance

- Begin with repository 0.2.1 and skin 0.2.0. Record the theme and configure both shortcuts, including The Crew and Daddy Live if installed. Verify that the existing catalogue offers 0.3.0 after release. Install through Kodi's update screen without reinstalling the repository, then confirm settings and library contents.
- Navigate all sixteen Home tiles with the remote. Verify labels at TV distance, focus outlines, icon placement, artwork legibility and overscan. Move between categories without pressing OK and confirm approved artwork changes where supplied.
- Rename one shortcut and leave the other automatic. Reassign both, restart Kodi and confirm that the manual name survives reassignment and the automatic name follows the destination.
- For Movies, TV Shows, Sports, Live TV and Music, test launch of an installed compatible add-on, Kodi Favourites and the native default. Confirm Back returns correctly and that setting a native route remains reversible.
- In native library, PVR, music, favourites and add-on browsing, verify the themed backdrop and preserve posters and thumbnails. Toggle Kodi browsing fanart back on and verify the original backdrop returns. Test playback and any add-on-specific screens independently.
- Confirm rollback ZIP availability, retest on the Android box and Android TV and record results in Issue #1. Development CI validates package structure. It cannot verify physical navigation, colours, persistence, proprietary add-on screens or Kodi's automatic updater in use.

## v0.4.1 preview acceptance (Kodi 21.2 Android box and Android TV)

- Verify the default setting is off; existing TV Channels/Guide and background video behave as before.
- Enable **Live TV video preview** under Skin Settings → General; start a PVR TV channel and press Back. Confirm the upper-right Channels preview is playing, without a second stream or full-screen background.
- Open the Guide, cycle every grid layout, move across times and channels, and open/close the side menu. Confirm the bottom-right preview does not hide EPG cells, the selected programme title/plot remains legible, and the caption is the actual playing channel. Select another channel, confirm full-screen playback and return to both menus.
- Stop playback, switch to radio, play a movie, navigate away from PVR, and switch the setting off; confirm there is no orphan preview, background video returns where applicable, and original layouts return.
- Restart Kodi; confirm setting persistence, no unexpected focus changes, and no artwork/shortcut regression. Test hardware-decoded live streams specifically; renderer behavior is not covered by static XML checks.
- No public deployment until the owner accepts the Android-device test.

- In TV Channels and TV Guide open Options → Manage channel groups. Create Australia and New Zealand groups and assign known channels; confirm OK, then use the existing Group selector in both views. Check group persistence after a merge and Kodi restart, and ensure All channels and existing categories still work. No automatic country classification is claimed.

## v0.4.2 playback navigation correction

- With preview enabled, start live TV from the full EPG. Bring up playback controls. Select the calendar icon: it must open the full TV Guide grid, not just the current channel's programme pop-up. Select the remote-control icon: it must open TV Channels. In both windows confirm playback remains in the preview and the background is not playing full-screen.
- With preview disabled, both OSD icons must retain their standard Kodi dialog behavior. Test movies, recordings and radio for no navigation regression. Physical device acceptance is still needed for video rendering. Back keymap remains optional and separate.
