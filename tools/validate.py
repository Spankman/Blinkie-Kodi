"""Check the generated repository and the Blinkie controls in the skin ZIP."""

import argparse
import hashlib
from io import BytesIO
import re
from pathlib import Path, PurePosixPath
import xml.etree.ElementTree as ET
import zipfile

from PIL import Image

from artwork import CATEGORIES
from build import OUT, REPOSITORY_INDEX, REPOSITORY_URL, REPOSITORY_VERSION
from skin import (CATEGORY_ART, DESTINATIONS, HOME_BASE, HOME_ENTRIES, HOME_TILE, SHARED_LOGO,
                  SHORTCUT_DIALOG, THEME_DIALOG, THEME_SETTING, THEMES, THEME_VALUES)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controls(window):
    buttons = {
        node.get("id"): node for node in window.findall("./controls/control[@type='button']")
    }
    require(window.findtext("defaultcontrol") in buttons, "Window default focus is missing")
    focusable = {node.get("id") for node in window.findall("./controls/control") if node.get("id")}
    for button in buttons.values():
        for direction in ("onup", "ondown", "onleft", "onright"):
            for action in button.findall(direction):
                require(action.text in focusable, f"Invalid {direction} target {action.text}")
    return buttons


def validate_skin(archive, addon_id, release, publish):
    def read_xml(name):
        return ET.fromstring(archive.read(f"{addon_id}/xml/{name}.xml"))

    home = read_xml("Home")
    buttons = controls(home)
    require(home.findtext("defaultcontrol") == str(HOME_TILE), "Home must start on its category")
    actions = {action.text for button in buttons.values() for action in button.findall("onclick")}
    require(f"ActivateWindow({THEME_DIALOG})" in actions, "Home theme selector is unreachable")
    require(f"ActivateWindow({SHORTCUT_DIALOG})" in actions, "Home shortcut editor is unreachable")
    theme_buttons = controls(read_xml(f"Custom_{THEME_DIALOG}_Blinkie"))
    shortcuts = controls(read_xml(f"Custom_{SHORTCUT_DIALOG}_Blinkie"))
    require([button.findtext("label") for button in theme_buttons.values()] == list(THEMES),
            "Incorrect theme chooser entries")
    for theme, button in zip(THEMES, theme_buttons.values()):
        require([action.text for action in button.findall("onclick")] == [
            f"Skin.SetString({THEME_SETTING},{THEME_VALUES[theme]})", f"Dialog.Close({THEME_DIALOG})"
        ], f"Incorrect selection handler for {theme}")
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
    shared_image = next((node for node in home.findall("./controls/control[@type='image']")
                         if node.findtext("texture") == f"blinkie/{SHARED_LOGO}"), None)
    if release and shared_image is not None:
        require(shared_image.find("visible") is None and shared_image.findtext("aspectratio") == "keep",
                "Monty Vision must be visible across themes without stretching")
    home_background = home.find("./controls/control/control/texture")
    require(home_background is not None and home_background.text == "$VAR[BlinkieHomeArtwork]",
            "Missing full-screen Home background")
    for index, (_, _, icon, _) in enumerate(HOME_ENTRIES):
        button = buttons[str(HOME_BASE + index)]
        for texture in (f"icons/{icon}.png", button.findtext("texturefocus"), button.findtext("texturenofocus")):
            require(f"{addon_id}/media/{texture}" in archive.namelist(), f"Missing Home texture {texture}")
    require("ActivateWindow(1170)" in actions, "Viewing hub unreachable")
    hub = read_xml("Custom_1170_Blinkie")
    controls(hub)
    require(hub.findtext("./controls/control[@id='9280']/content") ==
            "special://skin/playlists/blinkie_recent_movies.xsp", "Missing native recent movie widget")
    variables = read_xml("Includes")
    for name in ("BlinkieWallpaper", "BlinkieAccent", "BlinkieBackground"):
        values = variables.findall(f"./variable[@name='{name}']/value")
        require(len(values) == len(THEMES) + 1, f"{name} needs three values and a fallback")
        require(all(THEME_SETTING in value.get("condition", "") for value in values[:-1]),
                f"{name} is not driven by the shared theme setting")
        if name == "BlinkieWallpaper":
            for value in values:
                require(f"{addon_id}/media/{value.text}" in archive.namelist(), f"Missing {value.text}")

    entries = set(archive.namelist())
    for name in sorted(entries):
        if name.startswith(f"{addon_id}/media/blinkie/") and name.endswith((".jpg", ".png")):
            with Image.open(BytesIO(archive.read(name))) as image:
                expected = "JPEG" if name.endswith(".jpg") else "PNG"
                require(image.format == expected, f"Unexpected image format for {name}")
                image.verify()
            with Image.open(BytesIO(archive.read(name))) as image:
                image.load()
    for packaged, original in {
        "blinkie-home.png": "Blinkie-Kodi-Approved-Master.png",
        "blinkie-logo.png": "Blinkie-Kodi-Approved-Cartoon-Master.png",
        SHARED_LOGO: "Monty-Vision-Official-Master.jpeg",
    }.items():
        approved = OUT.parent / "artwork" / "approved" / original
        require(archive.read(f"{addon_id}/media/blinkie/{packaged}") == approved.read_bytes(),
                f"Package does not contain the exact owner master: {packaged}")
    home_art = variables.find("./variable[@name='BlinkieHomeArtwork']")
    native_art = variables.find("./variable[@name='BlinkieNativeArtwork']")
    require(home_art is not None and native_art is not None, "Missing category artwork variables")
    for artwork in (home_art, native_art):
        for value in artwork.findall("value[@condition]"):
            require(f"{addon_id}/media/{value.text}" in entries, f"Missing category artwork {value.text}")
    for index, (_, category, _, _) in enumerate(HOME_ENTRIES):
        if not category:
            continue
        for theme in THEMES:
            path = f"blinkie/{CATEGORY_ART[theme, category]}"
            if f"{addon_id}/media/{path}" in entries:
                require(any(value.text == path and f"Control.HasFocus({HOME_BASE + index})" in value.get("condition", "")
                            for value in home_art.findall("value")), f"Missing focus condition for {path}")
    if publish:
        required_art = {path for (_, category), path in CATEGORY_ART.items()
                        if category in CATEGORIES}
        required_art.update(("blinkie-home.png", "blinkie-logo.png"))
        missing_art = sorted(name for name in required_art if f"{addon_id}/media/blinkie/{name}" not in entries)
        require(not missing_art, "Approved artwork required for publication: " + ", ".join(missing_art))

    required_logos = {THEMES["Monty Racing"][1], THEMES["Helios Gate"][1], SHARED_LOGO}
    required_logos.add(THEMES["Blinkie Kodi"][1])
    home_textures = {control.findtext("texture") for control in home.findall("./controls/control")}
    missing_logos = sorted(
        name for name in required_logos
        if (f"{addon_id}/media/blinkie/{name}" not in archive.namelist()
            or f"blinkie/{name}" not in home_textures)
    )
    if release:
        require(not missing_logos, f"Missing release branding: {', '.join(missing_logos)}")
    elif missing_logos:
        print(f"Preview only. Release branding pending: {', '.join(missing_logos)}")


def main(output, release=False, publish=False):
    index = output / "addons.xml"
    require(hashlib.md5(index.read_bytes()).hexdigest() ==
            (output / "addons.xml.md5").read_text().strip(), "Repository checksum mismatch")
    catalogue = ET.parse(index).getroot()
    require(catalogue.tag == "addons", "Kodi requires an addons root element")
    addons = list(catalogue)
    require({addon.get("id") for addon in addons} == {"skin.blinkie", "repository.blinkie"},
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
            else:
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
    print("Validated ZIPs, repository indexes and checksums, Home, theme assets, and destination settings.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    main(args.output, args.release, args.publish)
