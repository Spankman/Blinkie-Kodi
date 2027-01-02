import datetime as dt
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).parent / "script.blinkie.setup"))
import news_ticker as n

NOW = dt.datetime(2027,1,2,0,tzinfo=dt.timezone.utc).timestamp()
RSS = b"<rss><channel><item><title>Test headline [B]</title><pubDate>Sat, 02 Jan 2027 00:00:00 GMT</pubDate></item><item><title>Old story</title><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item></channel></rss>"
WX = json.dumps({"current":{"time":"2027-01-02T10:00","temperature_2m":28,"weather_code":2},"daily":{"time":["2027-01-02"],"temperature_2m_min":[22],"temperature_2m_max":[30]}}).encode()

class TickerTests(unittest.TestCase):
    def test_headlines(self):
        self.assertEqual(n.headlines(RSS,NOW),["Test headline B"])
    def test_weather(self):
        self.assertIn("Yeppoon 28°C",n.weather(WX,NOW))
        self.assertIn("open-meteo.com",n.weather(WX,NOW))
    def test_stale_weather(self):
        with self.assertRaises(ValueError): n.weather(WX,NOW+10000)
    def test_invalid_xml(self):
        with self.assertRaises(ValueError): n.headlines(b"<!DOCTYPE rss><rss/>",NOW)
    def test_partial_failure(self):
        def get(url):
            if url==n.SPORT: raise TimeoutError
            return WX if url==n.WEATHER else RSS
        result=n.collect(threading.Event(),get,NOW)
        self.assertIn("SBS News",result)
        self.assertIn("Yeppoon 28°C",result)
        self.assertIn("SPORT  ·  Feed temporarily unavailable",result)
    def test_stop(self):
        stop=threading.Event();stop.set()
        self.assertEqual(n.collect(stop,lambda u:self.fail(),NOW),"")
    def test_refresh_keeps_same_text_stable_and_updates_changed_feed(self):
        stop=threading.Event()
        published=[]
        def wait(seconds):
            self.assertEqual(seconds,600)
            if len(published)==2:
                stop.set()
        with patch.object(stop,"wait",side_effect=wait), patch.object(n,"collect",side_effect=["first","first","updated"]):
            n.run(stop,published.append)
        self.assertEqual(published,["first","updated"])

    def test_geometry(self):
        root=ET.parse(Path(__file__).parent/"script.blinkie.setup/resources/skins/default/1080i/MontyDashboard.xml").getroot()
        ctrls=root.find("controls")
        ticker=[c for c in ctrls if c.findtext("label")=="$INFO[Window.Property(MontyNewsText)]"]
        self.assertEqual(len(ticker),1)
        self.assertEqual(ticker[0].get("type"),"fadelabel")
        self.assertEqual(len(ticker[0].findall("label")),2)
        self.assertEqual(ticker[0].findtext("scrollout"),"true")
        self.assertEqual(ticker[0].findtext("pauseatend"),"0")
        self.assertEqual(ticker[0].findtext("scrollspeed"),"55")
        self.assertTrue(any(c.findtext("label")=="Smart Tipping Slip  |  Public Monty Selections" for c in ctrls))
        strip=[c for c in ctrls if "MontyNewsTicker" in c.findtext("visible","") and c.findtext("top")=="998"]
        self.assertEqual(len(strip),2)
        for c in ctrls:
            if c.get("type")=="button" and c.get("id")!="124":
                self.assertLessEqual(int(c.findtext("top","0"))+int(c.findtext("height","0")),998)
        logos=[c for c in ctrls if c.findtext("texture")=="monty-vision-official.jpg"]
        self.assertTrue(any(c.findtext("left")=="34" for c in logos))
        self.assertTrue(all("full" in c.findtext("visible","") for c in logos))

if __name__=="__main__": unittest.main()

