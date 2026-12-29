import importlib.util
import sys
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
        with patch.object(m,"start_channel") as start,patch.object(m,"checked_channel"):
            m.test_channel(channel(),store,d)
            start.assert_called_once_with(channel())
            store.save.assert_called_once_with(m.identity(channel()),"unavailable")


if __name__ == "__main__":
    unittest.main()
