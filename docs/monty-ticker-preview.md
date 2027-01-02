# Monty ticker — preview only

**Out of date:** this describes the first ticker. See the "livelier news ticker" entry in [HANDOVER.md](../HANDOVER.md) for the current one.

Owner asked for the fixed Monty logo at the bottom left, with headlines moving into it from the right. This is not a release and no version number, publishing configuration or Monty selection logic has changed.

The ticker uses native Kodi scrolling labels and a separate background worker refreshing every ten minutes. It fetches SBS Australia's public news RSS, Guardian Australia's sport RSS (personal non-commercial use), and Open-Meteo's non-commercial weather forecast for the Yeppoon town centre (no private location). Source names are displayed. Stale headlines and weather are excluded, and unavailable sources are explicitly reported. There are no live scores or BOM warning feeds yet. The public feed requests do not access Monty or use racing credits.

The ticker can be switched off in the Blinkie Live TV Setup add-on settings. It is hidden when the racing video is enlarged; the original Monty logo returns when the ticker is disabled. The left-hand content has been compacted by 4.5% below the header to reserve room, without resizing the video.

Validation: local fixture tests exercise freshness, error isolation, cancellation, malformed XML and layout bounds. Real Kodi runtime, Android scroll/overscan and feed connectivity must be checked before publication. No live testing or install is authorised until the owner has seen the preview.
