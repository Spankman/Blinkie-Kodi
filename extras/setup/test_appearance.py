import sys
from pathlib import Path
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent/"script.blinkie.setup"))
from appearance import palette, contrast, normalize, SWATCHES, write_tiles
from PIL import Image

class AppearanceTests(unittest.TestCase):
    def test_contrast(self):
        colours=[v for _,v in SWATCHES]
        self.assertEqual(len(set(colours)),10)
        for colour in colours:
            p=palette(colour)
            self.assertEqual(p["Ink"],"101010")
            for surface in ("Background","Surface","Row","Focus"):
                for role in ("Ink","Muted","Gold","Blue","Green","Maroon","Charcoal"):
                    self.assertGreaterEqual(contrast(p[role],p[surface]),4.5,(colour,role,surface))
                for role in ("Rule","Disabled"):
                    self.assertGreaterEqual(contrast(p[role],p[surface]),3,(colour,role,surface))
    def test_validation(self):
        self.assertEqual(normalize("#aabbcc"),"AABBCC")
        for invalid in ("XX","123456,","/tmp/xx","FF000000",""):
            with self.assertRaises(ValueError): normalize(invalid)
    def test_reject_unapproved_backgrounds(self):
        for value in ("000000","101010","FFFFFF","AA0011"):
            with self.assertRaises(ValueError): palette(value)
    def test_tile(self):
        with tempfile.TemporaryDirectory() as d:
            p=palette("DDE9F0")
            write_tiles(Path(d),p)
            for name,role in (("tile","Surface"),("focus","Focus"),("panel","Surface"),("bar","Background")):
                with Image.open(Path(d)/(name+".png")) as im:
                    self.assertEqual(im.getpixel((32,32)),tuple(bytes.fromhex(p[role]))+(255,))


class NamedStyleTests(unittest.TestCase):
    def test_all_styles_and_palettes_contrast(self):
        from appearance import STYLES
        self.assertEqual(tuple(STYLES),("classic","signature","coastal","grandstand","trackside"))
        for style in STYLES:
            for _,base in SWATCHES:
                p=palette(base,style)
                for surface in ("Background","Surface","Row","Focus"):
                    for role in ("Ink","Muted","Gold","Blue","Green","Maroon","Charcoal"):
                        self.assertGreaterEqual(contrast(p[role],p[surface]),4.5,(style,base,role,surface))
                    for role in ("Rule","Disabled"):
                        self.assertGreaterEqual(contrast(p[role],p[surface]),3,(style,base,role,surface))
    def test_styles_have_different_tiles(self):
        from appearance import STYLES
        with tempfile.TemporaryDirectory() as d:
            paths=[]
            for style in STYLES:
                folder=Path(d)/style
                write_tiles(folder,palette("F4F2EC",style),style)
                paths.append((folder/"tile.png").read_bytes())
            self.assertEqual(len(set(paths)),5)
    def test_unknown_style_is_rejected(self):
        with self.assertRaises(ValueError):
            palette("F4F2EC","not-a-style")
    def test_style_buttons_have_valid_navigation(self):
        from xml.etree import ElementTree as ET
        path=Path(__file__).resolve().parent/"script.blinkie.setup/resources/skins/default/1080i/Appearance.xml"
        root=ET.parse(path).getroot()
        buttons={int(e.get("id")):e for e in root.findall(".//control[@type='button']")}
        self.assertEqual(set(buttons),set(range(100,110))|{123,124,125,130,131,132,133,134})
        for button in buttons.values():
            for direction in ("up","down","left","right"):
                self.assertIn(int(button.findtext("on"+direction)),buttons)
        for cid in range(130,135):
            self.assertTrue(buttons[cid].findtext("label"))
