"""Optional first-run setup, using Kodi and IPTV Merge's own interfaces.

Never download third-party repositories or write provider settings directly.
Existing profiles require explicit confirmation before the native IPTV Merge
setup action is invoked for a selected provider.
"""
import json
import sys
from urllib.parse import quote_plus

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

MERGE = "plugin.program.iptv.merge"
SIMPLE = "pvr.iptvsimple"
SLYGUY = "repository.slyguy"
KEYMAP = "blinkie-live-tv-back.xml"
TITLE = "Blinkie Live TV Setup"
FULLSCREEN_SETTING = "pvrplayback.switchtofullscreenchanneltypes"
SELECT_SETTING = "epg.selectaction"
SOURCES = (
    ("Samsung TV Plus", "plugin.program.blinkie.countrygroups"),
    ("Australian TV (IPTV AU)", "plugin.program.blinkie.au.groups"),
    ("New Zealand TV (IPTV NZ)", "plugin.program.blinkie.nz.groups"),
    ("Plex Live", "slyguy.plex.live"),
    ("Pluto TV", "slyguy.pluto.tv.provider"),
    ("Roku (guide availability varies)", "slyguy.roku"),
    ("7plus (account/guide availability varies)", "slyguy.7plus"),
    ("PBS Live (availability varies)", "slyguy.pbs.live"),
    ("RugbyPass TV (account/guide availability varies)", "slyguy.rugbypass.tv"),
    ("Kayo Sports (subscription required)", "plugin.program.blinkie.kayo.groups"),
)


def installed(addon_id):
    try:
        xbmcaddon.Addon(addon_id)
        return True
    except RuntimeError:
        return False


def rpc(method, params=None):
    request = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        request["params"] = params
    response = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    if "error" in response:
        raise RuntimeError(response["error"].get("message", method))
    return response.get("result", {})


def existing_pvr():
    # Refuse automatic changes if a prior provider profile, Simple settings,
    # or any enabled PVR client is present. Err on the side of preservation.
    if installed(MERGE):
        return True
    for addon_id in (MERGE, SIMPLE):
        if xbmcvfs.exists("special://profile/addon_data/{}/".format(addon_id)):
            return True
    try:
        clients = rpc("Addons.GetAddons", {"type": "xbmc.pvrclient",
                                         "installed": True, "enabled": True})
        return bool(clients.get("addons"))
    except Exception:
        return True


def install(addon_id):
    if installed(addon_id):
        return
    xbmc.executebuiltin("InstallAddon({})".format(addon_id), True)
    monitor = xbmc.Monitor()
    for _ in range(30):
        if installed(addon_id):
            return
        if monitor.waitForAbort(1):
            break
    raise RuntimeError("Installation incomplete: {}".format(addon_id))


def setup_provider(addon_id):
    url = "plugin://{}/?_=setup_addon&addon_id={}".format(MERGE, quote_plus(addon_id))
    # The SlyGuy run_plugin utility also invokes folder routes via listdir.
    # setup_addon creates playlist/EPG entries and performs its own PVR setup.
    xbmcvfs.listdir(url)


def preview_first():
    """Use Kodi 21.2's native settings, preserving radio fullscreen preference."""
    old_full = rpc("Settings.GetSettingValue", {"setting": FULLSCREEN_SETTING})["value"]
    old_select = rpc("Settings.GetSettingValue", {"setting": SELECT_SETTING})["value"]
    if type(old_full) is not int or old_full not in (0, 1, 2, 3) or type(old_select) is not int:
        raise RuntimeError("Unexpected Kodi playback settings")
    updates = [(FULLSCREEN_SETTING, old_full, old_full & 2), (SELECT_SETTING, old_select, 1)]
    changed = []
    try:
        for name, old, new in updates:
            if old != new:
                if rpc("Settings.SetSettingValue", {"setting": name, "value": new}) is not True:
                    raise RuntimeError("Kodi rejected " + name)
                changed.append((name, old))
    except Exception:
        for name, old in reversed(changed):
            try:
                rpc("Settings.SetSettingValue", {"setting": name, "value": old})
            except Exception:
                xbmc.log("Blinkie: could not restore " + name, xbmc.LOGWARNING)
        raise
    xbmc.executebuiltin("Skin.SetBool(BlinkieLiveTVPreview)")


