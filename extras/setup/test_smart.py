import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m
smart=load("smart",Path(__file__).parent/"script.blinkie.setup/smart.py")
dup=load("smart_duplicates",Path(__file__).parent/"script.blinkie.setup/duplicates.py")
audit=load("channel_audit",ROOT/"tools/channel_audit.py")


def row(i,name="Hot Ones HD",state="played",groups=("Australia",)):
    return {"name":name,"stream_key":bytes([i]),"fingerprint":str(i),
            "provider":"plugin.program.blinkie.countrygroups","source":"Samsung",
            "slug":str(i),"channel":{"channelid":i},"health":state,
            "groups":frozenset(groups),"customized":False}


class SmartTests(unittest.TestCase):
    def test_union_countries_with_working_keeper(self):
        a,b,c=row(1),row(2,state="untested",groups=("New Zealand",)),row(3,state="untested",groups=("United Kingdom",))
        p,u=smart.propose([[a,b,c]],{}, {1:{1},2:{2},3:{3}},set(),{1:"Australia",2:"New Zealand",3:"United Kingdom"},dup)
        self.assertEqual(p[0][:3],(a,[b,c],["New Zealand","United Kingdom"]))
        self.assertEqual(len(u),3)

    def test_new_hd_does_not_replace_remembered_working_keeper(self):
        a,b,c=row(1,"Hot Ones FHD"),row(2,"Hot Ones SD"),row(3,"Hot Ones HD")
        pref={smart.source_id(a):smart.source_id(a), smart.source_id(b):smart.source_id(a)}
        p,u=smart.propose([[a,b,c]],pref,{1:{1},2:{1},3:{1}},set(),{1:"Australia"},dup)
        self.assertEqual(p[0][0],a)
        self.assertEqual(p[0][1],[b,c])

    def test_stale_or_absent_keeper_no_proposal(self):
        a,b=row(1,state="recheck"),row(2)
        pref={smart.source_id(a):smart.source_id(a),smart.source_id(b):smart.source_id(a)}
        for rows in ([a,b],[b,row(3)]):
            p,u=smart.propose([rows],pref,{1:{1},2:{1},3:{1}},set(),{1:"Australia"},dup)
            self.assertIsNone(p[0][0])
            self.assertEqual(u,[])

    def test_protected_and_custom_group_not_suppressed(self):
        a,b,c,d=row(1),row(2),row(3,groups=("Custom",)),row(4)
        d["customized"]=True
        p,u=smart.propose([[a,b,c,d]],{}, {1:{1},2:{1},3:{2},4:{1}},{2},{1:"Australia",2:"Custom"},dup)
        self.assertEqual(p[0][1],[])

    def test_export_same_adapter_only_and_restore(self):
        a,b,c=row(1),row(2,groups=("New Zealand",)),row(3,groups=("United Kingdom",))
        for i,r in enumerate((a,b,c),1):
            r.update(slug="2."+str(i),epg=str(i))
        c["provider"]="slyguy.plex.live"
        membership={1:{1},2:{2},3:{3}}
        names={1:"Australia",2:"New Zealand",3:"United Kingdom"}
        health=MagicMock()
        health.identity.side_effect=lambda c:(1,c["channelid"],"TV")
        p,_=smart.propose([[a,b,c]],{},membership,set(),names,dup)
        rules=smart.export_plans(p,membership,names,health,{})
        self.assertEqual(len(rules),1)
        key=next(iter(rules))
        self.assertEqual(len(rules[key]["backups"]),1)
        with tempfile.TemporaryDirectory() as tmp:
            store=MagicMock(); store.connect.side_effect=lambda:sqlite3.connect(Path(tmp)/"health.db")
            ledger=smart.Consolidation(store)
            ledger.save(rules)
            self.assertEqual(ledger.rules(),rules)
            ledger.restore(key)
            self.assertEqual(ledger.rules(),{})

    def test_export_extends_approved_rule_without_replacing_backups(self):
        a,b,c=row(1),row(2,groups=("New Zealand",)),row(3,groups=("United Kingdom",))
        for i,r in enumerate((a,b,c),1):
            r.update(slug="2."+str(i),epg=str(i))
        health=MagicMock()
        health.identity.side_effect=lambda c:(1,c["channelid"],"TV")
        members={1:{1,2},2:{2},3:{3}}
        names={1:"Australia",2:"New Zealand",3:"United Kingdom"}
        old=smart.export_plans([(a,[b],["New Zealand"],"")],members,names,health,{})
        a["groups"]=frozenset({"Australia","New Zealand"})
        new=smart.export_plans([(a,[c],["United Kingdom"],"")],members,names,health,old)
        self.assertEqual(len(next(iter(new.values()))["backups"]),2)
        self.assertEqual(next(iter(new.values()))["keeper"]["groups"],["Australia"])

    def test_native_plex_preserves_groups_and_export_rules(self):
        a,b,c=row(1),row(2),row(3,groups=("New Zealand",))
        b["provider"]=c["provider"]="slyguy.plex.live"
        p=[(a,[b,c],[],"")]
        m={1:{1},2:{1},3:{2}}
        names={1:"Australia",2:"New Zealand"}
        self.assertEqual(smart.native_pairs(p,m,set(),names,dup,{}),[(a,b)])
        self.assertEqual(smart.native_pairs(p,m,{2},names,dup,{}),[])
        existing={"b":{"keeper":{"key":b["stream_key"].hex()},"backups":[]}}
        self.assertEqual(smart.native_pairs(p,m,set(),names,dup,existing),[])

    def test_auto_setting_defaults_off_and_idle_snapshot_no_tuning(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=MagicMock();store.connect.side_effect=lambda:sqlite3.connect(Path(tmp)/"health.db")
            self.assertFalse(smart.auto_setting(store))
            health=MagicMock()
            health.xbmc.Player().isPlaying.return_value=False
            health.rpc.return_value=[]
            health.channels.return_value=[{"channelid":1}]
            health.identity.return_value=(1,2,"TV")
            store.records.return_value={(1,2,"TV"):("played",123)}
            health.status.return_value="played"
            health.xbmcvfs.translatePath.return_value=tmp
            self.assertTrue(smart.record_idle_snapshot(health,store))
            with store.connect() as db:
                self.assertIn("played",db.execute("SELECT summary FROM smart_idle_summary").fetchone()[0])
            health.start_channel.assert_not_called()
            health.xbmc.Player().isPlaying.return_value=True
            self.assertFalse(smart.record_idle_snapshot(health,store))

    def test_register_survives_reopen_preserves_other_tables(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"test.db"
            store=MagicMock();store.connect.side_effect=lambda:sqlite3.connect(path)
            with sqlite3.connect(path) as c:
                c.execute("CREATE TABLE health (state TEXT)")
                c.execute("INSERT INTO health VALUES ('played')")
            smart.Register(store).save([("a","a"),("b","a")],100)
            smart.Register(store).save([("c","a")],101)
            self.assertEqual(smart.Register(store).preferences(),{"a":"a","b":"a","c":"a"})
            with sqlite3.connect(path) as c:
                self.assertEqual(c.execute("SELECT state FROM health").fetchone(),("played",))

    def test_log_report_never_returns_raw_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"kodi.log"
            p.write_text("HTTP error 403 https://secret.example/auth?token=private\nConnection refused\n")
            result=smart.log_counts(p)
            self.assertEqual(sum(result.values()),2)
            self.assertNotIn("secret",str(result))
            self.assertNotIn("private",str(result))

    def test_log_window_records_only_new_events_and_no_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"kodi.log"
            path.write_text("HTTP error 404 https://example.invalid/old\n")
            health=MagicMock()
            health.xbmcvfs.translatePath.return_value=tmp
            marker=smart.log_marker(health)
            with path.open("a") as f:
                f.write("HTTP error 403 https://example.invalid/token=secret\n")
            store=MagicMock()
            store.connect.side_effect=lambda:sqlite3.connect(Path(tmp)/"health.db")
            smart.record_findings(store,(1,2,"TV"),"interrupted",marker)
            result=smart.saved_findings(store)
            self.assertEqual(result[(1,2,"TV")][0],"interrupted")
            self.assertEqual(sum(result[(1,2,"TV")][1].values()),1)
            self.assertNotIn("secret",str(result))
            self.assertNotIn("404",str(result))
            # Log rotation cannot attribute later lines to the old tune.
            path.rename(Path(tmp)/"old.log")
            path.write_text("HTTP error 429\n")
            self.assertEqual(smart.tune_findings(marker),{})

    def test_catalogue_name_only_and_distinct_schedule(self):
        time=1000
        seq=[[1000+i*3600,"Episode "+str(i)] for i in range(5)]
        other=[[p[0]+60,p[1]] for p in seq]
        entries=[("Samsung","a","Hot Ones HD",("au",),seq),
                 ("Plex","b","Hot Ones FHD",("nz",),seq),
                 ("Plex","c","Hot Ones SD",("gb",),other),
                 ("Plex","d","Hot Ones",("ca",),None)]
        r=audit.audit(entries,time)
        self.assertEqual(r["name_excess"],3)
        self.assertEqual(r["schedule_excess"],1)
        self.assertTrue(r["report_only"])
        self.assertNotIn("Episode",str(r))


if __name__=="__main__":
    unittest.main()
