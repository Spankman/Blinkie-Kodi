# Blinkie whole-system acceptance programme

Owner direction: stop using the lounge-room Android Kodi as a developer test bench; deliver a tested, reversible upgrade. No deployment from this branch. No home runner, credentials, private logs, real IPTV streams or Monty paid provider calls in public CI.

## Release gates

1. Real Kodi Omega runtime (21.2), native IPTV Simple, 2,171 synthetic channels, multiple country/provider groups, two PVR instances (only one enabled), EPG and playback; preserve the current skin and settings during upgrade.
2. Integrate the exact available IPTV Merge and dependency versions using synthetic inputs. Test existing localhost output, smart playlist, one-click activation on the correct instance, restart/merge refresh, rollback, failed activation, timers/active playback guard. Confirm keeper and group preservation, an unchanged EPG, stable IDs, duplicate/quality preferences HD > FHD > SD, and newly introduced duplicates. Do not conflate mere name matches or different language/regional feeds.
3. Background stream health with bounded parallel probes, caching, a retry/quarantine policy, and no interruption of user playback. Only purge from output when verified and reversible; preserve unknown and unconfirmed feeds. Distinguish inaccessible from definitely failed. Report timing and coverage.
4. Android emulator test using compatible Omega and PVR add-ons; exercise D-pad/back navigation, storage restrictions, upgrading from an earlier installation, reboot and restore. Record architecture/version differences from owner's physical TV box; emulator is not proof of hardware decoding or actual provider availability.
5. Upgrade package plus backup/restore, migration and runtime test evidence. No experimental releases or destructive settings changes on owner's box.

## TV-remote usability

- Single Live TV dashboard: channel groups, search, guide/preview, favorites, health and recovery; predictable Back navigation.
- One-click merge/refresh, preserve user's country groups, progress and resumable background maintenance.
- Home dashboard for live TV, movie/TV libraries, authorized streaming apps, favourites, recently watched and continue watching; configurable shortcuts without removing current skin/themes.
- Simple system status (network, space, add-on updates, playlist/EPG freshness), sensible notifications, opt-in diagnostics export with redaction; no secrets in logs.
- Backup and rollback before updates; retention limits and user control.

## Monty TV dashboard (separate optional addon, read-only first)

Use only genuine verified Monty artifacts via an authorized, versioned read interface. No independent picks, no new paid capture, no write credentials on Kodi or in Blinkie repository. Do not change Monty production engines/workflows or use the home runner. No bet placement. Cache the existing daily index and signed/verified results where provided; show timestamps, model, data age, stale/expired and unavailable states; fail closed on missing results.

Remote-friendly pages: Today / RMA (V6 official and V7 development clearly identified), Adelaide Theory, Place Only, meetings and races with single race selections, Best Bets, Roughies, Sweet Spot, suggested exotics, Black Book and scorecard. Refresh retrieves existing results; only consider a separately authorized trigger later, with duplicate-capture protection and cost controls. Test with synthetic non-pick fixtures; do not put private or licensed source data in public artifacts. Verify current published Monty result interface before implementation. 

## Owner-requested racing viewing mode and protected feeds

- Add dedicated Sky Racing 1 and Sky Racing 2 buttons to Monty. Use the upper quarter of the screen for a live video preview while the rest of the dashboard remains navigable; retain remote focus and Back behavior, offer fullscreen and a stop/close action. Switching races or browsing Monty results must not restart the stream.
- Protect every distinct configured authorized Sky Racing 1/2 source from automatic duplicate exclusion, including new imports, irrespective of provider or quality. Keep even temporarily unsuccessful feeds selectable, with last known health and optional manual recheck. Do not discover or add unauthorized streams. Show a source chooser for each channel (Source 1, Source 2, etc. with provider/quality/health when known), stable numbering where feasible, and make switching a failed source quick. Never silently remove a source. Respect explicit user pause/restore choices. Test across merge/restart, source additions, rollback, failures, preview playback and remote navigation with synthetic feeds, not actual broadcast streams in public CI.

## Owner-requested mascot animations

Preserve approved original artwork for Blinkie, Scooter and Chilli; add subtle optional blinking, ear/tail movements, breathing and occasional idle reactions, with a static fallback and reduced-motion setting. Pause animations during video or heavy loading where appropriate; test performance, focus and theme compatibility on the sandbox and Android emulator before release.

## Monty brand continuity (owner requirement)

Every Monty Racing screen, including the racing preview, source picker, race lists, selections, scorecard, alerts and slips, must retain the established black, white and gold Monty theme and display the existing approved small Monty/Monty Vision logo. Reuse verified original branding assets; never redraw or replace the logo. Keep text and focus states readable at TV distance, and apply branding consistently across all Blinkie themes without changing their non-Monty pages.

## Portable installation and additional devices (owner requirement)