def preview_settings():
    d = xbmcgui.Dialog()
    if not d.yesno(TITLE, "Make selecting a TV channel or guide programme start in the preview rather than full screen? This changes Kodi's native TV playback and guide selection settings. Radio fullscreen behaviour stays unchanged."):
        return
    try:
        preview_first()
        d.ok(TITLE, "Preview-first enabled. Select a programme in TV Guide, then select the preview for full screen. Undo in Settings > PVR & Live TV > Playback and Guide.")
    except Exception as exc:
        d.ok(TITLE, "Could not configure preview-first: {}. Use Settings > PVR & Live TV > Playback > Switch to fullscreen and Guide > Default select action.".format(exc))


def back_settings():
    d = xbmcgui.Dialog()
    if d.yesno(TITLE, "Use one Back press in full-screen live TV to open the TV Guide? Other playback stays unchanged. Existing XML keymaps will not be overwritten."):
        if configure_back_key():
            d.ok(TITLE, "Live TV Back shortcut installed. Restart Kodi to activate it.")
        else:
            d.ok(TITLE, "Existing custom keymaps were not changed. To check or remove Blinkie's own shortcut, use your profile keymaps folder (blinkie-live-tv-back.xml).")


def configure_back_key():
    """Install the existing live-TV-only mapping on a new, uncustomized profile."""
    folder = "special://profile/keymaps/"
    if xbmcvfs.exists(folder):
        _, files = xbmcvfs.listdir(folder)
        if any(name.lower().endswith(".xml") for name in files):
            return False
    else:
        if not xbmcvfs.mkdirs(folder):
            return False
    source = xbmcaddon.Addon().getAddonInfo("path") + "/resources/" + KEYMAP
    dest = folder + KEYMAP
    if xbmcvfs.exists(dest):
        return False
    if not xbmcvfs.copy(source, dest):
        return False
    return True


def choose_sources(d):
    preset = d.select("Choose a Live TV setup", [
        "Recommended: Samsung, Australia and New Zealand",
        "All available free sources (larger channel list)",
        "Customize sources",
    ])
    if preset == 0:
        return [0, 1, 2]
    if preset == 1:
        return [i for i, (_, addon_id) in enumerate(SOURCES) if addon_id != "plugin.program.blinkie.kayo.groups"]
    if preset == 2:
        return d.multiselect("Choose your TV sources", [name for name, _ in SOURCES], preselect=[0, 1, 2])
    return None


def merge_manifest(addon_id):
    """Read the installed provider's actual integration; never invent a route."""
    path = xbmcaddon.Addon(addon_id).getAddonInfo("path").rstrip("/\\") + "/.iptv_merge"
    if not xbmcvfs.exists(path):
        return {}
    with xbmcvfs.File(path) as handle:
        data = json.loads(handle.read())
    if not isinstance(data, dict):
        return {}
    return data


def add_existing_source():
    """Explicit, single-source expansion; native Merge owns the registration."""
    d = xbmcgui.Dialog()
    if not installed(MERGE) or not installed(SLYGUY):
        d.ok(TITLE, "Install IPTV Merge and SlyGuy Repository first, then return here.")
        return
    choice = d.select("Add one TV provider", [name for name, _ in SOURCES])
    if choice < 0:
        return
    name, addon_id = SOURCES[choice]
    if not d.yesno(TITLE, "Add {}? Check IPTV Merge > Playlists first: if the same provider is already listed, cancel to avoid duplicates. IPTV Merge may refresh its PVR Simple configuration and run a merge. Existing sources are not removed.".format(name)):
        return
    if "kayo" in addon_id and not d.yesno(TITLE, "Kayo requires your own active subscription and sign-in. Continue?"):
        return
    try:
        install(addon_id)
        data = merge_manifest(addon_id)
        if not all(isinstance(data.get(key), str) and data[key].strip() for key in ("playlist", "epg")):
            d.ok(TITLE, "{} does not advertise both a playlist and EPG in its installed integration. It has not been added to IPTV Merge. You can check the provider manually.".format(name))
            return
        if addon_id == "plugin.program.blinkie.au.groups":
            xbmcaddon.Addon("plugin.video.au.freeview").openSettings()
        setup_provider(addon_id)
        d.ok(TITLE, "Registration requested for {}. Wait for the merge to finish, then check Playlists, EPG and TV Guide. Availability and subscriptions are controlled by the provider. Add another provider only after the merge finishes.".format(name))
    except Exception as exc:
        d.ok(TITLE, "Could not complete {}: {}. Check IPTV Merge before trying again.".format(name, exc))


