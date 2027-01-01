"""Optional Kodi Omega native PVR video preview; no stream or PVR changes."""
from copy import deepcopy
import xml.etree.ElementTree as ET

SETTING = "BlinkieLiveTVPreview"
LIVE = f"Skin.HasSetting({SETTING}) + PVR.IsPlayingTV + Player.HasVideo"
CHANNELS = f"[{LIVE}] + Window.IsActive(TVChannels)"
GUIDE = f"[{LIVE}] + Window.IsActive(TVGuide)"
ACTIVE = f"[{CHANNELS}] | [{GUIDE}]"
CHANNEL_PREVIEW_ID = "9101"
GUIDE_PREVIEW_ID = "9102"
ORIGIN_VISIBLE = "String.IsEqual(ListItem.ChannelName,Window(Home).Property(BlinkieOriginChannel)) + !String.IsEmpty(Window(Home).Property(BlinkieChannelOrigin))"


def origin_label(parent, top, left=None, right=None, with_name=False):
    label = add(parent, "control", type="label")
    add(label, "top", top)
    if left is not None:
        add(label, "left", left)
    if right is not None:
        add(label, "right", right)
    add(label, "height", 30)
    add(label, "font", "font12")
    add(label, "textcolor", "$VAR[BlinkieAdaptiveAccent]")
    add(label, "scroll", "true")
    add(label, "label", ("$INFO[ListItem.ChannelName]  •  " if with_name else "") + "$INFO[Window(Home).Property(BlinkieChannelOrigin)]")
    add(label, "visible", f"[{ORIGIN_VISIBLE}] + [Window.IsActive(TVGuide) | Window.IsActive(TVChannels)]")
    if with_name:
        fallback = deepcopy(label)
        fallback.find("label").text = "$INFO[ListItem.ChannelName]"
        fallback.find("visible").text = f"![{ORIGIN_VISIBLE}]"
        parent.append(fallback)



def add(parent, tag, value=None, **attrs):
    node = ET.SubElement(parent, tag, attrs)
    if value is not None:
        node.text = str(value)
    return node


def write(root, path):
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def unique(parent, query):
    nodes = parent.findall(query)
    if len(nodes) != 1:
        raise ValueError(f"Expected exactly one Omega control: {query} (found {len(nodes)})")
    return nodes[0]


def preview(parent, predicate, left, top, width, button_id, return_id):
    """Use Kodi's existing player, not a second tuner or stream."""
    group = add(parent, "control", type="group")
    add(group, "description", "Blinkie live TV preview")
    add(group, "visible", predicate)
    add(group, "left", left)
    add(group, "top", top)
    add(group, "width", width)
    height = width * 9 // 16
    add(group, "height", height + 30)
    frame = add(group, "control", type="image")
    add(frame, "width", width)
    add(frame, "height", height + 30)
    add(frame, "texture", "colors/white.png", colordiffuse="$VAR[BlinkiePaperBackground]")
    video = add(group, "control", type="videowindow")
    add(video, "left", 0)
    add(video, "top", 0)
    add(video, "width", width)
    add(video, "height", height)
    caption = add(group, "control", type="label")
    add(caption, "top", height)
    add(caption, "width", width)
    add(caption, "height", 30)
    add(caption, "font", "font12")
    add(caption, "textcolor", "$VAR[BlinkieAdaptiveAccent]")
    add(caption, "align", "center")
    add(caption, "aligny", "center")
    add(caption, "scroll", "true")
    add(caption, "label", "Watching: $INFO[VideoPlayer.ChannelName] • OK for full screen")
    # Video controls themselves cannot accept clicks; overlay a transparent
    # standard Kodi button, with a light focus highlight.
    button = add(group, "control", type="button", id=button_id)
    add(button, "left", 0)
    add(button, "top", 0)
    add(button, "width", width)
    add(button, "height", height + 30)
    add(button, "texturefocus", "colors/white.png", colordiffuse="25FFFFFF")
    add(button, "texturenofocus", "-")
    add(button, "label", "")
    add(button, "onclick", "Action(FullScreen)")
    for direction in ("left", "up", "down"):
        add(button, "on" + direction, return_id)
    add(button, "onright", return_id)


