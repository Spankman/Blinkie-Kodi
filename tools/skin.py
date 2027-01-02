"""Apply the Blinkie Home, artwork and palette to the Omega Estuary baseline.

Blinkie is the only theme. The Monty Vision badge stays on Home and the
viewing hub as the umbrella brand.
"""

from pathlib import Path
import shutil
from copy import deepcopy
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageOps

from artwork import CATEGORIES, compile_artwork
from pvr import apply_live_preview

WALLPAPER = "blinkie-home.png"
LOGO = "blinkie-logo.png"
LOGO_BADGE = "blinkie-logo-badge.png"
SHARED_LOGO = "monty-vision-official.jpg"
PALETTE = {
    "BlinkieAccent": "FFA8862C",       # Blinkie gold
    "BlinkieAltFocus": "80A8862C",
    "BlinkieBackground": "FF25231F",   # warm near-black
    "BlinkieSecondary": "33A8862C",
}
THE_CREW = "plugin.video.thecrew"
SHORTCUT_DIALOG = "1161"
SHORTCUTS = {
    "Sports": "BlinkieSports",
    "Shortcut 1": "BlinkieShortcut1",
    "Shortcut 2": "BlinkieShortcut2",
}
# Add-on a shortcut opens before the owner picks one, if it is installed.
DEFAULT_ADDONS = {"Shortcut 1": THE_CREW}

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
# (title, backdrop category, icon texture without .png, action)
HOME_ENTRIES = [
    ("Shortcut 1", "movies", "blinkie/icons/paw", None),
    ("Movies", "movies", "blinkie/icons/movies", None),
    ("TV Shows", "tv-shows", "blinkie/icons/tv-shows", None),
    ("Sports", "sports", "blinkie/icons/sports", None),
    ("Live TV", "live-tv", "blinkie/icons/live-tv", None),
    ("Music", "music", "blinkie/icons/music", None),
    ("Shortcut 2", "add-ons", "blinkie/icons/paw", None),
    ("Add-ons", "add-ons", "blinkie/icons/add-ons", "ActivateWindow(1100)"),
    ("Favourites", "favourites", "blinkie/icons/favourites", "ActivateWindow(favouritesbrowser)"),
    ("Video Library", "movies", "blinkie/icons/video-library", "ActivateWindow(Videos,root,return)"),
    ("Music Library", "music", "blinkie/icons/music-library", "ActivateWindow(Music,root,return)"),
    ("Now Playing", None, "blinkie/icons/now-playing", "Fullscreen"),
    ("Edit Shortcuts", "settings", "blinkie/icons/edit", f"ActivateWindow({SHORTCUT_DIALOG})"),
    ("Settings", "settings", "blinkie/icons/settings", "ActivateWindow(Settings)"),
    ("Power", None, "blinkie/icons/power", "ActivateWindow(shutdownmenu)"),
    ("Appearance", "settings", "blinkie/icons/paintbrush", "RunScript(script.blinkie.setup,appearance)"),
    ("Home", "home", "blinkie/icons/home", "ActivateWindow(1170)"),
]
HOME_BASE = 9100
HOME_TILE = HOME_BASE + len(HOME_ENTRIES) - 1
MONTY_TILE = HOME_TILE + 1
TRANSFER_ENTRIES = (("Backup", "settings", "blinkie/icons/backup", "RunScript(script.blinkie.setup,transfer-backup)"),
                    ("Restore", "settings", "blinkie/icons/restore", "RunScript(script.blinkie.setup,transfer-restore)"))
BACKUP_TILE = MONTY_TILE + 1
RESTORE_TILE = MONTY_TILE + 2
COLUMNS = 2
TILE_W, TILE_H, STEP_X, STEP_Y = 430, 75, 450, 84
GRID_LEFT, GRID_TOP = 72, 306
NATIVE_ART_SETTING = "BlinkieUseKodiFanart"
NAMED_STYLE = "[String.IsEqual(Skin.String(BlinkieAppearanceStyle),signature) | String.IsEqual(Skin.String(BlinkieAppearanceStyle),coastal) | String.IsEqual(Skin.String(BlinkieAppearanceStyle),grandstand) | String.IsEqual(Skin.String(BlinkieAppearanceStyle),trackside)]"
COASTAL_STYLE = "String.IsEqual(Skin.String(BlinkieAppearanceStyle),coastal)"
def style_slide(control, dx):
    """Move a single live control, never duplicate focus IDs or actions."""
    element(control,"animation",{"effect":"slide","start":"0,0","end":f"{dx},0","time":"0","condition":COASTAL_STYLE}).text="Conditional"

