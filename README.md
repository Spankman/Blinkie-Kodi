# Blinkie Kodi

**Working on this repo? Read [HANDOVER.md](HANDOVER.md) first and add to it when you finish.**

Blinkie Media Centre is an Estuary-derived skin for Kodi 21.2 Omega themed
around Blinkie, Scooter and Chilli, under the Monty Vision badge. It changes
how Kodi looks and includes an optional first-run Live TV setup. Existing
add-ons, libraries and TV configuration are not replaced.

## Quick start: fresh Kodi 21.2 Omega

1. Install official Kodi from your device's app store or https://kodi.tv/download/.
2. In Kodi Settings → File manager → Add source, enter `https://spankman.github.io/Blinkie-Kodi/` and name it Blinkie. Install the `repository.blinkie-0.2.1.zip` from Settings → Add-ons → Install from zip file.
3. Install the SlyGuy Repository from its official source `https://slyguy.uk` in the same way. Kodi must approve third-party repositories; Blinkie does not silently add them.
4. Install from repository → Blinkie Repository → Look and feel → Skin → Blinkie Media Centre, then accept the skin change.
5. Accept the first-run **Blinkie Live TV Setup**. Choose Recommended (Samsung, Australia and NZ), All free sources, or Customize. Select the provider regions you want when prompted. IPTV Merge and its PVR client are configured via their own installer. The live preview is enabled. Optionally install the live-TV-only Back shortcut and restart Kodi.
6. Open TV → Guide or Channels. Check EPG and use the Group selector for countries and sports. Favourites opens Kodi's native favourites; it does not create a separate favourites-only PVR group.

If you already have IPTV Merge or a PVR profile, the wizard will not reconfigure it. Use the individual Blinkie group adapters with existing sources; do not duplicate playlists. If automatic setup is interrupted, open IPTV Merge and finish manually. Kayo requires authorised subscriber access and is not installed automatically. Service availability and guide coverage depend on providers and location; premium channels are not bundled. See [setup details](extras/setup/README.md).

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
The Channels preview is 640×360 (just over twice the previous video area), with programme details below it. The preview identifies the playing channel, not the highlighted one.
Select the preview with a pointer, or press Right from the scrollbar and OK;
the TV options menu also offers Continue in full screen.
For preview-first tuning, use General → Preview-first channel selection and
accept the native Kodi PVR settings change. The setup wizard enables this
for a fresh profile. Manually, set PVR & Live TV → Playback → Switch to
fullscreen to Radio channels (or Never) and Guide → Default select action
to Switch to channel. Movies and episodes are unchanged.
In full-screen live TV, open playback controls and select the calendar icon
for the full guide, or remote-control icon for the full channel list. When
preview is enabled these open the main PVR windows instead of the small
single-channel dialogs. The upgrade enables the preview once; switching it off restores the original background
video and layout. No IPTV Merge or PVR configuration is changed.

## Optional Live TV Back button

If Back already returns to the EPG when you start a channel from the EPG,
no extra change is necessary. For Back to open the full TV Guide directly
even when you started playback elsewhere, use General → Live TV Back shortcut, or manually install the optional
[Live TV keymap](extras/keymaps/blinkie-live-tv-back.xml) in the active Kodi
profile's `special://profile/keymaps/` directory. Restart Kodi. Android Back
maps to Backspace in Kodi; remote Back, browser Back and Escape are also
covered. The mapping applies only to FullscreenLiveTV. Movies, episodes,
Stop, and navigation within the OSD retain their existing mappings.

Kodi loads keymaps from userdata, not the skin ZIP. Back up any existing
custom keymaps, and remove this file and restart to undo. Device remote
acceptance is required; a conflicting user keymap may override this one.

## Channel identity and logos

The EPG includes available channel icons and explicitly identifies the selected
channel above the programme description. The read-only Blinkie service derives
its country/source line from Kodi channel-group membership. It never changes
channel names, channel IDs or existing EPG data. When several channels share a
name with conflicting membership, the origin line is omitted rather than guessed.
After installing the 0.4.0 adapters, run IPTV Merge again to create the new
Source: Samsung TV Plus / IPTV AU / IPTV NZ / Kayo Sports groups. Providers using
other sources are not automatically identified. Existing logos are reused.

