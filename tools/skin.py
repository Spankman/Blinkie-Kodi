"""Apply the Blinkie Home and theme controls to the Omega Estuary baseline."""

from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

THEMES = {
    "Monty": ("monty.jpg", "monty-logo.png", "FFD4AF37", "FF101014", "332E2410"),
    "Helios Gate": ("helios.jpg", "helios-logo.png", "FFEEAD55", "FF080F24", "33416DAD"),
    "Blinkie": ("blinkie-banner.jpg", "blinkie-logo.png", "FFE4B66D", "FF201A17", "335E3920"),
}
SHARED_LOGO = "monty-vision-logo.png"
THEME_SETTING = "BlinkieTheme"
THEME_DIALOG = "1160"
SHORTCUT_DIALOG = "1161"
SHORTCUTS = {
    "Sports": "BlinkieSports",
    "Shortcut 1": "BlinkieShortcut1",
    "Shortcut 2": "BlinkieShortcut2",
}


def element(parent, tag, attributes=None, **properties):
    node = ET.SubElement(parent, tag, attributes or {})
    for key, value in properties.items():
        ET.SubElement(node, key).text = str(value)
    return node


def write_xml(root, path):
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def condition(theme):
    selected = f"String.IsEqual(Skin.String({THEME_SETTING}),{theme})"
    if theme == "Monty":
        return f"{selected} | String.IsEmpty(Skin.String({THEME_SETTING}))"
    return selected


def variable(root, name, values):
    node = element(root, "variable", {"name": name})
    for theme, value in zip(THEMES, values):
        element(node, "value", {"condition": condition(theme)}).text = value
    element(node, "value").text = values[0]


def image(parent, texture, left, top, width, height, **properties):
    return element(parent, "control", {"type": "image"}, left=left, top=top,
                   width=width, height=height, texture=texture, **properties)


def label(parent, text, left, top, width, height, font, align="left"):
    return element(parent, "control", {"type": "label"}, left=left, top=top,
                   width=width, height=height, label=text, font=font,
                   textcolor="white", aligny="center", align=align)


def button(parent, cid, text, actions, left, top, width, height, navigation):
    node = element(parent, "control", {"type": "button", "id": str(cid)},
                   left=left, top=top, width=width, height=height, label=text,
                   font="font27", align="left", aligny="center", textoffsetx=24,
                   textcolor="white", focusedcolor="black", **navigation)
    element(node, "texturefocus", {"colordiffuse": "$VAR[BlinkieAccent]"}).text = "colors/white.png"
    element(node, "texturenofocus", {"colordiffuse": "DD17171C"}).text = "colors/white.png"
    for action, predicate in actions:
        attrs = {"condition": predicate} if predicate else {}
        element(node, "onclick", attrs).text = action
    return node


def shortcut_actions(setting):
    available = f"!String.IsEmpty(System.AddonTitle(Skin.String({setting})))"
    return [
        (f"RunAddon($INFO[Skin.String({setting})])", available),
        (f"Skin.SetAddon({setting},xbmc.addon.video)", available[1:]),
    ]


def home(xml, assets):
    root = ET.Element("window")
    element(root, "defaultcontrol").text = "9100"
    element(root, "backgroundcolor").text = "FF08080C"
    controls = element(root, "controls")
    backdrop = image(controls, "colors/white.png", 0, 0, 1920, 1080)
    backdrop.find("texture").set("colordiffuse", "$VAR[BlinkieBackground]")
    image(controls, "$VAR[BlinkieWallpaper]", 532, 112, 1316, 740, aspectratio="keep")
    for theme, (_, logo, *_colors) in THEMES.items():
        if logo in assets and theme != "Blinkie":
            image(controls, f"blinkie/{logo}", 1516, 136, 300, 146,
                  aspectratio="keep", visible=condition(theme))
    if {"blinkie.jpg", "blinkie-logo.png"} <= assets:
        # The preview banner already has the logo. A standalone mark is paired
        # with the approved clean Blinkie wallpaper when both are supplied.
        image(controls, "blinkie/blinkie-logo.png", 1516, 136, 300, 146,
              aspectratio="keep", visible=condition("Blinkie"))
    if SHARED_LOGO in assets:
        image(controls, f"blinkie/{SHARED_LOGO}", 1588, 902, 244, 110, aspectratio="keep")
    label(controls, "Blinkie Media Centre", 72, 50, 650, 68, "font37")
    label(controls, "$INFO[System.Time]", 1688, 50, 150, 68, "font27", align="right")
    label(controls, "$VAR[BlinkieThemeName]", 72, 849, 440, 46, "font27")
    entries = [
        ("Movies", "ActivateWindow(Videos,videodb://movies/titles/,return)"),
        ("TV Shows", "ActivateWindow(Videos,videodb://tvshows/titles/,return)"),
        ("Live TV", "ActivateWindow(TVChannels)"),
        ("Sports", None),
        ("Music", "ActivateWindow(Music,root,return)"),
        ("Add-ons", "ActivateWindow(1100)"),
        ("Favourites", "ActivateWindow(favouritesbrowser)"),
        ("Settings", "ActivateWindow(Settings)"),
        ("Shortcut 1", None),
        ("Shortcut 2", None),
        ("Edit shortcuts", f"ActivateWindow({SHORTCUT_DIALOG})"),
        ("Themes", f"ActivateWindow({THEME_DIALOG})"),
        ("Power", "ActivateWindow(shutdownmenu)"),
        ("Now playing", "Fullscreen"),
    ]
    base = 9100
    rows = len(entries) // 2
    for index, (text, action) in enumerate(entries):
        row, column = divmod(index, 2)
        actions = [(action, None)] if action else shortcut_actions(SHORTCUTS[text])
        if text == "Now playing":
            actions = [("Fullscreen", "Player.HasMedia"), ("ActivateWindow(playercontrols)", "!Player.HasMedia")]
        navigation = {
            "onleft": base + row * 2,
            "onright": base + row * 2 + 1,
            "onup": base + ((row - 1) % rows) * 2 + column,
            "ondown": base + ((row + 1) % rows) * 2 + column,
        }
        button(controls, base + index, text, actions, 72 + column * 215,
               138 + row * 98, 205, 80, navigation)
    write_xml(root, xml / "Home.xml")