PAPER_PLAYBACK = ("[!Player.HasMedia | [Skin.HasSetting(BlinkieLiveTVPreview) + PVR.IsPlayingTV + Player.HasVideo + "
                  "[Window.IsActive(TVChannels) | Window.IsActive(TVGuide)]]]")
PAPER = ("!Skin.HasSetting(BlinkieUseKodiFanart) + " + PAPER_PLAYBACK + " + !Slideshow.IsActive + "
         "!Window.IsActive(Home) + !Window.IsActive(1170)")



def element(parent, tag, attributes=None, **properties):
    node = ET.SubElement(parent, tag, attributes or {})
    for key, value in properties.items():
        ET.SubElement(node, key).text = str(value)
    return node


def write_xml(root, path):
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def variable(root, name, value):
    element(element(root, "variable", {"name": name}), "value").text = value


def image(parent, texture, left, top, width, height, **properties):
    return element(parent, "control", {"type": "image"}, left=left, top=top,
                   width=width, height=height, texture=texture, **properties)


def label(parent, text, left, top, width, height, font, align="left", color="$VAR[BlinkieUiInk]"):
    return element(parent, "control", {"type": "label"}, left=left, top=top,
                   width=width, height=height, label=text, font=font,
                   textcolor=color, aligny="center", align=align)


def button(parent, cid, text, actions, left, top, width, height, navigation, icon=None):
    for focused in (False,True):
        condition="Skin.HasSetting(BlinkieAppearanceCustom) + !"+NAMED_STYLE+" + "+("" if focused else "!")+f"Control.HasFocus({cid})"
        for inset,role in ((0,"Gold" if focused else "Rule"),(3,"Focus" if focused else "Surface")):
            bg=image(parent,"blinkie/appearance-shape.png",left+inset,top+inset,width-2*inset,height-2*inset,visible=condition)
            bg.find("texture").set("border","26")
            bg.find("texture").set("colordiffuse","$VAR[BlinkieUi"+role+"]")
    for focused in (False,True):
        condition=NAMED_STYLE+" + "+("" if focused else "!")+f"Control.HasFocus({cid})"
        bg=image(parent,"$VAR[BlinkieUi"+("FocusTile" if focused else "Tile")+"]",left,top,width,height,visible=condition)
        bg.find("texture").set("border","26")
    node = element(parent, "control", {"type": "button", "id": str(cid)},
                   left=left, top=top, width=width, height=height, label=text,
                   font="font32_title", align="left", aligny="center", textoffsetx=82 if icon else 25,
                   textcolor="$VAR[BlinkieUiInk]", focusedcolor="$VAR[BlinkieUiInk]", scroll="true", **navigation)
    element(node, "texturefocus", {"border": "26","colordiffuse":"$VAR[BlinkieUiOriginalTileTint]"}).text = "blinkie/tile-focus.png"
    element(node, "texturenofocus", {"border": "26","colordiffuse":"$VAR[BlinkieUiOriginalTileTint]"}).text = "blinkie/tile.png"
    for action, predicate in actions:
        attrs = {"condition": predicate} if predicate else {}
        element(node, "onclick", attrs).text = action
    if icon:
        glyph = image(parent, f"{icon}.png", left + 24, top + (height - 40) // 2, 40, 40,
                      aspectratio="keep")
        glyph.find("texture").set("colordiffuse", "$VAR[BlinkieUiGold]")
    return node


def default_condition(setting, addon):
    return f"String.IsEmpty(Skin.String({setting})) + System.HasAddon({addon})"


def destination_actions(setting, fallback, addon_type, default_addon=None):
    available = f"!String.IsEmpty(System.AddonTitle(Skin.String({setting})))"
    favourites = f"String.IsEqual(Skin.String({setting}),favourites)"
    unset = f"!{favourites} + {available[1:]}"
    actions = [
        ("ActivateWindow(favouritesbrowser)", favourites),
        (f"RunAddon($INFO[Skin.String({setting})])", f"!{favourites} + {available}"),
    ]
    if default_addon:
        default = default_condition(setting, default_addon)
        actions.append((f"RunAddon({default_addon})", default))
        unset += f" + ![{default}]"
    actions.append((fallback or f"Skin.SetAddon({setting},{addon_type})", unset))
    return actions


def cinematic(parent, variable_name, native=False):
    group = element(parent, "control", {"type": "group"})
    element(group, "include").text = "FullScreenDimensions"
    if native:
        element(group, "depth").text = "DepthBackground"
        element(group, "visible").text = (
            f"!Skin.HasSetting({NATIVE_ART_SETTING}) + {PAPER_PLAYBACK} + !Slideshow.IsActive"
        )
    backdrop = element(group, "control", {"type": "image"}, aspectratio="scale", fadetime=240)
    element(backdrop, "include").text = "FullScreenDimensions"
    element(backdrop, "texture", {"background": "true"}).text = f"$VAR[{variable_name}]"
    overlay = element(group, "control", {"type": "image"})
    element(overlay, "include").text = "FullScreenDimensions"
    # Backdrops are already dark on the menu side; keep the dogs visible.
    element(overlay, "texture", {"colordiffuse": "$VAR[BlinkieUiOverlay]" if native else "00FFFFFF"}).text = "colors/white.png"


