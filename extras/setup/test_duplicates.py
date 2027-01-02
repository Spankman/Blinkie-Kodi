import datetime as dt
import gzip
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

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

    def test_cached_guide_reuses_exact_file_and_subset_but_rechecks_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"epg.xml.gz"
            with gzip.open(p,"wt") as file:
                file.write("<tv>"+xml_schedule("a")+xml_schedule("b")+xml_schedule("c",3600)+"</tv>")
            cache=m.GuideCache()
            updates=[]
            with patch.object(m,"scan_schedules",wraps=m.scan_schedules) as scan:
                original=m.schedules(p,{"a","b"},NOW,progress=lambda pct,msg:updates.append((pct,msg)),cache=cache)
                reused=m.schedules(p,{"a"},NOW+1,cache=cache)
                scan.assert_called_once()
                self.assertIn("a",original)
                self.assertEqual(len(original["a"]),5)
                self.assertEqual(len(reused["a"]),4)
                fresh=m.schedules(p,{"a"},NOW+1)
                self.assertEqual(reused,fresh)
                m.schedules(p,{"a","c"},NOW+1,cache=cache)
                self.assertEqual(scan.call_count,3)
                m.schedules(p,{"a"},NOW+m.GUIDE_CACHE_SECONDS+2,cache=cache)
                self.assertEqual(scan.call_count,4)
            self.assertTrue(updates)
            self.assertTrue(all(0<=pct<=99 for pct,msg in updates))

    def test_cache_expands_24_hour_window_without_stale_programmes(self):
        fmt=lambda t:dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime("%Y%m%d%H%M%S +0000")
        # 24 hours of 5-minute programmes plus 2 entries beyond the first window.
        programmes="".join('<programme channel="a" start="{}" stop="{}"><title>Show {}</title></programme>'.format(
            fmt(NOW+i*300),fmt(NOW+(i+1)*300),i) for i in range(290))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"epg.xml"
            p.write_text("<tv>"+programmes+"</tv>")
            cache=m.GuideCache()
            with patch.object(m,"scan_schedules",wraps=m.scan_schedules) as scan:
                first=m.schedules(p,{"a"},NOW,cache=cache)
                second=m.schedules(p,{"a"},NOW+300,cache=cache)
                scan.assert_called_once()
            self.assertEqual(len(first["a"]),288)
            self.assertEqual(len(second["a"]),288)
            self.assertEqual(second["a"][0][0],NOW+300)
            self.assertEqual(second["a"][-1][1],NOW+86400+300)

    def test_cache_cannot_reuse_changed_or_cancelled_guide(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"epg.xml"
            p.write_text("<tv>"+xml_schedule("a")+"</tv>")
            cache=m.GuideCache()
            self.assertIn("a",m.schedules(p,{"a"},NOW,cache=cache))
            with self.assertRaisesRegex(RuntimeError,"cancelled"):
                m.schedules(p,{"a"},NOW,lambda:True,cache=cache)
            p.write_text("<tv>"+xml_schedule("a",repeated=True)+"</tv>")
            self.assertEqual(m.schedules(p,{"a"},NOW,cache=cache),{})
            p.write_text("<tv>"+xml_schedule("a")+"</tv>")
            def changed(*args):
                p.write_text("<tv/>")
                return {},set()
            with patch.object(m,"scan_schedules",side_effect=changed):
                with self.assertRaisesRegex(RuntimeError,"changed"):
                    m.schedules(p,{"a"},NOW,cache=cache)
            self.assertIsNone(cache.entry)

    def test_guide_limits_fail_closed_and_dont_cache_partial_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"epg.xml"
            p.write_text("<tv>"+xml_schedule("a")+"</tv>")
            for name,value,message in (("MAX_EPG_BYTES",10,"size"),
                                       ("MAX_SCHEDULE_ITEMS",2,"entries"),
                                       ("MAX_SCAN_SECONDS",-1,"timed out")):
                cache=m.GuideCache()
                with patch.object(m,name,value):
                    with self.assertRaisesRegex(RuntimeError,message):
                        m.schedules(p,{"a"},NOW,cache=cache)
                self.assertIsNone(cache.entry)

    def test_invalid_programme_outside_window_still_invalidates_channel(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"epg.xml"
            p.write_text("<tv>"+xml_schedule("a")+'<programme channel="a" start="bad" stop="bad"><title>Other</title></programme></tv>')
            self.assertEqual(m.schedules(p,{"a"},NOW),{})

    def test_working_au_keeper_and_groups(self):
        au = row("a",1,groups=("Australia","Plex"))
        b = row("b",2,state="untested",groups=("Plex",))
        c = row("c",3,groups=("New Zealand","Plex"))
        d = row("d",4,groups=("Plex",),customized=True)
        membership = {1:{1,2},2:{2},3:{2,3},4:{2}}
        self.assertEqual(m.plan([[b,au,c,d]],membership,set()),[(au,b)])
        self.assertEqual(m.plan([[b,au,c,d]],membership,{2}),[])
        self.assertEqual(m.plan([[b,au,c,d]],{1:{1},2:{2}},set()),[])

    def cross_provider_fixture(self):
        samsung=row("s",43,name="GB News",groups=("Australia","News","Samsung TV Plus"),
                    provider="plugin.program.blinkie.countrygroups")
        plex=row("p",330,name="GB News",state="untested",groups=("Australia","Plex Live"),
                 provider="slyguy.plex.live")
        members={43:{1,2,3,4},330:{1,2,5}}
        names={1:"All channels",2:"Australia",3:"News",4:"Samsung TV Plus",5:"Plex Live"}
        return samsung,plex,members,names

    def test_cross_provider_gb_news_can_hide_only_own_provider_group(self):
        samsung,plex,members,names=self.cross_provider_fixture()
        self.assertEqual(m.plan([[samsung,plex]],members,set(),names),[(samsung,plex)])
        self.assertIsNone(m.backup_reason(samsung,plex,members,set(),names))
        # Unknown Kodi groups are not exempt even if the playlist permits it.
        self.assertEqual(m.plan([[samsung,plex]],members,set()),[])
        self.assertEqual(m.plan([[samsung,plex]],members,set(),dict(names)|{5:"My Plex Live"}),[])
        # The exemption is tied to the backup's source, not just a known label.
        self.assertEqual(m.plan([[samsung,dict(plex,provider="unknown")]],members,set(),names),[])
        self.assertEqual(m.plan([[samsung,dict(plex,provider="slyguy.samsung.tv.plus")]],
                                members,set(),names),[])

    def test_cross_provider_keeps_country_genre_favourites_and_custom_groups(self):
        samsung,plex,members,names=self.cross_provider_fixture()
        for group in ("New Zealand","Sport","My channels","Plex Live HD","Favourites"):
            with self.subTest(group=group):
                self.assertEqual(m.plan([[samsung,dict(plex,groups=plex["groups"]|{group})]],
                                        members,set(),names),[])
                self.assertEqual(m.plan([[samsung,plex]],members|{330:members[330]|{6}},
                                        set(),names|{6:group}),[])
        self.assertEqual(m.plan([[samsung,plex]],members,{330},names),[])
        self.assertEqual(m.plan([[samsung,dict(plex,customized=True)]],
                                members,set(),names),[])
        # No exemption when Kodi names a provider group absent from the playlist.
        self.assertEqual(m.plan([[samsung,dict(plex,groups=frozenset({"Australia"}))]],
                                members,set(),names),[])

    def test_cross_provider_reverse_samsung_and_quality(self):
        samsung,plex,members,names=self.cross_provider_fixture()
        keeper=dict(plex,health="played",groups=plex["groups"]|{"News"},name="GB News HD")
        backup=dict(samsung,name="GB News FHD")
        members[330].add(3)
        self.assertEqual(m.plan([[keeper,backup]],members,set(),names),[(keeper,backup)])
        hd=dict(backup,name="GB News HD")
        fhd=dict(keeper,name="GB News FHD")
        self.assertEqual(m.plan([[fhd,hd]],members,set(),names),[(hd,fhd)])
        self.assertEqual(m.plan([[fhd,dict(hd,health="untested")]],members,set(),names),[])
        self.assertEqual(m.plan([[dict(keeper,health="untested"),dict(backup,health="untested")]],
                                members,set(),names),[])

    def test_cross_provider_confirmation_rechecks_group_labels(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        d.yesno.return_value=True
        samsung,plex,members,names=self.cross_provider_fixture()
        def protections(health, channels, relevant, group_names):
            group_names.update(names)
            return members,set()
        with patch.object(m,"snapshot",return_value=(({},[[samsung,plex]]),[],None)), \
             patch.object(m,"protections",side_effect=protections), \
             patch.object(m,"apply",return_value=1) as apply:
            m.confirm_exclusions(health,store,d,[(samsung,plex)])
            apply.assert_called_once_with(health,store,[(samsung,plex)])
            self.assertIn("provider groups",d.yesno.call_args.args[1])
        names[5]="Custom group"
        with patch.object(m,"snapshot",return_value=(({},[[samsung,plex]]),[],None)), \
             patch.object(m,"protections",side_effect=protections), \
             patch.object(m,"apply") as apply:
            with self.assertRaisesRegex(RuntimeError,"Evidence changed"):
                m.confirm_exclusions(health,store,d,[(samsung,plex)])
            apply.assert_not_called()

    def test_no_working_keeper(self):
        a,b = row("a",1,state="untested"),row("b",2,state="recheck")
        self.assertEqual(m.plan([[a,b]],{1:{1},2:{1}},set()),[])

    def test_best_keeper_maximises_safe_coverage_and_explains_blockers(self):
        preferred=row("a",1,groups=("Australia",))
        wide=row("b",2,groups=("Australia","Plex"))
        another=row("c",3,groups=("Plex",))
        regional=row("d",4,groups=("NZ",))
        custom=row("e",5,customized=True)
        favourite=row("f",6)
        unmapped=row("g",7,channel=None)
        membership={1:{1},2:{1,2},3:{2},4:{3},5:{1},6:{1}}
        group=[preferred,wide,another,regional,custom,favourite,unmapped]
        self.assertIs(m.best_keeper(group,membership,{6}),wide)
        self.assertEqual(m.plan([group],membership,{6}),[(wide,preferred),(wide,another)])
        self.assertIn("playlist groups: NZ",m.backup_reason(wide,regional,membership,{6}))
        self.assertIn("Customised",m.backup_reason(wide,custom,membership,{6}))
        self.assertIn("Favourite",m.backup_reason(wide,favourite,membership,{6}))
        self.assertIn("not mapped",m.backup_reason(wide,unmapped,membership,{6}))
        self.assertIn("Kodi groups: Other",m.backup_reason(wide,another,{2:{1},3:{2}},set(),{2:"Other"}))
        self.assertEqual(m.keeper_pairs(group,preferred,membership,{6}),[])
        self.assertIn("fresh working",m.keeper_reason(dict(wide,health="untested"),membership))

    def test_candidate_batch_bounded_and_never_name_only(self):
        rows=[row(str(i),i,state="untested") for i in range(1,m.MAX_PLAYBACK_TESTS+7)]
        rows.insert(0,row("fresh",99))
        rows.insert(0,row("opaque",100,channel=None))
        self.assertEqual(len(m.test_candidates([rows])),m.MAX_PLAYBACK_TESTS)
        self.assertEqual(len(m.test_candidates([rows],limit=None)),m.MAX_PLAYBACK_TESTS+6)
        self.assertEqual(len(m.test_candidates([rows,rows])),m.MAX_PLAYBACK_TESTS)

    def playback_fixture(self):
        health,store,monitor=MagicMock(),MagicMock(),MagicMock()
        channel={"channelid":7,"clientid":11,"uniqueid":99,"channel":"Example TV"}
        key=(11,99,"Example TV")
        health.xbmc.Player().isPlaying.return_value=False
        health.checked_channel.return_value=channel
        health.identity.return_value=key
        monitor.waitForAbort.return_value=False
        probe=health.new_playback_probe.return_value
        probe.terminal=None
        probe.av_started=True
        health.rpc.side_effect=[[],"OK",[],[]]
        return health,store,monitor,channel,key,probe

    def test_fast_playback_without_advancing_clock(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        with patch.object(m,"active_test_player",return_value=1), \
             patch.object(m,"stream_signal",return_value="played") as signal:
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                             ("played",True))
        self.assertEqual(signal.call_count,4)
        health.current_sample.assert_not_called()
        store.save.assert_called_once_with(key,"played",observed=True)
        store.save_duplicate_attempt.assert_called_once_with(key,"played")
        health.rpc.assert_called_with("Player.GetActivePlayers")

    def test_audio_only_does_not_qualify_keeper(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        with patch.object(m,"active_test_player",return_value=1), patch.object(m,"stream_signal",return_value="audio"):
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                             ("audio",True))
        store.save.assert_not_called()
        store.save_duplicate_attempt.assert_called_once_with(key,"audio")

    def test_stream_signal_distinguishes_video_audio_and_buffering(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        health.xbmc.getCondVisibility.return_value=False
        probe.isPlaying.return_value=True
        probe.isPlayingVideo.return_value=True
        health.rpc.side_effect=None
        health.rpc.return_value={"currentvideostream":{"index":0,"width":1280,"height":720,"codec":"h264"},
                                 "currentaudiostream":{"index":0,"channels":2,"codec":"aac"}}
        self.assertEqual(m.stream_signal(health,probe,1),"played")
        health.rpc.return_value={"currentvideostream":{},"currentaudiostream":{"index":0,"channels":2,"codec":"aac"}}
        self.assertEqual(m.stream_signal(health,probe,1),"audio")
        health.rpc.return_value={}
        self.assertEqual(m.stream_signal(health,probe,1),"signal")
        probe.av_started=False
        self.assertIsNone(m.stream_signal(health,probe,1))
        health.xbmc.getCondVisibility.return_value=True
        self.assertIsNone(m.stream_signal(health,probe,1))

    def test_timeout_with_stopped_player_can_continue(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        with patch.object(m,"active_test_player",return_value=1), patch.object(m,"stream_signal",return_value=None):
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                             ("timeout",True))
        store.save.assert_not_called()
        store.save_duplicate_attempt.assert_called_once_with(key,"timeout")
        self.assertEqual(monitor.waitForAbort.call_count,m.PLAYBACK_SECONDS + m.QUIET_TICKS - 1)

    def test_pending_tune_never_overlaps_next(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        health.rpc.side_effect=[[]]
        probe.av_started=False
        with patch.object(m,"active_test_player",return_value=None):
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                             ("pending",False))
        store.save.assert_not_called()
        store.save_duplicate_attempt.assert_called_once_with(key,"pending")

    def test_unscoped_error_never_allows_overlapping_tune(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        probe.terminal="failed"
        health.rpc.side_effect=[[]]
        with patch.object(m,"active_test_player",return_value=None):
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                             ("pending",False))
        store.save.assert_not_called()

    def test_stale_stop_callback_while_exact_channel_active(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        def active(*args):
            probe.terminal="stopped"
            return 1
        with patch.object(m,"active_test_player",side_effect=active), \
             patch.object(m,"stream_signal",return_value="played"):
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                             ("played",True))

    def test_correlated_terminal_can_continue_after_idle(self):
        for terminal, outcome in (("failed","failed"),("stopped","interrupted")):
            health,store,monitor,channel,key,probe=self.playback_fixture()
            health.rpc.side_effect=[[],[],[]]
            probe.isPlaying.return_value=False
            calls=iter([1]+[None]*m.PLAYBACK_SECONDS)
            def active(*args):
                pid=next(calls)
                if pid is None:
                    probe.terminal=terminal
                return pid
            with patch.object(m,"active_test_player",side_effect=active), \
                 patch.object(m,"stream_signal",return_value=None):
                self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                                 (outcome,True))
            store.save.assert_not_called()
            store.save_duplicate_attempt.assert_called_once_with(key,outcome)

    def test_cancelled_stops_own_playback_and_never_continues(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        with patch.object(m,"active_test_player",return_value=1):
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,
                                             MagicMock(side_effect=[False,True])),("cancelled",False))
        store.save.assert_not_called()

    def test_batch_skips_recent_and_continues_stopped_timeout(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        health.xbmcgui.DialogProgress().iscanceled.return_value=False
        health.xbmc.Monitor().abortRequested.return_value=False
        health.identity.side_effect=lambda c: c["channelid"]
        store.duplicate_attempts.return_value={1:("timeout",100)}
        d.select.return_value=0
        d.yesno.return_value=True
        rows=[row("a",1,state="untested"),row("b",2,state="untested"),row("c",3,state="untested")]
        with patch.object(m.time,"time",return_value=110), \
             patch.object(m,"check_playback",side_effect=[("timeout",True),("played",True)]) as check:
            m.auto_test(health,store,d,[rows])
        self.assertEqual([c.args[2]["channelid"] for c in check.call_args_list],[2,3])
        self.assertIn("Video: 1",d.ok.call_args.args[1])
        self.assertIn("Timed out: 1",d.ok.call_args.args[1])
        self.assertIn("Not tested: 0",d.ok.call_args.args[1])
        health.toggle_merge.assert_not_called()

    def test_unattended_pending_settles_and_moves_on(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmcgui.DialogProgress().iscanceled.return_value=False
        health.xbmc.Monitor().abortRequested.return_value=False
        health.status.return_value="played"
        a,b=row("a",1,state="untested"),row("b",2,state="untested")
        observer=MagicMock()
        with patch.object(m,"check_playback",side_effect=[("pending",False),("played",True)]) as check, \
             patch.object(m,"settle_pending",return_value=True) as settle:
            self.assertTrue(m.run_queue(health,store,d,[(0,a),(1,b)],0,2,10,
                             observer=observer,summary=False,unattended=True))
            settle.assert_called_once()
            self.assertEqual(check.call_count,2)
            self.assertEqual(observer.call_args_list[0].args,(a,"timeout",True))
            d.ok.assert_not_called()

    def test_unattended_still_stops_on_unresolved_tune(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmcgui.DialogProgress().iscanceled.return_value=False
        health.xbmc.Monitor().abortRequested.return_value=False
        a,b=row("a",1,state="untested"),row("b",2,state="untested")
        with patch.object(m,"check_playback",return_value=("pending",False)) as check, \
             patch.object(m,"settle_pending",return_value=False):
            self.assertFalse(m.run_queue(health,store,d,[(0,a),(1,b)],0,2,10,
                             summary=False,unattended=True))
            check.assert_called_once()
            d.ok.assert_not_called()

    def test_pending_and_interrupted_channels_eligible_on_resume(self):
        health,store=MagicMock(),MagicMock()
        health.identity.side_effect=lambda c:c["channelid"]
        health.status.return_value="untested"
        store.records.return_value={}
        store.duplicate_attempts.return_value={1:("pending",100),2:("interrupted",100),3:("timeout",100)}
        channels=[{"channelid":i,"channel":str(i)} for i in range(1,4)]
        queued,skipped=m.ready_queue(health,store,[],channels,[],200)
        self.assertEqual({i for i,_ in queued},{1,2})
        self.assertEqual(skipped,1)

    def test_checkpoint_survives_cooldown(self):
        health,store=MagicMock(),MagicMock()
        health.identity.side_effect=lambda c:c["channelid"]
        health.status.return_value="untested"
        store.records.return_value={}
        store.duplicate_attempts.return_value={1:("timeout",100)}
        channels=[{"channelid":i,"channel":str(i)} for i in (1,2)]
        q,skipped=m.ready_queue(health,store,[],channels,[],1000000,{1:("","timeout")})
        self.assertEqual([i for i,_ in q],[2])
        self.assertEqual(skipped,1)

    def test_batch_counts_pending_and_untested(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        health.xbmcgui.DialogProgress().iscanceled.return_value=False
        health.xbmc.Monitor().abortRequested.return_value=False
        store.duplicate_attempts.return_value={}
        d.select.return_value=0
        d.yesno.return_value=True
        rows=[row("a",1,state="untested"),row("b",2,state="untested")]
        with patch.object(m,"check_playback",return_value=("pending",False)) as check:
            m.auto_test(health,store,d,[rows])
        check.assert_called_once()
        self.assertIn("Timed out: 1",d.ok.call_args_list[0].args[1])
        self.assertIn("Not tested: 1",d.ok.call_args_list[0].args[1])
        self.assertIn("pending",d.ok.call_args_list[1].args[1])

    def test_transient_stop_during_tune_recovers(self):
        health,store,monitor,channel,key,probe=self.playback_fixture()
        probe.isPlaying.return_value=False
        calls=iter([1,None,None,1,1,1,1,1])
        def active(*args):
            pid=next(calls)
            if pid is None:
                probe.terminal="stopped"
            return pid
        with patch.object(m,"active_test_player",side_effect=active), \
             patch.object(m,"stream_signal",side_effect=[None,"played","played","played","played"]):
            self.assertEqual(m.check_playback(health,store,channel,lambda tick:None,monitor,lambda:False),
                             ("played",True))

    def test_interrupted_tune_retried_once_before_next(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmcgui.DialogProgress().iscanceled.return_value=False
        health.xbmc.Monitor().abortRequested.return_value=False
        health.status.return_value="played"
        a,b=row("a",1,state="untested"),row("b",2,state="untested")
        with patch.object(m,"check_playback",side_effect=[("interrupted",True),("played",True),("played",True)]) as check:
            self.assertTrue(m.run_queue(health,store,d,[(0,a),(1,b)],0,2,m.PLAYBACK_SECONDS))
        self.assertEqual([c.args[2]["channelid"] for c in check.call_args_list],[1,1,2])
        self.assertIn("Video: 2",d.ok.call_args.args[1])

    def test_cleanup_queues_unique_channels_without_retesting_backups(self):
        health,store=MagicMock(),MagicMock()
        health.identity.side_effect=lambda c:c["channelid"]
        health.status.side_effect=lambda record,now: record[0] if record else "untested"
        first,backup=row("a",1),row("b",2,state="untested")
        unique={"channelid":3,"channel":"Unique"}
        tested={"channelid":4,"channel":"Recently tested"}
        store.records.return_value={}
        store.duplicate_attempts.return_value={4:("timeout",100)}
        queue,skipped=m.cleanup_queue(health,store,[[first,backup]],
                                      [first["channel"],backup["channel"],unique,tested],2000)
        self.assertEqual([r["channel"]["channelid"] for _,r in queue],[3])
        self.assertEqual(skipped,2)

    def test_ready_queue_tests_all_distinct_due_channels(self):
        health,store=MagicMock(),MagicMock()
        health.identity.side_effect=lambda c:c["channelid"]
        health.status.side_effect=lambda record,now:record[0] if record else "untested"
        store.records.return_value={1:("played",100)}
        store.duplicate_attempts.return_value={5:("failed",100)}
        ch=lambda i:{"channelid":i,"channel":"Channel "+str(i)}
        rows=[row("a",1),row("b",2),row("c",3),row("d",4),row("e",5)]
        for r in rows: r["channel"]=ch(r["channel"]["channelid"])
        q,skipped=m.ready_queue(health,store,rows,[ch(i) for i in range(1,6)],[(rows[0],rows[1])],1200)
        self.assertEqual({n for n,_ in q},{3,4,5})
        self.assertEqual(skipped,2)
        self.assertEqual(len({g for g,_ in q}),len(q))

    def test_failed_quarantine_requires_exact_first_failure_and_protects_groups(self):
        import sys
        from types import SimpleNamespace
        health,store=MagicMock(),MagicMock()
        health.identity.side_effect=lambda c:c["channelid"]
        health.status.side_effect=lambda record,now:record[0] if record else "untested"
        health.RACING=m.re.compile("racing",m.re.I)
        r=row("a",1,name="Example TV",provider="slyguy.plex.live",stream_key=b"a"*32,groups=("Australia",))
        key=m.cleanup_source(r)
        store.records.return_value={}
        groups={1:{1,2}}
        names={1:"All channels",2:"Australia"}
        with patch.dict(sys.modules,{"lineup":SimpleNamespace(GROUPS={"Australia","Plex Live","Horse Racing"})}):
            store.cleanup_failures.return_value={1:(key,1000,1900,1)}
            self.assertEqual(m.failed_rows(health,store,[r],groups,set(),names,2000),[r])
            store.cleanup_failures.return_value={1:(key,1000,1900,2)}
            self.assertEqual(m.failed_rows(health,store,[r],groups,set(),names,2000),[r])
            for variant,protected,labels in ((dict(r,name="Sky Racing 1"),set(),names),
                    (dict(r,customized=True),set(),names),(r,{1},names),(r,set(),{1:"All channels",2:"My favourites"}),
                    (dict(r,stream_key=b"b"*32),set(),names)):
                self.assertEqual(m.failed_rows(health,store,[variant],groups,protected,labels,2000),[])
            store.records.return_value={1:("played",1950)}
            self.assertEqual(m.failed_rows(health,store,[r],groups,set(),names,2000),[])

    def test_migrate_exact_saved_timeout_but_retest_legacy_unverified(self):
        health,store=MagicMock(),MagicMock()
        health.identity.side_effect=lambda c:c["channelid"]
        health.status.return_value="untested"
        store.records.return_value={}
        a,b,c=[row(x,i,stream_key=bytes(x,"ascii")*32) for i,x in enumerate("abc",1)]
        source=m.cleanup_source(a)
        store.ready_checkpoint.return_value={1:(source,"timeout"),2:("old","timeout")}
        store.duplicate_attempts.return_value={1:("timeout",100),2:("timeout",100),3:("failed",100)}
        store.cleanup_failures.return_value={}
        m.import_saved_failures(health,store,[a,b,c],200)
        store.record_cleanup_result.assert_called_once_with(1,source,"timeout",True,now=100)
        store.cleanup_failures.return_value={1:(source,100,100,1)}
        channels=[dict(r["channel"],channel=r["name"]) for r in (a,b,c)]
        q,skipped=m.ready_queue(health,store,[a,b,c],channels,[],200,store.ready_checkpoint())
        self.assertEqual({i for i,_ in q},{2,3})
        self.assertEqual(skipped,1)

    def test_prepare_lineup_stops_before_mutation_on_unsafe_tune(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        health.rpc.return_value=[]
        store.duplicate_attempts.return_value={}
        d.yesno.return_value=True
        with patch.object(m,"collect_ready",return_value=([],[],[],{},{},{})), \
             patch.object(m,"ready_queue",return_value=([(1,row("a",1))],0)), \
             patch.object(m,"run_queue",return_value=False),patch.object(m,"apply") as apply:
            self.assertFalse(m.ready_lineup(health,store,d))
            apply.assert_not_called()
            health.launch_merge.assert_not_called()
            d.yesno.assert_called_once()

    def test_apply_saved_cleanup_skips_all_tunes_and_merges_first_failure(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        health.rpc.return_value=[]
        health.status.return_value="untested"
        store.duplicate_attempts.return_value={}
        store.records.return_value={}
        d.yesno.return_value=True
        a=row("a",1)
        channels=[a["channel"]]
        first=([a],channels,[],{},{},{})
        second=([],channels,[],{},{},{})
        with patch.object(m,"collect_ready",side_effect=[first,first,second]), \
             patch.object(m,"ready_queue",return_value=([(1,a)],0)), \
             patch.object(m,"failed_rows",side_effect=[[a],[]]), \
             patch.object(m,"apply_failed",return_value=1) as apply, \
             patch.object(m,"run_queue") as tune:
            self.assertTrue(m.ready_lineup(health,store,d,saved_only=True))
            tune.assert_not_called()
            apply.assert_called_once()
            health.launch_merge.assert_called_once()
            health.remember_lineup_merge.assert_called_once_with(store,channels,{1})
            store.clear_ready_checkpoint.assert_not_called()

    def test_prepare_lineup_bulk_applies_and_merges_once(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        health.rpc.return_value=[]
        health.status.return_value="played"
        store.duplicate_attempts.return_value={}
        store.records.return_value={}
        d.yesno.return_value=True
        a,b=row("a",1),row("b",2)
        channels=[a["channel"],b["channel"]]
        first=([a,b],channels,[(a,b)],{},{},{})
        second=([a],channels,[],{},{},{})
        with patch.object(m,"collect_ready",side_effect=[first,first,second]), \
             patch.object(m,"ready_queue",return_value=([],1)),patch.object(m,"failed_rows",return_value=[]), \
             patch.object(m,"apply",return_value=1) as apply:
            self.assertTrue(m.ready_lineup(health,store,d))
            apply.assert_called_once()
            health.launch_merge.assert_called_once()
            d.yesno.assert_called_once()

    def test_quality_suffix_only_and_matching_schedule_required(self):
        hd=row("h",1,name="GB News HD")
        fhd=row("f",2,name="GB News (FHD)")
        sd=row("s",3,name="GB News - SD")
        regional=row("r",4,name="GB News AU HD")
        shifted=row("t",5,name="GB News +1 HD")
        wrong=row("w",6,name="GB News [1080p]")
        names, verified=m.clusters([hd,fhd,sd,regional,shifted,wrong],
                                  {r["epg"]:("same",) for r in (hd,fhd,sd,regional,shifted)} | {"w":("other",)})
        self.assertEqual(list(names),["gb news"])
        self.assertEqual(verified,[[hd,fhd,sd]])
        self.assertEqual([m.quality(r) for r in (hd,fhd,sd)],[0,1,2])
        self.assertEqual(m.duplicate_key("BBC HD +1"),"bbc hd +1")
        self.assertEqual(m.duplicate_key("Radio FHDsomething"),"radio fhdsomething")

    def test_hd_keeper_preferred_and_never_hidden_by_lower_quality(self):
        hd=row("z",1,name="GB News HD")
        fhd=row("a",2,name="GB News FHD",state="confirmed")
        sd=row("b",3,name="GB News SD")
        membership={1:{1},2:{1},3:{1}}
        self.assertEqual(m.plan([[fhd,sd,hd]],membership,set()),[(hd,fhd),(hd,sd)])
        self.assertIn("Preferred quality",m.backup_reason(fhd,hd,membership,set()))
        self.assertEqual(m.plan([[dict(hd,health="untested"),fhd,sd]],membership,set()),[(fhd,sd)])
        self.assertEqual(m.plan([[hd,fhd,sd]],membership,{2}),[(hd,sd)])
        self.assertEqual(m.plan([[hd,dict(fhd,groups=frozenset({"NZ"})),sd]],membership,set()),[(hd,sd)])

    def test_automatic_queue_hd_first_even_if_fhd_already_working(self):
        health=MagicMock()
        health.identity.side_effect=lambda c:c["channelid"]
        rows=[row("f",2,name="X FHD"),row("h",1,state="untested",name="X HD"),
              row("s",3,state="untested",name="X SD")]
        queue,skipped=m.automatic_candidates(health,[rows],{},100)
        self.assertEqual([(g,r["channel"]["channelid"]) for g,r in queue],[(0,1)])
        self.assertEqual(skipped,1)
        queue,skipped=m.automatic_candidates(health,[rows],{1:("timeout",99)},100)
        self.assertEqual(queue,[])
        self.assertEqual(skipped,2)

    def test_batch_stops_testing_group_after_first_working_copy(self):
        for outcomes,expected in (
            ([("played",True),("played",True)],[1,4]),
            ([("timeout",True),("played",True),("played",True)],[1,2,4])):
            health,store,d=MagicMock(),MagicMock(),MagicMock()
            health.xbmc.Player().isPlaying.return_value=False
            health.xbmcgui.DialogProgress().iscanceled.return_value=False
            health.xbmc.Monitor().abortRequested.return_value=False
            store.duplicate_attempts.return_value={}
            health.status.return_value="played"
            d.select.return_value=0
            d.yesno.return_value=True
            first=[row("a",3,state="untested",name="X SD"),
                   row("b",2,state="untested",name="X FHD"),
                   row("c",1,state="untested",name="X HD")]
            second=[row("a2",4,state="untested",name="Y"),
                    row("b2",5,state="untested",name="Y")]
            with patch.object(m,"check_playback",side_effect=outcomes) as check:
                m.auto_test(health,store,d,[first,second])
            self.assertEqual([c.args[2]["channelid"] for c in check.call_args_list],expected)
            self.assertIn("Skipped: "+str(5-len(expected)),d.ok.call_args.args[1])
            health.toggle_merge.assert_not_called()

    def test_back_from_duplicate_detail_to_copies_group_and_root(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        group=[row("a",1),row("b",2)]
        d.select.side_effect=[2,0,0,-1,-1,-1]
        with patch.object(m,"snapshot",return_value=(({ "example":group },[group]),[],None)) as snapshot:
            self.assertFalse(m.menu(health,store,d))
        self.assertEqual([c.args[0] for c in d.select.call_args_list],
                         [m.TITLE,"Matching schedules","Sources and health (read only)",
                          "Sources and health (read only)","Matching schedules",m.TITLE])
        snapshot.assert_called_once()
        health.toggle_merge.assert_not_called()

    def test_manual_keeper_back_never_confirms_exclusion(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        group=[row("a",1),row("b",2)]
        d.select.side_effect=[0,0,0,0,-1,-1,-1,-1]
        with patch.object(m,"confirm_exclusions") as confirm:
            self.assertIsNone(m.keeper_menu(health,store,d,[group],{1:{1},2:{1}},set(),{},True))
            confirm.assert_not_called()

    def test_duplicate_pause_offers_merge_only_after_confirmed_apply(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        a,b=row("a",1),row("b",2)
        d.yesno.return_value=True
        with patch.object(m,"snapshot",return_value=(({},[[a,b]]),[],None)), \
             patch.object(m,"protections",return_value=({1:{1},2:{1}},set())), \
             patch.object(m,"apply",return_value=1) as apply:
            health.offer_merge.return_value=False
            self.assertEqual(m.confirm_exclusions(health,store,d,[(a,b)]),"changed")
            apply.assert_called_once()
            self.assertIn("1 backups paused",health.offer_merge.call_args.args[1])
            health.offer_merge.return_value=True
            self.assertEqual(m.confirm_exclusions(health,store,d,[(a,b)]),"merge")
            health.offer_merge.reset_mock()
            d.yesno.return_value=False
            self.assertIsNone(m.confirm_exclusions(health,store,d,[(a,b)]))
            health.offer_merge.assert_not_called()

    def test_duplicate_merge_exit_propagates_without_more_scan(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        group=[row("a",1),row("b",2)]
        d.select.return_value=1
        with patch.object(m,"snapshot",return_value=(({ "example":group },[group]),[],None)) as snapshot, \
             patch.object(m,"protections",return_value=({1:{1},2:{1}},set())), \
             patch.object(m,"confirm_exclusions",return_value="merge"):
            self.assertTrue(m.menu(health,store,d))
            snapshot.assert_called_once()
            d.select.assert_called_once()

    def test_different_playback_never_stopped(self):
        health=MagicMock()
        health.rpc.side_effect=[[{"type":"video","playerid":1}],{"item":{"type":"channel","id":123}}]
        with self.assertRaisesRegex(RuntimeError,"Different playback"):
            m.active_test_player(health,{"channelid":7})
        self.assertEqual(health.rpc.call_count,2)

    def test_manual_keeper_revalidated_without_auto_substitution(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        a,b=row("a",1),row("b",2)
        d.yesno.return_value=True
        with patch.object(m,"snapshot",return_value=(({},[[a,b]]),[],None)), \
             patch.object(m,"protections",return_value=({1:{1},2:{1}},set())), \
             patch.object(m,"apply",return_value=1) as apply:
            m.confirm_exclusions(health,store,d,[(b,a)])
            apply.assert_called_once_with(health,store,[(b,a)])
        changed=dict(b,channel={"channelid":2,"clientid":99})
        with patch.object(m,"snapshot",return_value=(({},[[a,changed]]),[],None)), \
             patch.object(m,"protections",return_value=({1:{1},2:{1}},set())), \
             patch.object(m,"apply") as apply:
            with self.assertRaisesRegex(RuntimeError,"Evidence changed"):
                m.confirm_exclusions(health,store,d,[(b,a)])
            apply.assert_not_called()

    def test_auto_playback_requires_explicit_consent(self):
        health,store,d=MagicMock(),MagicMock(),MagicMock()
        health.xbmc.Player().isPlaying.return_value=False
        store.duplicate_attempts.return_value={}
        d.select.return_value=0
        d.yesno.return_value=False
        with patch.object(m,"check_playback") as test:
            m.auto_test(health,store,d,[[row("a",1,state="untested"),row("b",2)]])
            test.assert_not_called()
        store.save.assert_not_called()
        health.toggle_merge.assert_not_called()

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

    def test_simple_client_selects_exact_merge_instance(self):
        health = MagicMock()
        clients = [{"addonid":"pvr.iptvsimple","clientid":3,"instanceid":1},
                   {"addonid":"pvr.iptvsimple","clientid":4,"instanceid":2},
                   {"addonid":"pvr.other","clientid":5,"instanceid":1}]
        def omega_rpc(method, params=None):
            self.assertEqual(method, "PVR.GetClients")
            if params is not None and set(params) - {"limits"}:
                raise RuntimeError("Invalid params.")
            return {"clients": clients}
        health.rpc.side_effect = omega_rpc
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            profile = folder / "merge"
            def info(key):
                return {"version":"21.11.0","profile":str(folder)}[key]
            health.xbmcaddon.Addon().getAddonInfo.side_effect = info
            health.xbmcvfs.translatePath.side_effect = lambda value: value
            health.slyguy_setting.return_value = "http://127.0.0.1:8097/"
            def config(i, kind, source):
                field = "m3uPath" if kind == 0 else "m3uUrl"
                (folder / ("instance-settings-%s.xml" % i)).write_text(
                    '<settings version="2"><setting id="m3uPathType">%s</setting><setting id="%s">%s</setting></settings>' % (kind, field, source))
            config(1, 1, "https://example.invalid/other.m3u")
            config(2, 1, "http://127.0.0.1:8097/playlist.m3u8")
            self.assertEqual(m.simple_client(health, profile), 4)
            health.rpc.assert_called_once_with("PVR.GetClients")
            # Local path also works; competing exact sources must not be guessed.
            config(2, 0, str(profile / "playlist.m3u8"))
            self.assertEqual(m.simple_client(health, profile), 4)
            config(1, 1, "http://127.0.0.1:8097/playlist.m3u8")
            with self.assertRaisesRegex(m.ClientIdentityUnavailable, "2 matching"):
                m.simple_client(health, profile)
            config(1, 1, "https://example.invalid/other.m3u")
            config(2, 1, "http://127.0.0.1:9999/playlist.m3u8")
            with self.assertRaisesRegex(m.ClientIdentityUnavailable, "0 matching"):
                m.simple_client(health, profile)
            (folder / "instance-settings-2.xml").unlink()
            with self.assertRaisesRegex(m.ClientIdentityUnavailable, "Cannot read"):
                m.simple_client(health, profile)
            clients.clear()
            with self.assertRaisesRegex(m.ClientIdentityUnavailable, "no IPTV Simple"):
                m.simple_client(health, profile)

    def test_ambiguous_client_keeps_review_and_disables_changes(self):
        health, store, dialog = MagicMock(), MagicMock(), MagicMock()
        health.xbmc.Player().isPlaying.return_value = False
        with tempfile.TemporaryDirectory() as tmp:
            profile = Path(tmp)
            (profile / "playlist.m3u8").write_text("#EXTM3U\n")
            (profile / "epg.xml").write_text("<tv/>")
            health.merge_addon().getAddonInfo.return_value = tmp
            health.xbmcvfs.translatePath.side_effect = lambda p: p
            rows = [row("a", 1), row("b", 2)]
            guide = {"a": ("same",), "b": ("same",)}
            with patch.object(m, "read_rows", return_value=rows), \
                 patch.object(m, "schedules", return_value=guide), \
                 patch.object(m, "simple_client", side_effect=m.ClientIdentityUnavailable("Ambiguous client")):
                (names, verified), channels, warning = m.snapshot(health, store, dialog)
                self.assertEqual(len(names), 1)
                self.assertEqual(len(verified), 1)
                self.assertEqual(warning, "Ambiguous client")
                self.assertTrue(all(r["channel"] is None for r in rows))
                dialog.select.side_effect = [1,-1]
                m.menu(health, store, dialog)
                health.toggle_merge.assert_not_called()
                store.remember_pause.assert_not_called()

    def test_native_favourites_are_protected(self):
        health=MagicMock()
        health.rpc.return_value={"favourites":[{"path":"pvr://channels/tv/All channels/xyz"}]}
        with self.assertRaises(RuntimeError):
            m.protections(health,[],{1})
        self.assertEqual(health.rpc.call_count,1)

    def test_exact_native_favourite_protects_only_matching_instance_and_uid(self):
        health=MagicMock()
        channels=[{"channelid":1,"clientid":11,"uniqueid":99},
                  {"channelid":2,"clientid":12,"uniqueid":99},
                  {"channelid":3,"clientid":11,"uniqueid":100}]
        clients=[{"addonid":"pvr.iptvsimple","instanceid":1,"clientid":11},
                 {"addonid":"pvr.iptvsimple","instanceid":2,"clientid":12}]
        health.rpc.side_effect=[
            {"favourites":[{"type":"media","path":"pvr://channels/tv/Favourites@-1/1@pvr.iptvsimple_99.pvr"},
                           {"type":"window","windowparameter":"pvr://channels/tv/*/1@pvr.iptvsimple_99.pvr"},
                           {"type":"media","path":"plugin://plugin.video.example/"}]},
            {"clients":clients},
            {"channelgroups":[{"channelgroupid":8,"label":"All channels"}]},
            {"channels":channels}]
        self.assertEqual(m.protections(health,channels,{1,2,3}),({1:{8},2:{8},3:{8}},{1}))
        self.assertEqual(health.rpc.call_args_list[1].args,("PVR.GetClients",))
        a,b,c=row("a",1),row("b",2),row("c",3)
        pairs=m.plan([[a,b,c]],{1:{8},2:{8},3:{8}},{1})
        self.assertEqual({backup["channel"]["channelid"] for _,backup in pairs},{2,3})

    def test_non_pvr_and_radio_favourites_do_not_block(self):
        health=MagicMock()
        health.rpc.return_value={"favourites":[
            {"type":"media","path":"https://example.com/video"},
            {"type":"script","path":"script.example"},
            {"type":"androidapp","path":"androidapp://sources/apps/example"},
            {"type":"window","windowparameter":""},
            {"type":"media","path":"pvr://channels/radio/All%20channels@-1/1@pvr.iptvsimple_99.pvr"}]}
        self.assertEqual(m.native_favourite_ids(health,[],{1}),set())
        self.assertEqual(health.rpc.call_count,1)

    def test_legacy_favourite_protects_across_same_addon_instances(self):
        health=MagicMock()
        health.rpc.side_effect=[
            {"favourites":[{"type":"media","path":"pvr://channels/tv/*/pvr.iptvsimple_99.pvr"}]},
            {"clients":[{"addonid":"pvr.iptvsimple","instanceid":1,"clientid":11},
                        {"addonid":"pvr.iptvsimple","instanceid":2,"clientid":12},
                        {"addonid":"pvr.other","instanceid":1,"clientid":13}]}]
        channels=[{"channelid":i,"clientid":i+10,"uniqueid":99} for i in (1,2,3)]
        self.assertEqual(m.native_favourite_ids(health,channels,{1,2,3}),{1,2})

    def test_opaque_or_unknown_favourite_never_allows_changes(self):
        for favourite in (
            {"type":"media","path":"pvr://channels/tv/All channels/xyz"},
            {"type":"window","windowparameter":"pvr%3A%2F%2Fchannels%2Ftv%2F"},
            {"type":"unknown","path":"plugin://example"},
            {"type":"media"},
        ):
            with self.subTest(favourite=favourite):
                health=MagicMock()
                health.rpc.return_value={"favourites":[favourite]}
                with self.assertRaises(RuntimeError):
                    m.native_favourite_ids(health,[],{1})

    def test_missing_or_ambiguous_instance_fails_closed(self):
        target={"type":"media","path":"pvr://channels/tv/*/1@pvr.iptvsimple_99.pvr"}
        client={"addonid":"pvr.iptvsimple","instanceid":1,"clientid":11}
        for clients in ([], [client,dict(client,clientid=12)], [dict(client,instanceid="1")]):
            with self.subTest(clients=clients):
                health=MagicMock()
                health.rpc.side_effect=[{"favourites":[target]},{"clients":clients}]
                with self.assertRaises(RuntimeError):
                    m.native_favourite_ids(health,[],{1})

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
