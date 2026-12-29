# Blinkie Country Groups (0.1.0)

Optional, separate companion add-on for Kodi 21 Omega and IPTV Merge. Does not
modify Blinkie skin, Samsung TV Plus, Kodi databases, artwork, EPG, or workflows.

## Install/test

1. Back up Kodi userdata; keep Samsung TV Plus and IPTV Merge installed.
2. Install `plugin.program.blinkie.countrygroups-0.1.0.zip` using
   Settings → Add-ons → Install from zip file. Enable Unknown sources only
   if needed for your trusted ZIP.
3. Open IPTV Merge → Playlists → the existing Samsung TV Plus playlist →
   **Source: Samsung TV Plus** → Add-on → **Blinkie Country Groups**.
   Edit the existing playlist rather than creating a duplicate. This keeps
   the playlist record and its existing channel overrides.
4. Configure Source opens the original Samsung region selector. Choose the
   countries you want. If already configured, no changes are needed.
5. Make sure Skip playlist group names is False. If IPTV Merge's global
   Disable groups is enabled, turn it off. Keep the existing Samsung TV
   Plus EPG source enabled and unchanged. Existing per-channel group
   overrides may replace the automatically supplied groups.
6. Run Merge. Use the Group selector in Kodi's main TV Guide or TV Channels.
   Original genre groups are retained; Australia, New Zealand and all other
   selected countries are added automatically. New channels are classified
   each time IPTV Merge refreshes.
7. If needed, restart Kodi or refresh PVR; do not clear guide data unless
   troubleshooting shows it is necessary.

Rollback: change the playlist's Source back to Samsung TV Plus, merge again,
then optionally uninstall Blinkie Country Groups. Existing EPG remains.

Implementation: delegates the playlist export to the installed Samsung
add-on (0.2.5+), adds provider country memberships based on exact tvg-id
from the same provider's regional metadata, preserves every playable stream
URL, channel ID, channel number and genre. Shared IDs receive all provider
countries, unknown IDs retain their original groups. If the metadata cannot
be read or no IDs match, the adapter reports an error instead of generating
a replacement playlist. IPTV Merge controls its own caching and refresh.
No country is inferred from channel names, languages or IP addresses.

Verified against current provider metadata (30 regional keys, 5,160 distinct
IDs) and the actual Samsung 0.2.5 exporter using mocked playback paths:
AU/NZ 400/400 and all-region 4,905/4,905 eligible channel records matched.
Python unit tests cover exact attribute preservation, groups, shared and
unknown IDs, idempotence and malformed/empty input. Device acceptance
and actual IPTV Merge execution remain pending.

Build ZIP (from this folder):
```sh
python -m unittest discover -s . -v
python package.py
```