def home_tint(parent):
    for x,y,w,h in ((0,0,980,1080),(980,0,940,220),(980,900,940,180)):
        region=image(parent,"colors/white.png",x,y,w,h,visible="Skin.HasSetting(BlinkieAppearanceCustom)")
        region.find("texture").set("colordiffuse","$VAR[BlinkieUiBackground]")


def home_tile_label(title):
    """One label source for the regular tile and its large focus card."""
    if title.startswith("Shortcut "):
        return f"$VAR[BlinkieShortcutLabel{title[-1]}]"
    return "Shortcuts" if title == "Edit Shortcuts" else title


def home_focus_card(controls):
    """Display the exact selected tile label and icon over unlabelled dog art."""
    # The same metallic border and adaptive paper surface as the Home palette.
    for inset,role in ((0,"Gold"),(3,"Surface")):
        bg=image(controls,"blinkie/appearance-shape.png",1070+inset,772+inset,
                 785-2*inset,132-2*inset)
        bg.find("texture").set("border","26")
        bg.find("texture").set("colordiffuse","$VAR[BlinkieUi"+role+"]")
    items=[(HOME_BASE+i,home_tile_label(title),icon)
           for i,(title,_,icon,_) in enumerate(HOME_ENTRIES)]
    items.append((MONTY_TILE,"Monty Racing","blinkie/icons/monty"))
    items.extend((BACKUP_TILE+i,title,icon) for i,(title,_,icon,_) in enumerate(TRANSFER_ENTRIES))
    for i,(cid,title,icon) in enumerate(items):
        condition=f"Control.HasFocus({cid})"
        if cid==HOME_TILE:
            other=" | ".join(f"Control.HasFocus({other_id})" for other_id,_,_ in items if other_id!=HOME_TILE)
            condition=f"[{condition} | ![{other}]]"
        glyph=image(controls,f"{icon}.png",1110,788,100,100,aspectratio="keep",visible=condition)
        glyph.set("id",str(9450+i))
        glyph.find("texture").set("colordiffuse","$VAR[BlinkieUiGold]")
        text=label(controls,title,1245,779,575,118,"font45_title")
        text.set("id",str(9400+i))
        element(text,"visible").text=condition
        element(text,"scroll").text="true"


