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
