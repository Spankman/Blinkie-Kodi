## 2 January 2027: First-test channel cleanup and header logo (ChatGPT)

- Candidate setup 0.1.43, skin stays 0.9.6. Ferg instructed removal on the first completed playback failure. Ferg approved release; publication pending. Claude's #59 / setup 0.1.42 was published while testing. Reconciled without losing its ticker feeds or handover; retain 0.1.42 rollback. No private Monty data, home runner or changes to Monty selection logic.
- Exact supported sources with one safely completed failed, settled timeout, audio-only or no usable video test qualify. Late-opening, interrupted, pending or cancelled tests do not qualify. Allow the full loading window for audio/AV-only. Existing favourite/racing/custom group protection and reversible pause journal retained.
- Preservation: existing tested working evidence, prior exact-source failures and matching safe saved checkpoints are reused. Legacy attempts without exact safe evidence need one targeted new test; old audio/AV-only results are rechecked because they previously stopped early. Apply saved cleanup now runs without tuning. The Lineup status / verify merge entry reports actual eligible PVR counts and remaining expected exclusions; does not claim async merge completion.
- Large official logo next to Monty title in every style, retaining ticker logo, optical alignment and unchanged video geometry.
- Initial GitHub packaging caught an obsolete layout assertion expecting the old right-side logo to displace the clock. Updated the assertion to check both clock positions and actual non-overlap with the new header logo. Local 90 focused tests passed (health, duplicates, header XML). Standalone GitHub package and native CI passed (53266971371 and 53266971397). Combined 0.1.42 + 0.1.43 CI pending. No actual Android device or live provider testing. Existing 0.1.41 is retained as rollback; if #59 publishes first also retain 0.1.42.


## 2 January 2027: 0.9.6 approved for publication (ChatGPT)

- Ferg explicitly approved publication of skin 0.9.6 / setup 0.1.41 after reviewing the final native Trackside screenshots. Candidate source `25aae636` passed [package validation](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53255057677) and [Kodi 21.2 native lab](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53255057643), 143/143 native assertions. Tests use synthetic PVR and archive fixtures, not live Android hardware/providers.
- Trackside now uses bright broadcast-white, saturated green, its own two-tone raised tiles, dark green lower shading and ticker/live badge accents. Classic and the other four-choice selector architecture remain; Classic restores the prior individual palette, and reset remains separate. Original approved pet art, movements and Monty logo retained. Adelaide Theory / Suggested Exotics fit correctly, Monty subtitle is “Smart Tipping Slip | Monty Selections”, and title / clock optical centres align (0.5 px in the native reference).
- No changes to Monty selections, permissions, data charges, Sky source or channel data. Keep 0.9.5 / 0.1.40 rollback ZIPs. Publish through existing versioned repository and verify anonymous download bytes and metadata. Android owner-device checks remain open.

## 2 January 2027: ASX and entertainment on the ticker (Claude)

- **Version:** setup add-on 0.1.42, built on ChatGPT's 0.9.6 / 0.1.41. The skin stays 0.9.6. 0.1.41 stays as a rollback ZIP.
- **ASX:** ASX 200, All Ords, BHP, CBA, the Aussie dollar and gold from Yahoo's free, unofficial price feed (ASX about 20 minutes late), then two market stories from The Australian. Change `MARKET` in `news_ticker.py` to add or drop a share.
- **Entertainment:** GB News, Fox News and News.com.au, two each. Ferg wants the bikini and swearing headlines left in, so do not filter them.
- Both were asked for by Ferg. If a feed stops, its part just disappears. Only the ticker's feeds changed; styles and layout are untouched.

## 2 January 2027: Selectable appearance styles (ChatGPT)