def home(xml):
    root = ET.Element("window")
    element(root, "defaultcontrol").text = str(HOME_TILE)
    element(root, "backgroundcolor").text = "FFE8E8E8"
    controls = element(root, "controls")
    cinematic(controls, "BlinkieHomeArtwork")
    home_tint(controls)
    # Named styles use a dedicated light canvas and the original, unedited dog
    # master as a separate hero, rather than replacing any approved image.
    canvas=image(controls,"colors/white.png",0,0,1920,1080,visible=NAMED_STYLE)
    canvas.find("texture").set("colordiffuse","$VAR[BlinkieUiBackground]")
    trackside="String.IsEqual(Skin.String(BlinkieAppearanceStyle),trackside)"
    for y,h,colour in ((0,5,"FF00B94F"),(5,7,"FF005124"),(205,2,"FF35DD76"),(207,3,"FF007535")):
        stripe=image(controls,"colors/white.png",0,y,1920,h,visible=trackside)
        stripe.find("texture").set("colordiffuse",colour)
    hero=image(controls,"blinkie/"+WALLPAPER,980,234,920,517,aspectratio="keep",visible=NAMED_STYLE)
    style_slide(hero,-950)
    start=len(controls)
    home_focus_card(controls)
    for child in list(controls)[start:]:
        style_slide(child,-980)

    image(controls, f"blinkie/{LOGO_BADGE}", 72, 36, 300, 169, aspectratio="keep")
    # Three independently moving portraits from the exact approved illustration,
    # with low-amplitude, staggered movement and a single reduce-motion setting.
    for i, (name, duration, delay) in enumerate((("scooter", 1800, 0), ("blinkie", 2400, 350), ("chilli", 2100, 700))):
        dog = image(controls, f"blinkie/cartoon-{name}.png", 1370 + i*158, 48, 130, 130, aspectratio="keep")
        element(dog, "animation", {"effect": "slide", "start": "0,0", "end": "0,-10",
            "time": str(duration), "delay": str(delay), "pulse": "true", "tween": "sine", "easing": "inout",
            "condition": "!Skin.HasSetting(BlinkieReduceMotion)"}).text = "Conditional"
    label(controls, "Blinkie Media Centre", 400, 52, 570, 90, "font52_title")
    label(controls, "Scooter  •  Blinkie  •  Chilli", 403, 134, 570, 56, "font32",
          color="$VAR[BlinkieUiGold]")
    brand=image(controls, f"blinkie/{SHARED_LOGO}", 1672, 910, 174, 108, aspectratio="keep")
    clock=label(controls, "$INFO[System.Time]", 1450, 934, 185, 56, "font32", align="right")
    style_slide(brand,-980)
    style_slide(clock,-980)
    count = len(HOME_ENTRIES) - 1
    rows = (count + COLUMNS - 1) // COLUMNS
    title, _, icon, action = HOME_ENTRIES[-1]
    start=len(controls)
    button(controls, HOME_TILE, title, [(action, None)], GRID_LEFT, 218, TILE_W, 76,
           {"onup": HOME_BASE + (rows - 1) * COLUMNS, "ondown": HOME_BASE, "onright": MONTY_TILE}, icon)
    button(controls, MONTY_TILE, "Monty Racing", [("RunScript(script.blinkie.setup,monty)", None)],
           GRID_LEFT + STEP_X, 218, TILE_W, 76,
           {"onleft": HOME_TILE, "onup": HOME_BASE + count - 1, "ondown": HOME_BASE + 1},
           "blinkie/icons/monty")
    for child in list(controls)[start:]:
        style_slide(child,950)
    grid=element(controls,"control",{"type":"grouplist","id":"9190"},left=GRID_LEFT,top=GRID_TOP,
                 width=2*STEP_X,height=8*STEP_Y-9,itemgap=STEP_Y-TILE_H,
                 orientation="vertical",usecontrolcoords="false",scrolltime=180,
                 onup=HOME_TILE,ondown=HOME_TILE,onleft=HOME_TILE,onright=MONTY_TILE)
    style_slide(grid,950)
    items=[(HOME_BASE+i,*v) for i,v in enumerate(HOME_ENTRIES[:-1])]
    items.extend((BACKUP_TILE+i,*v) for i,v in enumerate(TRANSFER_ENTRIES))
    for index,(cid,title,_,icon,action) in enumerate(items):
        row,col=divmod(index,COLUMNS)
        if col==0:
            group=element(grid,"control",{"type":"group","id":str(9200+row)},width=2*STEP_X,height=TILE_H,
                          defaultcontrol=cid)

        text = home_tile_label(title)
        if title in DESTINATIONS:
            actions = destination_actions(*DESTINATIONS[title], DEFAULT_ADDONS.get(title))
        else:
            actions = [(action, None)]
        if title == "Now Playing":
            actions = [("Fullscreen", "Player.HasMedia"), ("ActivateWindow(playercontrols)", "!Player.HasMedia")]
        navigation={
            "onleft":items[index^1][0], "onright":items[index^1][0],
            "onup":items[index-2][0] if row else HOME_TILE,
            "ondown":items[index+2][0] if index+2<len(items) else HOME_TILE,
        }
        button(group,cid,text,actions,col*STEP_X,0,TILE_W,TILE_H,navigation,icon)
    write_xml(root, xml / "Home.xml")


def dialog(xml, dialog_id, title, entries):
    root = ET.Element("window", {"type": "dialog", "id": dialog_id})
    element(root, "defaultcontrol", {"always": "true"}).text = "9200"
    controls = element(root, "controls")
    backdrop = image(controls, "colors/white.png", 0, 0, 1920, 1080)
    backdrop.find("texture").set("colordiffuse", "B0000000")
    panel = image(controls, "colors/white.png", 478, 112, 964, 856)
    panel.find("texture").set("colordiffuse", "$VAR[BlinkieUiSurface]")
    label(controls, title, 528, 134, 864, 92, "font45", color="$VAR[BlinkieUiInk]")
    for index, (text, actions) in enumerate(entries):
        navigation = {
            "onup": 9200 + (index - 1) % len(entries),
            "ondown": 9200 + (index + 1) % len(entries),
        }
        button(controls, 9200 + index, text, actions, 528, 242 + 83 * index, 864, 72, navigation)
    write_xml(root, xml / f"Custom_{dialog_id}_Blinkie.xml")


