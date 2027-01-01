"""Optional first-run setup, using Kodi and IPTV Merge's own interfaces.

Never download third-party repositories or write provider settings directly.
Existing profiles require explicit confirmation before the native IPTV Merge
setup action is invoked for a selected provider.
"""
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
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
    ("9Now", "slyguy.9now"),
    ("10 Play", "slyguy.10play"),
    ("SBS On Demand", "slyguy.sbs.ondemand"),
    ("ThreeNow (NZ)", "plugin.video.three.now"),
    ("TVNZ+", "plugin.video.tvnz.ondemand"),
    ("Shine TV (NZ)", "slyguy.shine.tv"),
)
# Catalog of optional account/subscription apps from SlyGuy's published index.
# Installing the add-on is NOT a subscription; never launch login in bulk.
SUBSCRIPTIONS = (
    ("Kayo Sports", "slyguy.kayo.sports"),
    ("Stan", "plugin.video.stan.au"),
    ("Paramount+", "slyguy.paramount.plus"),
    ("Disney+", "slyguy.disney.plus"),
    ("Max", "slyguy.max"),
    ("beIN Sports", "plugin.video.beinsports.apac"),
    ("Sky Sport Now (NZ)", "plugin.video.sky.sport.now"),
    ("Sky Go (NZ)", "slyguy.skygo.nz"),
    ("Neon (NZ)", "slyguy.neon"),
    ("ESPN", "slyguy.espn"),
    ("FOX Sports", "slyguy.fox.sports"),
    ("Discovery+", "slyguy.discovery.plus"),
    ("CuriosityStream", "slyguy.curiositystream"),
    ("Nebula", "slyguy.nebula"),
    ("Hulu", "slyguy.hulu"),
    ("Philo", "slyguy.philo"),
    ("Willow TV", "plugin.video.willow.tv"),
    ("DStv", "plugin.video.dstv.now"),
    ("Singtel TV GO", "slyguy.singtel.tv.go"),
)
ALIASES = (
    {"plugin.program.blinkie.countrygroups", "slyguy.samsung.tv.plus"},
    {"plugin.program.blinkie.au.groups", "plugin.video.au.freeview"},
    {"plugin.program.blinkie.nz.groups", "plugin.video.nz.freeview"},
    {"plugin.program.blinkie.kayo.groups", "slyguy.kayo.sports"},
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
        return list(range(len(SOURCES)))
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


def merge_profile():
    return Path(xbmcvfs.translatePath(xbmcaddon.Addon(MERGE).getAddonInfo("profile")))


def registrations():
    """Read only IPTV Merge 0.30.x's source registry; never mutate its DB."""
    db = merge_profile() / "data.db"
    uri = db.resolve().as_uri() + "?mode=ro"
    result = {}
    with closing(sqlite3.connect(uri, uri=True, timeout=5)) as conn:
        for table in ("playlist", "epg"):
            for addon_id, enabled, results in conn.execute(
                    "SELECT path, enabled, results FROM " + table + " WHERE source_type=2"):
                result.setdefault(addon_id, {})[table] = (bool(enabled), json.loads(results or "[]"))
    return result


def registered(addon_id, registry):
    aliases = next((group for group in ALIASES if addon_id in group), {addon_id})
    return any(key in registry for key in aliases)


def exports_guide(addon_id):
    data = merge_manifest(addon_id)
    return all(isinstance(data.get(key), str) and data[key].strip() for key in ("playlist", "epg"))


def epg_stamp():
    result = []
    for name in ("epg.xml", "epg.xml.gz"):
        try:
            stat = (merge_profile() / name).stat()
            result.append((name, stat.st_mtime_ns, stat.st_size))
        except FileNotFoundError:
            pass
    return tuple(result)


def merge_busy():
    return bool(xbmcgui.Window(10000).getProperty("_iptv_merge_running"))


def wait_for_merge(addon_id, baseline, started, timeout=900):
    """Wait for fresh source results and completed guide output, not a fixed sleep."""
    monitor = xbmc.Monitor()
    deadline = time.monotonic() + timeout
    previous = None
    while time.monotonic() < deadline:
        try:
            rows = registrations().get(addon_id, {})
            stamp = epg_stamp()
            latest = [rows[k][1][0] for k in ("playlist", "epg")
                      if k in rows and rows[k][0] and rows[k][1]]
            if (len(latest) == 2 and all(r[0] >= started for r in latest)
                    and stamp and stamp != baseline and not merge_busy()):
                if previous == stamp:
                    return all(r[1] == 1 and re.match(r"^(?:Added )?[1-9][0-9]*\b", str(r[2])) for r in latest)
                previous = stamp
            else:
                previous = None
        except (sqlite3.Error, OSError, ValueError, TypeError, IndexError):
            previous = None
        if monitor.waitForAbort(3):
            break
    return None


def free_choices():
    """Curated free catalog; detect installed add-ons from these known IDs."""
    return [(name + (" [installed]" if installed(key) else ""), key) for name, key in SOURCES]


def add_batch(sources, confirm=True):
    d = xbmcgui.Dialog()
    if confirm and not d.yesno(TITLE, "Install selected free TV apps and automatically merge compatible new providers one at a time? Kodi may ask to install dependencies. Your existing sources and paid subscriptions will not be changed."):
        return
    try:
        registry = registrations()
        if merge_busy():
            raise RuntimeError("IPTV Merge is already running")
    except Exception as exc:
        d.ok(TITLE, "Cannot safely check existing sources: {}. Open IPTV Merge and wait for it to finish.".format(exc))
        return
    messages = []
    for index, (name, addon_id) in enumerate(sources):
        if xbmc.Monitor().abortRequested():
            break
        try:
            if registered(addon_id, registry):
                messages.append(name + ": already registered (left unchanged)")
                continue
            if merge_busy():
                messages.append("Merge busy; remaining providers not attempted.")
                break
            install(addon_id)
            if not exports_guide(addon_id):
                messages.append(name + ": installed; no playlist + EPG integration")
                continue
            # Refresh registry immediately before the native action.
            registry = registrations()
            if registered(addon_id, registry):
                messages.append(name + ": already registered (left unchanged)")
                continue
            baseline, started = epg_stamp(), int(time.time())
            d.notification(TITLE, "Merging " + name)
        except Exception as exc:
            messages.append(name + ": " + str(exc))
            continue
        try:
            setup_provider(addon_id)
            result = wait_for_merge(addon_id, baseline, started)
            if result is None:
                messages.append(name + ": merge unconfirmed; {} remaining not attempted".format(len(sources)-index-1))
                break
            messages.append(name + (": merged" if result else ": empty or failed playlist/EPG; check IPTV Merge"))
            registry = registrations()
        except Exception as exc:
            messages.append(name + ": merge unconfirmed (" + str(exc) + "); stopped")
            break
    d.textviewer(TITLE, "\n".join(messages) or "Nothing selected.")


def open_provider(addon_id):
    native = {"plugin.program.blinkie.countrygroups": "slyguy.samsung.tv.plus",
              "plugin.program.blinkie.au.groups": "plugin.video.au.freeview",
              "plugin.program.blinkie.nz.groups": "plugin.video.nz.freeview"}
    addon_id = native.get(addon_id, addon_id)
    install(addon_id)
    xbmc.executebuiltin("ActivateWindow(Videos,plugin://{}/,return)".format(addon_id))


def install_subscription_apps():
    results = []
    for name, key in SUBSCRIPTIONS:
        if xbmc.Monitor().abortRequested():
            break
        try:
            install(key)
            results.append(name + ": installed")
        except Exception as exc:
            results.append(name + ": " + str(exc))
    xbmcgui.Dialog().textviewer(TITLE, "\n".join(results) or "No apps installed.")


def app_menu(sources, subscription=False):
    d = xbmcgui.Dialog()
    while True:
        labels = [name + (" [installed]" if installed(key) else " [install]") for name, key in sources]
        if subscription:
            labels += ["Install all subscription apps (no sign-in)"]
        choice = d.select("Subscription services" if subscription else "Free TV apps", labels)
        if choice < 0:
            return
        if subscription and choice == len(sources):
            if not d.yesno(TITLE, "Install all listed subscription add-ons? No subscriptions will be purchased, no login or guide merge will run. Some apps are region-limited."):
                continue
            install_subscription_apps()
            continue
        name, key = sources[choice]
        action = d.select(name, ["Install / open app to watch or sign in", "Add to TV Guide (after sign-in if required)"])
        if action < 0:
            continue
        try:
            if action == 0:
                install(key)
                open_provider(key)
                return
            if not d.yesno(TITLE, "Add {} to TV Guide using its native integration? Sign in first if required. Only apps exporting both playlist and EPG can be added.".format(name)):
                continue
            guide_key = "plugin.program.blinkie.kayo.groups" if key == "slyguy.kayo.sports" else key
            add_batch([(name, guide_key)], confirm=False)
        except Exception as exc:
            d.ok(TITLE, str(exc))


def add_existing_source():
    d = xbmcgui.Dialog()
    if not installed(MERGE) or not installed(SLYGUY):
        d.ok(TITLE, "Install IPTV Merge and SlyGuy Repository first, then return here.")
        return
    choices = free_choices()
    options = ["Add all free TV providers automatically", "Subscription services (optional sign-in)", "Free TV apps (open / sign in)", "Add one free TV provider", "Set up everything (free guide + subscription apps)"]
    choice = d.select("TV providers", options)
    if choice == 0:
        add_batch(choices)
    elif choice == 1:
        app_menu(SUBSCRIPTIONS, subscription=True)
    elif choice == 2:
        app_menu(SOURCES)
    elif choice == 3:
        selected = d.select("Add one free TV provider", [name for name, _ in choices])
        if selected >= 0:
            add_batch([choices[selected]])
    elif choice == 4:
        if d.yesno(TITLE, "Install all listed free and subscription apps? Free compatible providers will be merged; paid apps will be installed only, with no login or subscription purchase."):
            add_batch(choices, confirm=False)
            install_subscription_apps()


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
    if not d.yesno(TITLE, "Set up free live TV, programme guide and automatic country/sports groups? Kodi will ask to install the selected providers. Subscription services are available separately under Add more TV providers."):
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
                install(addon_id)
                data = merge_manifest(addon_id)
                if not all(isinstance(data.get(key), str) and data[key].strip() for key in ("playlist", "epg")):
                    raise RuntimeError("Provider does not advertise both playlist and EPG")
                baseline, started = epg_stamp(), int(time.time())
            except Exception as exc:
                failed.append(next(name for name, key in SOURCES if key == addon_id))
                xbmc.log("Blinkie setup: {}: {}".format(addon_id, exc), xbmc.LOGWARNING)
                continue
            try:
                setup_provider(addon_id)
                requested.append(addon_id)
                result = wait_for_merge(addon_id, baseline, started)
                if result is None:
                    failed.append("Remaining providers not attempted (merge unconfirmed)")
                    break
                if not result:
                    failed.append(next(name for name, key in SOURCES if key == addon_id))
            except Exception as exc:
                failed.append(next(name for name, key in SOURCES if key == addon_id))
                xbmc.log("Blinkie setup: {}: {}".format(addon_id, exc), xbmc.LOGWARNING)
                failed.append("Remaining providers not attempted (merge unconfirmed)")
                break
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
    if "transfer-backup" in sys.argv[1:] or "transfer-restore" in sys.argv[1:]:
        from transfer import launch
        launch("transfer-restore" in sys.argv[1:])
    elif "appearance" in sys.argv[1:]:
        from appearance import launch
        launch()
    elif "monty" in sys.argv[1:]:
        from monty import launch
        launch()
    elif "ready-lineup" in sys.argv[1:]:
        import health
        import duplicates
        try:
            duplicates.ready_lineup(health, health.Store(), xbmcgui.Dialog())
        except Exception as exc:
            xbmcgui.Dialog().ok("Prepare TV lineup", "Stopped safely; saved pauses remain reversible. " + str(exc))
    elif "channel-health" in sys.argv[1:]:
        from health import menu
        menu()
    elif "add-source" in sys.argv[1:]:
        add_existing_source()
    elif "preview-first" in sys.argv[1:]:
        preview_settings()
    elif "live-tv-back" in sys.argv[1:]:
        back_settings()
    else:
        run("first-run" in sys.argv[1:])

