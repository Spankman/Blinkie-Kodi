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


class SmartExportTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        self.now=1000
        self.programs=[[1000+i*3600,"Episode "+str(i)] for i in range(5)]
        self.meta={"regions":{"au":{"channels":{"a":{"programs":self.programs}}},
                              "nz":{"channels":{"b":{"programs":self.programs}}}}}
        self.raw='#EXTM3U\n#EXTINF:-1 tvg-id="a" group-title="News;Australia",TV\nplugin://slyguy.samsung.tv.plus/?id=a\n#EXTINF:-1 tvg-id="b" group-title="News;New Zealand",TV\nplugin://slyguy.samsung.tv.plus/?id=b'
        def row(epg,country):
            return dict(key=hashlib.sha256(("TV\0plugin://slyguy.samsung.tv.plus/?id="+epg).encode()).hexdigest(),
                        epg=epg,groups=["News",country,"Samsung TV Plus"])
        self.rules=[dict(keeper=row("a","Australia"),backups=[row("b","New Zealand")])]

    def run_export(self, raw=None, rules=None, hidden=()):
        from grouping import smart_consolidate
        return smart_consolidate(self.raw if raw is None else raw,
                                 self.rules if rules is None else rules,self.meta,self.now,["Samsung TV Plus"],hidden)

    def test_atomic_country_union_and_exact_stream(self):
        out,n=self.run_export()
        self.assertEqual(n,1)
        self.assertIn('group-title="Australia;New Zealand;News"',out)
        self.assertIn('tvg-id="a"',out)
        self.assertNotIn('tvg-id="b"',out)
        self.assertTrue(out.strip().endswith('?id=a'))

    def test_changed_guide_preserves_original(self):
        self.meta["regions"]["nz"]["channels"]["b"]["programs"]=[[p[0]+60,p[1]] for p in self.programs]
        self.assertEqual(self.run_export(),(self.raw,0))

    def test_missing_keeper_or_changed_url_or_group_preserves_all(self):
        for raw in (self.raw.replace("?id=a","?id=d"),self.raw.replace("News;Australia","Movies;Australia"),
                    "#EXTM3U\n#EXTINF:"+self.raw.split("#EXTINF:")[2]):
            self.assertEqual(self.run_export(raw=raw),(raw,0))

    def test_restore_removes_rule_and_hidden_groups_skip(self):
        self.assertEqual(self.run_export(rules=[]),(self.raw,0))
        self.assertEqual(self.run_export(hidden=["New Zealand"]),(self.raw,0))

    def test_ambiguous_duplicate_id_and_overlapping_plan_fail_open(self):
        raw=self.raw+"\n#EXTINF:-1 tvg-id=\"a\" group-title=\"News\",TV\nplugin://slyguy.samsung.tv.plus/?id=c"
        self.assertEqual(self.run_export(raw=raw),(raw,0))
        self.assertEqual(self.run_export(rules=self.rules*2),(self.raw,0))


class IncrementalTests(SmartExportTests):
    def setUp(self):
        super().setUp()
        self.rules[0]["pid"]=2
        self.rules[0]["keeper"]["identity"]=[1,11,"TV"]
        self.context=dict(pid=2,previous={"a"},overrides=set(),blocked_uids=set())
        self.meta["regions"]["gb"]={"channels":{"c":{"programs":self.programs}}}
        self.added=self.raw+'\n#EXTINF:-1 tvg-id="c" group-title="News;United Kingdom",TV HD\nplugin://slyguy.samsung.tv.plus/?id=c'

    def expand(self,raw,seen,links,init=True):
        from grouping import smart_incremental
        return smart_incremental(raw,self.rules,self.meta,self.now,["Samsung TV Plus"],[],self.context,seen,links,init)

    def test_baseline_no_automatic_suppression(self):
        r,seen,links,n=self.expand(self.added,set(),{},False)
        self.assertEqual(n,0)
        self.assertEqual(seen,{"a","b","c"})
        self.assertEqual(self.expand(self.added,seen,links)[3],0)

    def test_new_exact_schedule_copy_is_saved_and_group_transferred(self):
        from grouping import smart_consolidate
        r,seen,links,n=self.expand(self.added,{"a","b"},{})
        self.assertEqual(n,1)
        out,count=smart_consolidate(self.added,r,self.meta,self.now,["Samsung TV Plus"])
        self.assertEqual(count,2)
        self.assertIn("United Kingdom",out)
        self.assertEqual(self.expand(self.added,seen,links)[3],1)
        self.context["previous"].add("c")
        self.assertEqual(self.expand(self.added,seen,links)[3],0)

    def test_changed_schedule_unknown_group_or_existing_id_is_not_suppressed(self):
        self.meta["regions"]["gb"]["channels"]["c"]["programs"]=[[p[0]+60,p[1]] for p in self.programs]
        self.assertEqual(self.expand(self.added,{"a","b"},{})[3],0)
        self.meta["regions"]["gb"]["channels"]["c"]["programs"]=self.programs
        self.assertEqual(self.expand(self.added.replace("News;United Kingdom","Unknown;United Kingdom"),{"a","b"},{})[3],0)
        self.assertEqual(self.expand(self.added.replace(",TV HD",",TV +1"),{"a","b"},{})[3],0)
        self.context["previous"].add("c")
        self.assertEqual(self.expand(self.added,{"a","b"},{})[3],0)

    def test_favourite_or_uid_collision_and_native_override_protected(self):
        from grouping import pvr_uids
        self.context["blocked_uids"]=pvr_uids("TV HD","plugin://slyguy.samsung.tv.plus/?id=c")
        self.assertEqual(self.expand(self.added,{"a","b"},{})[3],0)
        self.context["blocked_uids"]=set()
        _,_,links,n=self.expand(self.added,{"a","b"},{})
        self.assertEqual(n,1)
        self.context["overrides"].add(links["c"]["slug"])
        self.assertEqual(self.expand(self.added,{"a","b"},{})[3],0)



