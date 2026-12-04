# Artwork

## Approved sources (`approved/`, checked by `SHA256SUMS`)

| File | Used for |
| --- | --- |
| `Blinkie-Kodi-Approved-Master.png` | Home wallpaper, skin fanart, and source of every per-dog backdrop |
| `Blinkie-Kodi-Approved-Cartoon-Master.png` | Home logo, skin icon, Favourites backdrop |
| `Monty-Vision-Official-Master.jpeg` | Monty Vision badge, bottom-right |

These are packaged byte-for-byte. Everything else is generated at build time
by `tools/artwork.py`:

- `categories/<category>.jpg`: 1920x1080 backdrops. Dog per category: Movies,
  Live TV, Settings = Blinkie; TV Shows, Add-ons = Scooter; Sports, Music =
  Chilli; Favourites = illustrated trio; Home = approved master.
- `icons/<name>.png`: white glyphs, tinted gold in the skin.
- `tile.png`, `tile-focus.png`: warm dark 9-slice tiles.

`blinkie-banner.jpg` and `monty-vision-logo.png` are kept for reference only.
Earlier Monty, Helios Gate and Blinkie category sheets remain in git history.

`fonts/Poppins-Bold.ttf` is used for backdrop labels (SIL OFL 1.1, see `fonts/OFL.txt`).