def alternative(parent, original, predicate):
    """Keep the original layout unchanged when preview is inactive."""
    alternate = deepcopy(original)
    add(original, "visible", f"![{predicate}]")
    add(alternate, "visible", predicate)
    parent.insert(list(parent).index(original) + 1, alternate)
    return alternate


def apply_live_preview(xml):
    # Suppress the original full-screen video only in these two live-TV windows.
    path = xml / "Includes.xml"
    root = ET.parse(path).getroot()
    background = unique(root, "./include[@name='DefaultBackground']/definition/control[@type='videowindow']")
    add(background, "visible", f"![{ACTIVE}]")
    write(root, path)

    # Channel information panel is shared with recordings/radio: scope every
    # change to TVChannels, and leave all focusable controls alone.
    path = xml / "Includes_PVR.xml"
    root = ET.parse(path).getroot()
    panel = unique(root, "./include[@name='PVRInfoPanel']/control[@type='group'][visible='!ListItem.IsFolder']")
    logo = unique(panel, "./control[@type='image'][texture='$VAR[ChannelListEPGIconVar]']")
    add(logo, "visible", f"![{CHANNELS}]")
    heading = unique(panel, "./control[@type='group'][width='600']")
    compact = alternative(panel, heading, CHANNELS)
    # A 640×360 preview has just over twice the area of 440×247.
    # Move channel/programme details below it, rather than covering the list.
    compact.find("width").text = "830"
    compact.find("top").text = "535"
    labels = compact.findall("./control[@type='label']")
    labels[0].find("height").text = "50"
    labels[1].find("top").text = "55"
    labels[1].find("height").text = "125"
    for bar in compact.findall("./control[@type='progress']"):
        bar.find("top").text = "185"
    origin_label(heading, 215)
    origin_label(compact, 205)
    for node in list(panel):
        if node.get("type") in ("label", "textbox") and node.findtext("top") in ("365", "410", "465"):
            alt = alternative(panel, node, CHANNELS)
            alt.find("top").text = {"365":"780", "410":"835", "465":"885"}[node.findtext("top")]
            if alt.get("type") == "label":
                alt.find("height").text = "50"
    preview(panel, CHANNELS, 190, 135, 640, CHANNEL_PREVIEW_ID, "73")
    scrollbar = unique(root, "./include[@name='EpgGrid']/definition/control[@id='60']")
    grid = unique(root, "./include[@name='EpgGrid']/definition/control[@type='epggrid']")
    # Reserve room above the footer for a full 16:9 Guide preview and caption.
    grid.find("bottom").text = "435"
    scrollbar.find("bottom").text = "442"
    for kind in ("channellayout", "focusedchannellayout"):
        layout = unique(grid, f"./{kind}")
        number = unique(layout, "./control[@type='label'][left='2']")
        number.find("width").text = "70"
        name = unique(layout, "./control[@type='label'][@id='1']")
        name.find("left").text = "140"
        logo = add(layout, "control", type="image")
        add(logo, "left", 74)
        add(logo, "top", 5)
        add(logo, "width", 60)
        add(logo, "height", 52)
        add(logo, "aspectratio", "keep")
        add(logo, "texture", "$INFO[ListItem.Icon]")
        add(logo, "visible", "!String.IsEmpty(ListItem.Icon)")
    original_right = unique(scrollbar, "./onright")
    original_right.set("condition", f"![{GUIDE}]")
    add(scrollbar, "onright", GUIDE_PREVIEW_ID, condition=GUIDE)

    write(root, path)

    path = xml / "MyPVRChannels.xml"
    root = ET.parse(path).getroot()
    scrollbar = unique(root, ".//control[@id='73']")
    unique(scrollbar, "./onright").set("condition", f"![{CHANNELS}]")
    add(scrollbar, "onright", CHANNEL_PREVIEW_ID, condition=CHANNELS)
    write(root, path)

    # Guide: retain all four timeline modes and programme details. Reserve
    # space on the bottom right rather than overlaying the EPG grid.
    path = xml / "MyPVRGuide.xml"
    root = ET.parse(path).getroot()
    timeline = unique(root, "./controls/control[@type='group']/control[@type='group'][description='Guide Timeline']")
    details = unique(timeline, "./control[@type='group'][height='300']")
    grid_back = unique(timeline, ".//control[@type='image'][bottom='336']")
    grid_back.find("bottom").text = "438"
    details.find("bottom").text = "120"
    details.find("height").text = "315"
    compact = alternative(timeline, details, GUIDE)
    heading = unique(compact, "./control[@type='group'][left='350']")
    add(heading, "right", 535)
    unique(heading, "./control[@type='label'][width='70%']/width").text = "60%"
    unique(heading, "./control[@type='label'][width='30%']/width").text = "40%"
    unique(compact, "./control[@type='textbox'][left='350']/right").text = "535"
    for group, right in ((details, 30), (compact, 535)):
        plot = unique(group, "./control[@type='textbox'][left='350']")
        plot.find("top").text = "110"
        plot.find("height").text = "145"
        origin_label(group, 70, left=350, right=right, with_name=True)
    preview(compact, GUIDE, 1410, 0, 480, GUIDE_PREVIEW_ID, "60")
    write(root, path)

    # Persistent opt-in, using Estuary's existing General settings group.
    path = xml / "SkinSettings.xml"
    root = ET.parse(path).getroot()
    general = unique(root, ".//control[@type='grouplist'][@id='700']")
    if root.find(".//control[@id='708']") is not None:
        raise ValueError("Omega setting ID 708 already in use")
    toggle = add(general, "control", type="radiobutton", id="708")
    add(toggle, "label", "Live TV video preview")
    add(toggle, "include", "DefaultSettingButton")
    add(toggle, "selected", f"Skin.HasSetting({SETTING})")
    add(toggle, "onclick", f"Skin.ToggleSetting({SETTING})")
    write(root, path)

    # Expose Kodi's native group manager from both TV views. Country membership
    # is supplied by the playlist or explicitly assigned by the viewer.
    path = xml / "Includes_MediaMenu.xml"
    root = ET.parse(path).getroot()
    sidebar = unique(root, "./include[@name='PVRSideBar']/definition/control[@id='9000']")
    group_selector = unique(sidebar, "./control[@id='6054']")
    if root.find(".//control[@id='6057']") is not None:
        raise ValueError("Omega sidebar ID 6057 already in use")
    manager = ET.Element("control", type="button", id="6057")
    add(manager, "include", "MediaMenuItemsCommon")
    add(manager, "label", "Manage channel groups")
    add(manager, "onclick", "ActivateWindow(pvrgroupmanager)")
    add(manager, "visible", "Window.IsActive(TVChannels) | Window.IsActive(TVGuide)")
    sidebar.insert(list(sidebar).index(group_selector) + 1, manager)
    fullscreen = ET.Element("control", type="button", id="6059")
    add(fullscreen, "include", "MediaMenuItemsCommon")
    add(fullscreen, "label", "Continue in full screen")
    add(fullscreen, "onclick", "Action(FullScreen)")
    add(fullscreen, "visible", ACTIVE)
    sidebar.insert(list(sidebar).index(manager) + 1, fullscreen)
    write(root, path)

    # The standard OSD icons open single-channel/mini-channel dialogs, not the
    # main views that contain the preview. Route them to the full PVR windows
    # only when the owner has enabled live TV preview.
    path = xml / "VideoOSD.xml"
    root = ET.parse(path).getroot()
    for cid, original, target in (
            ("70040", "PVROSDChannels", "TVChannels"),
            ("70041", "pvrchannelguide", "TVGuide")):
        button = unique(root, f".//control[@id='{cid}']")
        action = unique(button, f"./onclick[.='ActivateWindow({original})']")
        action.set("condition", f"![{LIVE}]")
        add(button, "onclick", f"ActivateWindow({target})", condition=LIVE)
    write(root, path)

