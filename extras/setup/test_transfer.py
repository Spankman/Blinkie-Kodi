import copy
import json
import re
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0,str(Path(__file__).resolve().parent/"script.blinkie.setup"))
import transfer

class TransferTests(unittest.TestCase):
    def setUp(self):
        self.providers={"slyguy.plex.live"}
        self.key=transfer.stable_key("slyguy.plex.live","News","epg","plugin://slyguy.plex.live/?id=secret")
        self.data={"version":1,"created":int(time.time()),"providers":list(self.providers),
                   "palette":"E8E8E8","shortcuts":dict.fromkeys(transfer.SKIN_KEYS,""),
                   "flags":dict.fromkeys(transfer.BOOL_KEYS,False),"channels":[
                       {"key":self.key,"pause":True,"health":None,"test":None,"checkpoint":None}]}
    def test_roundtrip_and_no_raw_source(self):
        raw=transfer.pack(self.data,self.providers)
        self.assertNotIn(b"secret",raw)
        self.assertNotIn(b"plugin://",raw)
        self.assertEqual(transfer.unpack(raw,self.providers),self.data)
        other=transfer.stable_key("slyguy.plex.live","News","epg","plugin://slyguy.plex.live/?id=other")
        self.assertNotEqual(self.key,other)
    def test_reject_extra_and_secret_fields(self):
        for field,value in (("token","ghp_fake"),("url","https://example.com"),("password","secret")):
            data=copy.deepcopy(self.data); data["channels"][0][field]=value
            with self.assertRaises(ValueError):
                transfer.pack(data,self.providers)
        data=copy.deepcopy(self.data); data["shortcuts"][transfer.SKIN_KEYS[0]]="ghp_fake"
        with self.assertRaises(ValueError):
            transfer.pack(data,self.providers)
    def test_reject_duplicate_and_tamper(self):
        data=copy.deepcopy(self.data); data["channels"]*=2
        with self.assertRaises(ValueError):
            transfer.pack(data,self.providers)
        env=json.loads(transfer.pack(self.data,self.providers))
        env["data"]["channels"][0]["pause"]=False
        with self.assertRaises(ValueError):
            transfer.unpack(transfer.canonical(env),self.providers)
    def test_public_repo_never_written(self):
        request=Mock(return_value={"full_name":transfer.REPOSITORY,"private":False,"visibility":"public","default_branch":"main"})
        with self.assertRaises(ValueError):
            transfer.upload(transfer.pack(self.data,self.providers),"dummy",request)
        request.assert_called_once_with(transfer.API,token="dummy")
    def test_private_upload_download(self):
        repo={"full_name":transfer.REPOSITORY,"private":True,"visibility":"private","default_branch":"main"}
        raw=transfer.pack(self.data,self.providers)
        request=Mock(side_effect=[repo,{"sha":"a"*40},{"content":{} }])
        transfer.upload(raw,"dummy",request)
        body=request.call_args.kwargs["payload"]
        self.assertEqual(body["sha"],"a"*40)
        request=Mock(side_effect=[repo,{"encoding":"base64","content":body["content"]}])
        self.assertEqual(transfer.download("dummy",request),raw)
    def test_unprovisioned_pair_stops_cleanly(self):
        with patch.object(transfer,"api_request") as request:
            with self.assertRaisesRegex(ValueError,"not provisioned"):
                transfer.pair(Mock(),Mock())
            request.assert_not_called()
    def test_protected_and_unknown_groups_skip_pause(self):
        import duplicates
        r={"name":"News","visible":True,"groups":{"News"},"channel":{"channelid":22}}
        health=Mock(); health.RACING=re.compile("Sky Racing"); health.identity.return_value=(1,2,"News")
        health.status.return_value="untested"
        store=Mock(); store.records.return_value={}
        for protected,label,expected in (({22},"News",0),(set(),"My custom group",0),(set(),"News",1)):
            def memberships(health,channels,relevant,names):
                names[9]=label
                return {22:{9}},protected
            with patch.object(transfer,"read_channel_rows",return_value={self.key:r}), patch.object(transfer,"matched_rows",return_value=[r["channel"]]), patch.object(duplicates,"protections",side_effect=memberships):
                result=transfer.restore_channels(self.data,health,store,Path("."),self.providers)
                self.assertEqual(result["paused"],expected)
            self.assertEqual(health.toggle_merge.call_count,expected)
            health.reset_mock()
    def test_local_backup_explicit_only(self):
        setup,xbmc,dialog=Mock(),Mock(),Mock()
        dialog.yesno.return_value=False
        transfer.full_local(False,setup,xbmc,dialog)
        setup.install.assert_not_called()
        dialog.yesno.return_value=True
        transfer.full_local(True,setup,xbmc,dialog)
        setup.install.assert_called_once_with(transfer.BACKUP_ADDON)
        xbmc.executebuiltin.assert_called_once_with("RunScript(script.xbmcbackup)")
if __name__=="__main__":
    unittest.main()