def library_hub(skin):
    """A native, dependency-free viewing panel reachable from the Home tile."""
    xml = skin / "xml"
    root = ET.Element("window", {"id": "1170"})
    element(root, "defaultcontrol", {"always": "true"}).text = "9270"
    controls = element(root, "controls")
    cinematic(controls, "BlinkieNativeArtwork")
    home_tint(controls)
    label(controls, "Watch next", 72, 50, 900, 82, "font45")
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
            ("Use default destination" if native or title in DEFAULT_ADDONS else "Clear destination",
             [(f"Skin.Reset({setting})", None)]),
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


def category_variables(includes):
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
        "settings": "Window.IsActive(Settings) | Window.IsActive(SkinSettings)",
    }
    for index, (_, category, _, _) in enumerate(HOME_ENTRIES):
        if category:
            element(home_var, "value", {"condition": f"Control.HasFocus({HOME_BASE + index})"}).text = (
                f"blinkie/home-focus/{category}.jpg")
    for category, window in windows.items():
        element(native_var, "value", {"condition": window}).text = f"blinkie/categories/{category}.jpg"
    element(home_var, "value", {"condition": f"Control.HasFocus({MONTY_TILE})"}).text = "blinkie/home-focus/sports.jpg"
    for i in (BACKUP_TILE,RESTORE_TILE):
        element(home_var,"value",{"condition":f"Control.HasFocus({i})"}).text="blinkie/home-focus/settings.jpg"
    element(home_var, "value").text = "blinkie/home-focus/home.jpg"
    element(native_var, "value").text = "$VAR[BlinkieWallpaper]"
    for suffix in (1, 2):
        title = f"Shortcut {suffix}"
        setting = SHORTCUTS[title]
        node = element(includes, "variable", {"name": f"BlinkieShortcutLabel{suffix}"})
        element(node, "value", {"condition": f"!String.IsEmpty(Skin.String({setting}Name))"}).text = f"$INFO[Skin.String({setting}Name)]"
        element(node, "value", {"condition": f"String.IsEqual(Skin.String({setting}),favourites)"}).text = "Favourites"
        element(node, "value", {"condition": f"!String.IsEmpty(System.AddonTitle(Skin.String({setting})))"}).text = f"$INFO[System.AddonTitle(Skin.String({setting}))]"
        if title in DEFAULT_ADDONS:
            addon = DEFAULT_ADDONS[title]
            element(node, "value", {"condition": default_condition(setting, addon)}).text = f"$INFO[System.AddonTitle({addon})]"
        element(node, "value").text = title


def rounded(source, dest, size, radius):
    with Image.open(source) as art:
        art = ImageOps.fit(art.convert("RGB"), size, Image.Resampling.LANCZOS)
    mask = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] * 4 - 1, size[1] * 4 - 1), radius=radius * 4, fill=255)
    art.putalpha(mask.resize(size, Image.Resampling.LANCZOS))
    art.save(dest, optimize=True)


def branding(skin, media):
    """Skin badge for Home, plus Blinkie add-on icon and fanart in Kodi's skin list."""
    rounded(media / LOGO, media / LOGO_BADGE, (600, 338), 36)
    # Native UI textures: crop the existing owner-approved master, not new
    # illustrations. Coordinate boxes are fractions of its 1670x941 canvas.
    with Image.open(media / LOGO) as source:
        w,h=source.size
        for name, bounds in (("scooter",(165,245,605,650)), ("blinkie",(588,10,1042,575)),
                             ("chilli",(1030,173,1536,659))):
            box=tuple(round(v*(w/1670 if i%2==0 else h/941)) for i,v in enumerate(bounds))
            head=ImageOps.fit(source.convert("RGB").crop(box),(256,256),Image.Resampling.LANCZOS)
            mask=Image.new("L",(256,256),0)
            ImageDraw.Draw(mask).ellipse((5,5,250,250),fill=255)
            head.putalpha(mask)
            portrait=Image.new("RGBA",(256,256))
            portrait.alpha_composite(head)
            ImageDraw.Draw(portrait).ellipse((4,4,251,251),outline=(168,134,44,255),width=3)
            portrait.save(media / f"cartoon-{name}.png",optimize=True)
    resources = skin / "resources"
    with Image.open(media / LOGO) as art:
        square = ImageOps.fit(art.convert("RGB"), (512, 512), Image.Resampling.LANCZOS,
                              centering=(0.5, 0.35))
    square.save(resources / "icon.png", optimize=True)
    with Image.open(media / WALLPAPER) as art:
        ImageOps.fit(art.convert("RGB"), (1920, 1080), Image.Resampling.LANCZOS).save(
            resources / "fanart.jpg", quality=90, optimize=True)
    for shot in resources.glob("screenshot-*.jpg"):
        shot.unlink()


