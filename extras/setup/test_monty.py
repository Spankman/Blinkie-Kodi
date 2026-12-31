"""Synthetic tests only. Never commit private Monty records or credentials."""
import datetime as dt
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import unittest
import tempfile
from unittest.mock import MagicMock, patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).parent / "script.blinkie.setup"
spec = importlib.util.spec_from_file_location("blinkie_monty", ROOT / "monty.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
DAY = "2026-01-01"

class Response(io.BytesIO):
    pass

class Opener:
    def __init__(self, mapping):
        self.mapping = mapping
        self.calls = []
    def open(self, request, timeout):
        self.calls.append(request)
        return Response(self.mapping[request.full_url.split("/contents/")[1].split("?")[0]])

def data(obj):
    return json.dumps(obj).encode()

class TestMonty(unittest.TestCase):
    def test_only_exact_result_paths(self):
        for path in ("../keys/token", "runs/2026-01-01/a/forecast.json", "index/2026-01-02.json",
                     "shootout/entries/2026-01-01/chatgpt.json", "https://example.com"):
            self.assertFalse(m.safe_path(path, DAY))
        self.assertTrue(m.safe_path("runs/2026-01-01/run-1/day-board.txt", DAY))

    def test_board_hash_and_get_only(self):
        path = "runs/" + DAY + "/run-1/day-board.txt"
        content = b"synthetic board"
        idx = {"date":DAY,"schema":"monty.private-result-index.v1","tickets":{"day-board.txt":path},
               "board_sha256":{"day-board.txt":hashlib.sha256(content).hexdigest()}}
        o = Opener({"daily/"+DAY+"/latest.json":data(idx),path:content})
        a = m.Archive("synthetic-test-token", DAY, o)
        self.assertEqual(a.board("day-board.txt"), "synthetic board")
        self.assertTrue(all(req.get_method()=="GET" and req.full_url.startswith(m.API) for req in o.calls))
        o.mapping[path] = b"mismatch"
        with self.assertRaises(m.Unavailable):
            a.board("day-board.txt")

    def test_wrong_schema_and_date(self):
        path = "daily/"+DAY+"/latest.json"
        a = m.Archive("test",DAY,Opener({path:data({"date":"2026-01-02","schema":"x"})}))
        with self.assertRaises(m.Unavailable):
            a.ledger(path,"x")
        with self.assertRaises(m.Unavailable):
            a.ledger(path,"y")

    def test_sweet_primary_exact(self):
        p = {"meeting":"Synthetic","race":"1","primary_number":"5","selections":[{"number":"5","horse":"Example","odds":6.0}]}
        self.assertIn("Example",m.sweet_rows([p]))
        p["primary_number"]="6"
        with self.assertRaises(m.Unavailable):
            m.sweet_rows([p])

    def test_expired_price_and_markup(self):
        a={"prices_expire_at":"2026-01-01T00:00:00Z","selections":[{"number":1,"horse":"[COLOR red]fake","odds":5}]}
        text=m.assessment_text(a,dt.datetime(2026,1,2,tzinfo=dt.timezone.utc))
        self.assertIn("EXPIRED",text)
        self.assertNotIn("[COLOR",text)

    def test_pairing_persists_and_refreshes_without_remote_entry(self):
        now=1000
        credentials={"access_token":"ghu_"+"a"*30,"refresh_token":"ghr_"+"b"*30,
                     "expires_in":3600,"refresh_token_expires_in":86400}
        with tempfile.TemporaryDirectory() as tmp, patch.object(m,"PAIRING_CLIENT_ID","synthetic-public-id"):
            p=Path(tmp)/"pair.json"
            m.save_pairing(p,m.paired_credentials(credentials,now))
            request=MagicMock(return_value=credentials)
            self.assertEqual(m.pair_token(p,MagicMock(),MagicMock(),request,lambda:now),"ghu_"+"a"*30)
            request.assert_not_called()
            self.assertEqual(m.pair_token(p,MagicMock(),MagicMock(),request,lambda:now+3600),"ghu_"+"a"*30)
            self.assertEqual(request.call_args.args[1]["grant_type"],"refresh_token")
            self.assertNotIn("client_secret",request.call_args.args[1])
            self.assertEqual(p.stat().st_mode & 0o777,0o600)

    def test_pairing_presenter_gets_short_code_and_polls(self):
        now=[1000.0]
        monitor=MagicMock()
        monitor.abortRequested.return_value=False
        def wait(seconds):
            now[0]+=seconds
            return False
        monitor.waitForAbort.side_effect=wait
        device={"verification_uri":m.VERIFY_URL,"user_code":"TEST-1234",
                "device_code":"synthetic-device-code-123456789","interval":5,"expires_in":90}
        creds={"access_token":"ghu_"+"a"*30,"refresh_token":"ghr_"+"b"*30,
               "expires_in":3600,"refresh_token_expires_in":86400}
        request=MagicMock(side_effect=[device,{"error":"authorization_pending"},creds])
        def present(code,poll):
            self.assertEqual(code,"TEST-1234")
            return poll(lambda:False)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"pair.json"
            self.assertEqual(m.pair_token(path,MagicMock(),monitor,request,lambda:now[0],present),
                             creds["access_token"])
            self.assertEqual(now[0],1010)
            self.assertEqual(m.load_pairing(path)["access"],creds["access_token"])
            self.assertEqual(request.call_count,3)

    def test_pairing_cancel_never_saves_credentials(self):
        device={"verification_uri":m.VERIFY_URL,"user_code":"TEST-1234",
                "device_code":"synthetic-device-code-123456789","interval":5,"expires_in":90}
        request=MagicMock(return_value=device)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"pair.json"
            self.assertIsNone(m.pair_token(path,MagicMock(),MagicMock(),request,lambda:1000,
                                           lambda code,poll:poll(lambda:True)))
            self.assertFalse(path.exists())
            request.assert_called_once()

    def test_pairing_rejects_pat_and_nonexpiring_token(self):
        with self.assertRaises(m.Unavailable):
            m.paired_credentials({"access_token":"ghp_"+"a"*30},1000)

    def test_dashboard_native_video_has_no_opaque_backing(self):
        root=ET.parse(ROOT/"resources/skins/default/1080i/MontyDashboard.xml").getroot()
        self.assertNotEqual(root.get("type"),"dialog")
        self.assertEqual(root.findtext("backgroundcolor"),"00000000")
        images=root.findall("./controls/control[@type='image']")
        full=next(i for i in images if i.findtext("width")=="1920" and i.findtext("height")=="1080")
        self.assertIn("![PVR.IsPlayingTV + Player.HasVideo]",full.findtext("visible"))
        card=next(i for i in images if i.findtext("left")=="930" and i.findtext("top")=="170")
        self.assertIn("![PVR.IsPlayingTV + Player.HasVideo]",card.findtext("visible"))

    def test_dashboard_all_tiles_and_focus(self):
        root=ET.parse(ROOT/"resources/skins/default/1080i/MontyDashboard.xml")
        buttons=root.findall(".//control[@type='button']")
        ids={b.get("id") for b in buttons}
        self.assertEqual(len(ids),16)
        categories=[b for b in buttons if 100 <= int(b.get("id")) < 110]
        self.assertEqual([b.findtext("label") for b in categories],[t[0] for t in m.TILES])
        ids.update(c.get("id") for c in root.findall(".//control") if c.get("id"))
        self.assertEqual(root.find("./controls/control[@type='image'][texture='monty-vision-official.jpg']").findtext("aspectratio"),"keep")
        self.assertTrue(any(v.findtext("width")=="960" and v.findtext("height")=="540"
                            for v in root.findall("./controls/control[@type='videowindow']")))
        for b in buttons:
            for d in ("onleft","onright","onup","ondown"):
                self.assertIn(b.findtext(d),ids)
