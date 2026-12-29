import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "plugin.program.blinkie.countrygroups"))
from grouping import add_country_groups, region_index


class GroupingTests(unittest.TestCase):
    def setUp(self):
        self.index = region_index({"regions": {
            "au": {"name": "Australia", "channels": {"au1": {}, "both": {}}},
            "nz": {"name": "New Zealand", "channels": {"nz1": {}, "both": {}}},
            "all": {"name": "All", "channels": {"au1": {}}},
        }})

    def test_groups_only(self):
        source = '#EXTM3U\r\n#EXTINF:-1 tvg-id="au1" tvg-name="News, local" group-title="News",News, local\r\nplugin://original/au\r\n#EXTINF:-1 tvg-id="nz1" group-title="Sport",TV\r\nplugin://original/nz'
        result, matched, total = add_country_groups(source, self.index)
        self.assertEqual((matched, total), (2, 2))
        self.assertEqual(result, source.replace('group-title="News"', 'group-title="News;Australia"').replace('group-title="Sport"', 'group-title="Sport;New Zealand"'))

    def test_shared_unknown_and_idempotent(self):
        source = '#EXTM3U\n#EXTINF:-1 tvg-id="both",Shared\nurl\n#EXTINF:-1 tvg-id="unknown" group-title="Kids",Unknown\nurl'
        result, matched, total = add_country_groups(source, self.index)
        self.assertEqual((matched, total), (1, 2))
        self.assertIn('group-title="Australia;New Zealand",Shared', result)
        self.assertTrue(result.endswith('group-title="Kids",Unknown\nurl'))
        self.assertEqual(add_country_groups(result, self.index)[0], result)

    def test_refuse_no_matches(self):
        for source in ('', '#EXTM3U', '#EXTM3U\n#EXTINF:-1 tvg-id="unknown",Unknown\nurl'):
            with self.assertRaises(ValueError):
                add_country_groups(source, self.index)

    def test_invalid_index(self):
        with self.assertRaises(ValueError):
            region_index({"regions": {}})

    def test_group_already_present(self):
        source = '#EXTM3U\n#EXTINF:-1 tvg-id="au1" group-title="News;Australia",News\nurl'
        self.assertEqual(add_country_groups(source, self.index)[0], source)


if __name__ == "__main__":
    unittest.main()
