# Theme artwork

The approved `blinkie-artwork.zip` supplied the three unchanged JPEGs. Each is 1672 × 941 and under 400 KiB. The Blinkie banner already includes the approved upper-right gold Blinkie Media Centre mark and preserves Blinkie's likeness.

| Asset | Source or status |
| --- | --- |
| `monty.jpg` | Owner artwork pack |
| `helios.jpg` | Owner artwork pack |
| `blinkie-banner.jpg` | Owner artwork pack with approved Blinkie mark |
| `monty-logo.png` | Existing Minimalist M Logo with Horse Swoosh artwork, matching the approved rounded-square horse-head M |
| `helios-logo.png` | Approved Helios Gate portal emblem and wordmark needed |
| `monty-vision-logo.png` | Approved Monty Vision channel mark needed |

Home renders the individual marks in the artwork area and reserves a separate bottom-right area for Monty Vision. An approved clean `blinkie.jpg` paired with its standalone `blinkie-logo.png` can be supplied in place of the combined banner.

## v0.3.0 category artwork

Place owner-approved JPEGs at `categories/{monty,helios,blinkie}/<category>.jpg`.
The eight required category filenames for each theme are `movies.jpg`, `tv-shows.jpg`, `sports.jpg`,
`live-tv.jpg`, `music.jpg`, `add-ons.jpg`, `favourites.jpg` and `settings.jpg`.
Optional shortcut artwork uses `shortcut-1.jpg` and `shortcut-2.jpg`. These images fill the screen while
preserving aspect ratio, so compose important subjects within the central region.
Kodi chooses category art on focus. The development package falls back to the
approved theme wallpaper where category artwork is pending.

The final Blinkie theme needs the approved clean `blinkie.jpg` with Blinkie,
Scooter and Chilli and the separate approved `blinkie-logo.png`. The existing
approved banner remains the preview fallback. Existing Monty, Helios Gate and
shared Monty Vision logos are reused byte-for-byte. The publication workflow
requires the complete artwork set.

## Complete-build approved sources

The eight original owner files in `approved/` are retained byte-for-byte.
`SHA256SUMS` records their fingerprints. The compiler packages the exact
Blinkie photo/cartoon masters and Monty Vision JPEG. It crops the horse-head
mark from the official ticket and reuses the existing approved Helios Gate
emblem as a separate overlay. Card illustrations use crops of the approved
sheets or Blinkie category ZIP, excluding inherited corner branding. The
Helios sheet has Books and Documentaries instead of Sports and Live TV. The
compiler uses the approved Helios background and electric-blue field and
broadcast graphics for those two categories. Kodi draws the exact official
brand marks separately across all three themes. The previous v0.3.0 artwork
and development remain available on their original branch.
