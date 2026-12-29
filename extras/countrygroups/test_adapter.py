"""Mock Kodi/SlyGuy calls; exercise the same adapter entry point and file paths."""
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ADDON = Path(__file__).parent / "plugin.program.blinkie.countrygroups"
sys.path.insert(0, str(ADDON))


class AdapterTests(unittest.TestCase):
    def test_success_then_failure_keeps_prior_file(self):
        original = '#EXTM3U\n#EXTINF:-1 tvg-id="au1" group-title="News",Station\nplugin://slyguy.samsung.tv.plus/?_=play&id=au1'
        metadata = {"regions": {"au": {"name": "Australia", "channels": {"au1": {}}}}}
        def run_plugin(url):
            self.assertEqual(urlsplit(url).netloc, "slyguy.samsung.tv.plus")
            query = parse_qs(urlsplit(url).query)
            self.assertEqual(query["_"], ["playlist"])
            Path(query["output"][0]).write_text(original)
        def identity(*args, **kwargs):
            return lambda fn: fn
        fake = types.SimpleNamespace(plugin=types.SimpleNamespace(route=identity, merge=identity))
        with patch.dict(sys.modules, {
            "slyguy": fake,
            "slyguy.exceptions": types.SimpleNamespace(PluginError=RuntimeError),
            "slyguy.log": types.SimpleNamespace(log=types.SimpleNamespace(info=lambda _: None)),
            "slyguy.session": types.SimpleNamespace(Session=lambda: types.SimpleNamespace(gz_json=lambda _: metadata)),
            "slyguy.util": types.SimpleNamespace(run_plugin=run_plugin)
        }):
            spec = importlib.util.spec_from_file_location("adapter_test", ADDON / "default.py")
            adapter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(adapter)
            with tempfile.TemporaryDirectory() as tmp:
                output = Path(tmp) / "merge output.m3u8"
                adapter.playlist(str(output))
                expected = original.replace('group-title="News"', 'group-title="News;Australia;Source: Samsung TV Plus"')
                self.assertEqual(output.read_text(), expected)
                with patch.object(adapter, "run_plugin", side_effect=RuntimeError("simulated error")):
                    with self.assertRaises(RuntimeError):
                        adapter.playlist(str(output))
                self.assertEqual(output.read_text(), expected)
                self.assertEqual(list(Path(tmp).iterdir()), [output])


if __name__ == "__main__":
    unittest.main()
