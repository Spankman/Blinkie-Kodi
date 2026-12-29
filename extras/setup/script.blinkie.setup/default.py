"""Optional first-run setup, using Kodi and IPTV Merge's own interfaces.

Do not download third-party repositories, write provider settings, or modify
a pre-existing Kodi PVR profile. Each selected adapter is installed from an
enabled Kodi repository before IPTV Merge's own setup_addon action is invoked.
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
TITLE = "Blinkie Live TV Setup"
SOURCES = (
    ("Samsung TV Plus", "plugin.program.blinkie.countrygroups"),
    ("Australian TV (IPTV AU)", "plugin.program.blinkie.au.groups"),
    ("New Zealand TV (IPTV NZ)", "plugin.program.blinkie.nz.groups"),
    ("Plex Live", "slyguy.plex.live"),
    ("Pluto TV", "slyguy.pluto.tv.provider"),
    ("Roku (guide availability varies)", "slyguy.roku"),
    ("7plus (guide availability varies)", "slyguy.7plus"),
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


def run(first_run=False):
    d = xbmcgui.Dialog()
    xbmc.executebuiltin("Skin.SetBool(BlinkieTVSetupOffered)")
    if existing_pvr():
        if not first_run:
            if d.yesno(TITLE, "Existing TV configuration detected. It will not be changed. Open IPTV Merge to manage your sources?"):
                if installed(MERGE):
                    xbmc.executebuiltin("ActivateWindow(Programs,plugin://{}/,return)".format(MERGE))
        return
    if not installed(SLYGUY):
        d.ok(TITLE, "First install the SlyGuy Repository from its official source https://slyguy.uk using Kodi File manager and Install from zip. Then reopen Blinkie Live TV Setup in Skin settings. Blinkie will not install another repository silently.")
        return
    if not d.yesno(TITLE, "Set up free live TV, programme guide and automatic country/sports groups? Kodi will ask to install the selected providers. Paid services will not be installed."):
        return
    chosen = d.multiselect("Choose your TV sources", [name for name, _ in SOURCES], preselect=[0,1,2])
    if not chosen:
        return
    selected = [SOURCES[i][1] for i in chosen]
    try:
        install(MERGE)
        for addon_id in selected:
            install(addon_id)
        # Allow users to choose the AU region in the original add-on. Samsung
        # opens its own region selector as part of setup_addon.
        if "plugin.program.blinkie.au.groups" in selected:
            xbmcaddon.Addon("plugin.video.au.freeview").openSettings()
        for addon_id in selected:
            setup_provider(addon_id)
        xbmc.executebuiltin("Skin.SetBool(BlinkieLiveTVPreview)")
        # Exact success depends on live provider availability and Kodi PVR.
        try:
            groups = rpc("PVR.GetChannelGroups", {"channeltype": "tv"}).get("channelgroups", [])
        except Exception:
            groups = []
        if any(g.get("label") in ("Australia", "New Zealand", "Horse Racing", "AFL") for g in groups):
            d.ok(TITLE, "TV groups detected. Open TV Guide to confirm channels and programme data.")
        else:
            d.ok(TITLE, "Setup requested. Open IPTV Merge and check each source and the merge result. If needed, run Merge before opening TV Guide.")
    except Exception as exc:
        d.ok(TITLE, "Setup stopped: {}. Existing selections have been retained; open IPTV Merge to finish manually. Nothing will be automatically retried.".format(exc))


if __name__ == "__main__":
    run("first-run" in sys.argv[1:])