def run(first_run=False):
    d = xbmcgui.Dialog()
    xbmc.executebuiltin("Skin.SetBool(BlinkieTVSetupOffered)")
    if existing_pvr():
        if not first_run:
            choice = d.select("Existing Live TV setup", ["Add another TV provider", "Open IPTV Merge"])
            if choice == 0:
                add_existing_source()
            elif choice == 1 and installed(MERGE):
                xbmc.executebuiltin("ActivateWindow(Programs,plugin://{}/,return)".format(MERGE))
        return
    if not installed(SLYGUY):
        d.ok(TITLE, "First install the SlyGuy Repository from its official source https://slyguy.uk using Kodi File manager and Install from zip. Then reopen Blinkie Live TV Setup in Skin settings. Blinkie will not install another repository silently.")
        return
    if not d.yesno(TITLE, "Set up free live TV, programme guide and automatic country/sports groups? Kodi will ask to install the selected providers. Paid services are excluded from the free presets and require explicit selection."):
        return
    chosen = choose_sources(d)
    if not chosen:
        return
    selected = [SOURCES[i][1] for i in chosen]
    try:
        install(MERGE)
        failed = []
        requested = []
        for addon_id in selected:
            try:
                if "kayo" in addon_id and not d.yesno(TITLE, "Kayo requires your own active subscription and sign-in. Continue?"):
                    continue
                install(addon_id)
                # The original provider controls its region selector.
                if addon_id == "plugin.program.blinkie.au.groups":
                    xbmcaddon.Addon("plugin.video.au.freeview").openSettings()
                data = merge_manifest(addon_id)
                if not all(isinstance(data.get(key), str) and data[key].strip() for key in ("playlist", "epg")):
                    raise RuntimeError("Provider does not advertise both playlist and EPG")
                setup_provider(addon_id)
                requested.append(addon_id)
            except Exception as exc:
                failed.append(next(name for name, key in SOURCES if key == addon_id))
                xbmc.log("Blinkie setup: {}: {}".format(addon_id, exc), xbmc.LOGWARNING)
        if not requested:
            d.ok(TITLE, "No selected provider setup completed. Open IPTV Merge to finish manually.")
            return
        failure_note = (" Setup could not complete for: " + ", ".join(failed) + ".") if failed else ""
        xbmc.executebuiltin("Skin.SetBool(BlinkieLiveTVPreview)")
        preview_note = ""
        try:
            preview_first()
        except Exception:
            preview_note = " To enable preview-first manually, use Settings > PVR & Live TV > Playback and Guide."
        keymap_note = ""
        if d.yesno(TITLE, "Make Back return directly to the full TV Guide during live TV? Movies and episodes are unaffected."):
            if configure_back_key():
                keymap_note = " Restart Kodi to activate the live-TV Back shortcut."
            else:
                keymap_note = " Existing remote customizations were not changed; Back shortcut not installed."
        # Exact success depends on live provider availability and Kodi PVR.
        try:
            groups = rpc("PVR.GetChannelGroups", {"channeltype": "tv"}).get("channelgroups", [])
        except Exception:
            groups = []
        if any(g.get("label") in ("Australia", "New Zealand", "Horse Racing", "AFL") for g in groups):
            d.ok(TITLE, "TV groups detected. Open TV Guide to confirm channels and programme data." + failure_note + preview_note + keymap_note)
        else:
            d.ok(TITLE, "Setup requested. Open IPTV Merge and check each source and the merge result. If needed, run Merge before opening TV Guide." + failure_note + preview_note + keymap_note)
    except Exception as exc:
        d.ok(TITLE, "Setup stopped: {}. Existing selections have been retained; open IPTV Merge to finish manually. Nothing will be automatically retried.".format(exc))


if __name__ == "__main__":
    if "add-source" in sys.argv[1:]:
        add_existing_source()
    elif "preview-first" in sys.argv[1:]:
        preview_settings()
    elif "live-tv-back" in sys.argv[1:]:
        back_settings()
    else:
        run("first-run" in sys.argv[1:])
