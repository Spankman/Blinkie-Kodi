"""Package the Samsung, AU, NZ and optional subscription Kayo adapters.

Each adapter changes just its existing provider's playlist source. No provider
playlist is copied, no new stream is created, and the existing EPG is unchanged.
"""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parent
source = root / "plugin.program.blinkie.countrygroups"
PROVIDERS = [
    ("plugin.program.blinkie.countrygroups", "Blinkie Country Groups", "slyguy.samsung.tv.plus", "0.2.5", "0.86.79", None),
    ("plugin.program.blinkie.au.groups", "Blinkie AU Groups", "plugin.video.au.freeview", "0.20.6", "0.86.79", "Australia"),
    ("plugin.program.blinkie.nz.groups", "Blinkie NZ Groups", "plugin.video.nz.freeview", "0.19.5", "0.86.84", "New Zealand"),
    ("plugin.program.blinkie.kayo.groups", "Blinkie Kayo Groups", "slyguy.kayo.sports", "0.0.7", "0.87.2", "Australia"),
]


def packages():
    outputs = []
    for addon_id, title, provider, provider_version, library_version, country in PROVIDERS:
        manifest = ET.parse(source / "addon.xml").getroot()
        manifest.set("id", addon_id)
        manifest.set("name", title)
        manifest.set("version", "0.4.3")
        manifest.find("./requires/import[@addon='slyguy.samsung.tv.plus']").attrib.update(
            addon=provider, version=provider_version)
        manifest.find("./requires/import[@addon='script.module.slyguy']").set("version", library_version)
        meta = manifest.find("./extension[@point='xbmc.addon.metadata']")
        meta.find("summary").text = "Automatic TV country, sports and genre groups for IPTV Merge"
        meta.find("description").text = "Adds country, Horse Racing, AFL and standard genre groups to existing authorised channels; preserves the EPG and playback links."
        config = {"playlist": "plugin://$ID/?_=playlist&output=$FILE"}
        epgs = {
            "slyguy.samsung.tv.plus": "https://i.mjh.nz/SamsungTVPlus/all.xml.gz",
            "plugin.video.au.freeview": "plugin://plugin.video.au.freeview/?_=epg",
            "plugin.video.nz.freeview": "https://i.mjh.nz/nz/epg.xml.gz",
            "slyguy.kayo.sports": "plugin://slyguy.kayo.sports/?_=epg&output=$FILE",
        }
        config["epg"] = epgs[provider]
        if country is None:
            config["configure"] = "plugin://slyguy.samsung.tv.plus/?_=configure_merge"
        py = (source / "default.py").read_text()
        py = py.replace("PROVIDER = SAMSUNG", "PROVIDER = " + repr("plugin://" + provider + "/?_="))
        py = py.replace("COUNTRY = None", "COUNTRY = " + repr(country))
        source_names = {"slyguy.samsung.tv.plus": "Samsung TV Plus",
                        "plugin.video.au.freeview": "IPTV AU",
                        "plugin.video.nz.freeview": "IPTV NZ",
                        "slyguy.kayo.sports": "Kayo Sports"}
        py = py.replace('SOURCE_NAME = "Samsung TV Plus"', "SOURCE_NAME = " + repr(source_names[provider]))
        py = py.replace('TITLE = "Blinkie Country Groups"', "TITLE = " + repr(title))
        contents = {"addon.xml": ET.tostring(manifest, encoding="utf-8", xml_declaration=True),
                    ".iptv_merge": json.dumps(config).encode(), "default.py": py.encode(),
                    "grouping.py": (source / "grouping.py").read_bytes(),
                    "smart_rules.py": (source / "smart_rules.py").read_bytes()}
        output = root / (addon_id + "-" + manifest.get("version") + ".zip")
        with ZipFile(output, "w", ZIP_DEFLATED) as archive:
            for name, data in contents.items():
                if name.endswith(".py"):
                    compile(data, name, "exec")
                archive.writestr(addon_id + "/" + name, data)
        with ZipFile(output) as archive:
            assert archive.testzip() is None
            assert set(archive.namelist()) == {addon_id + "/" + n for n in contents}
        outputs.append(output)
    return outputs


if __name__ == "__main__":
    for output in packages():
        print(output)
