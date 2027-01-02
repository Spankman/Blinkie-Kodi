import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

class MontyHeaderTests(unittest.TestCase):
    def test_header_logo_is_large_visible_and_separate_from_ticker(self):
        root = ET.parse(Path(__file__).parent / "script.blinkie.setup/resources/skins/default/1080i/MontyDashboard.xml")
        controls = root.findall(".//control")
        logos = [c for c in controls if c.findtext("texture") == "monty-vision-official.jpg"]
        header = next(c for c in logos if c.findtext("left") == "720")
        self.assertGreaterEqual(int(header.findtext("height")), 140)
        self.assertNotIn("MontyNewsTicker", header.findtext("visible"))
        self.assertTrue(all("full" in c.findtext("visible", "") for c in logos))
        self.assertTrue(any(c.findtext("left") == "34" for c in logos))
        clocks = [c for c in controls if c.findtext("label") == "$INFO[System.Time(h:mm xx)]"]
        self.assertEqual(len(clocks), 2)
        self.assertTrue(all(c.findtext("left") == "1490" for c in clocks))
        title = next(c for c in controls if c.findtext("label") == "Monty Racing")
        self.assertEqual(int(clocks[0].findtext("top")) - int(title.findtext("top")), 7)