class RuleGuardTests(unittest.TestCase):
    def test_read_only_guard_accepts_fresh_and_rejects_favourite_and_stale(self):
        import json,sqlite3,tempfile,time
        from types import SimpleNamespace
        from unittest.mock import patch
        from smart_rules import load_rules
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            setup=root/"script.blinkie.setup"; setup.mkdir()
            common=root/"script.module.slyguy"; common.mkdir()
            merge=root/"plugin.program.iptv.merge"; merge.mkdir()
            k=dict(key="a",slug="2.a",identity=[1,11,"TV"],cid=101,kodi_groups=["Australia"])
            b=dict(key="b",slug="2.b",identity=[1,12,"TV"],cid=102,kodi_groups=["New Zealand"])
            rule=dict(pid=2,keeper=k,backups=[b])
            with sqlite3.connect(setup/"channel-health.db") as db:
                db.execute("CREATE TABLE smart_consolidation (keeper TEXT,rule TEXT)")
                db.execute("INSERT INTO smart_consolidation VALUES (?,?)",("a",json.dumps(rule)))
                db.execute("CREATE TABLE health (client INTEGER,uid INTEGER,name TEXT,state TEXT,checked INTEGER)")
                db.execute("INSERT INTO health VALUES (1,11,'TV','played',?)",(int(time.time()),))
            with sqlite3.connect(common/"settings.db") as db:
                db.execute("CREATE TABLE settings (addon_id TEXT,key TEXT,value TEXT)")
            with sqlite3.connect(merge/"data.db") as db:
                db.execute("CREATE TABLE playlist (id INTEGER,group_name TEXT,default_visible INTEGER,skip_playlist_groups INTEGER,enabled INTEGER,path TEXT,source_type INTEGER)")
                db.execute("INSERT INTO playlist VALUES (2,'Samsung TV Plus',1,0,1,'plugin.program.blinkie.countrygroups',2)")
                db.execute('CREATE TABLE "override" (slug TEXT,playlist_id INTEGER)')
            fav=[]
            groups=[dict(channelgroupid=1,label="Australia"),dict(channelgroupid=2,label="New Zealand")]
            current=[dict(channelid=cid,clientid=1,uniqueid=uid,channel="TV",hidden=False,locked=False)
                     for cid,uid in ((101,11),(102,12))]
            def rpc(raw):
                r=json.loads(raw);method=r["method"];params=r["params"]
                if method=="Favourites.GetFavourites": result={"favourites":fav}
                elif method=="PVR.GetChannelGroups": result={"channelgroups":groups}
                else:
                    gid=params["channelgroupid"]
                    result={"channels":current if gid=="alltv" else [current[gid-1]]}
                return json.dumps({"result":result})
            versions={"plugin.program.iptv.merge":"0.30.20","script.module.slyguy":"0.87.13"}
            def addon(a):
                return SimpleNamespace(getAddonInfo=lambda key:versions.get(a,"") if key=="version" else str(root/a))
            modules={"xbmc":SimpleNamespace(executeJSONRPC=rpc),"xbmcaddon":SimpleNamespace(Addon=addon),
                     "xbmcvfs":SimpleNamespace(translatePath=lambda p:p)}
            with patch.dict(sys.modules,modules):
                self.assertEqual(load_rules(),([rule],["Samsung TV Plus"],[]))
                fav.append(dict(type="media",path="pvr://channels/tv/*/pvr.iptvsimple_12.pvr"))
                self.assertEqual(load_rules()[0],[])
                fav.clear()
                with sqlite3.connect(setup/"channel-health.db") as db:
                    db.execute("UPDATE health SET checked=0")
                self.assertEqual(load_rules()[0],[])



if __name__ == "__main__":
    unittest.main()

class ProtectedRacingExportTests(SmartExportTests):
    def test_preexisting_racing_rule_not_applied(self):
        import hashlib
        raw=self.raw.replace(",TV\n",",Sky Racing 1 HD\n")
        for member in [self.rules[0]["keeper"]]+self.rules[0]["backups"]:
            epg=member["epg"]
            member["key"]=hashlib.sha256(("Sky Racing 1 HD\0plugin://slyguy.samsung.tv.plus/?id="+epg).encode()).hexdigest()
        self.assertEqual(self.run_export(raw=raw),(raw,0))
