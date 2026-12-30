"""Wire the optional first-run Live TV wizard and native favourites shortcuts."""
import xml.etree.ElementTree as ET

SCRIPT = "script.blinkie.setup"
FIRST_RUN = (
    "System.HasAddon(script.blinkie.setup) + "
    "!Skin.HasSetting(BlinkieTVSetupOffered) + "
    "!System.HasAddon(plugin.program.iptv.merge)"
)


def save(root, path):
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def apply_setup(xml):
    path = xml / "Home.xml"
    root = ET.parse(path).getroot()
    action = ET.Element("onload", condition=FIRST_RUN)
    action.text = f"RunScript({SCRIPT},first-run)"
    root.insert(0, action)
    save(root, path)

    path = xml / "SkinSettings.xml"
    root = ET.parse(path).getroot()
    settings = root.find(".//control[@type='grouplist'][@id='700']")
    assert settings is not None and root.find(".//control[@id='709']") is None
    button = ET.SubElement(settings, "control", type="button", id="709")
    ET.SubElement(button, "label").text = "Live TV setup"
    ET.SubElement(button, "include").text = "DefaultSettingButton"
    ET.SubElement(button, "onclick").text = f"RunScript({SCRIPT})"
    for cid, label, arg in (
            ("710", "Preview-first channel selection", "preview-first"),
            ("711", "Live TV Back shortcut", "live-tv-back"),
            ("712", "Add more TV providers", "add-source"),
            ("713", "Channel Health", "channel-health")):
        assert root.find(f".//control[@id='{cid}']") is None
        button = ET.SubElement(settings, "control", type="button", id=cid)
        ET.SubElement(button, "label").text = label
        ET.SubElement(button, "include").text = "DefaultSettingButton"
        ET.SubElement(button, "onclick").text = f"RunScript({SCRIPT},{arg})"
    motion = ET.SubElement(settings, "control", type="radiobutton", id="714")
    ET.SubElement(motion, "label").text = "Reduce cartoon motion"
    ET.SubElement(motion, "include").text = "DefaultSettingButton"
    ET.SubElement(motion, "selected").text = "Skin.HasSetting(BlinkieReduceMotion)"
    ET.SubElement(motion, "onclick").text = "Skin.ToggleSetting(BlinkieReduceMotion)"
    save(root, path)

    path = xml / "Includes_MediaMenu.xml"
    root = ET.parse(path).getroot()
    sidebar = root.find("./include[@name='PVRSideBar']/definition/control[@id='9000']")
    assert sidebar is not None and root.find(".//control[@id='6058']") is None
    manager = sidebar.find("./control[@id='6057']")
    button = ET.Element("control", type="button", id="6058")
    ET.SubElement(button, "include").text = "MediaMenuItemsCommon"
    ET.SubElement(button, "label").text = "Favourites"
    ET.SubElement(button, "onclick").text = "ActivateWindow(Favourites)"
    ET.SubElement(button, "visible").text = "Window.IsActive(TVChannels) | Window.IsActive(TVGuide)"
    sidebar.insert(list(sidebar).index(manager) + 1, button)
    assert root.find(".//control[@id='6061']") is None
    health = ET.Element("control", type="button", id="6061")
    ET.SubElement(health, "include").text = "MediaMenuItemsCommon"
    ET.SubElement(health, "label").text = "Channel Health"
    ET.SubElement(health, "onclick").text = f"RunScript({SCRIPT},channel-health)"
    ET.SubElement(health, "visible").text = "Window.IsActive(TVChannels) | Window.IsActive(TVGuide)"
    sidebar.insert(list(sidebar).index(button) + 1, health)
    save(root, path)
