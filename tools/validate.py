"""Check the generated repository and the Blinkie controls in the skin ZIP."""

import argparse
import hashlib
import json
from io import BytesIO
import re
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image

from artwork import CATEGORIES
from build import GROUP_INSTALLERS, SETUP_ID, SETUP_ZIP, OUT, REPOSITORY_INDEX, REPOSITORY_URL, REPOSITORY_VERSION
from skin import (DEFAULT_ADDONS, DESTINATIONS, HOME_BASE, HOME_ENTRIES, HOME_TILE, TRANSFER_ENTRIES, BACKUP_TILE, RESTORE_TILE, LOGO, LOGO_BADGE,
                  PALETTE, SHARED_LOGO, SHORTCUT_DIALOG, WALLPAPER)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controls(window):
    buttons = {
        node.get("id"): node for node in window.findall(".//control[@type='button']")
    }
    require(window.findtext("defaultcontrol") in buttons, "Window default focus is missing")
    focusable = {node.get("id") for node in window.findall(".//control") if node.get("id")}
    for button in buttons.values():
        for direction in ("onup", "ondown", "onleft", "onright"):
            for action in button.findall(direction):
                require(action.text in focusable, f"Invalid {direction} target {action.text}")
    return buttons


def validate_live_preview(read_xml):
    from pvr import ACTIVE, CHANNELS, GUIDE, LIVE, SETTING, CHANNEL_PREVIEW_ID, GUIDE_PREVIEW_ID

    background = read_xml("Includes").find(
        "./include[@name='DefaultBackground']/definition/control[@type='videowindow']")
    require(background is not None and f"![{ACTIVE}]" in
            [v.text for v in background.findall("visible")],
            "Full-screen video must be suppressed only for active live previews")
    settings = read_xml("SkinSettings")
    toggles = settings.findall(".//control[@id='708']")
    require(len(toggles) == 1 and toggles[0].get("type") == "radiobutton"
            and toggles[0].findtext("selected") == f"Skin.HasSetting({SETTING})"
            and toggles[0].findtext("onclick") == f"Skin.ToggleSetting({SETTING})",
            "Missing persistent opt-in toggle")

    osd = read_xml("VideoOSD")
    for cid, original, target in (("70040", "PVROSDChannels", "TVChannels"),
                                  ("70041", "pvrchannelguide", "TVGuide")):
        button = osd.find(f".//control[@id='{cid}']")
        actions = [(a.text, a.get("condition")) for a in button.findall("onclick")]
        require(actions == [("Dialog.Close(VideoOSD)", None),
                            (f"ActivateWindow({original})", f"![{LIVE}]"),
                            (f"ActivateWindow({target})", LIVE)],
                "OSD must open full preview views when enabled and preserve normal behavior otherwise")

    sidebar = read_xml("Includes_MediaMenu").find(
        "./include[@name='PVRSideBar']/definition/control[@id='9000']")
    manager = sidebar.find("./control[@id='6057']")
    require(manager is not None and manager.findtext("onclick") ==
            "ActivateWindow(pvrgroupmanager)" and manager.findtext("visible") ==
            "Window.IsActive(TVChannels) | Window.IsActive(TVGuide)",
            "Native TV group manager shortcut missing")
    require(sidebar.find("./control[@id='6059']").findtext("onclick") == "Action(FullScreen)", "Full-screen menu shortcut missing")
    require(sidebar.find("./control[@id='6054']").findtext("onclick") == "SendClick(28)",
            "Native group selector changed")

    grid = read_xml("Includes_PVR").find("./include[@name='EpgGrid']/definition/control[@type='epggrid']")
    for name in ("channellayout", "focusedchannellayout"):
        require(grid.find(f"./{name}/control[@type='image']/texture").text == "$INFO[ListItem.Icon]", "Missing channel logo")
    channels = read_xml("MyPVRChannels")
    require(channels.findtext("views") == "50,51" and
            channels.findtext("defaultcontrol") == "50" and
            any(i.text == "PVRInfoPanel" for i in channels.iter("include")),
            "Channel list views or native information panel changed")
    guide = read_xml("MyPVRGuide")
    require(guide.findtext("views") == "50,51,52,53" and
            guide.findtext("defaultcontrol") == "50",
            "Guide views or focus changed")
    require(any("BlinkieChannelOrigin" in (node.text or "") for node in guide.iter("label")), "Missing selected channel origin label")
    require(len(guide.findall(".//include[@content='EpgGrid']")) == 4,
            "Native guide grid layouts changed")

    for root, condition, width, left, top, bid in (
            (read_xml("Includes_PVR"), CHANNELS, 640, 190, 135, CHANNEL_PREVIEW_ID),
            (guide, GUIDE, 480, 1410, 0, GUIDE_PREVIEW_ID)):
        previews = root.findall(".//control[@type='group'][description='Blinkie live TV preview']")
        require(len(previews) == 1, "Expected exactly one preview per TV layout")
        group = previews[0]
        require(group.findtext("visible") == condition, "Preview visibility must be live-TV only")
        videos = group.findall("./control[@type='videowindow']")
        require(len(videos) == 1 and videos[0].get("id") is None,
                "Preview must use a single unfocusable native video control")
        video = videos[0]
        require((video.findtext("width"), video.findtext("height")) ==
                (str(width), str(width * 9 // 16)), "Preview must be 16:9")
        require((group.findtext("left"), group.findtext("top")) ==
                (str(left), str(top)), "Unexpected preview placement")
        require(group.findtext("./control[@type='label']/label") ==
                "Watching: $INFO[VideoPlayer.ChannelName] • OK for full screen",
                "Preview must label the actually playing channel")
        click = group.find(f"./control[@id='{bid}']")
        require(click is not None and click.findtext("onclick") == "Action(FullScreen)"
                and click.findtext("width") == str(width), "Preview needs full-screen click target")
        require(any(v.text == f"![{condition}]" for v in root.iter("visible")),
                "Missing original layout fallback")


def validate_skin(archive, addon_id, release, publish):
    entries = set(archive.namelist())

    def read_xml(name):
        return ET.fromstring(archive.read(f"{addon_id}/xml/{name}.xml"))

    def media(texture):
        return f"{addon_id}/media/{texture}"

    validate_live_preview(read_xml)
    home = read_xml("Home")
    buttons = controls(home)
    require(home.findtext("defaultcontrol") == str(HOME_TILE), "Home must start on its category")
    actions = {action.text for button in buttons.values() for action in button.findall("onclick")}
    require(f"ActivateWindow({SHORTCUT_DIALOG})" in actions, "Home shortcut editor is unreachable")
    require(not any("BlinkieTheme" in (a or "") for a in actions), "Theme switching should be gone")
    shortcuts = controls(read_xml(f"Custom_{SHORTCUT_DIALOG}_Blinkie"))
    options = list(shortcuts.values())
    for index, (title, (setting, native, addon_type)) in enumerate(DESTINATIONS.items(), 1162):
        entry = options[index - 1162]
        require(entry.findtext("label") == title and entry.findtext("onclick") == f"ActivateWindow({index})",
                f"Missing editor entry for {title}")
        edit_buttons = controls(read_xml(f"Custom_{index}_Blinkie"))
        edit_actions = {button.findtext("onclick") for button in edit_buttons.values()}
        require({f"Skin.SetAddon({setting},{addon_type})", f"Skin.Reset({setting})",
                 f"Skin.SetString({setting},favourites)"} <= edit_actions, f"Missing destination modes for {title}")
        require(f"RunAddon($INFO[Skin.String({setting})])" in actions, f"Missing Home launch for {title}")
        if not native:
            require({f"Skin.SetString({setting}Name)", f"Skin.Reset({setting}Name)"} <= edit_actions,
                    f"Missing independent label controls for {title}")
    for title, addon in DEFAULT_ADDONS.items():
        require(f"RunAddon({addon})" in actions, f"{title} does not default to {addon}")

    home_textures = {c.findtext("texture") for c in home.iter("control") if c.findtext("texture")}
    for name in (SHARED_LOGO, LOGO_BADGE):
        require(f"blinkie/{name}" in home_textures and media(f"blinkie/{name}") in entries,
                f"Missing Home branding: {name}")
    for dog in ("scooter", "blinkie", "chilli"):
        name=f"blinkie/cartoon-{dog}.png"
        node=next((c for c in home.findall("./controls/control[@type='image']") if c.findtext("texture")==name),None)
        require(node is not None and media(name) in entries, f"Missing animated portrait: {dog}")
        animation=node.find("animation")
        require(animation is not None and animation.get("pulse")=="true" and
                animation.get("condition")=="!Skin.HasSetting(BlinkieReduceMotion)" and animation.get("effect")=="slide",
                f"Independent motion or opt-out missing: {dog}")
    shared = next(n for n in home.findall("./controls/control[@type='image']")
                  if n.findtext("texture") == f"blinkie/{SHARED_LOGO}")
    require(shared.find("visible") is None and shared.findtext("aspectratio") == "keep",
            "Monty Vision must always be visible without stretching")
    home_background = home.find("./controls/control/control/texture")
    require(home_background is not None and home_background.text == "$VAR[BlinkieHomeArtwork]",
            "Missing full-screen Home background")
    for index, (_, _, icon, _) in enumerate(HOME_ENTRIES):
        button = buttons[str(HOME_BASE + index)]
        for texture in (f"{icon}.png", "blinkie/tile-focus.png", "blinkie/tile.png"):
            require(media(texture) in entries, f"Missing Home texture {texture}")
    # Every live focus card has the same exact label source and icon as its
    # corresponding small tile, including dynamic shortcut names and Monty.
    focus_items=[(HOME_BASE+i,icon) for i,(_,_,icon,_) in enumerate(HOME_ENTRIES)]
    focus_items.append((HOME_TILE+1,"blinkie/icons/monty"))
    focus_items.extend((BACKUP_TILE+i,icon) for i,(_,_,icon,_) in enumerate(TRANSFER_ENTRIES))
    for i,(cid,icon) in enumerate(focus_items):
        title=home.find(f"./controls/control[@id='{9400+i}']")
        glyph=home.find(f"./controls/control[@id='{9450+i}']")
        require(title is not None and title.findtext("label")==buttons[str(cid)].findtext("label"),
                f"Focus card title differs from Home tile {cid}")
        require(glyph is not None and glyph.findtext("texture")==icon+".png",
                f"Focus card icon differs from Home tile {cid}")
        require(title.findtext("visible")==glyph.findtext("visible") and f"Control.HasFocus({cid})" in title.findtext("visible"),
                f"Focus card condition differs from Home tile {cid}")
    appearance=next(button for button in buttons.values() if button.findtext("label")=="Appearance")
    require(appearance.findtext("font")=="font32_title" and "RunScript(script.blinkie.setup,appearance)" in actions,
            "Appearance tile missing bold title or action")

    require({"RunScript(script.blinkie.setup,transfer-backup)","RunScript(script.blinkie.setup,transfer-restore)"} <= actions,"Transfer actions missing")
    require(home.find(".//control[@id='9190']").get("type")=="grouplist","Home menu must scroll")
    require("RunScript(script.blinkie.setup,monty)" in actions, "Monty dashboard unreachable")
    require("ActivateWindow(1170)" in actions, "Viewing hub unreachable")
    hub = read_xml("Custom_1170_Blinkie")
    controls(hub)
    require(hub.findtext("./controls/control[@id='9280']/content") ==
            "special://skin/playlists/blinkie_recent_movies.xsp", "Missing native recent movie widget")

    variables = read_xml("Includes")
    for name in ("BlinkieWallpaper", *PALETTE):
        values = variables.findall(f"./variable[@name='{name}']/value")
        require(len(values) == 1, f"{name} should have a single Blinkie value")
    wallpaper = variables.findtext("./variable[@name='BlinkieWallpaper']/value")
    require(media(wallpaper) in entries, f"Missing {wallpaper}")
    for name in ("BlinkieHomeArtwork", "BlinkieNativeArtwork"):
        node = variables.find(f"./variable[@name='{name}']")
        require(node is not None, f"Missing {name}")
        for value in node.findall("value[@condition]"):
            require(media(value.text) in entries, f"Missing category artwork {value.text}")
    home_art = variables.find("./variable[@name='BlinkieHomeArtwork']")
    for index, (_, category, _, _) in enumerate(HOME_ENTRIES):
        if category:
            path = f"blinkie/home-focus/{category}.jpg"
            require(any(v.text == path and v.get("condition") == f"Control.HasFocus({HOME_BASE + index})"
                        for v in home_art.findall("value")), f"Missing focus artwork for {path}")

    for category in CATEGORIES:
        require(media(f"blinkie/categories/{category}.jpg") in entries, f"Missing backdrop {category}")
        require(media(f"blinkie/home-focus/{category}.jpg") in entries, f"Missing label-free focus backdrop {category}")
        require(media(f"blinkie/icons/{category}.png") in entries, f"Missing icon {category}")
    for name in sorted(entries):
        if name.startswith(media("blinkie/")) and name.endswith((".jpg", ".png")):
            with Image.open(BytesIO(archive.read(name))) as image:
                expected = "JPEG" if name.endswith(".jpg") else "PNG"
                require(image.format == expected, f"Unexpected image format for {name}")
                image.verify()
            if "/categories/" in name or "/home-focus/" in name:
                with Image.open(BytesIO(archive.read(name))) as image:
                    require(image.size == (1920, 1080), f"Backdrop is not 1920x1080: {name}")
    for packaged, original in {
        WALLPAPER: "Blinkie-Kodi-Approved-Master.png",
        LOGO: "Blinkie-Kodi-Approved-Cartoon-Master.png",
        SHARED_LOGO: "Monty-Vision-Official-Master.jpeg",
    }.items():
        approved = OUT.parent / "artwork" / "approved" / original
        require(archive.read(media(f"blinkie/{packaged}")) == approved.read_bytes(),
                f"Package does not contain the exact owner master: {packaged}")
    stray = [n for n in entries if any(k in n.lower() for k in ("helios", "monty-logo", "monty.jpg"))]
    require(not stray, f"Retired theme files still packaged: {stray}")


def validate_setup_package(package):
    # Explicit allowlist: the runtime depends on Monty as well as the
    # pre-existing setup modules. Never accept arbitrary new packaged files.
    modules = ("default.py", "channelinfo.py", "health.py", "duplicates.py",
               "smart.py", "lineup.py", "monty.py", "monty_silks.py", "racing_sources.py", "appearance.py", "transfer.py", "news_ticker.py")
    expected = {f"{SETUP_ID}/{name}" for name in
                ("addon.xml", *modules, "resources/settings.xml", "resources/blinkie-live-tv-back.xml",
                 "resources/skins/default/1080i/MontyDashboard.xml",
                 "resources/skins/default/1080i/MontyPairing.xml", "resources/skins/default/1080i/Appearance.xml")}
    media = ("appearance-shape.png", "monty-pairing-qr.png", "monty-card.png", "monty-card-focus.png", "monty-star.png", *(f"monty-icon-{i}.png" for i in range(10)))
    expected.update(f"{SETUP_ID}/resources/skins/default/media/{name}" for name in media)
    logo_path = f"{SETUP_ID}/resources/skins/default/media/monty-vision-official.jpg"
    expected.add(logo_path)
    members = package.namelist()
    require(len(members) == len(expected) and set(members) == expected,
            "Unexpected setup package files")
    for name in media:
        with Image.open(BytesIO(package.read(f"{SETUP_ID}/resources/skins/default/media/{name}"))) as image:
            require(image.format == "PNG", "Monty dashboard texture must be PNG")
            image.verify()
    appearance=ET.fromstring(package.read(f"{SETUP_ID}/resources/skins/default/1080i/Appearance.xml"))
    require(set(controls(appearance))=={str(i) for i in (*range(100,110),123,124,125)}, "Appearance swatches or controls missing")
    pairing = ET.fromstring(package.read(f"{SETUP_ID}/resources/skins/default/1080i/MontyPairing.xml"))
    require(pairing.find("./controls/control[@type='image'][texture='monty-pairing-qr.png']") is not None,
            "Monty pairing QR missing")
    require(pairing.find("./controls/control[@type='label'][@id='201']") is not None and
            pairing.find("./controls/control[@type='button'][@id='202']") is not None,
            "Monty pairing code or cancel control missing")
    menu = ET.fromstring(package.read(f"{SETUP_ID}/resources/skins/default/1080i/MontyDashboard.xml"))
    buttons = controls(menu)
    require({str(i) for i in range(100,110)} <= set(buttons), "Monty dashboard must contain ten navigable tiles")
    require({str(i) for i in (110,111,112,113,122,124)} <= set(buttons), "Monty preview controls missing")
    require(menu.find("./controls/control[@type='image'][texture='monty-vision-official.jpg']") is not None,
            "Monty dashboard logo missing")
    require(package.read(logo_path) == (OUT.parent / "artwork/approved/Monty-Vision-Official-Master.jpeg").read_bytes(),
            "Monty dashboard logo differs from official master")
    previews = menu.findall("./controls/control[@type='videowindow']")
    require(any(v.findtext("width") == "960" and v.findtext("height") == "540" for v in previews),
            "Quarter-screen Monty live preview missing")
    require(menu.find("./controls/control[@type='textbox'][@id='121']") is not None,
            "Monty result pane missing")
    require({str(i) for i in (125,126)} <= set(buttons), "Monty slip page controls missing")
    require(all(menu.find("./controls/control[@type='label'][@id='%s']" % i) is not None
                for i in range(150,170)), "Monty native table cells missing")
    require(menu.find("./controls/control[@type='label'][@id='139']") is not None,
            "Monty next-race countdown control missing")
    ticker = [c for c in menu.findall("./controls/control[@type='fadelabel']") if c.findtext("label") == "$INFO[Window.Property(MontyNewsText)]"]
    require(len(ticker) == 1 and ticker[0].findtext("scroll") == "true"
            and ticker[0].findtext("scrollout") == "true" and len(ticker[0].findall("label")) == 2, "Monty repeating ticker missing")
    require(any(c.findtext("texture") == "monty-vision-official.jpg" and c.findtext("left") == "34"
                for c in menu.findall("./controls/control[@type='image']")), "Monty ticker logo missing")
    settings = ET.fromstring(package.read(f"{SETUP_ID}/resources/settings.xml"))
    require(settings.find(".//setting[@id='monty_news_ticker']") is not None, "Monty ticker setting missing")
    keymap = ET.fromstring(package.read(f"{SETUP_ID}/resources/blinkie-live-tv-back.xml"))
    require(keymap.tag == "keymap" and [child.tag for child in keymap] == ["FullscreenLiveTV"],
            "Back keymap must apply only to full-screen live TV")
    for name in modules:
        compile(package.read(f"{SETUP_ID}/{name}"), name, "exec")
    require(ET.fromstring(package.read(f"{SETUP_ID}/addon.xml")).find(
        "./extension[@point='xbmc.service']").get("library") == "channelinfo.py",
        "Missing origin info service")


def main(output, release=False, publish=False):
    index = output / "addons.xml"
    require(hashlib.md5(index.read_bytes()).hexdigest() ==
            (output / "addons.xml.md5").read_text().strip(), "Repository checksum mismatch")
    catalogue = ET.parse(index).getroot()
    require(catalogue.tag == "addons", "Kodi requires an addons root element")
    addons = list(catalogue)
    require({addon.get("id") for addon in addons} == {"skin.blinkie", "repository.blinkie", SETUP_ID, *(name.rsplit("-", 1)[0] for name in GROUP_INSTALLERS)},
            "Unexpected repository catalogue entries")
    for addon in addons:
        addon_id, version = addon.get("id"), addon.get("version")
        filename = f"{addon_id}-{version}.zip"
        path = output / addon_id / filename
        with zipfile.ZipFile(path) as archive:
            require(archive.testzip() is None, f"Corrupt ZIP: {filename}")
            for member in archive.namelist():
                parts = PurePosixPath(member).parts
                require(parts and parts[0] == addon_id and ".." not in parts,
                        f"Invalid path in {filename}: {member}")
                if member.endswith(".xml"):
                    ET.fromstring(archive.read(member))
            manifest = ET.fromstring(archive.read(f"{addon_id}/addon.xml"))
            require(ET.tostring(manifest) == ET.tostring(addon), f"Index mismatch for {addon_id}")
            if addon_id == "skin.blinkie":
                gui = manifest.find("./requires/import[@addon='xbmc.gui']")
                require(gui is not None and gui.get("version") == "5.17.0", "Wrong Omega GUI API")
                require(f"{addon_id}/LICENSE.txt" in archive.namelist(), "Estuary licence missing")
                validate_skin(archive, addon_id, release or publish, publish)
                require(manifest.find("./requires/import[@addon='script.blinkie.setup']") is not None, "Setup dependency missing")
                home = ET.fromstring(archive.read("skin.blinkie/xml/Home.xml"))
                from setup_skin import FIRST_RUN, READY_LINEUP, PREVIEW_UPGRADE
                require(any(a.text == "RunScript(script.blinkie.setup,first-run)" and a.get("condition") == FIRST_RUN for a in home.findall("onload")), "First run setup guard missing")
                for action, guard in (("RunScript(script.blinkie.setup,ready-lineup)", READY_LINEUP),
                                      ("Skin.SetBool(BlinkieLineupReadyOffered)", READY_LINEUP),
                                      ("Skin.SetBool(BlinkieLiveTVPreview)", PREVIEW_UPGRADE),
                                      ("Skin.SetBool(BlinkieLargePreviewOffered)", PREVIEW_UPGRADE)):
                    require(any(a.text == action and a.get("condition") == guard for a in home.findall("onload")), "Missing guarded upgrade action: " + action)
                settings = ET.fromstring(archive.read("skin.blinkie/xml/SkinSettings.xml"))
                require(settings.findtext(".//control[@id='709']/onclick") == "RunScript(script.blinkie.setup)", "Setup shortcut missing")
                require(settings.findtext(".//control[@id='710']/onclick") == "RunScript(script.blinkie.setup,preview-first)", "Preview-first settings shortcut missing")
                require(settings.findtext(".//control[@id='711']/onclick") == "RunScript(script.blinkie.setup,live-tv-back)", "Back shortcut setup missing")
                require(settings.findtext(".//control[@id='712']/onclick") == "RunScript(script.blinkie.setup,add-source)", "Add-provider shortcut missing")
                require(settings.findtext(".//control[@id='713']/onclick") == "RunScript(script.blinkie.setup,channel-health)", "Channel Health shortcut missing")
                require(settings.findtext(".//control[@id='715']/onclick") == "RunScript(script.blinkie.setup,ready-lineup)", "One-step lineup shortcut missing")
                sidebar = ET.fromstring(archive.read("skin.blinkie/xml/Includes_MediaMenu.xml"))
                require(sidebar.findtext(".//control[@id='6061']/onclick") == "RunScript(script.blinkie.setup,channel-health)", "PVR Channel Health shortcut missing")
            elif addon_id == "repository.blinkie":
                require(version == REPOSITORY_VERSION, "Incorrect repository installer version")
                dependency = manifest.find("./requires/import[@addon='xbmc.addon']")
                require(dependency is not None and dependency.get("version") == "12.0.0",
                        "Missing Omega repository API requirement")
                extension = manifest.find("./extension[@point='xbmc.addon.repository']")
                require(extension is not None and len(extension.findall("./dir")) == 1
                        and extension.find("./info") is None, "Expected one Omega repository directory")
                directory = extension.find("./dir")
                require(directory.findtext("./info") == REPOSITORY_URL + REPOSITORY_INDEX,
                        "Incorrect repository index URL")
                require(directory.findtext("./datadir") == REPOSITORY_URL.rstrip("/"),
                        "Incorrect repository package base URL")
                checksum = directory.find("./checksum")
                require(checksum is not None and checksum.get("verify") == "sha256"
                        and checksum.text == REPOSITORY_URL + REPOSITORY_INDEX + ".sha256",
                        "Expected Omega SHA-256 checksum URL")
                published_index = output / REPOSITORY_INDEX
                require(published_index.read_bytes() == index.read_bytes(), "Published catalogue differs")
                checksum_bytes = published_index.with_suffix(".xml.sha256").read_bytes()
                require(checksum_bytes == hashlib.sha256(index.read_bytes()).hexdigest().encode("ascii") + b"\n",
                        "Invalid Kodi SHA-256 checksum")
                require(path.read_bytes() == (output / filename).read_bytes(),
                        "Root repository installer differs")
                listing = (output / "index.html").read_text(encoding="utf-8")
                # Match Kodi Omega's HTTP directory parser, including the text after the anchor.
                entries = re.findall(r'<a href="([^"]*)"[^>]*>\s*(.*?)\s*</a>(.+?)(?=<a|</tr|$)',
                                     listing, re.IGNORECASE)
                require(any(href == label == filename for href, label, _ in entries),
                        "Root listing needs a Kodi-readable filename link to the installer")
    for filename in GROUP_INSTALLERS:
        addon_id = filename.rsplit("-", 1)[0]
        with zipfile.ZipFile(output / filename) as archive:
            require(archive.testzip() is None, "Corrupt groups ZIP")
            names = {"addon.xml", ".iptv_merge", "default.py", "grouping.py", "smart_rules.py"}
            require(set(archive.namelist()) == {f"{addon_id}/{name}" for name in names},
                    "Unexpected groups package members")
            manifest = ET.fromstring(archive.read(f"{addon_id}/addon.xml"))
            require(manifest.get("id") == addon_id and manifest.get("version") == "0.4.3",
                    "Incorrect groups manifest")
            integration = json.loads(archive.read(f"{addon_id}/.iptv_merge"))
            epgs = {
                "plugin.program.blinkie.countrygroups": "https://i.mjh.nz/SamsungTVPlus/all.xml.gz",
                "plugin.program.blinkie.au.groups": "plugin://plugin.video.au.freeview/?_=epg",
                "plugin.program.blinkie.nz.groups": "https://i.mjh.nz/nz/epg.xml.gz",
                "plugin.program.blinkie.kayo.groups": "plugin://slyguy.kayo.sports/?_=epg&output=$FILE",
            }
            expected = {"playlist": "plugin://$ID/?_=playlist&output=$FILE", "epg": epgs[addon_id]}
            if addon_id == "plugin.program.blinkie.countrygroups":
                expected["configure"] = "plugin://slyguy.samsung.tv.plus/?_=configure_merge"
            require(integration == expected, "Groups must preserve existing EPG source")
            for name in ("default.py", "grouping.py", "smart_rules.py"):
                compile(archive.read(f"{addon_id}/{name}"), name, "exec")
        require(any(href == label == filename for href, label, _ in entries),
                "Root listing is missing groups installer")
    with zipfile.ZipFile(output / SETUP_ID / SETUP_ZIP) as package:
        validate_setup_package(package)
    print("Validated ZIPs, repository indexes and checksums, Blinkie Home, artwork, country groups and destination settings.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    main(args.output, args.release, args.publish)