def dialog(xml, dialog_id, title, entries):
    root = ET.Element("window", {"type": "dialog", "id": dialog_id})
    element(root, "defaultcontrol", {"always": "true"}).text = "9200"
    controls = element(root, "controls")
    image(controls, "colors/white.png", 0, 0, 1920, 1080)
    controls[-1].find("texture").set("colordiffuse", "B0000000")
    image(controls, "colors/white.png", 570, 180, 780, 720)
    controls[-1].find("texture").set("colordiffuse", "$VAR[BlinkieBackground]")
    label(controls, title, 625, 210, 670, 86, "font37")
    for index, (text, actions) in enumerate(entries):
        navigation = {
            "onup": 9200 + (index - 1) % len(entries),
            "ondown": 9200 + (index + 1) % len(entries),
        }
        button(controls, 9200 + index, text, actions, 625, 310 + 75 * index, 670, 64, navigation)
    write_xml(root, xml / f"Custom_{dialog_id}_Blinkie.xml")


def apply_skin(skin: Path, artwork: Path):
    xml = skin / "xml"
    required = {wallpaper for wallpaper, *_ in THEMES.values()}
    requested = required | {THEMES["Monty"][1], THEMES["Helios Gate"][1], SHARED_LOGO}
    if (artwork / "blinkie.jpg").is_file() and (artwork / THEMES["Blinkie"][1]).is_file():
        requested.update(("blinkie.jpg", THEMES["Blinkie"][1]))
    assets = {
        name for name in requested
        if (artwork / name).is_file() and (artwork / name).stat().st_size
    }
    missing = required - assets
    if missing:
        raise RuntimeError("Missing wallpapers: " + ", ".join(sorted(missing)))
    media = skin / "media" / "blinkie"
    media.mkdir()
    for name in assets:
        shutil.copyfile(artwork / name, media / name)
    if requested - assets:
        print("Preview missing approved standalone branding: " + ", ".join(sorted(requested - assets)))

    includes = ET.parse(xml / "Includes.xml").getroot()
    variable(includes, "BlinkieThemeName", list(THEMES))
    variable(includes, "BlinkieWallpaper", [
        "blinkie/blinkie.jpg" if theme == "Blinkie" and {"blinkie.jpg", "blinkie-logo.png"} <= assets
        else f"blinkie/{values[0]}" for theme, values in THEMES.items()
    ])
    variable(includes, "BlinkieAccent", [values[2] for values in THEMES.values()])
    variable(includes, "BlinkieBackground", [values[3] for values in THEMES.values()])
    variable(includes, "BlinkieSecondary", [values[4] for values in THEMES.values()])
    variable(includes, "BlinkieAltFocus", ["80" + values[2][2:] for values in THEMES.values()])
    write_xml(includes, xml / "Includes.xml")

    # Kodi's dynamic color parser accepts skin variables. Replace references in
    # Estuary controls and include parameters so native windows match Home.
    palette = {
        "blue": "BlinkieAccent", "selected": "BlinkieAccent",
        "button_focus": "BlinkieAccent", "button_alt_focus": "BlinkieAltFocus",
        "primary_background": "BlinkieBackground", "secondary_background": "BlinkieSecondary",
    }
    for path in xml.glob("*.xml"):
        root = ET.parse(path).getroot()
        changed = False
        for node in root.iter():
            if node.tag.endswith("color") and node.text in palette:
                node.text = f"$VAR[{palette[node.text]}]"
                changed = True
            for attr in ("colordiffuse", "value", "default"):
                if node.get(attr) in palette:
                    node.set(attr, f"$VAR[{palette[node.get(attr)]}]")
                    changed = True
        if changed:
            write_xml(root, path)

    home(xml, assets)
    close_theme = (f"Dialog.Close({THEME_DIALOG})", None)
    dialog(xml, THEME_DIALOG, "Choose a theme", [
        (theme, [(f"Skin.SetString({THEME_SETTING},{theme})", None), close_theme])
        for theme in THEMES
    ])
    edits = [
        (f"Choose {title.lower()} add-on", [(f"Skin.SetAddon({setting},xbmc.addon.video)", None)])
        for title, setting in SHORTCUTS.items()
    ]
    resets = [
        (f"Clear {title.lower()} add-on", [(f"Skin.Reset({setting})", None)])
        for title, setting in SHORTCUTS.items()
    ]
    dialog(xml, SHORTCUT_DIALOG, "Edit shortcuts", edits + resets)