## Country channel groups

In TV Channels or TV Guide, open the left Options menu and select **Manage
channel groups**. Make a new group (e.g. Australia or New Zealand), select
channels to add, and confirm OK. Use the existing **Group** selector to view
the chosen country in either screen. All channels remains available.

The native group manager is useful for manual changes. Blinkie's companion
adapters now also create automatic country and Horse Racing/AFL groups from
provider metadata while preserving existing playback URLs. The skin alone
cannot classify every provider's channels.
IPTV Merge's own channel overrides can also maintain group membership across
merges. Check custom group persistence after the next automatic merge.

## Install the test ZIP

1. Back up Kodi userdata. Leave Estuary installed so you can switch back.
2. **Settings → Add-ons → Install from zip file** and pick
   `skin.blinkie-0.4.4.zip` (install `script.blinkie.setup-0.1.1.zip` first if testing outside the repository). Allow Unknown sources if Kodi asks.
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
Repository 0.2.1 is unchanged, so existing installs see 0.4.4 as an update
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


### Expanding an existing Live TV installation (0.4.6)

Open **Skin settings > General > Add more TV providers**. Choose **Add all free
TV providers automatically** to install the curated free apps through Kodi
and register those exporting both a playlist and EPG. The wizard reads IPTV
Merge's source registry read-only, skips existing (even disabled or incomplete)
registrations including known native/adapter aliases, and waits for each native
merge before requesting the next. An unconfirmed merge stops the queue safely.
It reports installed apps without guide integration, errors and skipped sources.
Provider country settings and existing groups/favourites are not overwritten.
No promise of unique channels across different providers or complete guide data.

**Set up everything** combines the free guide setup and installation of the subscription apps without login. **Subscription services** is a separate menu for optional apps such as Kayo,
Stan, Paramount+, Disney+, Max and Sky Sport Now. Install/open an individual
app or request all listed subscription app installations without signing in.
No subscriptions are purchased or registered automatically. Sign in through the
provider itself; then explicitly choose Add to TV Guide if the app supports
both exports. Kayo uses Blinkie's grouped adapter. Other compatible providers
retain their native groups; on-demand apps are available in the subscription
menu, not as fabricated TV channels. Free accounts, geographic restrictions,
Kodi dependency errors and provider availability may still apply. No extra
repositories are installed. Existing PVR setup is preserved, though IPTV Merge
may refresh its own PVR Simple instance.

### Channel Health (0.4.7)

Open **TV Guide / TV Channels > side menu > Channel Health**, or **Skin
settings > General > Channel Health**. The local health lists are separate
from Kodi's native PVR channel groups: Working (observed or manually confirmed),
Unavailable (explicit user mark), Recheck due, Untested, Horse Racing, and Find
any channel. Normal live TV viewing is passively observed only on Blinkie;
advancing live-video playback for at least 10 seconds records evidence, not
a guarantee of picture quality or a provider's future availability. A user
can manually test one selected channel and confirm the picture, or mark an
already-tried channel unavailable. No bulk tuning, automatic stream probes,
provider credential storage, native group edits, or channel deletion; country
groups and favourites are not edited. Results use client ID,
channel unique ID and name, never just name. Failure marks become due for
recheck after 24 hours, positive marks after seven days. A recheck is a
user-initiated playback test, not background channel scanning. Horse Racing
uses the existing native group and conservative channel-name matching, ranking
recently working channels first and Racing.com prominently when present.
The addon cannot repair provider-side outages, georestrictions or missing
subscriptions, nor does it claim every listed channel will play.

Confirmed failures can optionally be paused from the merged playlist, using
IPTV Merge 0.30.20's own Hide Channel action. Confirm the precise source
entry; ambiguous duplicate names in the same source are refused. The native
visibility override is checked before and after the operation, and the source
database is read-only. No automatic merge or re-test is started; the next
normal merge removes the paused channel, and **Paused channels / restore**
allows manual re-inclusion. **Exclude unused guide entries** enables IPTV
Merge's native orphan EPG removal after confirmation while playback is stopped.
This reduces the merged output, not the upstream providers' playlist/EPG
downloads; shared EPG IDs remain if used by another visible channel. Other
IPTV Merge versions or remote Merge are not modified. The feature does not
automatically classify failed streams or diagnose Android crashes.

