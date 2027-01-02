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
            for base in set([v for _,v in SWATCHES]+[STYLES[style][1]]):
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
    def test_trackside_broadcast_palette(self):
        from appearance import TRACKSIDE_WHITE, STYLES
        p=palette(TRACKSIDE_WHITE,"trackside")
        self.assertEqual(STYLES["trackside"][1],TRACKSIDE_WHITE)
        self.assertEqual(p["Surface"],"FFFFFF")
        r,g,b=bytes.fromhex(p["Focus"])
        self.assertGreater(g,r+90)
        self.assertGreater(g,b+70)
        self.assertGreaterEqual(contrast("FFFFFF","006B32"),4.5)
        with self.assertRaises(ValueError): palette(TRACKSIDE_WHITE,"classic")
    def test_trackside_two_tone_textures(self):
        from appearance import STYLES, bevel_fill
        for base in [v for _,v in SWATCHES]+[STYLES["trackside"][1]]:
            p=palette(base,"trackside")
            for fill in (p["Background"],p["Surface"],p["Focus"]):
                for y in (0,31,32,63):
                    face=bevel_fill(fill,y)
                    for role in ("Ink","Muted","Gold","Blue","Green","Maroon","Charcoal"):
                        self.assertGreaterEqual(contrast(p[role],face),4.5,(base,role,y))
            with tempfile.TemporaryDirectory() as d:
                write_tiles(Path(d),p,"trackside")
                for filename,role in (("tile","Surface"),("focus","Focus"),("panel","Surface"),("bar","Background")):
                    with Image.open(Path(d)/(filename+".png")) as im:
                        for y in (14,31,32,48):
                            self.assertEqual(im.getpixel((32,y)),tuple(bytes.fromhex(bevel_fill(p[role],y)))+(255,))
                        self.assertNotEqual(im.getpixel((32,14)),im.getpixel((32,48)))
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

class StylePersistenceTests(unittest.TestCase):
    def test_migration_cancel_and_classic_restore(self):
        """Exercise the real dialog's click handlers using fake Kodi settings."""
        from appearance import PREFIX, launch
        from unittest.mock import patch
        from types import SimpleNamespace
        settings={PREFIX+"Custom":True,PREFIX+"Background":"FFDDE9F0"}
        commands=[]
        clicks=[]
        class Dialog:
            def __init__(self,*args): self.properties={}
            def setProperty(self,key,value): self.properties[key]=value
            def close(self): pass
            def doModal(self):
                self.onInit()
                for cid in clicks: self.onClick(cid)
        def builtin(command, wait):
            commands.append(command)
            action,body=command.split("(",1)
            key,_,value=body[:-1].partition(",")
            if action=="Skin.Reset":settings.pop(key,None)
            elif action=="Skin.SetBool":settings[key]=True
            elif action=="Skin.SetString":settings[key]=value
            else:raise AssertionError(command)
        def info(query):
            return settings.get(query.removeprefix("Skin.String(").removesuffix(")"),"")
        with tempfile.TemporaryDirectory() as folder, patch.dict(sys.modules,{
                "xbmc":SimpleNamespace(executebuiltin=builtin,getInfoLabel=info,getCondVisibility=lambda _:bool(settings.get(PREFIX+"Custom"))),
                "xbmcgui":SimpleNamespace(WindowXMLDialog=Dialog),
                "xbmcaddon":SimpleNamespace(Addon=lambda:SimpleNamespace(getAddonInfo=lambda _:folder)),
                "xbmcvfs":SimpleNamespace(translatePath=lambda p:p)}):
            original=dict(settings)
            clicks[:]=[134,125] # preview Trackside; cancel
            launch()
            self.assertEqual(settings,original)
            self.assertEqual(commands,[])
            clicks[:]=[134,124] # Trackside
            launch()
            self.assertEqual(settings[PREFIX+"Style"],"trackside")
            self.assertEqual(settings[PREFIX+"ClassicBase"],"DDE9F0")
            self.assertTrue((Path(folder)/"appearance/v3-trackside-F6FAF7/tile.png").is_file())
            clicks[:]=[132,108,124] # Coastal, alternate approved background
            launch()
            self.assertEqual(settings[PREFIX+"Style"],"coastal")
            self.assertEqual(settings[PREFIX+"Base"],"E0EEE8")
            self.assertEqual(settings[PREFIX+"ClassicBase"],"DDE9F0")
            clicks[:]=[130,124] # Classic: restore owner's old Mist Blue
            launch()
            self.assertEqual(settings[PREFIX+"Style"],"classic")
            self.assertEqual(settings[PREFIX+"Background"],"FFDDE9F0")
            self.assertEqual(settings[PREFIX+"Base"],"DDE9F0")
            clicks[:]=[123,124] # explicit factory reset
            launch()
            self.assertEqual(settings[PREFIX+"Style"],"classic")
            self.assertNotIn(PREFIX+"Custom",settings)
            self.assertEqual(settings[PREFIX+"ClassicBase"],"E8E8E8")
