# Blinkie Live TV Setup

On a fresh Kodi 21 installation, install the Blinkie repository and choose
Blinkie Media Centre from Install from repository → Look and feel → Skin.
The skin installs the local Blinkie Live TV Setup dependency and offers the
wizard once on first activation when IPTV Merge is absent.

A repository ZIP cannot itself run installation code. SlyGuy Repository must
already be installed from its official source (https://slyguy.uk); the wizard
will not silently add a third-party repository or enable Unknown sources.
If SlyGuy is not installed, add it using Matt Huisman's official instructions,
then reopen Settings → Interface → Configure skin → General → Live TV setup.

The wizard checks for IPTV Merge, existing PVR provider data and enabled PVR
clients. If anything is already configured, it refuses automatic writes and
lets the user open IPTV Merge instead. A fresh user chooses the sources;
Samsung TV Plus, IPTV AU, and IPTV NZ form the recommended preset. The
all-free preset also selects Plex, Pluto, Roku and 7plus; users can instead
choose individual sources. 7plus may require its own free login. Existing provider
region selection screens remain in control. The wizard invokes Kodi
InstallAddon for selected add-ons (dependencies are fetched from their own
enabled repositories) then IPTV Merge's existing setup_addon route; that route
creates its own playlist/EPG records and configures IPTV Simple. Live TV
preview is enabled after the setup actions. Fresh setup also requests Kodi
preview-first tuning, keeping radio fullscreen preference and selecting the
channel when a programme is chosen. Existing users can opt in from Skin
settings → General → Preview-first channel selection or Live TV Back shortcut. The wizard also offers to install
the existing live-TV-only Back keymap on profiles without custom XML
keymaps. Restart Kodi to activate it; existing custom maps are never overwritten. Kodi and provider confirmations
remain visible. Each selected source may trigger a merge; times vary.
An unavailable provider is skipped and reported, so other selected providers
can still be requested. The wizard does not auto-retry a partial setup or
claim all streams work.

All Blinkie adapters are available individually through Blinkie Repository,
including optional Kayo Groups, which needs a valid Kayo subscription.
Do not use Kayo unless the user already has authorised access. Existing
Samsung/IPTV AU/NZ users should edit their existing playlist source in IPTV
Merge rather than adding a second playlist; keep their existing EPG source.
The 0.3.0 adapters include EPG integration so a newly created source can
automatically register the appropriate programme guide.

The native Favourites shortcut is available in both TV side menus. Kodi's
Favourites and a favourites-only PVR channel group remain separate features.
No direct PVR database changes, paid subscription enrolment, or secret access.

Automated tests use mock Kodi modules; first-run behavior, actual installation
dialogs and IPTV Merge/PVR execution require a physical Kodi 21 device test.