**0.4.8 correction:** IPTV Merge 0.30.20 with SlyGuy Common 0.87.13
uses SlyGuy's own JSON settings database rather than Kodi's typed add-on
settings API. The guide pruning shortcut now reads that database read-only,
uses the native SlyGuy setting selection route only when the option is off,
and verifies the resulting value. The native loopback HTTP adapter is allowed;
external HTTP Merge URLs remain unsupported. With other versions, use
IPTV Merge > Settings > Add-on > Remove EPG entries without matching playlist tvg-id.

### 0.4.9 — Duplicate channels / backups (development)

Open TV Channels or TV Guide → Channel Health → Duplicate channels / backups.
Blinkie scans only enabled Plex Live and Samsung TV Plus (including Blinkie
Country Groups) using the local IPTV Merge 0.30.20 database and its existing
XMLTV guide; no streams are probed and no provider is contacted. Names alone
are advisory. A matching schedule requires at least four contiguous future
programmes, three distinct programme identities, at least three hours, and
exact UTC times, titles, episode/subtitle data across the next 24 hours.
Matching schedules are evidence of likely simulcasts, not proof of identical
video content. Time-shifted, missing or ambiguous feeds remain separate.

The optional safe exclusion action proposes at most ten backups per batch,
ranks recent confirmed/observed playback before untested or failed streams,
then prefers Australia when source groups identify it. Requires an unambiguous
Kodi name + explicit channel-number match, matching schedule, and identical
or covered playlist and Kodi group memberships. Customised entries, favourite
groups, and individually identified Kodi favourites are protected (unresolved
PVR favourites block exclusion). Native IPTV Merge visibility toggles are journalled in the
existing Paused channels / restore list before each change. Only explicit
batch confirmation permits changes; no immediate merge or background sweep.
Stop playback first. Restore a backup individually and merge normally.
No direct writes to IPTV Merge or PVR databases, no group/favourite migration,
no automatic failover, and no claim that all matching names can be removed.
Newly selected regions must be merged before scanning; unnumbered or
ambiguously mapped entries are review-only. Actual Android device validation
is required. This reduces visible output only; upstream refresh still runs.

### 0.5.0 — Stable Kodi identity matching

The previous duplicate scan relied on database channel numbers, which can
differ from Kodi numbers when IPTV Merge generates them. The final local
playlist is now read to confirm the exact name and plugin URI, then
matched against the IPTV Simple Omega stable channel ID (verified against
upstream Channels.cpp GenerateChannelId, Omega). Both possible platform
char signedness variants are checked; duplicate source entries, hash
collisions, mismatched names, multiple IPTV Simple instances and other
client versions fail closed. Source URLs are never displayed. The menu
shows the number of mapped matching-schedule entries. Other pruning
protections and batch limits remain unchanged. Device verification pending.

### 0.5.1 — Duplicate scanner Kodi Omega compatibility

Correct the client lookup to call PVR.GetClients without unsupported
properties parameters. Kodi returns addonid and clientid in the result.
A strict regression test reproduces the previous Invalid params failure.
Stable-identity matching, favourite protection, existing pause records,
regional feeds and reversible exclusions are unchanged. Android validation
is still required.

### 0.5.2 — Multiple IPTV Simple instances

Identify IPTV Merge's Kodi client by the instance ID reported in Kodi 21.2
GetClients and its read-only instance settings. Require exactly one match
to the current IPTV Merge local playlist or its configured loopback HTTP
playlist. Do not disable or reset any client. If provenance is missing or
ambiguous, schedules and names remain reviewable but exclusions stay disabled.
No provider requests, settings writes or channel changes are made by the scan.


### 0.5.3 — Targeted Kodi favourite protection

Recognise Kodi Omega native channel favourite paths using the add-on ID,
instance ID and channel UID, not the channel name, channel number or group
ID. Legacy paths protect matching UIDs across instances of the same add-on.
Ordinary non-PVR favourites no longer prevent unrelated exclusions.
Unresolved or ambiguous PVR favourites still block changes rather than risk
hiding a favourite. Favourite groups, schedule matching, confirmation,
reversible pauses and the ten-item batch cap are unchanged. Android testing
is required.


