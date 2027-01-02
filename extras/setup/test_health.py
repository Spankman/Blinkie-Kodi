import importlib.util
import sys
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SCRIPT = Path(__file__).parent / "script.blinkie.setup" / "health.py"


def load():
    with patch.dict(sys.modules, {name: MagicMock() for name in ("xbmc", "xbmcaddon", "xbmcgui", "xbmcvfs")}):
        spec = importlib.util.spec_from_file_location("blinkie_health_test", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def channel(cid=1, uid=10, client=3, name="Trackside", **extra):
    return dict(channelid=cid, uniqueid=uid, clientid=client, channel=name,
                channeltype="tv", hidden=False, locked=False) | extra


class HealthTests(unittest.TestCase):
    def test_identity_uses_provider_and_unique_id_and_name(self):
        m = load()
        self.assertEqual(m.identity(channel()), (3, 10, "Trackside"))
        self.assertNotEqual(m.identity(channel()), m.identity(channel(client=4)))
        self.assertNotEqual(m.identity(channel()), m.identity(channel(uid=11)))
        self.assertNotEqual(m.identity(channel()), m.identity(channel(name="Racing.com")))
        self.assertEqual(m.identity(channel(cid=50)), m.identity(channel()))
        self.assertIsNone(m.identity(channel(client=None)))
        self.assertIsNone(m.identity(channel(channeltype="radio")))
        self.assertFalse(m.eligible(channel(locked=True)))
        self.assertFalse(m.eligible(channel(hidden=True)))

    def test_status_expiry(self):
        m = load()
        self.assertEqual(m.status(None, 1), "untested")
        self.assertEqual(m.status(("unavailable", 0), 86399), "unavailable")
        self.assertEqual(m.status(("unavailable", 0), 86400), "recheck")
        self.assertEqual(m.status(("played", 0), m.FRESH-1), "played")
        self.assertEqual(m.status(("confirmed", 0), m.FRESH), "recheck")

    def test_duplicate_attempts_separate_from_health_and_pauses(self):
        m=load()
        with tempfile.TemporaryDirectory() as folder:
            store=m.Store(Path(folder)/"health.db")
            a=m.identity(channel())
            store.save_duplicate_attempt(a,"timeout",100)
            self.assertEqual(store.duplicate_attempts(),{a:("timeout",100)})
            self.assertEqual(store.records(),{})
            self.assertEqual(store.paused(),[])
            store.save_duplicate_attempt(a,"played",200)
            self.assertEqual(store.duplicate_attempts()[a],("played",200))
            self.assertEqual(store.records(),{})

    def test_ready_checkpoint_survives_restart_until_completed(self):
        m=load()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"health.db"
            a=m.identity(channel())
            store=m.Store(path)
            store.save_ready_checkpoint(a,"source-a","timeout")
            store.save_ready_checkpoint(a,"source-a","pending")
            self.assertEqual(m.Store(path).ready_checkpoint(),{a:("source-a","timeout")})
            m.Store(path).clear_ready_checkpoint()
            self.assertEqual(m.Store(path).ready_checkpoint(),{})

    def test_cleanup_failure_history_is_exact_first_test_and_reset_on_video(self):
        m=load()
        with tempfile.TemporaryDirectory() as folder:
            store=m.Store(Path(folder)/"health.db")
            key=m.identity(channel())
            for state in ("pending","interrupted","cancelled"):
                store.record_cleanup_result(key,"source-a",state,True,1000)
            store.record_cleanup_result(key,"source-a","failed",False,1000)
            self.assertEqual(store.cleanup_failures(),{})
            for state in ("timeout","failed","audio","signal"):
                store.record_cleanup_result(key,"source-a",state,True,1000)
                self.assertEqual(store.cleanup_failures()[key],("source-a",1000,1000,1))
            store.record_cleanup_result(key,"source-b","failed",True,2000)
            self.assertEqual(store.cleanup_failures()[key],("source-b",2000,2000,1))
            store.save(key,"unavailable",2000)
            store.save(key,"played",2001,observed=True)
            self.assertEqual(store.cleanup_failures(),{})
            self.assertEqual(store.records()[key],("unavailable",2000))

    def test_lineup_merge_report_survives_restart_and_checks_actual_ids(self):
        m=load()
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"health.db"
            store=m.Store(path)
            a,b=channel(),channel(cid=2,uid=11,name="Other")
            with patch.object(m,"merged_playlist_stamp",return_value=100):
                m.remember_lineup_merge(store,[a,b],{1})
            store=m.Store(path)
            with patch.object(m,"merged_playlist_stamp",return_value=101), patch.object(m,"merge_idle"):
                self.assertIn("not yet confirmed",m.lineup_status(store,[a,b]))
                self.assertIn("Merge/PVR exclusion verified",m.lineup_status(store,[b]))
                self.assertIn("2 before | 1 now",m.lineup_status(store,[b]))

    def test_store_preserves_explicit_failure_and_isolates_duplicates(self):
        m = load()
        with tempfile.TemporaryDirectory() as folder:
            store = m.Store(Path(folder) / "health.db")
            a, b = m.identity(channel()), m.identity(channel(client=4))
            store.save(a, "unavailable", 0)
            store.save(b, "played", 1, observed=True)
            store.save(a, "played", m.FRESH+2, observed=True)
            self.assertEqual(store.records()[a], ("unavailable", 0))
            self.assertEqual(store.records()[b], ("played", 1))
            store.save(a, "confirmed", 2)
            store.save(a, "played", 3, observed=True)
            self.assertEqual(store.records()[a], ("confirmed", 2))
            store.clear(a)
            self.assertEqual(store.records(), {b: ("played", 1)})

    def test_observer_requires_advancing_video_same_channel(self):
        m = load()
        store = MagicMock()
        observer = m.Observer(store)
        a, b = m.identity(channel()), m.identity(channel(uid=11))
        for now, position in [(0, 1), (4, 5), (8, 9)]:
            observer.sample((a, position), now)
        store.save.assert_not_called()
        observer.sample((a, 13), 12)
        store.save.assert_called_once_with(a, "played", observed=True)
        observer.sample((a, 17), 16)
        self.assertEqual(store.save.call_count, 1)
        observer.sample((b, 1), 20)
        observer.sample((b, 1), 24)
        observer.sample((b, 1), 28)
        observer.sample((b, 1), 32)
        self.assertEqual(store.save.call_count, 1)
        observer.sample(None, 36)
        observer.sample((b, 10), 40)
        observer.sample((b, 30), 61)  # long observation gap resets evidence
        self.assertEqual(store.save.call_count, 1)

    def test_current_sample_requires_matching_pvr_video_and_speed(self):
        m = load()
        m.xbmc.Player().isPlayingVideo.return_value = True
        m.xbmc.Player().getTime.return_value = 12
        item = {"item": {"type": "channel", "id": 1}}
        with patch.object(m, "rpc", side_effect=[[{"type":"video", "playerid":1}], item,
                                              {"channeldetails": channel()}, {"speed":1}, item]) as rpc:
            self.assertEqual(m.current_sample(), (m.identity(channel()), 12.0))
            self.assertFalse(any(c.args[0] == "Player.Open" for c in rpc.call_args_list))
        with patch.object(m, "rpc", side_effect=[[{"type":"video", "playerid":1}], item,
                                              {"channeldetails": channel()}, {"speed":1}, {"item":{"type":"channel","id":2}}]):
            self.assertIsNone(m.current_sample())
        with patch.object(m, "rpc", side_effect=[[{"type":"video","playerid":1}], {"item":{"type":"movie","id":1}}]):
            self.assertIsNone(m.current_sample())

    def test_racing_group_and_rank(self):
        m = load()
        items = [channel(1,name="Racing.com"),channel(2,uid=11,name="Trackside Premier"),
                 channel(3,uid=12,name="Other"),channel(4,uid=13,name="News")]
        with patch.object(m,"rpc",return_value={"channelgroups":[{"label":"Horse Racing","channelgroupid":7}]}),patch.object(m,"channels",return_value=[items[2]]):
            self.assertEqual(m.racing_channels(items), items[:3])
        records = {m.identity(items[1]):("unavailable",0),m.identity(items[2]):("played",0)}
        self.assertEqual([i["channelid"] for i in m.ranked(items[:3], records, 1)], [3, 1, 2])

    def test_channel_reuse_aborts_player_open(self):
        m = load()
        with patch.object(m,"rpc",return_value={"channeldetails": channel(uid=99)}) as rpc:
            with self.assertRaises(RuntimeError):
                m.start_channel(channel())
            self.assertEqual(rpc.call_count, 1)

    def test_cancelled_test_does_not_tune_or_record(self):
        m = load()
        d, store = MagicMock(), MagicMock()
        d.yesno.return_value = False
        with patch.object(m,"start_channel") as start:
            m.test_channel(channel(),store,d)
            start.assert_not_called()
            store.save.assert_not_called()

    def test_test_result_is_explicit(self):
        m = load()
        d, store = MagicMock(), MagicMock()
        d.yesno.return_value = True
        d.select.return_value = 1
        m.xbmc.Monitor().waitForAbort.return_value = False
        m.xbmcgui.DialogProgress().iscanceled.return_value = False
        with patch.object(m,"start_channel") as start,patch.object(m,"checked_channel"),patch.object(m,"pause_failed") as pause:
            m.test_channel(channel(),store,d)
            start.assert_called_once_with(channel())
            store.save.assert_called_once_with(m.identity(channel()),"unavailable")
            pause.assert_called_once_with(channel(), store, d)

    def test_merge_read_only_visibility_and_ambiguity(self):
        m = load()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.db"
            with sqlite3.connect(path) as conn:
                conn.executescript("""
                    CREATE TABLE playlist(id, path, source_type, group_name, enabled);
                    CREATE TABLE channel(slug, name, chno, visible, epg_id, playlist_id, radio);
                    CREATE TABLE "override"(slug, fields);
                    INSERT INTO playlist VALUES(1,'secret-url-token',0,'Australia',1),
                        (2,'plugin.video.test',2,'NZ',1),(3,'disabled',2,'Other',0);
                    INSERT INTO channel VALUES('1.ab+/cd','Racing.com',10,1,'abc',1,0),
                        ('2.xyz123','Racing.com',20,1,'xyz',2,0),
                        ('3.abc123','Racing.com',30,1,'abc',3,0),
                        ('1.def456','Other',11,1,'def',1,0),
                        ('1.ghi789','Other',12,1,'ghi',1,0);
                    INSERT INTO "override" VALUES('2.xyz123','{"visible":false}');
                """)
            before = path.read_bytes()
            rows = m.merge_rows(path)
            self.assertEqual(len(rows), 4)
            self.assertNotIn("secret-url-token", str(rows))
            self.assertEqual([r["visible"] for r in m.matching_rows(rows,"Racing.com")], [True,False])
            self.assertEqual(m.matching_rows(rows,"Other"), [])
            self.assertEqual(m.matching_rows(rows,"Racing"), [])
            self.assertEqual(path.read_bytes(), before)
            store = m.Store(Path(folder)/"health.db")
            store.remember_pause(rows[0])
            self.assertEqual(store.paused()[0][:4], (rows[0]["slug"],rows[0]["fingerprint"],rows[0]["name"],rows[0]["source"]))
            store.forget_pause(rows[0]["slug"])
            self.assertEqual(store.paused(), [])

    def test_toggle_uses_native_route_and_verifies(self):
        m = load()
        row = dict(slug="1.ab+/cd",fingerprint="same",visible=True)
        with patch.object(m,"merge_idle"),patch.object(m,"merge_rows",side_effect=[[row],[dict(row,visible=False)]]):
            m.toggle_merge(row,False)
        self.assertIn("method=toggle_visible",m.xbmcvfs.listdir.call_args.args[0])
        m.xbmcvfs.listdir.reset_mock()
        with patch.object(m,"merge_idle"),patch.object(m,"merge_rows",return_value=[dict(row,fingerprint="changed")]):
            with self.assertRaises(RuntimeError):
                m.toggle_merge(row,False)
        m.xbmcvfs.listdir.assert_not_called()

    def test_toggle_no_repeated_toggle_or_unverified_success(self):
        m = load()
        row = dict(slug="1.ab+/cd",fingerprint="same",visible=True)
        with patch.object(m,"merge_idle"),patch.object(m,"merge_rows",return_value=[dict(row,visible=False)]):
            m.toggle_merge(row,False)
        m.xbmcvfs.listdir.assert_not_called()
        with patch.object(m,"merge_idle"),patch.object(m,"merge_rows",return_value=[row]):
            with self.assertRaises(RuntimeError):
                m.toggle_merge(row,False)
        m.xbmcvfs.listdir.assert_called_once()

    def test_slyguy_settings_are_read_only_and_typed(self):
        m = load()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.db"
            with sqlite3.connect(path) as conn:
                conn.execute("CREATE TABLE settings(addon_id,key,value,PRIMARY KEY(addon_id,key))")
                conn.executemany("INSERT INTO settings VALUES(?,?,?)", [
                    (m.MERGE,"remove_epg_orphans","true"),
                    ("different.addon","http_url",'"http://example.invalid/"'),
                    (m.MERGE,"wrong_type",'"true"')])
            before = path.read_bytes()
            self.assertTrue(m.slyguy_setting("remove_epg_orphans",False,path))
            self.assertEqual(m.slyguy_setting("http_url","",path),"")
            with self.assertRaises(RuntimeError):
                m.slyguy_setting("wrong_type",False,path)
            self.assertEqual(path.read_bytes(),before)

    def test_native_prune_toggle_checked_once(self):
        m = load()
        d = MagicMock()
        d.yesno.return_value = True
        m.xbmc.Player().isPlaying.return_value = False
        with patch.object(m,"merge_addon"),patch.object(m,"merge_idle"),patch.object(m,"slyguy_setting",side_effect=[False,False,True]):
            m.prune_epg(d)
        m.xbmcvfs.listdir.assert_called_once_with("plugin://plugin.program.iptv.merge/?_=setting_select&id=remove_epg_orphans")
        m.xbmcvfs.listdir.reset_mock()
        with patch.object(m,"merge_addon"),patch.object(m,"merge_idle"),patch.object(m,"slyguy_setting",return_value=True):
            m.prune_epg(d)
        m.xbmcvfs.listdir.assert_not_called()

    def test_native_prune_failure_is_not_success_or_retry(self):
        m = load()
        d = MagicMock()
        d.yesno.return_value = True
        m.xbmc.Player().isPlaying.return_value = False
        with patch.object(m,"merge_addon"),patch.object(m,"merge_idle"),patch.object(m,"slyguy_setting",return_value=False):
            with self.assertRaises(RuntimeError):
                m.prune_epg(d)
        m.xbmcvfs.listdir.assert_called_once()
        d.ok.assert_not_called()

    def test_merge_now_calls_native_route_once_and_merge_later_does_nothing(self):
        m=load()
        d=MagicMock()
        d.yesno.return_value=False
        with patch.object(m,"merge_addon") as addon, patch.object(m,"merge_idle") as idle:
            self.assertFalse(m.offer_merge(d,"4 backups paused."))
            addon.assert_not_called()
            idle.assert_not_called()
        m.xbmc.executebuiltin.assert_not_called()
        d.yesno.return_value=True
        m.xbmc.Player().isPlaying.return_value=False
        with patch.object(m,"merge_addon") as addon, patch.object(m,"merge_idle") as idle, \
             patch.object(m,"rpc",return_value=[]):
            self.assertTrue(m.offer_merge(d))
            addon.assert_called_once()
            idle.assert_called_once()
        m.xbmc.executebuiltin.assert_called_once_with("RunPlugin(plugin://plugin.program.iptv.merge/?_=merge)")
        self.assertEqual(d.yesno.call_args.kwargs,{"nolabel":"Merge later","yeslabel":"Merge now"})

    def test_merge_never_starts_when_busy_playing_or_unsupported(self):
        m=load()
        d=MagicMock()
        d.yesno.return_value=True
        m.xbmc.Player().isPlaying.return_value=True
        with patch.object(m,"merge_addon"),patch.object(m,"merge_idle"),patch.object(m,"rpc") as rpc:
            self.assertFalse(m.offer_merge(d))
            rpc.assert_not_called()
        m.xbmc.Player().isPlaying.return_value=False
        with patch.object(m,"merge_addon"),patch.object(m,"merge_idle"),patch.object(m,"rpc",return_value=[{"playerid":1}]):
            self.assertFalse(m.offer_merge(d))
        with patch.object(m,"merge_addon"),patch.object(m,"merge_idle",side_effect=RuntimeError("Busy")):
            self.assertFalse(m.offer_merge(d))
        with patch.object(m,"merge_addon",side_effect=RuntimeError("Wrong version")):
            self.assertFalse(m.offer_merge(d))
        m.xbmc.executebuiltin.assert_not_called()

    def test_back_from_channel_action_to_list_then_health_then_sidebar(self):
        m=load()
        d,store=MagicMock(),MagicMock()
        store.records.return_value={}
        store.paused.return_value=[]
        # Root -> untested -> channel -> Back -> list -> Back -> root -> Back.
        d.select.side_effect=[5,0,-1,-1,-1]
        m.xbmcgui.Dialog.return_value=d
        with patch.object(m,"Store",return_value=store),patch.object(m,"channels",return_value=[channel()]):
            m.menu()
        self.assertEqual([c.args[0] for c in d.select.call_args_list],
                         [m.TITLE,"Untested channels","Trackside","Untested channels",m.TITLE])
        self.assertIn("Run IPTV Merge now",d.select.call_args_list[0].args[1])
        self.assertEqual(d.select.call_args_list[-1].kwargs["preselect"],5)
        m.xbmc.executebuiltin.assert_not_called()

    def test_restore_loop_merge_later_returns_to_paused_list(self):
        m=load()
        d,store=MagicMock(),MagicMock()
        records=[("a","finger","Example","Plex",0),("b","other","Second","Samsung",1)]
        store.paused.side_effect=[records,records[1:]]
        d.select.side_effect=[0,-1]
        d.yesno.return_value=True
        row={"slug":"a","fingerprint":"finger"}
        with patch.object(m,"merge_rows",return_value=[row]),patch.object(m,"toggle_merge") as toggle, \
             patch.object(m,"offer_merge",return_value=False) as offer:
            self.assertFalse(m.restore_menu(store,d))
            toggle.assert_called_once_with(row,True)
            offer.assert_called_once()
        store.forget_pause.assert_called_once_with("a")
        self.assertEqual(d.select.call_count,2)

    def test_merge_now_exits_health_menu_without_reopening(self):
        m=load()
        d,store=MagicMock(),MagicMock()
        store.records.return_value={}
        store.paused.return_value=[]
        m.xbmcgui.Dialog.return_value=d
        d.select.return_value=11
        with patch.object(m,"Store",return_value=store),patch.object(m,"channels",return_value=[channel()]), \
             patch.object(m,"offer_merge",return_value=True) as offer:
            m.menu()
        d.select.assert_called_once()
        offer.assert_called_once_with(d)

    def test_local_http_merge_allowed_remote_refused(self):
        m = load()
        m.xbmcaddon.Addon().getAddonInfo.return_value = m.MERGE_VERSION
        with patch.object(m,"slyguy_setting",return_value="http://127.0.0.1:1234/"):
            m.merge_addon()
        with patch.object(m,"slyguy_setting",return_value="http://192.168.1.1:1234/"):
            with self.assertRaises(RuntimeError):
                m.merge_addon()


if __name__ == "__main__":
    unittest.main()
