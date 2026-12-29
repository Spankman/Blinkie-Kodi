import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "plugin.program.blinkie.countrygroups"))
from grouping import transform

class SportsTests(unittest.TestCase):
    def test_au_nz_kayo(self):
        for name, cid, group in [
            ("Racing.com", "mjh-racing-fast", "Horse Racing"),
            ("Sky Racing #1", "mjh-sky-racing-1", "Horse Racing"),
            ("Trackside 2", "mjh-trackside-2", "Horse Racing"),
            ("FOX FOOTY", "504", "AFL"),
        ]:
            source = f'#EXTM3U\n#EXTINF:-1 tvg-id="{cid}" tvg-chno="504",{name}\nplugin://original/play'
            result, _, _ = transform(source,country="Australia",sports=True)
            self.assertIn(group, result)
            self.assertTrue(result.endswith("plugin://original/play"))
            self.assertEqual(transform(result,country="Australia",sports=True)[0], result)

    def test_provider_group_preserves_name_logo_and_id(self):
        source = '#EXTM3U\n#EXTINF:-1 tvg-id="id" tvg-name="Channel" tvg-logo="logo.png" group-title="News",Channel\nplugin://original/play'
        result, _, _ = transform(source, country="Australia", provider="IPTV AU")
        self.assertEqual(result, source.replace('group-title="News"', 'group-title="News;Australia;Source: IPTV AU"'))
        self.assertEqual(transform(result, country="Australia", provider="IPTV AU")[0], result)

    def test_no_motor_racing_or_generic_sports(self):
        for name in ("Racing America", "Motor Racing", "FOX SPORTS 504", "7", "ESPN"):
            source = f'#EXTM3U\n#EXTINF:-1 tvg-id="unrelated",{name}\nurl'
            result, _, _ = transform(source,country="Australia",sports=True)
            self.assertNotIn("Horse Racing",result)
            self.assertNotIn("AFL",result)

    def test_all_existing_attributes_unchanged(self):
        source = '#EXTM3U\n#EXTINF:-1 tvg-id="mjh-trackside-1" group-title="Sport" tvg-logo="logo" tvg-chno="23",Trackside 1\nurl'
        result, _, _ = transform(source,country="New Zealand",sports=True)
        self.assertEqual(result, source.replace('group-title="Sport"', 'group-title="Sport;Horse Racing;New Zealand"'))