### 0.5.4 — Guided duplicate review and playback checks

The duplicate menu offers an explicit automatic playback test of up to eight
mapped matching-schedule candidates, one at a time, for up to 25 seconds each.
It records advancing live video using the existing health observer policy,
never automatically labels failures or hides channels, and stops on timeout
or cancellation to avoid overlapping playback requests. Advancing video is
not proof of correct programme content. The manual keeper review explains
each excluded or protected copy, including missing playlist or Kodi groups,
and proposes only backups that meet every original safety rule. The default
keeper maximises safe exclusions, with existing health and Australian
preference as tie-breakers. Confirmation, re-scan, exact identity, the ten-item
batch cap, favourites and reversible pauses are retained. Name-only matches
remain read-only. Real Android playback testing is required.


### 0.5.5 — Fast adaptive playback test

Kodi Omega's AV-start/terminal callbacks and live stream metadata replace
the timeshift clock requirement. A stable three-second non-buffering video
signal is recorded as observed playback; audio or ambiguous AV evidence
is reported but does not qualify a TV keeper. Fast batch tests allow ten
seconds for loading; an individual recheck allows fifteen seconds. A verified
stop and idle player are required before moving to the next stream, or a
terminal callback and idle player. An unresolved pending asynchronous tune
stops the batch rather than risking overlapping playback. Separate attempted,
video, audio, error, timeout and untested counts; recent attempts are skipped
for 15 minutes in automatic batches, but manual retry is available. No
automatic failure labels, hiding, or group/favourite changes. Device testing
is required.

### 0.5.6 — HD first, first working copy

Automatic matching-schedule tests prefer explicit HD/720p labels, then FHD/1080p,
then SD, then unlabelled copies. Labels are not measured resolution. Stop testing
a group as soon as a copy has fresh confirmed video; move to the next group.
Late callbacks from earlier tunes cannot interrupt an exact active channel.
An unresolved tune still stops the batch safely. The compact summary separates
untested and skipped candidates. Exclusions remain explicit, reversible, and
require matching programme schedules, exact identities, group coverage and
favourite/customisation protection. A lower-priority copy cannot hide a
higher-priority label.

### 0.5.7 — Cross-provider duplicate exclusions

The working copy may replace a matching-schedule backup from another provider
even if the keeper lacks the backup's own recognised provider browsing group.
Only exact Plex Live and Samsung TV Plus labels tied to their supported source
IDs qualify; all other playlist and Kodi groups still require coverage.
A Kodi provider-group exception requires a corresponding playlist label.
Unknown groups, country/genre groups, native favourites, customised rows,
different schedules and preferred quality labels retain their protection.
The confirmation explicitly notes provider browsing impact; backups are
journalled and reversible. The same checks run again after confirmation.

### 0.5.8 — Remote-friendly Channel Health navigation

Find, status lists, Horse Racing, duplicates, paused channels, guide cleanup
and Run IPTV Merge now are arranged in a logical order. Back from channel
actions returns to the originating list; duplicate source details return to
copies, then matching groups, then Duplicate Channels, then Channel Health.
Manual keeper review and hiding are separate choices. A confirmed pause,
restore or guide cleanup offers Merge now / Merge later. Merge now invokes
IPTV Merge 0.30.20's native Run Merge route once, after local-version, idle
and playback checks; Blinkie exits its menus for the native operation.
Selecting Merge later does not launch or schedule a merge. Existing duplicate
evidence, protection rules and reversible journals remain unchanged.

### 0.5.9 — Large programme guide scanning

Stream XMLTV (including gzip) without retaining the guide tree. Allow up to
240 seconds, 768 MiB decompressed data and 300,000 unique candidate programme
entries; fail closed on bounds, cancellation, malformed or changed guides.
Show file progress and processed decompressed MiB. Cache repeated timestamps
and throttle Kodi dialog calls. Reuse one in-memory scan for up to ten
minutes only with an identical guide file identity and a subset of the same
candidate EPG IDs. Re-filter and validate the exact current 24-hour window on
reuse; changed files, expanded candidates or expired windows trigger a full
scan. Playlist identity, source rows, channel health, favourites and group
protections are rechecked independently; nothing is hidden automatically.

