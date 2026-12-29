"""Optional Kodi Omega native PVR video preview; no stream or PVR changes."""
from copy import deepcopy
import xml.etree.ElementTree as ET

SETTING = "BlinkieLiveTVPreview"
LIVE = f"Skin.HasSetting({SETTING}) + PVR.IsPlayingTV + Player.HasVideo"
CHANNELS = f"[{LIVE}] + Window.IsActive(TVChannels)"
GUIDE = f"[{LIVE}] + Window.IsActive(TVGuide)"
ACTIVE = f"[{CHANNELS}] | [{GUIDE}]"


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


def preview(parent, predicate, left, top, width):
    """Use Kodi's existing player, not a second tuner or stream."""
    group = add(parent, "control", type="group")
    add(group, "description", "Blinkie live TV preview")
    add(group, "visible", predicate)
    add(group, "left", left)
    add(group, "top", top)
    add(group, "width", width)
    height = width * 9 // 16
    add(group, "height", height + 38)
    frame = add(group, "control", type="image")
    add(frame, "width", width)
    add(frame, "height", height + 38)
    add(frame, "texture", "colors/white.png", colordiffuse="FF0E0A06")
    video = add(group, "control", type="videowindow")
    add(video, "left", 0)
    add(video, "top", 0)
    add(video, "width", width)
    add(video, "height", height)
    caption = add(group, "control", type="label")
    add(caption, "top", height)
    add(caption, "width", width)
    add(caption, "height", 38)
    add(caption, "font", "font27")
    add(caption, "textcolor", "FFE8B648")
    add(caption, "align", "center")
    add(caption, "aligny", "center")
    add(caption, "scroll", "true")
    add(caption, "label", "Watching: $INFO[VideoPlayer.ChannelName]")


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
    compact.find("width").text = "470"
    preview(panel, CHANNELS, 510, 135, 320)
    write(root, path)

    # Guide: retain all four timeline modes and programme details. Reserve
    # space on the bottom right rather than overlaying the EPG grid.
    path = xml / "MyPVRGuide.xml"
    root = ET.parse(path).getroot()
    timeline = unique(root, "./controls/control[@type='group']/control[@type='group'][description='Guide Timeline']")
    details = unique(timeline, "./control[@type='group'][height='300']")
    compact = alternative(timeline, details, GUIDE)
    heading = unique(compact, "./control[@type='group'][left='350']")
    add(heading, "right", 470)
    unique(compact, "./control[@type='textbox'][left='350']/right").text = "470"
    preview(compact, GUIDE, 1490, 8, 400)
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
