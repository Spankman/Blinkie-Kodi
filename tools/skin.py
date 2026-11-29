"""Apply the Blinkie Home and theme controls to the Omega Estuary baseline."""

from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from artwork import CATEGORIES, compile_artwork

THEMES = {
    "Monty Racing": ("monty.jpg", "monty-logo.png", "FFD4AF37", "FF101014", "332E2410"),
    "Helios Gate": ("helios.jpg", "helios-logo.png", "FF83C6FF", "FF080F24", "33416DAD"),
    "Blinkie Kodi": ("blinkie-home.png", "blinkie-logo.png", "FFD4AF37", "FF101014", "332E2410"),
}
SHARED_LOGO = "monty-vision-official.jpg"
THEME_SETTING = "BlinkieTheme"
THEME_DIALOG = "1160"
SHORTCUT_DIALOG = "1161"
SHORTCUTS = {
    "Sports": "BlinkieSports",
    "Shortcut 1": "BlinkieShortcut1",
    "Shortcut 2": "BlinkieShortcut2",
}

# Retain v0.2.0 keys for Sports and both existing shortcuts.
DESTINATIONS = {
    "Movies": ("BlinkieMovies", "ActivateWindow(Videos,videodb://movies/titles/,return)", "xbmc.addon.video"),
    "TV Shows": ("BlinkieTVShows", "ActivateWindow(Videos,videodb://tvshows/titles/,return)", "xbmc.addon.video"),
    "Sports": (SHORTCUTS["Sports"], "ActivateWindow(1100)", "xbmc.addon.video"),
    "Live TV": ("BlinkieLiveTV", "ActivateWindow(TVChannels)", "xbmc.addon.video"),
    "Music": ("BlinkieMusic", "ActivateWindow(Music,root,return)", "xbmc.addon.audio"),
    "Shortcut 1": (SHORTCUTS["Shortcut 1"], None, "xbmc.addon.video"),
    "Shortcut 2": (SHORTCUTS["Shortcut 2"], None, "xbmc.addon.video"),
}
HOME_ENTRIES = [
    ("Movies", "movies", "sidemenu/movies", None),
    ("TV Shows", "tv-shows", "sidemenu/tv", None),
    ("Sports", "sports", "sidemenu/games", None),
    ("Live TV", "live-tv", "sidemenu/livetv", None),
    ("Music", "music", "sidemenu/music", None),
    ("Add-ons", "add-ons", "sidemenu/addons", "ActivateWindow(1100)"),
    ("Favourites", "favourites", "sidemenu/favourites", "ActivateWindow(favouritesbrowser)"),
    ("Settings", "settings", "settings", "ActivateWindow(Settings)"),
    ("Shortcut 1", "shortcut-1", "sidemenu/programs", None),
    ("Shortcut 2", "shortcut-2", "sidemenu/programs", None),
    ("Edit Shortcuts", None, "sidemenu/manage", f"ActivateWindow({SHORTCUT_DIALOG})"),
    ("Themes", None, "sidemenu/pictures", f"ActivateWindow({THEME_DIALOG})"),
    ("Video Library", None, "sidemenu/videos", "ActivateWindow(Videos,root,return)"),
    ("Music Library", None, "sidemenu/music", "ActivateWindow(Music,root,return)"),
    ("Now Playing", None, "sidemenu/disc", "Fullscreen"),
    ("Power", None, "power", "ActivateWindow(shutdownmenu)"),
    ("Home", "home", "sidemenu/videos", "ActivateWindow(1170)"),
]
CATEGORY_ART = {
    (theme, category): f"categories/{slug}/{category}.jpg"
    for theme, slug in zip(THEMES, ("monty", "helios", "blinkie"))
    for _, category, _, _ in HOME_ENTRIES if category
}
HOME_BASE = 9100
HOME_TILE = HOME_BASE + len(HOME_ENTRIES) - 1
THEME_VALUES = {"Monty Racing": "Monty", "Helios Gate": "Helios Gate", "Blinkie Kodi": "Blinkie"}
NATIVE_ART_SETTING = "BlinkieUseKodiFanart"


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
    if theme == "Monty Racing":
        return f"{selected} | String.IsEqual(Skin.String({THEME_SETTING}),Monty) | String.IsEmpty(Skin.String({THEME_SETTING}))"
    if theme == "Blinkie Kodi":
        return f"{selected} | String.IsEqual(Skin.String({THEME_SETTING}),Blinkie)"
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