### 0.6.0 — Resumable channel cleanup (owner-test)
- Channel Health starts with Automatic Channel Cleanup: up to 100 sequential channel checks per run, matching-schedule duplicates first, then independent channels. Duplicate-only batch limit is 50. Recent combined results are skipped for 24 hours; working evidence keeps its existing expiry. Cancel and resume without losing completed checks.
- Allow transient stops the entire loading window to recover; wait for consecutive idle samples before another tune, and retry an interrupted, safely stopped tune once. Pending/unidentified playback still stops the batch.
- Review possible unavailable channels (including audio-only/timeout/interruption), with explicit confirmation before marking or pausing; a playback test does not prove a channel is dead. Review safe duplicate exclusions in groups of up to 50, retain HD/FHD/SD preference, exact source identity, regional/custom/favourite protection and journalled restoration. Merge only on request after reviewing.
- Actual Android playback reliability requires owner testing; no background stream probes or permanent deletions.

### 0.7.0 — Smart Blinkie, stage 1 (report-only owner-test)
- Channel Health → Smart Blinkie / channel intelligence → Build / review smart lineup uses exact existing IPTV Merge/PVR identity matching and current matching programme schedules. It proposes a working keeper and transfers known country groups in the proposed lineup (e.g. Australia + NZ + UK); protects favourites, custom and unknown groups. No channel is hidden, no membership is changed, and no streams are opened.
- The local SQLite smart keeper table remembers exact source fingerprints and preferred working copies across runs and merges. The existing health, duplicate tests and paused tables are untouched. A missing, stale or conflicting keeper requires review. Fresh matching programme evidence is still required for new copies; shared labels alone never establish an equivalent feed. A preferred working copy is not silently displaced by a newly added variant.
- Playback Diagnostics reads only bounded local Kodi log windows and reports fixed error-category counts, with no raw log lines, URLs, headers or passwords in the report. Existing saved test outcomes remain available. Future interrupted or failed batch tests record a local log-window summary; timestamps are correlation, not proof of a cause. Current older logs can be reviewed in aggregate.
- The GitHub-hosted catalogue audit workflow refreshes public Samsung/Plex catalogue metadata daily (04:23 Brisbane) and generates an advisory JSON artifact for AU, CA, NZ, GB, US. It compares exact normalized names/quality and programme starts/titles; no video traffic, user data, stream URLs, playlists, publishing or home runner. Only candidates are reported, not verified or removed channels.
- Stage 2 (not enabled) will reconcile country memberships before exclusions, integrate approved pre-merge output filtering, add incremental authorized endpoint health probes and idle scheduling/failover. This release does not yet automatically hide new duplicates or change the live playlist. Validate Smart Blinkie report against the actual Android installation first.

### 0.7.1 — Smart Blinkie approved Samsung export rules (owner-test)
- Update Blinkie Skin 0.7.1, Blinkie Live TV Setup 0.1.19 and Blinkie Country Groups 0.4.2. Use Channel Health → Smart Blinkie → Apply safe Samsung duplicate rules. The preview remains report-only; only the explicit Apply command saves rules and offers the native Merge action.
- Scope: exact matched Samsung entries from the same Blinkie Country Groups playlist. No direct write to IPTV Merge, provider or Kodi PVR databases. On each adapter export, require exact stream digests, original group memberships, current matching provider schedule, recent local working keeper evidence, supported merge configuration, no native override and protected Kodi memberships. Atomically union groups and omit only approved backups. Stale or changed evidence keeps original copies. No playback is opened.
- Restore smart backups removes the local rule and offers Merge. Rules live in the existing local health database; previous tests and native pause records are preserved. This is separate from the native Paused channels menu.
- Remaining limitations: no claim of actual content equivalence from schedule data, no automatic cross-provider suppression, no automatic approval of previously unseen channels; a subsequent Apply scan can extend a remembered keeper's rule with newly verified copies. No background stream probing. The applied count can be smaller than the report, and must be verified on the Android device after merging.