- Candidate skin 0.9.6 / setup 0.1.41, branch `feature/blinkie-selectable-styles-096`. Not merged or published. Builds on Claude's 0.9.5 / 0.1.40 including the latest ticker, race screen and channel behavior.
- Ferg approved exploring four full styles alongside Classic: Signature Club, Coastal Luxe, Grandstand, Trackside Live (green broadcast-inspired, distinct from Sky Racing's proprietary graphics). All use existing approved dogs, animation artwork and Monty Vision logo. Classic remains the default and remembers the user's prior light palette. Existing ten backgrounds remain available; preview, cancel, apply and factory reset are preserved.
- First implementation uses coordinated palette, generated style-specific panel shapes, a dedicated Home art panel and Coastal mirrored layout, plus themed Monty ticker background. Monty's existing native layout, video size, controls, semantic slip colours, source data and confidence rules are unchanged. Mockups are design targets, not pixel-exact runtime screenshots. Further layout polish remains subject to native screenshots and owner review.
- Local: 8 appearance tests (including 50 style/palette combinations), Python compilation and generated Home XML (20 unique buttons) passed. Added native lab checks for all style choices, Home/Monty inheritance and Classic reset. GitHub package/native tests pending, Android not tested. No extra Monty permissions, fees, protected media, home runner or channel data changes.
- Files: setup appearance.py, Appearance.xml, test_appearance.py, monty.py (ticker colour only), MontyDashboard.xml, setup manifest, tools/skin.py, validate.py, kodi_lab.py, build.py, build workflow and README. Preserve 0.9.5 / 0.1.40 rollback ZIPs. Check evolving main before merging; do not publish without Ferg's yes.

## 2 January 2027: ticker lines scroll in behind each other, world news (Claude)

- **Version:** setup add-on 0.1.40. The skin stays 0.9.5. 0.1.39 stays as a rollback ZIP.
- Ferg saw the old feed come back for a few seconds, then the next one pop up. Kodi repeats a label the moment it ends, and the change was timed by estimate. He wants every feed to scroll in after the last.
- **Now:** two `fadelabel` controls (390, 391) lie on top of each other and take turns. Each line starts with blanks wider than the bar, so its text enters at the right, and it starts as the end of the other line comes onto the screen. A blank second label stops Kodi repeating, and `Control.GetLabel` turning blank tells us a line has really finished. The box's true speed is measured from that after the first line, because `<scrollspeed>` is only a guide: Kodi scrolls by real screen pixels (720p runs half as fast again as 1080p), and faster still when it draws more often than its clock ticks (325 a second in the Kodi lab). The clock stops while the video is enlarged, because Kodi stops scrolling then.
- `BAR` in `news_ticker.py` must match the width of both controls.
- **World headlines** added, from the outlets Ferg chose: GB News and Fox News.
- **Clock** added in the top right corner of the Monty screen (the box's own time). With the ticker off it moves left of the logo.
- **The Guardian is gone**, at his request. Australian headlines now come from The Australian and SBS, with a new Queensland section from the Courier Mail (both mastheads through Google News). 2GB, 4BC and Sky News Australia have no feed that answers.

## 2 January 2027: livelier news ticker (Claude)

- **Version:** goes out with skin 0.9.5, setup add-on 0.1.39 (below).
- **Ferg asked for:** Yeppoon weather, weather warnings, breaking and Australian news, Yeppoon and Mount Isa news, and sport with live scores. **Scores he wants: cricket, NRL, AFL, big rugby union games and internationals, boxing. Nothing else.** No soccer, basketball or tennis.
- **How it works now:** short strips one after another, each with a coloured tag, instead of one 12-minute line. The next strip is built while the current one scrolls. The change is timed from the text's width, so `SPEED` in `news_ticker.py` must match `<scrollspeed>` in `MontyDashboard.xml` (90), and a font change means new `WIDTHS`.
- **Feeds (no keys, no cost):** ABC, SBS, Guardian, The North West Star, Google News search (Yeppoon, Mount Isa, boxing results), Bureau of Meteorology Queensland warnings (personal use), Open-Meteo, and ESPN scores. ESPN's feed is unofficial and can stop; its sections then just disappear. There is no free live boxing score feed, so boxing is **results only**, picked out of news headlines. Scores also include last night's results.
- 4LM was asked for, but its website publishes no written news to read.
- **Also:** the one-race screen now moves on **60 seconds** after the official jump, not 30, because his Sky Racing 1 picture runs about 30 seconds late.
- A dead warnings feed says so. It never reads as "no warnings".
- **Tested:** setup tests with made-up feeds, and one full round against the real feeds on a GitHub computer. Not tested on a real Android box.

## 2 January 2027: every box matches the race boxes (Claude)

- **Version:** skin 0.9.5, setup add-on 0.1.39. 0.9.4 / 0.1.38 stays as a rollback.
- Ferg did not like the thicker outlines in 0.9.4. He uses a colour theme, where the race boxes were one theme picture but every other box was two stacked shapes with an uneven gap. That gap was the outline that looked broken.
- Every box on the Monty screen now uses the same theme picture as the race boxes (`AppearanceCard`, `AppearanceCardFocus`). The standard grey outlines are back to what they were. **Do not stack `appearance-shape.png` for outlines on this screen again.**
- The bottom row stays lined up.

## 2 January 2027: bottom row lined up, thicker outlines (Claude)

- **Version:** skin 0.9.4, setup add-on 0.1.38. 0.9.3 / 0.1.37 stays as a rollback.
- Ferg checked 0.9.3 on his box and can read it. He asked for the bottom buttons to line up and the box outlines to be a little thicker, because they were breaking up.
- All seven bottom buttons now share one top and height, level with the bottom of the menu tiles. Monty's outlines are about twice as thick, in the standard and custom colours. Home is unchanged.
- **Files:** `MontyDashboard.xml`, `tools/artwork.py`, `tools/build.py`, `build.yml`, setup `addon.xml`, `test_race_screen.py`.

## 2 January 2027: race screen moves on by itself (Claude)

- **Version:** skin 0.9.3, setup add-on 0.1.37. Published 2 January 2027 (12:42 AEST), downloads verified: [run](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53237161324). Built on ChatGPT's 0.9.2 / 0.1.36 (#53), which stays available as a rollback. Publish only after 0.9.2 is live, because the build fetches it.
- **Ferg asked for:** the Next Race screen to move on 30 seconds after the official jump time without pressing the button (the button stays); the title as "Gawler Race 1" with the jump time beside it; and slip picks to win their card and carry a star.
- **What changed:** the existing 5-second watcher also looks after the race screen. Thirty seconds after the scheduled jump it loads the next race. Before that it re-reads the open race once a minute, so new picks appear without leaving the screen. Focus never moves, the remote always wins, and a failed read leaves the screen alone. It also works behind enlarged video.
- **Stars:** a card whose pick is on one of his slips gets that slip's star at the top right: **maroon** main slip, **blue** Place Only, **green** Adelaide Theory. On two slips, two stars (`MontyStar00` and so on hold the colour; picture `monty-star.png`). He asked for stars, not words.
- **Slip picks win:** the main slip's tagged roughie, then a pick that is only on the private slip, now beat a roughie named just for that race. A Place Only pick never takes a card. Before his first RMA of the day there are no maroon stars.
- **Bigger picture:** the live picture on the Monty screen is 1200 x 675, up 25% from 960 x 540. The left panel went from about 875 to 642 wide, with smaller text, and the four video buttons now sit in one row, so left and right moves between them. In the slip tables the meeting sits above the horse. Every page was measured with Kodi's own font on real slips: nothing is cut off, and a few long notes scroll.
- **Files:** `monty.py`, `test_monty.py`, new `test_race_screen.py`, `MontyDashboard.xml`, `tools/artwork.py`, `tools/validate.py`, `tools/kodi_lab.py`, setup `addon.xml`.
- **Tested:** all setup tests, and read-only against the real 2 January card. Not tested on a real Android box.

## 2 January 2027: Continuous Monty ticker and confidence fix (ChatGPT)

- 0.9.2 / setup 0.1.36 published with Ferg's approval. Published and byte-verified 2 January 2027 (12:10 AEST): [publication run](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53233850082). Candidate [package](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53232796704) and [native Kodi lab](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53232796708) passed, including 187 setup tests and the unchanged-feed repeat test. Live skin 0.9.2 / setup 0.1.36 and rollback 0.9.1 / 0.1.35 ZIPs verified. Actual Android box and live feed availability remain owner-device checks. Ferg reported ticker stopping, requested Public Monty Selections heading and missing arrows.
- Kodi Omega source confirms ordinary label has a two-cycle cap; use native fade label with two repeating entries, retaining feed refresh at ten minutes and production speed 55 px/s. Native lab accelerates only the extracted test copy to 220 px/s and checks unchanged text still moves after 100 seconds.
- Prefer published confidence arrow; enrich only from same assessment, exact horse/number and quote, never cross-engine or cross-run. Saved picks from #52 retain low arrow. Unknown confidence is explicitly identified on single-race cards. No selection creation or new credentials/costs.
- Base is #52 (0.1.35), live deployment run 53231516275 verified. Prior skin 0.9.1/setup 0.1.35 preserved on next deployment via ZIP/manifest validation (previous hashes not available).
- Local tests: 32 Monty and 8 ticker synthetic tests passed. GitHub package and native runtime passed before merging/publishing; do not claim Android testing. No home runner, full-screen playback or channel database change.

## 2 January 2027: every one-race card is filled (Claude)

- **Version:** setup add-on 0.1.35. The skin stays 0.9.1. **Not published until Ferg says yes.**
- **Why:** my 1 January change (#47) took out Blinkie's own fill-ins, so a race that was not on Monty's slip showed "No Monty Sweet Spot" and "No Monty exotic". Ferg wants those cards always filled, and does **not** want them marked as fill-ins. They always show the low confidence arrow (↓), which is how he tells them apart.
- **What changed:** Monty now saves a Sweet Spot, roughie and exotic for every race he rates (Monty-Racing #959, `picks` in `index/DATE.json`). The one-race screen uses them only when his slip has nothing for that card. Blinkie still never picks a horse itself. Blocked races stay blank.
- **Files:** `monty.py` (`single_race_slip`), `test_monty.py`, setup `addon.xml`, `tools/build.py`, `.github/workflows/build.yml` (keeps 0.1.34 as a rollback ZIP).
- **Tested:** all setup tests. Not tested on a real Android box.
- **Order matters:** merge Monty-Racing #959 first. Cards fill from his next price run after that.

## 2 January 2027: Monty ticker 0.9.1 published (ChatGPT)

- Published and byte-verified 2 January 2027 (10:29 AEST): [publication run](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53222949997). Final candidate [package](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53222339568) and [native Kodi lab](https://github.com/Spankman/Blinkie-Kodi/actions/runs/53222339591) passed. Live 0.9.1/0.1.34 and 0.9.0/0.1.33 rollback ZIPs verified. Native feed test uses synthetic inputs; real Android and public-feed availability remain owner-device checks.

- Ferg approved continuing and releasing after checks. Explicitly excludes next race and previous result text; Sky already carries them.
- Draft PR #51 initially failed both package builds because the strict ZIP allowlist was not updated for the ticker module and settings XML. Corrected the allowlist, preserved strict validation, added a synthetic-feed native scroll and fullscreen regression test, and bumped skin/setup versions to 0.9.1/0.1.34. Retain 0.9.0/0.1.33 rollback ZIPs, pinned to the previously verified live downloads.
- No home runner, model, auth, capture or racing-selection changes. No paid services or extra Monty credits.
- Do not report published until both candidate package/runtime checks are green and live Pages publication verifies. Android and live source connectivity are not guaranteed by synthetic fixtures.

# Handover log

Newest first. Every AI that changes Blinkie adds an entry here before finishing (see [AGENTS.md](AGENTS.md)).

Copy this for each entry:

```
## DATE: short title (who: ChatGPT or Claude)
- Pull request and version:
- What changed, and why Ferg wanted it:
- Files:
- Tested, and what was not tested:
- Still to do, or watch out for:
```

---

## 1 January 2027: 0.9.0 release rollback-pin correction (ChatGPT)

- PR #49 passed package and final native runtime checks and was merged after Ferg approved. Publication run 53144215744 stopped on the 0.8.9 rollback SHA: the latest live ZIP has been repackaged since the previous hash was captured.
- Downloaded both live previous ZIPs, passed archive integrity checks, verified 0.8.9 skin manifest, and compared all 988 filenames and uncompressed file contents against the earlier retained 0.8.9 copy: identical. Updated only the 0.8.9 archive SHA pin, retaining strict checksum verification. Setup 0.1.32 hash remains correct.
- Files: `.github/workflows/build.yml`, `HANDOVER.md`. No code or permission changes. Do not call 0.9.0 published until the deployment and live catalogue verify.


## 1 January 2027: Backup and restore Home tiles (ChatGPT)

- Pull request: transfer candidate 0.9.0 / setup 0.1.33, branch `feature/blinkie-transfer-090`; not released.
- Ferg wants a near-identical second Android Kodi box with the cleaned channel list. Added full-size Backup and Restore tiles, native scrolling group, matching focus labels/icons, official local Backup add-on launch and owner-gated private portable transfer scaffold. No Monty changes or extra permissions.
- Files: `tools/{skin,artwork,validate,build,kodi_lab}.py`, setup addon manifest and dispatcher, new `transfer.py` and `test_transfer.py`, rollback CI pins, README.
- Tested: 177 setup and 8 lab-helper unit tests; generated Home XML 20 buttons. GitHub packaging passed and first real Kodi runtime verified all 20 Home focus cards including Backup/Restore and remote scrolling. The subsequent appearance pixel assertion used the old fixed row position; screenshot confirmed correct focus fill at the scrolled position. Updated test verifies exact focus colour in either supported position and opens/cancels both new menus. Rerun and actual Android transfer remain outstanding. No live Android copy or cloud pairing performed.
- Next: verify sandbox navigation, owner approves merge/release. Full local backup intended to clone supported Kodi state; portability of binary add-ons, paths and account sessions is not guaranteed. For GitHub transfer only, owner must approve separate private repository and least-privilege app, then provision client ID and test with synthetic data. Never grant Monty write access or upload private Kodi archives to the public project.


## 1 January 2027: Detailed version-by-version README history (ChatGPT)

- Pull request: documentation-only; no skin, setup or repository version bump.
- Ferg requested an intricate history of every recorded version. README now follows the early three-theme prototypes, live baseline, all numbered skin versions through 0.8.9 and setup 0.1.32, with PR references, rationale, limitations and superseded behavior. Kept the original technical notes and corrected stale installation references.
- Files: `README.md`, `HANDOVER.md`.
- Checked against the delivery register, PR history, version-related commits, current build metadata and existing README. No executable changes; no new runtime or Android tests claimed.
- Do not merge without Ferg's yes. Keep the chronology current in future releases; record candidates separately from verified live deployments. No private data or credentials included.

## 1 January 2027: Monty screens now match Monty's slips (Claude)

**Pull request:** #47. **Version:** Live TV Setup add-on 0.1.32. The skin version is unchanged. Not published until Ferg says yes.

**What changed**

1. **Place Only value.** Monty saves place value as chance x price, so 1.20 means +20%. Blinkie was showing it as +120%. Fixed.
2. **Arrows.** Place and exotics now get the same ↑ → ↓ as Monty's slip, and exotics show chance and value. The cut-offs are copied from `operations/best_place.py` (`arrow`) and `operations/best_exotics.py` (`exotic_arrow`) in Monty-Racing. If they change there, change them here.
3. **The private system's arrows** are read from its published private slip text. The rule behind them is private: do not work it out or write it in this repo.
4. **Every tip comes from Monty.** Ferg's rule, 1 January 2027: the list pages mirror the RMA slips, and Next Race shows Monty's own pick for that race, the better of V6 and V7. This replaces the fill-ins added in 0.8.4. Blinkie must never choose a horse from the rankings or build its own exotic. If Monty has nothing, the card says "No Monty roughie" and so on. The private system's main-slip pick now shows under Roughies with its tag, as on the slip.
5. **Published exotics stay put.** On Monty's slip a later run can add an exotic in another race but never changes one already shown (`first_of_day` in Monty-Racing). Blinkie was showing the newest run's numbers. Fixed.
6. **Roughies** show the pair-with horse.
7. **Best Bets and RMA.** Monty's later price checks replace `daily/DATE/latest.json` with one that has no board, so Best Bets stopped opening and RMA could report "not completed". Both now fall back to the board saved with the newest slip run in `slips/DATE.json`.
8. **Silks.** `monty_silks.py` now has the same crosses and checked quarters as Monty-Racing's `operations/silks.py` (PR #950). The wording and drawing rules are a copy of that file, so copy future changes across too.

**Files:** `monty.py`, `monty_silks.py`, `addon.xml` and `test_monty.py` under `extras/setup`, plus `tools/build.py`, `tools/kodi_lab.py` and `.github/workflows/build.yml`.

**Tests changed on purpose:** two tests for the old fill-ins (`full_ranked` and the rank fallback) were removed with that code, and the whole-field forecast file is no longer readable from the box.

**Not tested:** Ferg's actual Android box.

**Watch out for**

- Pull request #46 (ChatGPT, skin 0.8.9) was merged while this was being built. It is already included here.
- The rollback copy of setup 0.1.31 is checked by version only. Pin its SHA-256 in `build.yml` like the others if you can download it.

## Up to 1 January 2027 (ChatGPT)

Blinkie up to skin 0.8.9 was built before this log existed. See the closed pull requests, `README.md` and issue #1.

