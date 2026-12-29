"""Build and validate the optional Kodi add-on ZIP."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parent
addon = root / "plugin.program.blinkie.countrygroups"
manifest = ET.parse(addon / "addon.xml").getroot()
assert manifest.get("id") == addon.name
json.loads((addon / ".iptv_merge").read_text())
output = root / (addon.name + "-" + manifest.get("version") + ".zip")
files = ["addon.xml", ".iptv_merge", "default.py", "grouping.py"]
with ZipFile(output, "w", ZIP_DEFLATED) as archive:
    for file in files:
        if file.endswith(".py"):
            compile((addon / file).read_text(), file, "exec")
        archive.write(addon / file, addon.name + "/" + file)
with ZipFile(output) as archive:
    assert archive.testzip() is None
    assert set(archive.namelist()) == {addon.name + "/" + file for file in files}
print(output)