### 0.7.2 — Incremental Samsung rules and safe Plex cleanup (owner-test)
- Update Skin 0.7.2, Live TV Setup 0.1.20, Country Groups 0.4.3. Explicit 0.7.1 rules remain intact. Smart Blinkie → Automatic new Samsung copies defaults OFF. Enable it and run one normal merge to establish a baseline. Later exports may omit genuinely unseen exact Samsung copies of already-approved, recently working keepers, with matching current provider schedules and equivalent known groups. Never hide pre-existing, changed, favourite, overridden, restored, or ambiguous IDs. Disable mode to restore automatic copies; restoring a keeper clears its auto links but remembers seen IDs. No provider/PVR database writes.
- Apply safe Plex / cross-provider backups reuses the existing verified native pause path only when all non-provider groups are already covered. Protected, distinct country groups, higher-priority quality and unmapped copies stay visible; no Plex adapter migration. Native pauses remain manually reversible from Paused channels. No automatic cross-provider group transfer.
- Last Samsung consolidation result reports the actual adapter export count, not the final PVR count. Background health summary periodically records existing playback evidence when Kodi has been idle for two minutes, no playback or merge running. Does not open streams or certify unattended channel playback/death. Kodi's native player cannot test arbitrary plugin streams invisibly; a separate unattended-playback workflow is not enabled.


### 0.7.3 — Optional Smart Plex / Samsung lineup (owner-test)