def apply_skin(skin: Path, artwork: Path):
    xml = skin / "xml"
    media = skin / "media" / "blinkie"
    media.mkdir()
    compile_artwork(artwork, media, artwork / "fonts" / "Poppins-Bold.ttf")
    branding(skin, media)
    includes = ET.parse(xml / "Includes.xml").getroot()
    variable(includes, "BlinkieWallpaper", f"blinkie/{WALLPAPER}")
    for name, value in PALETTE.items():
        variable(includes, name, value)
    custom = "Skin.HasSetting(BlinkieAppearanceCustom)"
    for role, default in (
        ("Background","FFE8E8E8"), ("Surface","FFFFFFFF"), ("Ink","FF101010"),
        ("Gold",PALETTE["BlinkieAccent"]), ("Overlay","DBE8E8E8"),
        ("Rule","FF9B9B9B"), ("Focus","FFD8C185"),
        ("Tile","blinkie/tile.png"), ("FocusTile","blinkie/tile-focus.png"),
    ):
        item=element(includes,"variable",{"name":"BlinkieUi"+role})
        element(item,"value",{"condition":custom}).text="$INFO[Skin.String(BlinkieAppearance"+role+")]"
        element(item,"value").text=default
    item=element(includes,"variable",{"name":"BlinkieUiOriginalTileTint"})
    element(item,"value",{"condition":custom}).text="00FFFFFF"
    element(item,"value").text="FFFFFFFF"
    # Native playback remains dark; browsing and modal controls use light surfaces.
    light_ui = "[" + PAPER + " | System.HasActiveModalDialog]"
    for name, light, dark in (
        ("BlinkieInk", "FF101010", "FFF0F0F0"),
        ("BlinkieMutedInk", "FF383838", "FFA0A0A0"),
        ("BlinkieDisabledInk", "FF757575", "40FFFFFF"),
        ("BlinkiePaperBackground", "FFE8E8E8", PALETTE["BlinkieBackground"]),
        ("BlinkiePaperSecondary", "33D9D9D9", PALETTE["BlinkieSecondary"]),
    ):
        item = element(includes, "variable", {"name": name})
        role = {"BlinkieInk":"Ink","BlinkieMutedInk":"Muted","BlinkieDisabledInk":"Disabled",
                "BlinkiePaperBackground":"Background","BlinkiePaperSecondary":"Surface"}[name]
        element(item,"value",{"condition":custom+" + "+light_ui}).text="$INFO[Skin.String(BlinkieAppearance"+role+")]"
        element(item, "value", {"condition": light_ui}).text = light
        element(item, "value").text = dark
    for name, light, dark in (
        ("BlinkieBarTexture", "blinkie/paper-bar.png", "frame/InfoBar.png"),
        ("BlinkiePanelTexture", "blinkie/paper-panel.png", "lists/panel.png"),
        ("BlinkieSettingsTile", "blinkie/tile.png", "dialogs/dialog-bg-nobo.png"),
        ("BlinkieSettingsFocusTile", "blinkie/tile-focus.png", "colors/grey.png"),
        ("BlinkieGuidePanel", "blinkie/paper-panel.png", "dialogs/dialog-bg-nobo.png"),
        ("BlinkiePaperFocusTint", "FFFFFFFF", PALETTE["BlinkieAccent"]),
        ("BlinkiePaperRowFocus", "FFD8C185", PALETTE["BlinkieAccent"]),
        ("BlinkieButtonTexture", "blinkie/tile.png", "buttons/button-nofo.png"),
        ("BlinkieButtonFocusTexture", "blinkie/tile-focus.png", "buttons/button-fo.png"),
        ("BlinkieDialogButtonTexture", "blinkie/tile.png", "buttons/dialogbutton-nofo.png"),
        ("BlinkieDialogButtonFocusTexture", "blinkie/tile-focus.png", "buttons/dialogbutton-fo.png"),
        ("BlinkieSidePanel", "blinkie/paper-panel.png", "lists/panel-mediamenu.png"),
        ("BlinkieCardPanel", "blinkie/paper-panel.png", "dialogs/dialog-bg-nobo.png"),
        ("BlinkieEpgCell", "blinkie/paper-panel.png", "$INFO[ListItem.Property(GenreType),windows/pvr/epg-genres/,.png]"),
    ):
        item = element(includes,"variable",{"name":name})
        role = {"BlinkieBarTexture":"Bar","BlinkiePanelTexture":"Panel","BlinkieSettingsTile":"Tile",
                "BlinkieSettingsFocusTile":"FocusTile","BlinkieGuidePanel":"Panel","BlinkiePaperFocusTint":None,
                "BlinkiePaperRowFocus":"Focus","BlinkieButtonTexture":"Tile","BlinkieButtonFocusTexture":"FocusTile",
                "BlinkieDialogButtonTexture":"Tile","BlinkieDialogButtonFocusTexture":"FocusTile",
                "BlinkieSidePanel":"Panel","BlinkieCardPanel":"Panel","BlinkieEpgCell":"Panel"}[name]
        element(item,"value",{"condition":custom+" + "+light_ui}).text=("$INFO[Skin.String(BlinkieAppearance"+role+")]" if role else "FFFFFFFF")
        element(item,"value",{"condition":light_ui}).text=light
        element(item,"value").text=dark
    for name,role,default in (("BlinkieAdaptiveAccent","Gold",PALETTE["BlinkieAccent"]),
                              ("BlinkieDialogHeader","Focus","FFD8C185")):
        item=element(includes,"variable",{"name":name})
        element(item,"value",{"condition":custom+" + "+light_ui}).text="$INFO[Skin.String(BlinkieAppearance"+role+")]"
        element(item,"value").text=default
    category_variables(includes)
    background = includes.find("./include[@name='DefaultBackground']/definition")
    cinematic(background, "BlinkieNativeArtwork", native=True)
    write_xml(includes, xml / "Includes.xml")

    launcher = xml / "Custom_1100_AddonLauncher.xml"
    root = ET.parse(launcher).getroot()
    fanart = root.find("./controls/control[@type='multiimage']/visible")
    fanart.text = f"[{fanart.text}] + Skin.HasSetting({NATIVE_ART_SETTING})"
    write_xml(root, launcher)

    # Kodi's dynamic colour parser accepts skin variables. Replace references in
    # Estuary controls and include parameters so native windows match Home.
    palette = {
        "blue": "BlinkieAdaptiveAccent", "selected": "BlinkieAdaptiveAccent",
        "button_focus": "BlinkieAdaptiveAccent", "button_alt_focus": "BlinkieAltFocus",
        "primary_background": "BlinkiePaperBackground", "secondary_background": "BlinkiePaperSecondary",
    }
    for path in xml.glob("*.xml"):
        root = ET.parse(path).getroot()
        changed = False
        for node in root.iter():
            if node.tag.endswith("color") and node.text == "FFE8B648":
                node.text = "$VAR[BlinkieAdaptiveAccent]"
                changed = True
            if node.tag.endswith("color") and node.text in palette:
                node.text = f"$VAR[{palette[node.text]}]"
                changed = True
            for attr in ("colordiffuse", "value", "default"):
                if node.get(attr) in palette:
                    node.set(attr, f"$VAR[{palette[node.get(attr)]}]")
                    changed = True
            surfaces = {"buttons/button-nofo.png":"BlinkieButtonTexture",
                        "buttons/button-fo.png":"BlinkieButtonFocusTexture",
                        "buttons/dialogbutton-nofo.png":"BlinkieDialogButtonTexture",
                        "buttons/dialogbutton-fo.png":"BlinkieDialogButtonFocusTexture",
                        "lists/panel-mediamenu.png":"BlinkieSidePanel",
                        "dialogs/dialog-bg-nobo.png":"BlinkieCardPanel"}
            if node.tag in ("texturefocus","texturenofocus","alttexturefocus","alttexturenofocus","texture") and node.text in surfaces:
                original = node.text
                # Leave the specialized replacements below intact.
                if original != "dialogs/dialog-bg-nobo.png" or path.name not in ("Includes.xml","MyPVRGuide.xml"):
                    node.text = "$VAR[" + surfaces[original] + "]"
                    if "button" in original:
                        node.set("border","26")
                        if "-fo." in original:
                            node.set("colordiffuse","$VAR[BlinkiePaperFocusTint]")
                    if original == "lists/panel-mediamenu.png":
                        node.attrib.pop("border",None)
                    changed = True
            if node.tag in ("texture","texturefocus","alttexturefocus") and node.text == "lists/focus.png":
                node.set("colordiffuse","$VAR[BlinkiePaperRowFocus]")
                changed = True
            # Only recolour UI ink (not poster art, channel logos or video).
            ink = {"white":"BlinkieInk", "grey":"BlinkieMutedInk",
                   "lightgrey":"BlinkieMutedInk", "disabled":"BlinkieDisabledInk"}
            if node.tag in {"textcolor", "focusedcolor", "disabledcolor"} and node.text in ink:
                node.text = f"$VAR[{ink[node.text]}]"
                changed = True
            if node.get("colordiffuse") == "dialog_tint":
                node.set("colordiffuse","$VAR[BlinkiePaperBackground]")
                changed = True
            if node.tag == "texture" and (node.text or "").startswith("icons/") and not (node.text or "").startswith("icons/pvr/"):
                if node.get("colordiffuse") in (None, "white", "grey", "lightgrey"):
                    node.set("colordiffuse", "$VAR[BlinkieInk]")
                    changed = True
        if path.name == "Includes.xml":
            dialog = root.find("./include[@name='DialogBackgroundCommons']")
            if dialog is not None:
                for t in dialog.iter("texture"):
                    if t.get("colordiffuse") == "dialog_tint":
                        t.set("colordiffuse","$VAR[BlinkiePaperBackground]")
                    elif t.text == "colors/white70.png":
                        t.text = "colors/white.png"
                        t.set("colordiffuse","$VAR[BlinkieDialogHeader]")
                for c in dialog.iter("control"):
                    if c.get("type") == "label":
                        color = c.find("textcolor")
                        if color is None:
                            color = element(c,"textcolor")
                        color.text = "$VAR[BlinkieInk]"
                        shadow = c.find("shadowcolor")
                        if shadow is not None:
                            c.remove(shadow)
                changed=True
            for name, texture, var in (
                ("TopBar", "frame/InfoBar.png", "BlinkieBarTexture"),
                ("BottomBar", "frame/InfoBar.png", "BlinkieBarTexture"),
                ("ContentPanel", "lists/panel.png", "BlinkiePanelTexture"),
                ("SettingsPanel", "dialogs/dialog-bg-nobo.png", "BlinkieSettingsTile"),
                ("SettingsPanel", "colors/grey.png", "BlinkieSettingsFocusTile"),
            ):
                scope = root.find(f"./include[@name='{name}']")
                if scope is not None:
                    for t in scope.iter("texture"):
                        if t.text == texture:
                            t.text = f"$VAR[{var}]"
                            if name=="SettingsPanel":
                                t.set("border","26")
                                t.set("colordiffuse","$VAR[BlinkiePaperFocusTint]" if texture=="colors/grey.png" else "FFFFFFFF")
                            changed=True
            settings_panel=root.find("./include[@name='SettingsPanel']")
            if settings_panel is not None:
                for t in settings_panel.iter("texture"):
                    if t.text=="$INFO[ListItem.Icon]":
                        t.set("colordiffuse","$VAR[BlinkieAdaptiveAccent]")
                        changed=True
        if path.name in ("View_54_InfoWall.xml","View_500_Wall.xml"):
            for t in root.iter("texture"):
                if t.text == "colors/grey.png" and t.get("colordiffuse") in ("$VAR[BlinkieAccent]","$VAR[BlinkieAdaptiveAccent]"):
                    t.text = "colors/white.png"
                    t.set("colordiffuse","$VAR[BlinkiePaperRowFocus]")
                    changed=True
        if path.name == "MyPVRGuide.xml":
            for t in root.iter("texture"):
                if t.text == "dialogs/dialog-bg-nobo.png":
                    t.text = "$VAR[BlinkieGuidePanel]"
                    t.set("colordiffuse","FFFFFFFF")
                    changed=True
        # Paper EPG cells with a narrow original genre-colour stripe.
        # Preserve the native dynamic grid controls, timer marks, progress and logos.
        if path.name == "Includes_PVR.xml":
            for epg in root.iter("control"):
                if epg.get("type") != "epggrid":
                    continue
                for layout in epg.findall("itemlayout") + epg.findall("focusedlayout"):
                    original = next((c for c in layout.findall("control") if
                        c.findtext("texture") == "$INFO[ListItem.Property(GenreType),windows/pvr/epg-genres/,.png]"),None)
                    if original is not None:
                        stripe=deepcopy(original)
                        stripe.attrib.pop("id",None)
                        stripe.find("width").text="4"
                        old_visible=stripe.find("visible")
                        if old_visible is not None:
                            stripe.remove(old_visible)
                        element(stripe,"visible").text=PAPER
                        layout.insert(list(layout).index(original)+1,stripe)
                        texture=original.find("texture")
                        texture.text="$VAR[BlinkieEpgCell]"
                        changed=True
                    for control in layout.iter("control"):
                        if control.get("type") in ("label", "fadelabel"):
                            color = control.find("textcolor")
                            if color is None:
                                color = element(control, "textcolor")
                            color.text = "$VAR[BlinkieInk]"
                            changed = True
        if changed:
            write_xml(root, path)

    # Estuary's inline colour markup does not use dynamic $VAR values.
    # Keep named accents neutral/gold across all upstream palettes.
    for path in (skin/"colors").glob("*.xml"):
        color_root=ET.parse(path).getroot()
        for node in color_root.findall("color"):
            if node.get("name") in ("blue","button_focus","selected","button_alt_focus"):
                node.text=PALETTE["BlinkieAccent"]
        write_xml(color_root,path)
    home(xml)
    library_hub(skin)
    edit_destinations(xml)
    apply_live_preview(xml)


