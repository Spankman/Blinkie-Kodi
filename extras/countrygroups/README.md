# Blinkie TV Country and Sports Groups (0.4.0)

Optional, separate companion add-on for Kodi 21 Omega and IPTV Merge. Does not
modify Blinkie skin, Samsung TV Plus, Kodi databases, artwork, EPG, or workflows.

## Install/test

1. Back up Kodi userdata; keep Samsung TV Plus and IPTV Merge installed.
2. Install `plugin.program.blinkie.countrygroups-0.4.0.zip` using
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


## Sports groups (0.4.0)

Install only the adapters for providers you already use. Each is a separate
optional ZIP; change the existing playlist source to the corresponding
adapter, keeping that playlist record and its EPG source unchanged:

| Existing source | Replace playlist source with |
| --- | --- |
| Samsung TV Plus | Blinkie Country Groups |
| IPTV AU | Blinkie AU Groups |
| IPTV NZ | Blinkie NZ Groups |
| Kayo Sports (authorised subscription required) | Blinkie Kayo Groups |

Configure each original add-on's account/region as before. Do not add a
duplicate playlist. Keep Skip playlist group names off. Automatic groups
are matched by exact known channel names and provider IDs, so general Seven
channels and motor-racing channels do not get incorrectly grouped. Dedicated
racing channels and FOX FOOTY are included when the provider actually lists
them. No subscription access, DRM or regional restrictions are changed.
This is not an automatic classification of live events on general TV.

Kodi already supports channel shortcuts via long OK → Add to favourites.
The main Favourites window is distinct from channel groups; for a
favourites-only EPG, use Kodi's Group Manager and create your own Favourites
group. The companion deliberately does not write into Kodi's PVR database.

Version 0.4.0 adds explicit Source: provider groups without renaming channels, changing logos or changing channel IDs. Re-merge after upgrading.