Deliver a repository-based, guided first-run experience for supported Kodi Omega installations on Android/Android TV and desktop. Installing the Blinkie repository and selecting the main Blinkie installer should install compatible Blinkie components and guide users through required authorized dependencies, native PVR setup, country groups, theme, Monty and optional features, using existing Kodi interfaces. Distinguish clean install from in-place upgrade; detect platform, architecture, Kodi/add-on compatibility, missing components, connectivity and storage before changes; never overwrite other builds or profiles. Provide a resumable setup, sensible defaults, one-click repair/recovery, preview of changes, and export/import of non-secret Blinkie preferences between devices, with explicit handling of backups and existing state. Never embed or migrate provider passwords/tokens, private Monty credentials, device-specific paths or paid subscription access; each device must authenticate through official provider interfaces where required. Only authorized configured sources. Test fresh install and upgrade on isolated desktop and Android emulator, interrupted install/resume, second device, offline/missing dependencies, and rollback. Document supported Kodi versions, architecture limitations and the short install flow; do not claim all devices/providers work without evidence.

## Lab handover — 30 December 2026

- Head `8c5e49fd4489`: build run [52742364849](https://github.com/Spankman/Blinkie-Kodi/actions/runs/52742364849) completed with 121 setup tests OK, but release ZIP validation failed because the strict setup manifest omitted the newly packaged `racing_sources.py`. Runtime lab run 52742365193 was cancelled, not passed.
- This iteration updates the explicit ZIP allowlist and compiles every setup Python module; four packaging regression tests (actual candidate, missing/extra file, malformed racing module) plus four existing racing-source tests passed locally using the fetched head's setup files. Full skin build and native runtime are not verified by that local test.
- Next gate: inspect candidate CI once when complete; if green, continue real PVR activation and rollback with synthetic inputs, then Android emulator. No publish, device install or production interaction.

## Lab handover — 31 December 2026

- Head `35f45a061b3f`: package build [52758844926](https://github.com/Spankman/Blinkie-Kodi/actions/runs/52758844926) succeeded. Runtime [52758844975](https://github.com/Spankman/Blinkie-Kodi/actions/runs/52758844975) built the candidate and Docker image, then was cancelled after about 19 minutes in the synthetic runtime step with no output or evidence files. Root cause and any native PVR acceptance remain unverified.
- This iteration adds a container-start marker, atomic per-phase/check evidence, unbuffered progress, bounded ffmpeg/screenshot calls and a 10-minute container ceiling (12-minute CI step); completion is marked only after cleanup. Three offline reporting regressions passed locally; Python compilation and YAML parsing succeeded. No real Kodi runtime execution locally.
- Next: use the first completed candidate's stage/log evidence to isolate the runtime blocker, then advance PVR activation/rollback and Android. Do not retry the unchanged silent run or claim actual IPTV Merge/device equivalence.

### Runtime bootstrap follow-up — 31 December 2026

- Head `6211d9db62ae`: package build [52769261714](https://github.com/Spankman/Blinkie-Kodi/actions/runs/52769261714) passed. Runtime [52769261466](https://github.com/Spankman/Blinkie-Kodi/actions/runs/52769261466) reached Python, fixture creation and Kodi startup, then failed waiting for RPC (connection refused). Its synthetic log reports missing `resolutions` and `viewstates` and a reset of guisettings to defaults. The 21.2-Omega CDisplaySettings/CViewStateSettings loaders confirm both sections are required. Native PVR checks did not run.
- Repair: emit the required core GUI sections separately from native add-on instance settings; use Omega's valid `general.addonupdates=2` (never auto-update), `addons.updatemode=0` (official only), and remove the obsolete group-sync setting. Add runtime assertion for the update policy. Five offline tests passed (including two new actual fixture/profile preparation regressions); Python compilation passed. Runtime result not yet known.
- Next: inspect new candidate's CI once; if RPC starts, continue through channel import, EPG, playback, activation/rollback, then Android. Other logged audio/font warnings are not yet proven blockers; no changes to approved artwork.

### Loopback RPC follow-up — 31 December 2026

- Head `0a8ad9aaa5e0`: package build [52778832919](https://github.com/Spankman/Blinkie-Kodi/actions/runs/52778832919) passed. Runtime [52778832954](https://github.com/Spankman/Blinkie-Kodi/actions/runs/52778832954) no longer resets GUI settings and logs native JSON-RPC server initialization, but HTTP RPC still refuses the connection. Omega's `CNetworkServices::StartWebserver` requires `IsAvailable()`; Linux only lists interfaces with nonzero MACs, so Docker's loopback-only `--network none` cannot start that HTTP service. Native TCP RPC does not require this interface check and supports localhost binding.
- Switch the lab to native TCP JSON-RPC on 127.0.0.1:9090, enable local-only event/RPC service, disable HTTP server and retain Docker network isolation without any exposed ports or credentials. Handle fragmented UTF-8, announcements, response IDs/errors, size and timeout bounds. Eight offline regressions passed and Python compilation succeeded. Native TCP access and PVR gates still need CI verification.
- Next: check the next candidate once; proceed through 2,171-channel import, native EPG/playback, activation/rollback and Android only as evidenced. No change to the actual add-on, user streams or artwork.
