"""Build an experimental Blinkie skin from a locally supplied Kodi 21.2 Estuary tree.
Usage: python tools/build.py /path/to/skin.estuary
No network access or third-party addon installation.
"""
import hashlib
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"
VERSION = "0.1.0"

def package(folder, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(folder.parent))

def main():
    source = Path(sys.argv[1]).resolve()
    original = ET.parse(source / "addon.xml").getroot()
    if original.get("id") != "skin.estuary":
        raise ValueError("Expected original Estuary source")
    gui = original.find("./requires/import[@addon='xbmc.gui']")
    if gui is None or gui.get("version") != "5.17.0":
        raise RuntimeError("Unexpected Kodi Omega skin API")
    with tempfile.TemporaryDirectory() as tmp:
        skin = Path(tmp) / "skin.blinkie"
        shutil.copytree(source, skin, ignore=shutil.ignore_patterns(".git"))
        original.set("id", "skin.blinkie")
        original.set("name", "Blinkie Media Centre")
        original.set("version", VERSION)
        original.set("provider-name", "Blinkie Kodi; based on Estuary by phil65 and Ichabod Fletchman")
        metadata = original.find("./extension[@point='xbmc.addon.metadata']")
        for child in list(metadata):
            if child.tag in {"summary", "description", "disclaimer", "source"}:
                metadata.remove(child)
        ET.SubElement(metadata, "source").text = "https://github.com/Spankman/Blinkie-Kodi"
        ET.SubElement(metadata, "summary", lang="en_GB").text = "Experimental Blinkie Media Centre skin"
        ET.SubElement(metadata, "description", lang="en_GB").text = "Modified Estuary for Kodi Omega. Upstream authors and licenses retained. Prototype only."
        # Preserve upstream license and artwork attribution.
        ET.ElementTree(original).write(skin / "addon.xml", encoding="utf-8", xml_declaration=True)
        colors = skin / "colors"
        default = colors / "defaults.xml"
        if not default.exists():
            raise RuntimeError("Upstream default palette missing")
        if default.exists():
            for theme, (accent, background, secondary) in {"Monty": ("FFD4AF37", "FF101014", "332E2410"), "Helios Gate": ("FFEEAD55", "FF080F24", "33416DAD"), "Blinkie": ("FFE4B66D", "FF201A17", "335E3920")}.items():
                palette = ET.parse(default)
                changed = 0
                for color in palette.getroot().findall("color"):
                    name = color.get("name", "").lower()
                    values = {"blue": accent, "selected": accent, "button_focus": accent, "button_alt_focus": "80" + accent[2:], "primary_background": background, "secondary_background": secondary}
                    if name in values:
                        color.text = values[name]
                        changed += 1
                if changed != 6:
                    raise RuntimeError(f"{theme}: no matching upstream accent entries; inspect palette")
                print(f"{theme}: {changed} palette entries changed")
                palette.write(colors / (theme + ".xml"), encoding="utf-8", xml_declaration=True)
        # Validate every skin XML document before packaging.
        for xml_file in skin.rglob("*.xml"):
            ET.parse(xml_file)
        # Preserve upstream navigation and add a non-interactive home brand.
        home = skin / "xml" / "Home.xml"
        tree = ET.parse(home)
        controls = tree.getroot().find("controls")
        if controls is None:
            raise RuntimeError("Unexpected Home.xml structure")
        brand = ET.SubElement(controls, "control", type="label")
        for tag, value in {"left":"30", "top":"1015", "width":"400", "height":"40", "font":"font12", "textcolor":"blue", "label":"BLINKIE MEDIA CENTRE", "visible":"!Player.HasMedia"}.items():
            ET.SubElement(brand, tag).text = value
        # Optional custom wallpaper selected independently of the colour palette.
        wallpaper = ET.Element("control", type="image")
        for tag, value in {"left":"0", "top":"0", "width":"1920", "height":"1080", "aspectratio":"scale", "texture":"$INFO[Skin.String(BlinkieWallpaper)]", "visible":"!Player.HasMedia + !String.IsEmpty(Skin.String(BlinkieWallpaper))"}.items():
            ET.SubElement(wallpaper, tag).text = value
        background = next((i for i, node in enumerate(controls) if node.tag == "include" and node.text == "DefaultBackground"), None)
        if background is None:
            raise RuntimeError("Home background anchor missing")
        controls.insert(background + 2, wallpaper)
        # Bundled artwork is optional until approved assets are available.
        artwork_dir = ROOT / "artwork"
        for theme, filename in (("Monty", "monty.jpg"), ("Helios Gate", "helios.jpg"), ("Blinkie", "blinkie.jpg")):
            asset = artwork_dir / filename
            if not asset.is_file():
                continue
            target = skin / "media" / "blinkie" / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(asset, target)
            image = ET.Element("control", type="image")
            for tag, value in {"left":"0", "top":"0", "width":"1920", "height":"1080", "aspectratio":"scale", "texture":"blinkie/" + filename, "visible":f"!Player.HasMedia + String.IsEmpty(Skin.String(BlinkieWallpaper)) + String.IsEqual(Skin.String(BlinkieArtwork),{theme})"}.items():
                ET.SubElement(image, tag).text = value
            controls.insert(background + 2, image)
        # Theme-specific logos remain above the wallpaper and never take focus.
        for theme, filename in (("Monty", "monty.png"), ("Helios Gate", "helios.png"), ("Blinkie", "blinkie.png")):
            asset = artwork_dir / filename
            if not asset.is_file():
                continue
            target = skin / "media" / "blinkie" / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(asset, target)
            logo = ET.SubElement(controls, "control", type="image")
            for tag, value in {"left":"1450", "top":"40", "width":"400", "height":"160", "aspectratio":"keep", "texture":"blinkie/" + filename, "visible":f"!Player.HasMedia + String.IsEqual(Skin.String(BlinkieArtwork),{theme})"}.items():
                ET.SubElement(logo, tag).text = value
        tree.write(home, encoding="utf-8", xml_declaration=True)
        settings = skin / "xml" / "SkinSettings.xml"
        settings_tree = ET.parse(settings)
        group = settings_tree.getroot().find(".//control[@id='600']")
        if group is None:
            raise RuntimeError("Background settings group missing")
        for cid, label, action in (("19601", "Choose custom home wallpaper", "Skin.SetImage(BlinkieWallpaper)"), ("19602", "Reset custom home wallpaper", "Skin.Reset(BlinkieWallpaper)"), ("19603", "Monty artwork", "Skin.SetString(BlinkieArtwork,Monty)"), ("19604", "Helios Gate artwork", "Skin.SetString(BlinkieArtwork,Helios Gate)"), ("19605", "Blinkie artwork", "Skin.SetString(BlinkieArtwork,Blinkie)"), ("19606", "Disable bundled artwork", "Skin.Reset(BlinkieArtwork)")):
            if cid in {"19603", "19604", "19605"}:
                stem = {"19603":"monty", "19604":"helios", "19605":"blinkie"}[cid]
                if not all((artwork_dir / (stem + suffix)).is_file() for suffix in (".jpg", ".png")):
                    continue
            if settings_tree.getroot().find(f".//control[@id='{cid}']") is not None:
                raise RuntimeError("Settings control ID collision")
            button = ET.SubElement(group, "control", type="button", id=cid)
            for tag, value in {"label":label, "include":"DefaultSettingButton", "onclick":action}.items():
                ET.SubElement(button, tag).text = value
            if cid in {"19603", "19604", "19605"}:
                ET.SubElement(button, "onclick").text = "Skin.Reset(BlinkieWallpaper)"
        settings_tree.write(settings, encoding="utf-8", xml_declaration=True)
        ET.parse(home)
        ET.parse(settings)
        for theme in ("Monty", "Helios Gate", "Blinkie"):
            assert (colors / (theme + ".xml")).is_file()
        package(skin, OUT / "skin.blinkie" / f"skin.blinkie-{VERSION}.zip")
        repo = Path(tmp) / "repository.blinkie"
        repo.mkdir()
        base = "https://spankman.github.io/Blinkie-Kodi/"
        addon = ET.Element("addon", id="repository.blinkie", name="Blinkie Repository", version=VERSION, **{"provider-name":"Blinkie Kodi"})
        ext = ET.SubElement(addon, "extension", point="xbmc.addon.repository")
        directory = ET.SubElement(ext, "dir")
        ET.SubElement(directory, "info", compressed="false").text = base + "addons.xml"
        ET.SubElement(directory, "checksum").text = base + "addons.xml.md5"
        ET.SubElement(directory, "datadir", zip="true").text = base
        meta = ET.SubElement(addon, "extension", point="xbmc.addon.metadata")
        ET.SubElement(meta, "summary", lang="en_GB").text = "Blinkie skin repository"
        ET.SubElement(meta, "platform").text = "all"
        ET.ElementTree(addon).write(repo / "addon.xml", encoding="utf-8", xml_declaration=True)
        package(repo, OUT / "repository.blinkie" / f"repository.blinkie-{VERSION}.zip")
        shutil.copyfile(OUT / "repository.blinkie" / f"repository.blinkie-{VERSION}.zip", OUT / f"repository.blinkie-{VERSION}.zip")
        index = ET.Element("addons")
        index.extend([original, addon])
        ET.ElementTree(index).write(OUT / "addons.xml", encoding="utf-8", xml_declaration=True)
        (OUT / "addons.xml.md5").write_text(hashlib.md5((OUT / "addons.xml").read_bytes()).hexdigest())
        (OUT / "index.html").write_text(f'<html><body><a href="repository.blinkie-{VERSION}.zip">Blinkie repository {VERSION}</a></body></html>')
        (OUT / ".nojekyll").touch()

if __name__ == "__main__":
    main()
