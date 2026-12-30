import copy
import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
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


    def test_native_http_endpoint_is_exact_and_rollback_preserved(self):
        for value in ("http://127.0.0.1:8097/","http://127.0.0.1:12345/"):
            h=SimpleNamespace(slyguy_setting=lambda k,d: value if k=="http_url" else d)
            self.assertEqual(lineup.native_url(h),value+"playlist.m3u8")
            self.assertIn(value+"playlist.m3u8",lineup.rollback_instruction(h))
        for value in ("http://localhost:8097/","http://127.0.0.1:8097/evil/",
                      "https://127.0.0.1:8097/","http://127.0.0.1:8097/?x=1",
                      "http://127.0.0.1:8097/#x","http://127.0.0.1:65536/",
                      "http://user@127.0.0.1:8097/","http://192.168.0.2:8097/"):
            h=SimpleNamespace(slyguy_setting=lambda k,d: value if k=="http_url" else d)
            with self.assertRaises(RuntimeError):
                lineup.native_url(h)
        h=SimpleNamespace(slyguy_setting=lambda k,d: False if k=="http_method" else d)
        self.assertEqual(lineup.native_url(h),"")
        self.assertIn(lineup.NATIVE,lineup.rollback_instruction(h))

    def test_http_original_requires_served_bytes_and_matching_guide(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            playlist=folder/"playlist.m3u8"
            guide=folder/"epg.xml"
            playlist.write_text(self.raw)
            guide.write_text("<tv/>")
            os.utime(guide,ns=(playlist.stat().st_mtime_ns+1000000,)*2)
            values={"http_url":"http://127.0.0.1:8097/","output_dir":d}
            h=SimpleNamespace(merge_idle=lambda:None,
                              merge_addon=lambda:SimpleNamespace(getAddonInfo=lambda k:d),
                              xbmcvfs=SimpleNamespace(translatePath=lambda p:p),
                              slyguy_setting=lambda k,default:values.get(k,default))
            with patch.object(lineup,"fetch_native",return_value=self.raw.encode()) as get:
                self.assertEqual(lineup.original(h)[3],self.raw)
                get.assert_called_once_with("http://127.0.0.1:8097/playlist.m3u8")
                os.utime(guide,ns=(playlist.stat().st_mtime_ns-1000000,)*2)
                with self.assertRaisesRegex(RuntimeError,"matching IPTV Merge guide"):
                    lineup.original(h)
            with patch.object(lineup,"fetch_native",return_value=b"different"):
                with self.assertRaisesRegex(RuntimeError,"changed while reading"):
                    lineup.original(h)
            values["output_dir"]=d+"/not-standard"
            with patch.object(lineup,"fetch_native") as get:
                with self.assertRaises(RuntimeError):
                    lineup.original(h)
                get.assert_not_called()

    def test_http_existing_client_and_local_overlay(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"instance-settings-2.xml"
            store=SimpleNamespace(path=root/"health.db")
            def setting(kind,path):
                field="m3uUrl" if kind=="1" else "m3uPath"
                p.write_text('<settings><setting id="m3uPathType">'+kind+
                             '</setting><setting id="'+field+'">'+path+'</setting></settings>')
            h=SimpleNamespace(
                xbmcaddon=SimpleNamespace(Addon=lambda k:SimpleNamespace(getAddonInfo=lambda k: "21.11.0" if k=="version" else d)),
                xbmcvfs=SimpleNamespace(translatePath=lambda p:p),
                rpc=lambda k:{"clients":[{"addonid":"pvr.iptvsimple","instanceid":2,"clientid":7}]},
                slyguy_setting=lambda k,default:"http://127.0.0.1:8097/" if k=="http_url" else default)
            setting("1","http://127.0.0.1:8097/playlist.m3u8")
            self.assertEqual(lineup.client(h,root,store),(7,False))
            setting("1","http://127.0.0.1:8098/playlist.m3u8")
            with self.assertRaises(RuntimeError):
                lineup.client(h,root,store)
            setting("0",str(lineup.state_path(store)))
            self.assertEqual(lineup.client(h,root,store),(7,True))
            setting("0",str(root/"playlist.m3u8"))
            self.assertEqual(lineup.client(h,root,store),(7,False))

    def test_http_fetch_never_follows_redirect_and_is_size_bounded(self):
        class Response:
            status=200
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,size): return b'x'*size
        opener=SimpleNamespace(open=lambda *a,**k:Response())
        with patch.object(lineup,"build_opener",return_value=opener) as build, patch.object(lineup,"MAX_BYTES",10):
            with self.assertRaisesRegex(RuntimeError,"too large"):
                lineup.fetch_native("http://127.0.0.1:8097/playlist.m3u8")
            self.assertIsInstance(build.call_args.args[1],lineup.NoRedirect)
        with self.assertRaises(RuntimeError):
            lineup.NoRedirect().redirect_request(None,None,None,None,None)


if __name__=="__main__":
    unittest.main()