def button(parent, cid, text, actions, left, top, width, height, navigation, icon=None):
    node = element(parent, "control", {"type": "button", "id": str(cid)},
                   left=left, top=top, width=width, height=height, label=text,
                   font="font32", align="left", aligny="center", textoffsetx=82 if icon else 25,
                   textcolor="white", focusedcolor="white", scroll="true", **navigation)
    element(node, "texturefocus", {"border": "26", "colordiffuse": "$VAR[BlinkieAccent]"}).text = "blinkie/tile-focus.png"
    element(node, "texturenofocus", {"border": "26"}).text = "blinkie/tile.png"
    for action, predicate in actions:
        attrs = {"condition": predicate} if predicate else {}
        element(node, "onclick", attrs).text = action
    if icon:
        glyph = image(parent, f"icons/{icon}.png", left + 24, top + (height - 38) // 2, 38, 38,
                      aspectratio="keep")
        glyph.find("texture").set("colordiffuse", "FFF3F4F7")
    return node


def destination_actions(setting, fallback, addon_type):
    available = f"!String.IsEmpty(System.AddonTitle(Skin.String({setting})))"
    favourites = f"String.IsEqual(Skin.String({setting}),favourites)"
    return [
        ("ActivateWindow(favouritesbrowser)", favourites),
        (f"RunAddon($INFO[Skin.String({setting})])", f"!{favourites} + {available}"),
        (fallback or f"Skin.SetAddon({setting},{addon_type})", f"!{favourites} + {available[1:]}"),
    ]


def cinematic(parent, variable_name, native=False):
    group = element(parent, "control", {"type": "group"})
    element(group, "include").text = "FullScreenDimensions"
    if native:
        element(group, "depth").text = "DepthBackground"
        element(group, "visible").text = (
            f"!Skin.HasSetting({NATIVE_ART_SETTING}) + !Player.HasMedia + !Slideshow.IsActive"
        )
    backdrop = element(group, "control", {"type": "image"}, aspectratio="scale", fadetime=240)
    element(backdrop, "include").text = "FullScreenDimensions"
    element(backdrop, "texture", {"background": "true"}).text = f"$VAR[{variable_name}]"
    overlay = element(group, "control", {"type": "image"})
    element(overlay, "include").text = "FullScreenDimensions"
    element(overlay, "texture", {"colordiffuse": "AA081019" if native else "82070912"}).text = "colors/white.png"


def home(xml, assets):
    root = ET.Element("window")
    element(root, "defaultcontrol").text = str(HOME_TILE)
    element(root, "backgroundcolor").text = "FF08080C"
    controls = element(root, "controls")
    cinematic(controls, "BlinkieHomeArtwork")
    for theme, (_, logo, *_colors) in THEMES.items():
        if logo in assets:
            image(controls, f"blinkie/{logo}", 1500, 70, 346, 176,
                  aspectratio="keep", visible=condition(theme))
    if SHARED_LOGO in assets:
        image(controls, f"blinkie/{SHARED_LOGO}", 1672, 910, 174, 108, aspectratio="keep")
    label(controls, "Blinkie Media Centre", 72, 74, 1100, 100, "font60")
    label(controls, "$VAR[BlinkieThemeName]", 75, 165, 600, 56, "font32")
    label(controls, "$INFO[System.Time]", 1450, 934, 185, 56, "font32", align="right")
    cols = 4
    rows = (len(HOME_ENTRIES) - 1) // cols
    title, _, icon, action = HOME_ENTRIES[-1]
    button(controls, HOME_TILE, title, [(action, None)], 72, 232, 426, 72,
           {"onup": HOME_BASE + (rows - 1) * cols, "ondown": HOME_BASE}, icon)
    for index, (title, _, icon, action) in enumerate(HOME_ENTRIES[:-1]):
        row, col = divmod(index, cols)
        text = f"$VAR[BlinkieShortcutLabel{title[-1]}]" if title.startswith("Shortcut ") else title
        actions = destination_actions(*DESTINATIONS[title]) if title in DESTINATIONS else [(action, None)]
        if title == "Now Playing":
            actions = [("Fullscreen", "Player.HasMedia"), ("ActivateWindow(playercontrols)", "!Player.HasMedia")]
        navigation = {
            "onleft": HOME_BASE + row * cols + (col - 1) % cols,
            "onright": HOME_BASE + row * cols + (col + 1) % cols,
            "onup": HOME_BASE + (row - 1) * cols + col if row else HOME_TILE,
            "ondown": HOME_BASE + (row + 1) * cols + col if row + 1 < rows else HOME_TILE,
        }
        button(controls, HOME_BASE + index, text, actions, 72 + col * 450,
               324 + row * 141, 426, 116, navigation, icon)
    write_xml(root, xml / "Home.xml")


