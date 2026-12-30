import datetime as dt
import gzip
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

SPEC = importlib.util.spec_from_file_location("duplicates", Path(__file__).parent / "script.blinkie.setup" / "duplicates.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)
NOW = 1798502400


def row(slug, number, state="played", groups=("Australia",), epg=None, **extra):
    return dict(slug=slug, name="Example TV", number=number, epg=epg or slug,
                groups=frozenset(groups), health=state, channel={"channelid": number},
                customized=False, fingerprint=slug, source="Plex") | extra


def xml_schedule(cid, shift=0, repeated=False):
    fmt = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y%m%d%H%M%S +0000")
    return "".join('<programme channel="{}" start="{}" stop="{}"><title>{}</title></programme>'.format(
        cid, fmt(NOW+i*3600+shift), fmt(NOW+(i+1)*3600+shift), "Slate" if repeated else "Episode "+str(i)) for i in range(5))


class DuplicateTests(unittest.TestCase):
    def test_schedule_matching_and_timeshift(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"epg.xml.gz"
            with gzip.open(p, "wt") as f:
                f.write("<tv>"+xml_schedule("a")+xml_schedule("b")+xml_schedule("c", 3600)+xml_schedule("d", repeated=True)+"</tv>")
            guide = m.schedules(p, {"a","b","c","d"}, NOW)
            self.assertEqual(guide["a"], guide["b"])
            self.assertNotEqual(guide["a"], guide["c"])
            self.assertNotIn("d", guide)
            names, signs = m.clusters([row("a",1),row("b",2),row("c",3),row("d",4)], guide)
            self.assertEqual(len(names),1)
            self.assertEqual([[r["slug"] for r in g] for g in signs],[["a","b"]])

    def test_distinct_names_and_no_guide(self):
        names, signs = m.clusters([row("a",1), row("b",2,name="Example TV +1"),row("c",3)], {})
        self.assertEqual(len(names),1)
        self.assertEqual(signs,[])
        self.assertNotEqual(m.normalized("ABC 1"),m.normalized("ABC 2"))

    def test_invalid_or_cancelled_epg(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"epg.xml"
            p.write_text("<tv>"+xml_schedule("a"))
            with self.assertRaises(Exception):
                m.schedules(p, {"a"}, NOW)
            with self.assertRaises(RuntimeError):
                m.schedules(p, {"a"}, NOW, lambda: True)

    def test_working_au_keeper_and_groups(self):
        au = row("a",1,groups=("Australia","Plex"))
        b = row("b",2,state="untested",groups=("Plex",))
        c = row("c",3,groups=("New Zealand","Plex"))
        d = row("d",4,groups=("Plex",),customized=True)
        membership = {1:{1,2},2:{2},3:{2,3},4:{2}}
        self.assertEqual(m.plan([[b,au,c,d]],membership,set()),[(au,b)])
        self.assertEqual(m.plan([[b,au,c,d]],membership,{2}),[])
        self.assertEqual(m.plan([[b,au,c,d]],{1:{1},2:{2}},set()),[])

    def test_no_working_keeper(self):
        a,b = row("a",1,state="untested"),row("b",2,state="recheck")
        self.assertEqual(m.plan([[a,b]],{1:{1},2:{1}},set()),[])

    def test_final_playlist_ids_match_without_channel_number(self):
        health = MagicMock()
        health.status.return_value = "played"
        urls = ["plugin://slyguy.plex.live/?id=1", "plugin://slyguy.plex.live/?id=2"]
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"playlist.m3u8"
            p.write_text("#EXTM3U\n" + "".join(
                '#EXTINF:-1 tvg-id="one,two" , Example TV\n'+u+"\n" for u in urls))
            index, collisions = m.playlist_identities(p)
            rows = [row(str(i), None, stream_key=m.stream_key("Example TV",u)) for i,u in enumerate(urls)]
            channels = [{"channel":"Example TV","channelnumber":100+i,"channelid":11+i,
                         "uniqueid":next(iter(m.iplayer_ids("Example TV",u))),"clientid":3}
                        for i,u in enumerate(urls)]
            m.match_channels(rows,channels,health,{},NOW,index,collisions,3)
            self.assertEqual([r["channel"] for r in rows], channels)
            m.match_channels(rows,channels,health,{},NOW,index,collisions,4)
            self.assertTrue(all(r["channel"] is None for r in rows))
            # Duplicate source or a hash collision is not a valid identity.
            rows.append(row("duplicated",None,stream_key=rows[0]["stream_key"]))
            m.match_channels(rows,channels,health,{},NOW,index,collisions,3)
            self.assertIsNone(rows[0]["channel"])
            collisions[channels[1]["uniqueid"]] += 1
            m.match_channels(rows,channels,health,{},NOW,index,collisions,3)
            self.assertTrue(all(r["channel"] is None for r in rows))

    def test_omega_hash_vectors_and_nonascii(self):
        self.assertEqual(m.iplayer_ids("A","B"),{2211})
        self.assertEqual(len(m.iplayer_ids("Café","plugin://test")),2)
        self.assertEqual(m.m3u_name('#EXTINF:-1 tvg-name="A,B" , Title, Part 2'),"Title, Part 2")

    def test_simple_client_requires_single_omega_instance(self):
        health=MagicMock()
        health.xbmcaddon.Addon().getAddonInfo.return_value="21.11.0"
        clients = [{"addonid":"pvr.iptvsimple","clientid":3}]
        def omega_rpc(method, params=None):
            # Actual Omega schema only accepts optional limits, never properties.
            self.assertEqual(method, "PVR.GetClients")
            if params is not None and set(params) - {"limits"}:
                raise RuntimeError("Invalid params.")
            return {"clients": clients}
        health.rpc.side_effect = omega_rpc
        self.assertEqual(m.simple_client(health),3)
        health.rpc.assert_called_once_with("PVR.GetClients")
        clients.append({"addonid":"pvr.iptvsimple","clientid":4})
        with self.assertRaises(RuntimeError):
            m.simple_client(health)

    def test_native_favourites_are_protected(self):
        health=MagicMock()
        health.rpc.return_value={"favourites":[{"path":"pvr://channels/tv/All channels/xyz"}]}
        with self.assertRaises(RuntimeError):
            m.protections(health,[],{1})
        self.assertEqual(health.rpc.call_count,1)

    def test_favourites_group_is_protected(self):
        health=MagicMock()
        health.rpc.side_effect=[{"favourites":[]},{"channelgroups":[{"channelgroupid":8,"label":"Favourites"}]},
                                {"channels":[{"channelid":1}]}]
        self.assertEqual(m.protections(health,[],{1,2}),({1:{8}},{1}))

    def test_apply_journals_before_native_hide_and_limits(self):
        health,store=MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        health.status.return_value="played"
        store.paused.return_value=[]
        a,b=row("a",1),row("b",2)
        health.merge_rows.return_value=[dict(a,visible=True),dict(b,visible=True)]
        def verify(backup, visible):
            store.remember_pause.assert_called_once()
            self.assertFalse(visible)
        health.toggle_merge.side_effect=verify
        self.assertEqual(m.apply(health,store,[(a,b)]),1)

    def test_apply_refuses_stale_or_playing(self):
        health,store=MagicMock(),MagicMock()
        a,b=row("a",1),row("b",2)
        health.xbmc.Player().isPlaying.return_value=True
        with self.assertRaises(RuntimeError):
            m.apply(health,store,[(a,b)])
        health.toggle_merge.assert_not_called()
        health.xbmc.Player().isPlaying.return_value=False
        health.status.return_value="played"
        health.merge_rows.return_value=[dict(a,visible=True),dict(b,visible=True,fingerprint="changed")]
        with self.assertRaises(RuntimeError):
            m.apply(health,store,[(a,b)])
        health.toggle_merge.assert_not_called()
        store.remember_pause.assert_not_called()

if __name__ == "__main__":
    unittest.main()