- Skin 0.7.3; Live TV Setup 0.1.21. Country Groups stays 0.4.3 and existing Samsung rules, native pauses, preferences and health records are preserved.
- Separate local final-playlist overlay, **not** a third-party add-on patch: Smart Blinkie > Smart Plex / Samsung lineup (new) > Prepare smart playlist. This writes an unchanged copy of the local IPTV Merge playlist into Blinkie's own profile. It does not change the PVR settings.
- In the **existing single IPTV Simple 21.x instance**, manually select local M3U path `special://profile/addon_data/script.blinkie.setup/smart-lineup.m3u8`. Keep the existing instance and EPG configuration (the original M3U's x-tvg-url is preserved). Do not add a second PVR instance. Original path: `special://profile/addon_data/plugin.program.iptv.merge/playlist.m3u8`. Only standard local IPTV Merge 0.30.20 output is supported. HTTP/custom output paths are deliberately not supported. If the file picker cannot access the path, stop rather than resetting TV configuration.
- Review and apply Plex / Samsung consolidation: requires a recently working preferred keeper and exact current distinct EPG IDs with matching, continuous programme schedules, source/stream identity, current Kodi protections, and known transferable country/genre/provider groups. No name-only exclusions. The final M3U preserves original playback URLs, channel names/numbers, KODIPROP directives and EPG references. Both provider directions and Plex/Plex are supported; current Samsung adapter rule members cannot be hidden by the overlay. Unknown/custom Kodi groups, manual source overrides, favourites, locked/hidden/ambiguous copies and unmatched schedules remain visible. Schedule matching is not proof of identical actual programme content.
- Automatic new matching copies is separate and defaults OFF. After applying reviewed rules, opt in to add genuinely new-to-the-register copies of those exact keepers when they are visible and mapped in Kodi and their current guide and group evidence matches. Previously encountered/explicitly restored entries are not automatically approved again. Service checks on idle intervals with no stream opening and no provider/PVR database writes. It may take the IPTV Simple refresh interval plus an idle check before newly merged channels can be mapped and consolidated. If the device is off, Kodi is stopped, the service is not running, a merge is ongoing, or the owner is actively watching, the overlay may lag the original. If current evidence fails after a successful original read, the service restores the complete original or restores affected copies. No claim of unattended active playback testing.
- Restore a keeper's backups, or Restore all original copies / disable consolidation; original provider data is untouched. To discontinue overlay entirely, change only the local M3U path back to the original path. IPTV Merge Setup (not ordinary Run Merge) may reset the IPTV Simple path; verify the path if adding providers invokes Setup. No clear-data/reset or reinstallation is needed.
- The overlay is a private local M3U and may contain the same sensitive playback URLs as the original; never upload or log it. Live Android PVR path selection and reload are **not yet owner-tested**. Keep 0.7.2 rollback available.


### 0.7.4 — Localhost HTTP IPTV Merge compatibility (owner-test)

- Skin 0.7.4, Live TV Setup 0.1.22. Country Groups remains 0.4.3. Existing health evidence, rules, settings and original Merge output are retained.
- Accepts the configured exact loopback HTTP IPTV Merge 0.30.20 endpoint (e.g. `http://127.0.0.1:8097/playlist.m3u8`) as the original source as well as the original local-file mode. Custom output directories and other hosts remain unsupported. The explicit default profile directory is accepted.
- Prepare an unchanged local overlay first, then manually change the existing IPTV Simple instance's Location to Local path and select the prepared M3U. Keep EPG, refresh settings and instance unchanged. The popup now shows the correct original source type and URL for rollback.
- The background refresh requests only Merge's normal loopback playlist endpoint (no proxies, redirects, forced merge or playback probes). This retains Merge's own automatic update decision in HTTP mode. A bounded response must match the local original and the guide must have been published after that playlist; if not, the existing overlay is left unchanged until a later retry. The native HTTP service must remain enabled. Normal automatic refresh is idle-dependent; the overlay can lag during viewing or when Kodi is off. IPTV Merge Setup can reset the PVR source; verify it if using that feature.
- Android integration remains owner-test only; do not change the original Kodi configuration until the prepare popup succeeds. If switching does not work, restore the original remote URL and location type shown in the popup.


### 0.8.0 development candidate — Monty Racing and Smart Tipping Slip styling

- Monty Racing on Home opens a two-column, ten-section remote-navigation dashboard. White paper cards (#FFFFFF), metallic gold (#A8862C), black (#101010), secondary grey (#6B6B6B) and grey rules (#D9D9D9) match the actual Smart Tipping Slip. The two-column Home layout keeps the approved dog master visible in a dedicated right showcase, retaining category focus artwork and fades. Native browsing panels, settings, and guide receive the same paper treatment; playback overlays and genre markers are retained. Full runtime visual acceptance remains required.
- The dashboard only reads the existing private Monty archive at its approved operational branch. No selections are generated, no provider is queried, and no workflows are dispatched. Published daily board text is SHA-256 checked against the daily index. Single race shows published model assessments and their original price validity. Date is Brisbane; missing or inaccessible results are explicit, never substituted. The existing Monty code/data is untouched.
- Initial private access uses an owner-provisioned fine-grained GitHub token restricted to **Contents: read** in the private result archive, entered directly on the Kodi device (masked). The token is held only for the open dashboard session, not saved or logged. Never put a token into a repository, chat or ZIP. No background refresh, persistent sign-in or a data-proxy service is included yet. Selecting each tile retrieves the current day's published data.
- Results require the private archive to be populated. The scorecard supports current day, previous day and cumulative published reports (daily results are unavailable before settlement); the Black Book shows active records. Place/exotics retain each published run separately, not a new recommendation. The Android runtime and full Kodi visual acceptance are required before publication.

#### Monty multiscreen follow-up (development)
- All ten categories use a single Monty dashboard with a 960×540 in-window native PVR preview and a scrollable report pane alongside it. Official Monty Vision artwork is packaged unchanged and displayed on the dashboard/report views. Sky Racing 1/2 buttons offer existing configured, unlocked TV sources only, with stable source numbers and local health labels. No new streams or subscriptions are installed. Preview-first PVR settings may be required on the device.
- Scooter, Blinkie and Chilli each have a small independently bobbing portrait cropped from the original cartoon master. Reduce cartoon motion in Skin Settings turns it off. The illustration and photo master stay unchanged; this is individual portrait motion, not articulated character animation.
- Live provider availability, Android hardware playback and result-pane navigation remain acceptance checks. The Linux lab uses only synthetic TV fixtures, never private archive credentials.

### One-step TV lineup preparation

On upgrade, accept the Prepare TV lineup prompt from Home, or select it in Skin Settings. The scan is resumable and tests due visible streams sequentially. It can take hours on a large lineup. Exact supported duplicate backups and repeat playback failures may be reversibly paused; favourites, racing, custom groups and uncertain or unsupported sources remain protected. A later run may be necessary to verify failures at least 15 minutes apart. Actual streaming access depends on the device, region and provider; the isolated Linux Kodi lab uses synthetic channels, not live provider accounts.
