"""Build Blinkie Media Centre from a locally supplied Kodi 21.2 Estuary tree.
Usage: python tools/build.py /path/to/skin.estuary
No network access or third-party addon installation.
"""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
import xml.etree.ElementTree as ET

from skin import apply_skin
from artwork import monty_dashboard_media
from setup_skin import apply_setup

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs"
VERSION = "0.9.6"
REPOSITORY_VERSION = "0.2.1"
REPOSITORY_URL = "https://spankman.github.io/Blinkie-Kodi/"
REPOSITORY_INDEX = f"catalogue-{REPOSITORY_VERSION}/addons.xml"
GROUP_INSTALLERS = tuple(
    f"plugin.program.blinkie.{name}-0.4.3.zip"
    for name in ("countrygroups", "au.groups", "nz.groups", "kayo.groups")
)

SETUP_ID = "script.blinkie.setup"
SETUP_VERSION = ET.parse(ROOT / "extras" / "setup" / SETUP_ID / "addon.xml").getroot().get("version")
SETUP_ZIP = f"{SETUP_ID}-{SETUP_VERSION}.zip"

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
        original.set("provider-name", "Blinkie Kodi, based on Estuary by phil65 and Ichabod Fletchman")
        metadata = original.find("./extension[@point='xbmc.addon.metadata']")
        for child in list(metadata):
            if child.tag in {"summary", "description", "disclaimer", "source"}:
                metadata.remove(child)
        ET.SubElement(metadata, "source").text = "https://github.com/Spankman/Blinkie-Kodi"
        ET.SubElement(metadata, "summary", lang="en_GB").text = "Blinkie Media Centre for Kodi Omega"
        ET.SubElement(metadata, "description", lang="en_GB").text = "Blinkie, Scooter and Chilli themed Kodi Omega skin with home shortcuts to your installed add-ons, including The Crew. Based on Estuary."
        # Preserve upstream license and artwork attribution.
        assets = metadata.find("assets")
        for screenshot in assets.findall("screenshot"):
            assets.remove(screenshot)
        ET.SubElement(original.find("requires"), "import", addon=SETUP_ID, version=SETUP_VERSION)
        ET.ElementTree(original).write(skin / "addon.xml", encoding="utf-8", xml_declaration=True)
        apply_skin(skin, ROOT / "artwork")
        apply_setup(skin / "xml")
        for xml_file in skin.rglob("*.xml"):
            ET.parse(xml_file)
        package(skin, OUT / "skin.blinkie" / f"skin.blinkie-{VERSION}.zip")
        repo = Path(tmp) / "repository.blinkie"
        repo.mkdir()
        addon = ET.Element("addon", id="repository.blinkie", name="Blinkie Repository", version=REPOSITORY_VERSION, **{"provider-name":"Blinkie Kodi"})
        requires = ET.SubElement(addon, "requires")
        ET.SubElement(requires, "import", addon="xbmc.addon", version="12.0.0")
        ext = ET.SubElement(addon, "extension", point="xbmc.addon.repository")
        directory = ET.SubElement(ext, "dir")
        ET.SubElement(directory, "info").text = REPOSITORY_URL + REPOSITORY_INDEX
        ET.SubElement(directory, "checksum", verify="sha256").text = REPOSITORY_URL + REPOSITORY_INDEX + ".sha256"
        ET.SubElement(directory, "datadir").text = REPOSITORY_URL.rstrip("/")
        meta = ET.SubElement(addon, "extension", point="xbmc.addon.metadata")
        ET.SubElement(meta, "summary", lang="en_GB").text = "Blinkie skin repository"
        ET.SubElement(meta, "platform").text = "all"
        ET.ElementTree(addon).write(repo / "addon.xml", encoding="utf-8", xml_declaration=True)
        package(repo, OUT / "repository.blinkie" / f"repository.blinkie-{REPOSITORY_VERSION}.zip")
        shutil.copyfile(OUT / "repository.blinkie" / f"repository.blinkie-{REPOSITORY_VERSION}.zip", OUT / f"repository.blinkie-{REPOSITORY_VERSION}.zip")
        # Package all local companions into the normal Kodi repository catalogue
        # and retain root ZIP links for users who prefer Install from zip.
        companion = ROOT / "extras" / "countrygroups"
        setup = ROOT / "extras" / "setup"
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(companion), "-v"], check=True)
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(setup), "-v"], check=True)
        subprocess.run([sys.executable, str(companion / "package.py")], check=True)
        setup_dir = Path(tmp) / SETUP_ID
        shutil.copytree(setup / SETUP_ID, setup_dir, ignore=shutil.ignore_patterns("__pycache__"))
        (setup_dir / "resources").mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "extras" / "keymaps" / "blinkie-live-tv-back.xml",
                        setup_dir / "resources" / "blinkie-live-tv-back.xml")
        monty_dashboard_media(setup_dir / "resources/skins/default/media", ROOT / "artwork/approved/Monty-Vision-Official-Master.jpeg")
        package(setup_dir, OUT / SETUP_ID / SETUP_ZIP)
        shutil.copyfile(OUT / SETUP_ID / SETUP_ZIP, OUT / SETUP_ZIP)
        index = ET.Element("addons")
        index.extend([original, addon, ET.parse(setup_dir / "addon.xml").getroot()])
        for name in GROUP_INSTALLERS:
            groups_id = name.rsplit("-", 1)[0]
            folder = OUT / groups_id
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(companion / name, folder / name)
            shutil.copyfile(folder / name, OUT / name)
            with zipfile.ZipFile(folder / name) as archive:
                index.append(ET.fromstring(archive.read(groups_id + "/addon.xml")))
        ET.ElementTree(index).write(OUT / "addons.xml", encoding="utf-8", xml_declaration=True)
        (OUT / "addons.xml.md5").write_text(hashlib.md5((OUT / "addons.xml").read_bytes()).hexdigest())
        current_index = OUT / REPOSITORY_INDEX
        current_index.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OUT / "addons.xml", current_index)
        current_index.with_suffix(".xml.sha256").write_text(
            hashlib.sha256(current_index.read_bytes()).hexdigest() + "\n", encoding="ascii"
        )
        installer = f"repository.blinkie-{REPOSITORY_VERSION}.zip"
        group_listing = "".join(
            f'<tr><td><a href="{name}">{name}</a></td>'
            f'<td align="right">{(OUT / name).stat().st_size} B</td></tr>\n'
            for name in (*GROUP_INSTALLERS, SETUP_ZIP)
        )
        # Kodi lists HTTP links whose visible text exactly matches the relative href.
        (OUT / "index.html").write_text(
            '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
            '<title>Blinkie Kodi Repository</title></head><body>\n'
            '<h1>Blinkie Kodi Repository</h1>\n<table>\n'
            f'<tr><td><a href="{installer}">{installer}</a></td>'
            f'<td align="right">{(OUT / installer).stat().st_size} B</td></tr>\n'
            f'{group_listing}'
            '</table>\n</body></html>\n',
            encoding="utf-8",
        )
        (OUT / ".nojekyll").touch()

if __name__ == "__main__":
    main()