def dialog(xml, dialog_id, title, entries):
    root = ET.Element("window", {"type": "dialog", "id": dialog_id})
    element(root, "defaultcontrol", {"always": "true"}).text = "9200"
    controls = element(root, "controls")
    backdrop = image(controls, "colors/white.png", 0, 0, 1920, 1080)
    backdrop.find("texture").set("colordiffuse", "B0000000")
    panel = image(controls, "colors/white.png", 478, 112, 964, 856)
    panel.find("texture").set("colordiffuse", "$VAR[BlinkieBackground]")
    label(controls, title, 528, 134, 864, 92, "font45")
    for index, (text, actions) in enumerate(entries):
        navigation = {
            "onup": 9200 + (index - 1) % len(entries),
            "ondown": 9200 + (index + 1) % len(entries),
        }
        button(controls, 9200 + index, text, actions, 528, 242 + 83 * index, 864, 72, navigation)
    write_xml(root, xml / f"Custom_{dialog_id}_Blinkie.xml")


def library_hub(skin, assets):
    """A native, dependency-free viewing panel reachable from the Home tile."""
    xml = skin / "xml"
    root = ET.Element("window", {"id": "1170"})
    element(root, "defaultcontrol", {"always": "true"}).text = "9270"
    controls = element(root, "controls")
    cinematic(controls, "BlinkieNativeArtwork")
    label(controls, "Watch next", 72, 50, 900, 82, "font45")
    if SHARED_LOGO in assets:
        image(controls, f"blinkie/{SHARED_LOGO}", 1672, 910, 174, 108, aspectratio="keep")
    entries = [
        ("Continue watching", "special://skin/playlists/inprogress_movies.xsp", "Library.HasContent(movies)"),
        ("Recently watched movies", "special://skin/playlists/blinkie_recent_movies.xsp", "Library.HasContent(movies)"),
        ("Recently watched episodes", "special://skin/playlists/blinkie_recent_episodes.xsp", "Library.HasContent(tvshows)"),
    ]
    for index, (title, path, predicate) in enumerate(entries):
        node = button(controls, 9270 + index, title, [(f"ActivateWindow(Videos,{path},return)", predicate),
               ("ActivateWindow(Videos,root,return)", f"!{predicate}")], 72, 165 + index*90, 640, 74,
               {"onup": 9270 + (index-1)%3, "ondown": 9270 + (index+1)%3})
    node.find("ondown").set("condition", "!Control.IsVisible(9280)")
    element(node, "ondown", {"condition": "Control.IsVisible(9280)"}).text = "9280"
    widget = element(controls, "control", {"type": "list", "id": "9280"}, left=72, top=488,
                     width=1728, height=360, orientation="horizontal", onup=9272,
                     ondown=9270, visible="Library.HasContent(movies) + Integer.IsGreater(Container(9280).NumItems,0)")
    element(widget, "content", {"target": "videos", "limit": "8", "browse": "never"}).text = (
        "special://skin/playlists/blinkie_recent_movies.xsp"
    )
    for layout in ("itemlayout", "focusedlayout"):
        card = element(widget, layout, {"width": "216", "height": "356"})
        if layout == "focusedlayout":
            frame = image(card, "blinkie/tile-focus.png", 0, 0, 211, 352)
            frame.find("texture").set("border", "26")
            frame.find("texture").set("colordiffuse", "$VAR[BlinkieAccent]")
        image(card, "$INFO[ListItem.Art(poster)]", 9, 7, 193, 289, aspectratio="keep")
        label(card, "$INFO[ListItem.Label]", 10, 299, 192, 46, "font27")
    write_xml(root, xml / "Custom_1170_Blinkie.xml")
    for kind in ("movies", "episodes"):
        playlist = ET.Element("smartplaylist", {"type": kind})
        element(playlist, "name").text = f"Recently watched {kind}"
        element(playlist, "match").text = "all"
        rule = element(playlist, "rule", {"field": "playcount", "operator": "greaterthan"})
        element(rule, "value").text = "0"
        element(playlist, "limit").text = "25"
        element(playlist, "order", {"direction": "descending"}).text = "lastplayed"
        write_xml(playlist, skin / "playlists" / f"blinkie_recent_{kind}.xsp")


def edit_destinations(xml):
    edits = []
    for index, (title, (setting, native, addon_type)) in enumerate(DESTINATIONS.items(), 1162):
        edits.append((title, [(f"ActivateWindow({index})", None)]))
        options = [
            ("Choose installed add-on", [(f"Skin.SetAddon({setting},{addon_type})", None)]),
            ("Open Kodi Favourites", [(f"Skin.SetString({setting},favourites)", None)]),
            ("Use default destination" if native else "Clear destination", [(f"Skin.Reset({setting})", None)]),
        ]
        if native:
            options.append(("Open Kodi default now", [(native, None)]))
        else:
            options.extend([
                ("Rename shortcut", [(f"Skin.SetString({setting}Name)", None)]),
                ("Restore automatic name", [(f"Skin.Reset({setting}Name)", None)]),
            ])
        dialog(xml, str(index), title, options)
    edits.append(("Toggle Kodi browsing fanart", [(f"Skin.ToggleSetting({NATIVE_ART_SETTING})", None)]))
    dialog(xml, SHORTCUT_DIALOG, "Edit Shortcuts", edits)


