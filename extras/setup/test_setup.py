import importlib.util
import sys
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SCRIPT = Path(__file__).parent / "script.blinkie.setup" / "default.py"


def load(mock_wait=True):
    modules = {name: MagicMock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}
    with patch.dict(sys.modules, modules):
        spec = importlib.util.spec_from_file_location("blinkie_wizard_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    module.merge_manifest = MagicMock(return_value={"playlist":"plugin://provider/playlist", "epg":"https://example.invalid/epg"})
    module.xbmc.Monitor().abortRequested.return_value = False
    module.xbmc.Monitor().waitForAbort.return_value = False
    if mock_wait:
        module.wait_for_merge = MagicMock(return_value=True)
        module.epg_stamp = MagicMock(return_value=())
    return module


class SetupTests(unittest.TestCase):
    def test_existing_first_run_never_installs(self):
        m = load()
        with patch.object(m, "existing_pvr", return_value=True), patch.object(m, "install") as install, patch.object(m,"setup_provider") as setup:
            m.run(first_run=True)
            install.assert_not_called()
            setup.assert_not_called()

    def test_missing_slyguy_never_installs(self):
        m = load()
        with patch.object(m, "existing_pvr", return_value=False), patch.object(m, "installed", return_value=False), patch.object(m, "install") as install:
            m.run()
            install.assert_not_called()
            m.xbmcgui.Dialog().ok.assert_called_once()

    def test_selected_only_with_preview(self):
        m = load()
        d=m.xbmcgui.Dialog()
        d.yesno.side_effect=[True,False]
        d.select.return_value=0
        with patch.object(m,"existing_pvr",return_value=False),patch.object(m,"installed",return_value=True),patch.object(m,"install") as install,patch.object(m,"setup_provider") as setup,patch.object(m,"rpc",return_value={"channelgroups":[{"label":"Australia"}]}):
            m.run()
            self.assertEqual([a.args[0] for a in install.call_args_list],[m.MERGE,*[a[1] for a in m.SOURCES[:3]]])
            self.assertEqual([a.args[0] for a in setup.call_args_list],[a[1] for a in m.SOURCES[:3]])
            m.xbmc.executebuiltin.assert_any_call("Skin.SetBool(BlinkieLiveTVPreview)")
            self.assertFalse(any("kayo" in a.args[0] for a in install.call_args_list))

    def test_origin_membership_does_not_guess_duplicate_names(self):
        with patch.dict(sys.modules, {"xbmc": MagicMock(), "xbmcgui": MagicMock()}):
            spec=importlib.util.spec_from_file_location("origin_service", SCRIPT.parent / "channelinfo.py")
            m=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
        all_channels=[{"channelid":1,"channel":"Trackside"},{"channelid":2,"channel":"Duplicate"},{"channelid":3,"channel":"Duplicate"},{"channelid":4,"channel":"Unknown"}]
        groups={"channelgroups":[{"label":"New Zealand","channelgroupid":1},{"label":"Source: IPTV NZ","channelgroupid":2},{"label":"Source: Samsung TV Plus","channelgroupid":3}]}
        with patch.object(m,"rpc",return_value=groups),patch.object(m,"channels",side_effect=[all_channels,[all_channels[0],all_channels[1]],[all_channels[0]],[all_channels[1]]]):
            self.assertEqual(m.metadata(), {"Trackside":"New Zealand | IPTV NZ"})

    def test_preview_first_preserves_radio_and_changes_guide(self):
        m=load()
        with patch.object(m,"rpc",side_effect=[{"value":3},{"value":2},True,True]) as rpc:
            m.preview_first()
            self.assertEqual(rpc.call_args_list[2].args, ("Settings.SetSettingValue", {"setting":m.FULLSCREEN_SETTING,"value":2}))
            self.assertEqual(rpc.call_args_list[3].args, ("Settings.SetSettingValue", {"setting":m.SELECT_SETTING,"value":1}))
        with patch.object(m,"rpc",side_effect=[{"value":1},{"value":2},True,False,True]) as rpc:
            with self.assertRaises(RuntimeError):
                m.preview_first()
            self.assertEqual(rpc.call_args_list[-1].args, ("Settings.SetSettingValue", {"setting":m.FULLSCREEN_SETTING,"value":1}))

    def test_presets_and_keymap_protection(self):
        m=load()
        d=m.xbmcgui.Dialog()
        d.select.return_value=1
        self.assertEqual(m.choose_sources(d), [i for i, (_, addon_id) in enumerate(m.SOURCES) if addon_id != "plugin.program.blinkie.kayo.groups"])
        d.select.return_value=-1
        self.assertIsNone(m.choose_sources(d))
        m.xbmcvfs.exists.return_value=True
        m.xbmcvfs.listdir.return_value=([], ["custom.xml"])
        self.assertFalse(m.configure_back_key())
        m.xbmcvfs.copy.assert_not_called()
        m.xbmcvfs.exists.side_effect=[True,False]
        m.xbmcvfs.listdir.return_value=([],[])
        m.xbmcaddon.Addon().getAddonInfo.return_value="/addon"
        m.xbmcvfs.copy.return_value=True
        self.assertTrue(m.configure_back_key())
        m.xbmcvfs.copy.assert_called_once()

    def test_one_provider_failure_does_not_block_others(self):
        m=load()
        d=m.xbmcgui.Dialog()
        d.yesno.side_effect=[True,False]
        d.select.return_value=0
        with patch.object(m,"existing_pvr",return_value=False),patch.object(m,"installed",return_value=True),patch.object(m,"install",side_effect=[None, RuntimeError("unavailable"), None, None]),patch.object(m,"setup_provider") as setup,patch.object(m,"rpc",return_value={}):
            m.run()
            self.assertEqual([a.args[0] for a in setup.call_args_list], [a[1] for a in m.SOURCES[1:3]])
            self.assertIn("Samsung TV Plus", d.ok.call_args.args[1])

    def test_cancel_and_failure(self):
        m=load()
        d=m.xbmcgui.Dialog()
        d.yesno.return_value=False
        with patch.object(m,"existing_pvr",return_value=False),patch.object(m,"installed",return_value=True),patch.object(m,"install") as install:
            m.run()
            install.assert_not_called()
        d.yesno.return_value=True
        d.select.return_value=2
        d.multiselect.return_value=[0]
        with patch.object(m,"existing_pvr",return_value=False),patch.object(m,"installed",return_value=True),patch.object(m,"install",side_effect=RuntimeError("blocked")),patch.object(m,"setup_provider") as setup:
            m.run()
            setup.assert_not_called()

    def test_add_existing_provider_requires_confirmation_and_epg(self):
        m = load()
        d = m.xbmcgui.Dialog()
        with patch.object(m,"registrations",return_value={}),patch.object(m,"merge_busy",return_value=False),patch.object(m,"install") as install,patch.object(m,"setup_provider") as setup:
            d.yesno.return_value = False
            m.add_batch([m.SOURCES[3]])
            install.assert_not_called()
            setup.assert_not_called()
            d.yesno.return_value = True
            m.merge_manifest.return_value = {"playlist":"plugin://provider/playlist"}
            m.add_batch([m.SOURCES[3]])
            setup.assert_not_called()
            m.merge_manifest.return_value = {"playlist":"plugin://provider/playlist","epg":"https://example.invalid/epg"}
            m.add_batch([m.SOURCES[3]])
            setup.assert_called_once_with("slyguy.plex.live")

    def test_bulk_skips_alias_and_stops_on_unconfirmed_merge(self):
        m = load()
        m.xbmcgui.Dialog().yesno.return_value = True
        registry = {"slyguy.samsung.tv.plus": {"playlist": (False, [])}}
        with patch.object(m,"registrations",return_value=registry),patch.object(m,"merge_busy",return_value=False),patch.object(m,"install") as install,patch.object(m,"setup_provider") as setup:
            m.wait_for_merge.return_value = None
            m.add_batch(m.SOURCES[:3])
            install.assert_called_once_with(m.SOURCES[1][1])
            setup.assert_called_once_with(m.SOURCES[1][1])
            self.assertIn("remaining not attempted", m.xbmcgui.Dialog().textviewer.call_args.args[1])

    def test_registry_read_only_and_paid_catalog_separate(self):
        m = load()
        self.assertFalse(set(x[1] for x in m.SOURCES) & set(x[1] for x in m.SUBSCRIPTIONS))
        self.assertIn(("Stan", "plugin.video.stan.au"), m.SUBSCRIPTIONS)
        self.assertIn(("9Now", "slyguy.9now"), m.SOURCES)
        with tempfile.TemporaryDirectory() as directory:
            profile = Path(directory)
            with sqlite3.connect(profile / "data.db") as conn:
                for table in ("playlist", "epg"):
                    conn.execute("CREATE TABLE "+table+" (path TEXT, enabled INT, results TEXT, source_type INT)")
                conn.execute("INSERT INTO playlist VALUES (?,0,'[]',2)", ("slyguy.samsung.tv.plus",))
            before = (profile / "data.db").read_bytes()
            with patch.object(m,"merge_profile",return_value=profile):
                result=m.registrations()
                self.assertTrue(m.registered(m.SOURCES[0][1],result))
            self.assertEqual(before,(profile / "data.db").read_bytes())

    def test_merge_completion_requires_fresh_results_and_stable_output(self):
        m = load(mock_wait=False)
        key = m.SOURCES[0][1]
        data = {key: {"playlist": (True, [[100,1,"20 Channels (1s)"]]),
                      "epg": (True, [[101,1,"Added 30 / Skipped 4 (1s)"]])}}
        old = (("epg.xml",1,10),)
        new = (("epg.xml",2,20),)
        with patch.object(m,"registrations",return_value=data),patch.object(m,"merge_busy",return_value=False),patch.object(m,"epg_stamp",side_effect=[old,new,new]),patch.object(m.time,"monotonic",side_effect=[0,1,2,3]):
            self.assertTrue(m.wait_for_merge(key,old,100))
        data[key]["epg"] = (True, [[101,1,"Added 0 / Skipped 4"]])
        with patch.object(m,"registrations",return_value=data),patch.object(m,"merge_busy",return_value=False),patch.object(m,"epg_stamp",return_value=new),patch.object(m.time,"monotonic",side_effect=[0,1,2]):
            self.assertFalse(m.wait_for_merge(key,old,100))
        with patch.object(m,"registrations",return_value=data),patch.object(m,"merge_busy",return_value=False),patch.object(m,"epg_stamp",return_value=old),patch.object(m.time,"monotonic",side_effect=[0,1,901]):
            self.assertIsNone(m.wait_for_merge(key,old,100))

    def test_subscriptions_install_only(self):
        m = load()
        m.xbmc.Monitor().abortRequested.return_value = False
        with patch.object(m,"install") as install,patch.object(m,"setup_provider") as setup,patch.object(m,"open_provider") as open_app:
            m.install_subscription_apps()
            self.assertEqual([a.args[0] for a in install.call_args_list],[key for _,key in m.SUBSCRIPTIONS])
            setup.assert_not_called()
            open_app.assert_not_called()

    def test_existing_profile_or_enabled_client_is_protected(self):
        m=load()
        with patch.object(m,"installed",return_value=False):
            m.xbmcvfs.exists.return_value=True
            self.assertTrue(m.existing_pvr())
            m.xbmcvfs.exists.return_value=False
            with patch.object(m,"rpc",return_value={"addons":[{"addonid":"pvr.other"}]}):
                self.assertTrue(m.existing_pvr())
            with patch.object(m,"rpc",return_value={"addons":[]}):
                self.assertFalse(m.existing_pvr())


if __name__ == "__main__":
    unittest.main()
