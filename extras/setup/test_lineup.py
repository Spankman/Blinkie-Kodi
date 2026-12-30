import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).parent/"script.blinkie.setup"))
import lineup
import duplicates as dup

SAMSUNG="plugin.program.blinkie.countrygroups"
PLEX="slyguy.plex.live"

def entry(name,epg,groups,url,extra=""):
    return '#EXTINF:-1 group-title="{}" tvg-id="{}" tvg-chno="10" , {}\n{}{}\n\n'.format(groups,epg,name,extra,url)

def key(name,url):
    return dup.stream_key(name,url).hex()

def mapped(provider,source,groups,working=False,live=True,**changes):
    row=dict(name="Hot Ones HD",provider=provider,health="played" if working else "untested",slug="2.abcdef",groups=frozenset(groups))
    m=dict(row=row,entry=dict(epg=source),source=source,groups=sorted(groups),working=working,
           live={"channelid":1} if live else None,blocked=False,reserved=False,sig=((1,2,"One","",""),))
    m.update(changes)
    return m

def state(**kwargs):
    return dict(dict(rules={},seen=[],omitted=[],auto=False),**kwargs)


class LineupTests(unittest.TestCase):
    def setUp(self):
        self.a="plugin://slyguy.samsung.tv.plus/?_=play&id=a"
        self.b="plugin://slyguy.plex.live/?_=play&id=b"
        self.c="plugin://slyguy.plex.live/?_=play&id=c"
        self.k=key("Hot Ones HD",self.a)
        self.bk=key("Hot Ones HD",self.b)
        self.ck=key("Hot Ones HD",self.c)
        self.raw='#EXTM3U x-tvg-url="/epg.xml"\n\n#EXTGRP:"Australia"\n#EXTGRP:\n\n'+entry("Hot Ones HD","a","Australia;News",self.a,"#KODIPROP:inputstream=inputstream.adaptive\n")+entry("Hot Ones HD","b","Canada;Plex Live",self.b)+entry("Different","c","Kids",self.c)

    def test_atomic_group_union_and_preserve_other_fields(self):
        out,applied=lineup.render(self.raw,{self.k:[self.bk]})
        self.assertEqual(applied,{self.k:[self.bk]})
        self.assertIn('group-title="Australia;Canada;News;Plex Live"',out)
        self.assertIn(self.a,out)
        self.assertNotIn(self.b,out)
        self.assertIn(self.c,out)
        self.assertIn("#KODIPROP:inputstream=inputstream.adaptive",out)
        self.assertIn('#EXTM3U x-tvg-url="/epg.xml"',out)

    def test_missing_member_or_duplicate_identity_never_omitted(self):
        for raw in (self.raw,self.raw+entry("Hot Ones HD","b","Canada",self.b)):
            self.assertEqual(lineup.render(raw,{self.k:["missing"]}),(raw,{}))
        raw=self.raw+entry("Hot Ones HD","b","Canada",self.b)
        self.assertEqual(lineup.render(raw,{self.k:[self.bk]}),(raw,{}))

    def test_overlap_rejected(self):
        with self.assertRaises(ValueError):
            lineup.render(self.raw,{self.k:[self.bk],self.bk:[self.k]})

    def test_preserve_radio_and_other_directive(self):
        raw=self.raw+entry("Hot Ones HD","d","Canada","plugin://example/?new","#EXT-X-PLAYLIST-TYPE:VOD\n")
        self.assertEqual(lineup.render(raw,{self.k:[key("Hot Ones HD","plugin://example/?new")]}),(raw,{}))

    def test_review_selects_remembered_working_keeper(self):
        a=mapped(SAMSUNG,"a",["Australia"],True)
        b=mapped(PLEX,"b",["Canada","Plex Live"])
        rules,active,n=lineup.plan({"k":a,"b":b},state(),{"a":"a","b":"a"},True)
        self.assertEqual(active,{"k":["b"]})
        self.assertEqual(n,1)
        self.assertEqual(rules["k"]["backups"]["b"]["groups"],["Canada","Plex Live"])

    def test_plex_keeper_can_keep_samsung_backup(self):
        a=mapped(PLEX,"a",["Canada"],True)
        b=mapped(SAMSUNG,"b",["Australia","News"])
        self.assertEqual(lineup.plan({"k":a,"b":b},state(),{},True)[1],{"k":["b"]})

    def test_different_schedules_and_unknown_groups_protected(self):
        a=mapped(SAMSUNG,"a",["Australia"],True)
        for b in (mapped(PLEX,"b",["Canada"],sig=((3,4,"Other","",""),)),
                  mapped(PLEX,"b",["Private custom group"]),
                  mapped(PLEX,"b",["Canada"],blocked=True),
                  mapped(PLEX,"b",["Canada"],reserved=True),
                  mapped(PLEX,"b",["Canada"],live=False)):
            self.assertEqual(lineup.plan({"k":a,"b":b},state(),{},True)[1],{})

    def test_approved_backup_survives_absent_kodi_and_auto_new_only(self):
        a=mapped(SAMSUNG,"a",["Australia"],True)
        b=mapped(PLEX,"b",["Canada"])
        c=mapped(PLEX,"c",["New Zealand"])
        d=mapped(PLEX,"d",["United Kingdom"])
        rules,_,_=lineup.plan({"k":a,"b":b},state(),{},True)
        b["live"]=None
        old=state(rules=rules,seen=["k","b","c"],omitted=["b"],auto=True)
        new,active,count=lineup.plan({"k":a,"b":b,"c":c,"d":d},old,{},False)
        self.assertEqual(count,1)
        self.assertEqual(active,{"k":["b","d"]})
        self.assertEqual(set(new["k"]["backups"]),{"d"})

    def test_stale_keeper_or_changed_original_group_restores(self):
        a=mapped(SAMSUNG,"a",["Australia"],True)
        b=mapped(PLEX,"b",["Canada"])
        rules,_,_=lineup.plan({"k":a,"b":b},state(),{},True)
        old=state(rules=rules,seen=["k","b"],omitted=["b"],auto=True)
        a["working"]=False
        self.assertEqual(lineup.plan({"k":a,"b":b},old,{},False)[1],{})
        a["working"]=True
        b["groups"]=["Canada","News"]
        self.assertEqual(lineup.plan({"k":a,"b":b},old,{},False)[1],{})
        b["groups"]=["Canada"]
        b["blocked"]=True
        self.assertEqual(lineup.plan({"k":a,"b":b},old,{},False)[1],{})

    def test_restore_seen_not_reapproved_and_never_replaces_keeper(self):
        a=mapped(SAMSUNG,"a",["Australia"],True)
        b=mapped(PLEX,"b",["Canada"],True)
        c=mapped(PLEX,"c",["New Zealand"])
        old=state(seen=["k","b"],auto=True)
        self.assertEqual(lineup.plan({"k":a,"b":b,"c":c},old,{},False)[1],{})
        self.assertEqual(lineup.plan({"k":a,"b":b},old,{"a":"gone","b":"gone"},True)[1],{})

    def test_no_stream_probe_or_writes_to_original(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"playlist.m3u8"
            target=Path(d)/lineup.FILENAME
            source.write_text(self.raw)
            result,_=lineup.render(source.read_text(),{self.k:[self.bk]})
            lineup.atomic_write(target,result)
            self.assertEqual(source.read_text(),self.raw)
            self.assertNotEqual(target.read_text(),self.raw)


if __name__=="__main__":
    unittest.main()