def category_variables(includes, assets):
    home_var = element(includes, "variable", {"name": "BlinkieHomeArtwork"})
    native_var = element(includes, "variable", {"name": "BlinkieNativeArtwork"})
    windows = {
        "home": "Window.IsActive(1170)",
        "tv-shows": "Window.IsActive(Videos) + Container.Content(tvshows)",
        "movies": "Window.IsActive(Videos)",
        "music": "Window.IsActive(Music)",
        "live-tv": "Window.IsActive(TVChannels) | Window.IsActive(TVGuide)",
        "add-ons": "Window.IsActive(AddonBrowser) | Window.IsActive(1100)",
        "favourites": "Window.IsActive(favouritesbrowser)",
        "settings": "Window.IsActive(Settings)",
    }
    for index, (_, category, _, _) in enumerate(HOME_ENTRIES):
        if not category:
            continue
        for theme in THEMES:
            path = CATEGORY_ART[theme, category]
            if path not in assets:
                continue
            focus = f"Control.HasFocus({HOME_BASE + index})"
            element(home_var, "value", {"condition": f"[{condition(theme)}] + {focus}"}).text = f"blinkie/{path}"
    for category, window in windows.items():
        for theme in THEMES:
            path = CATEGORY_ART[theme, category]
            if path in assets:
                element(native_var, "value", {"condition": f"[{condition(theme)}] + [{window}]"}).text = f"blinkie/{path}"
    for theme in THEMES:
        path = CATEGORY_ART[theme, "home"]
        element(home_var, "value", {"condition": condition(theme)}).text = f"blinkie/{path}"
    for node in (home_var, native_var):
        element(node, "value").text = "$VAR[BlinkieWallpaper]"
    for suffix in (1, 2):
        setting = f"BlinkieShortcut{suffix}"
        node = element(includes, "variable", {"name": f"BlinkieShortcutLabel{suffix}"})
        element(node, "value", {"condition": f"!String.IsEmpty(Skin.String({setting}Name))"}).text = f"$INFO[Skin.String({setting}Name)]"
        element(node, "value", {"condition": f"String.IsEqual(Skin.String({setting}),favourites)"}).text = "Favourites"
        element(node, "value", {"condition": f"!String.IsEmpty(System.AddonTitle(Skin.String({setting})))"}).text = f"$INFO[System.AddonTitle(Skin.String({setting}))]"
        element(node, "value").text = f"Shortcut {suffix}"


def apply_skin(skin: Path, artwork: Path):
    xml = skin / "xml"
    media = skin / "media" / "blinkie"
    media.mkdir()
    for name in ("monty.jpg", "helios.jpg", THEMES["Helios Gate"][1]):
        shutil.copyfile(artwork / name, media / name)
    compile_artwork(artwork, media, skin / "fonts" / "NotoSans-Regular.ttf")
    assets = {file.relative_to(media).as_posix() for file in media.rglob("*") if file.is_file()}
    for texture in ("tile.png", "tile-focus.png"):
        shutil.copyfile(artwork / "ui" / texture, media / texture)
    includes = ET.parse(xml / "Includes.xml").getroot()
    variable(includes, "BlinkieThemeName", list(THEMES))
    variable(includes, "BlinkieWallpaper", [f"blinkie/{values[0]}" for values in THEMES.values()])
    variable(includes, "BlinkieAccent", [values[2] for values in THEMES.values()])
    variable(includes, "BlinkieBackground", [values[3] for values in THEMES.values()])
    variable(includes, "BlinkieSecondary", [values[4] for values in THEMES.values()])
    variable(includes, "BlinkieAltFocus", ["80" + values[2][2:] for values in THEMES.values()])
    category_variables(includes, assets)
    background = includes.find("./include[@name='DefaultBackground']/definition")
    cinematic(background, "BlinkieNativeArtwork", native=True)
    write_xml(includes, xml / "Includes.xml")

    launcher = xml / "Custom_1100_AddonLauncher.xml"
    root = ET.parse(launcher).getroot()
    fanart = root.find("./controls/control[@type='multiimage']/visible")
    fanart.text = f"[{fanart.text}] + Skin.HasSetting({NATIVE_ART_SETTING})"
    write_xml(root, launcher)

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
    library_hub(skin, assets)
    close_theme = (f"Dialog.Close({THEME_DIALOG})", None)
    dialog(xml, THEME_DIALOG, "Choose a theme", [
        (theme, [(f"Skin.SetString({THEME_SETTING},{THEME_VALUES[theme]})", None), close_theme])
        for theme in THEMES
    ])
    edit_destinations(xml)
