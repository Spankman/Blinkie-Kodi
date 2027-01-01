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
        for path in ("../keys/token", "runs/2026-01-02/a/forecast.json", "index/2026-01-02.json",
                     "shootout/entries/2026-01-01/chatgpt.json", "https://example.com"):
            self.assertFalse(m.safe_path(path, DAY))
        self.assertTrue(m.safe_path("runs/2026-01-01/run-1/day-board.txt", DAY))
        self.assertTrue(m.safe_path("runs/2026-01-01/run-1/forecast.json", DAY))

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

    def test_single_race_slip_latest_exact_race_and_published_categories(self):
        race = {"meeting":"Fixture Park","race":"3"}
        def runner(number, horse, odds):
            return {"number":number,"horse":horse,"odds":odds}
        latest = dict(race, model="V6", status="SCORED", bet_type="WIN", scope="whole_day",
                      classification="PROVISIONAL", captured_at=DAY+"T02:00:00Z",
                      prices_expire_at=DAY+"T02:05:00Z", selections=[runner("2","Newest",3.5)],
                      roughies=[runner("8","Published roughie",15)])
        old = dict(latest, captured_at=DAY+"T01:00:00Z",selections=[runner("1","Old horse",2)])
        research = dict(latest, model="V7", selections=[runner("7","Research horse",2)])
        race["assessments"] = [old, research, latest, old]
        sweet = dict(meeting="Fixture Park",race="3",model="V6",primary_number="4",qualification="STANDARD",
                     selections=[runner("4","Sweet horse",6.5)],run_no=2)
        exotic = dict(meeting="Fixture Park",race="3",kind="QUINELLA",legs=[{"number":"2"},{"number":"4"}])
        ar=m.Archive("test",DAY,Opener({
            "sweet-spot/"+DAY+".json":data({"schema":"monty.sweet-spot-ledger.v1","picks":[dict(sweet,race="4"),sweet]}),
            "daily-roughies/"+DAY+".json":data({"schema":"monty.daily-roughies-ledger.v1","picks":[]}),
            "slips/"+DAY+".json":data({"schema":"monty.slip-runs.v1","runs":[{"run_no":2,"best_exotics":[exotic]}]})}))
        title, subtitle, cards=m.single_race_slip(ar,race,dt.datetime.fromisoformat(DAY+"T03:00:00+00:00"))
        self.assertEqual(title,"Fixture Park  |  Race 3")
        self.assertNotIn("V6",subtitle)
        self.assertNotIn("V7",subtitle)
        self.assertEqual([c[0] for c in cards],["→  #2  Newest  |  $3.50","↑  #4  Sweet horse  |  $6.50",
                                                "#8  Published roughie  |  $15.00","Quinella  |  2 – 4"])
        self.assertTrue(all("Historical" in c[1] for c in cards))

    def test_single_race_missing_categories_and_blocked_run_never_reconstructed(self):
        race={"meeting":"Fixture","race":"1","assessments":[{"meeting":"Fixture","race":"1","model":"V6",
             "status":"BLOCKED","captured_at":DAY+"T02:00:00Z","ranked":[{"number":"1","horse":"Not a tip","odds":9}]}]}
        a=MagicMock(day=DAY)
        a.ledger.side_effect=m.Unavailable("missing")
        _,_,cards=m.single_race_slip(a,race)
        self.assertEqual(cards[0],("No published win selection","No available assessment"))
        self.assertEqual([x[0] for x in cards[1:]],["Unavailable"]*3)

    def test_category_accents(self):
        self.assertEqual([m.slip_accent(i) for i in range(10)],
            ["maroon","green","blue","maroon","maroon","maroon","maroon","maroon","charcoal","maroon"])

    def test_rank_fallback_excludes_mismatched_snapshot_and_respects_odds(self):
        race={"meeting":"Fixture","race":"4"}
        def runner(n, odds, **kw):
            return dict(number=str(n),horse="Fixture "+str(n),odds=odds,**kw)
        a=dict(race,model="V6",status="SCORED",bet_type="WIN",scope="whole_day",
               captured_at=DAY+"T02:00:00Z",classification="PROVISIONAL",
               selections=[runner(2,2.5)],ranked=[runner(2,2.5),runner(8,3.7),runner(6,5),
                  runner(5,7.5),runner(9,20,scratched=True)])
        race["assessments"]=[a,dict(a,model="V7",captured_at=DAY+"T01:00:00Z",ranked=[runner(99,20)])]
        archive=MagicMock(day=DAY)
        archive.ledger.side_effect=m.Unavailable("missing")
        _,_,cards=m.single_race_slip(archive,race)
        self.assertIn("#6",cards[1][0])
        self.assertIn("Ranked alternative",cards[1][1])
        self.assertEqual(cards[2][0],"No qualifying roughie")
        self.assertIn("No $10+",cards[2][1])
        self.assertEqual(cards[3][0],"→  Boxed trifecta  |  2 – 8 – 6")
        self.assertIn("Ranked alternative",cards[3][1])
        a["ranked"].append(runner(7,14))
        _,_,cards=m.single_race_slip(archive,race)
        self.assertIn("#7",cards[2][0])
        self.assertIn("Ranked alternative",cards[2][1])

    def test_both_engines_compete_with_small_engine_labels(self):
        race={"meeting":"Fixture","race":"7"}
        def runner(n,odds,p):
            return dict(number=str(n),horse="Fixture "+str(n),odds=odds,probability=p)
        r1,r2,r3,r4,r5,r6=[runner(*x) for x in [(1,3.0,.25),(2,3.2,.40),(3,5,.15),(4,6,.25),(5,12,.07),(6,15,.12)]]
        a=dict(race,model="V6",status="SCORED",bet_type="WIN",run_id="same",captured_at=DAY+"T02:00:00Z",
               classification="PROVISIONAL",selections=[r1],roughies=[r5],ranked=[r1,r2,r3,r4,r5,r6])
        b=dict(a,model="V7",classification="RESEARCH ONLY",selections=[r2],roughies=[r6],ranked=[r2,r1,r4,r3,r6,r5])
        race["assessments"]=[a,b]
        sweet=[dict(race,model="V6",primary_number="3",selections=[r3]),dict(race,model="V7",primary_number="4",selections=[r4])]
        ar=MagicMock(day=DAY)
        ar.ledger.side_effect=lambda path,schema: {"picks":sweet} if path.startswith("sweet-spot") else {"picks":[],"runs":[]}
        ar.full_ranked.side_effect=m.Unavailable("not published")
        _,subtitle,cards=m.single_race_slip(ar,race)
        self.assertIn("#2",cards[0][0])
        self.assertIn("#4",cards[1][0])
        self.assertIn("#6",cards[2][0])
        self.assertTrue(all(c[1].startswith("V7  |  ") for c in cards))
        self.assertNotIn("RESEARCH ONLY",str(cards))
        self.assertIn("2 – 1",cards[3][0])
        b["run_id"]="different"
        _,_,cards=m.single_race_slip(ar,race)
        self.assertIn("#1",cards[0][0])
        b["run_id"]="same"
        b["status"]="BLOCKED"
        _,_,cards=m.single_race_slip(ar,race)
        self.assertIn("#1",cards[0][0])

    def test_confidence_arrows_follow_published_tiers_and_point_ev(self):
        self.assertEqual(m.confidence_arrow("sweet",{"qualification":"STANDARD"}),"↑")
        self.assertEqual(m.confidence_arrow("sweet",{"qualification":"RELAXED"}),"→")
        self.assertEqual(m.confidence_arrow("roughie",{"qualification":"STANDARD"}),"↑")
        self.assertEqual(m.confidence_arrow("roughie",{"qualification":"RELAXED","numerical_expected_value":.1}),"→")
        self.assertEqual(m.confidence_arrow("roughie",{"qualification":"RELAXED","numerical_expected_value":-.1}),"↓")
        self.assertEqual(m.confidence_arrow("roughie",{"probability":.06,"odds":15},rank_only=True),"↓")
        self.assertEqual(m.confidence_arrow("roughie",{"probability":.10,"odds":10},rank_only=True),"")
        self.assertEqual(m.confidence_arrow("roughie",{"odds":15},rank_only=True),"")
        self.assertEqual(m.confidence_arrow("place",{"value":.1}),"")
        self.assertEqual(m.confidence_arrow("best",{"classification":"PROVISIONAL"}),"→")
        self.assertEqual(m.confidence_arrow("blackbook",{}),"")

    def test_full_ranked_roughie_checksum_and_same_run(self):
        race={"meeting":"Fixture","race":"4","scheduled_start":DAY+"T03:00:00Z"}
        def runner(n,odds):
            return {"number":str(n),"horse":"Fixture "+str(n),"odds":odds}
        a=dict(race,model="V6",status="SCORED",bet_type="WIN",scope="whole_day",
               run_id="fixture-run",captured_at=DAY+"T02:00:00Z",classification="PROVISIONAL",
               selections=[runner(1,2.5)],ranked=[runner(1,2.5),runner(2,3.3),runner(3,5)],
               roughies=[runner(2,3.3)])
        race["assessments"]=[a]
        path="runs/"+DAY+"/fixture-run/forecast.json"
        forecast={"schema":"monty.operations.v1","status":"COMPLETED_ASSESSMENTS","date":DAY,"run_id":"fixture-run",
                  "races":[dict(race,country="AU",scratchings=[{"number":"4"}],
                        models={"V6":{"status":"SCORED","model_version":"V6",
                                  "ranked_runners":[runner(1,2.5),runner(2,3.3),runner(3,5),runner(4,11),runner(5,10),runner(6,20)]}})]}
        idx={"schema":"monty.private-result-index.v1","date":DAY,"status":"COMPLETED_ASSESSMENTS","run_id":"fixture-run",
             "forecast_path":path,"forecast_sha256":hashlib.sha256(data(forecast)).hexdigest()}
        files={"daily/"+DAY+"/latest.json":data(idx),path:data(forecast),
               "sweet-spot/"+DAY+".json":data({"schema":"monty.sweet-spot-ledger.v1","picks":[]}),
               "daily-roughies/"+DAY+".json":data({"schema":"monty.daily-roughies-ledger.v1","picks":[dict(race,model_version="V6",number="2",horse="Fixture 2",odds=3.3)]}),
               "slips/"+DAY+".json":data({"schema":"monty.slip-runs.v1","runs":[]})}
        opener=Opener(files)
        archive=m.Archive("test",DAY,opener)
        _,_,cards=m.single_race_slip(archive,race)
        self.assertEqual(cards[2][0],"#5  Fixture 5  |  $10.00")
        self.assertIn("Ranked alternative",cards[2][1])
        v7=forecast["races"][0]["models"]["V6"].copy()
        v7.update(model_version="V7",ranked_runners=[runner(7,16)])
        forecast["races"][0]["models"]["V7"]=v7
        opener.mapping[path]=data(forecast)
        idx["forecast_sha256"]=hashlib.sha256(opener.mapping[path]).hexdigest()
        opener.mapping["daily/"+DAY+"/latest.json"]=data(idx)
        self.assertEqual(archive.full_ranked(race,dict(a,model="V7"))[0]["number"],"7")
        self.assertTrue(all(r.get_method()=="GET" for r in opener.calls))
        opener.mapping[path]=b"corrupt"
        _,_,cards=m.single_race_slip(archive,race)
        self.assertEqual(cards[2][0],"No qualifying roughie")
        idx["run_id"]="other"
        opener.mapping["daily/"+DAY+"/latest.json"]=data(idx)
        with self.assertRaises(m.Unavailable):
            archive.full_ranked(race,a)

    def test_next_race_scheduled_and_country_filtered(self):
        now=dt.datetime.fromisoformat(DAY+"T01:00:00+00:00")
        a=MagicMock(day=DAY)
        a.ledger.return_value={"races":{
            "past":{"meeting":"Past","race":"1","scheduled_start":DAY+"T00:59:00Z"},
            "nz":{"meeting":"NZ","race":"2","country":"NZ","scheduled_start":DAY+"T01:01:00Z"},
            "next":{"meeting":"Fixture","race":"3","scheduled_start":DAY+"T01:02:00Z"},
            "later":{"meeting":"Later","race":"4","scheduled_start":DAY+"T01:03:00Z"}}}
        r=m.next_race(a,now)
        self.assertEqual(m.next_race_label(r,now),"Fixture R3  ·  02:00")
        later=m.next_race(a,now,after=r)
        self.assertEqual(later["race"],"4")
        self.assertIsNone(m.next_race(a,now,after=later))
        self.assertEqual(m.next_race(a,now+dt.timedelta(minutes=2),after=r),later)
        a.ledger.return_value["races"]["tie"]={"meeting":"Yard","race":"2","scheduled_start":DAY+"T01:02:00Z"}
        self.assertEqual(m.next_race(a,now,after=r)["meeting"],"Yard")
        self.assertEqual(m.next_race(a,now+dt.timedelta(minutes=2),after=r),later)

    def test_scorecard_period_uses_official_simple_rows(self):
        a=MagicMock(day=DAY)
        row={"winners":2,"settled":3,"selections":4,"strike_rate":0.667}
        a.ledger.return_value={"simple":{"periods":{"daily/"+DAY:{"daily":{"V6":{"rows":{"best_bets":row}}}}}}}
        _,pages=m.scorecard_pages(a,"daily/"+DAY)
        self.assertEqual(pages[0][1][0],("Best Bets","2/3 · 66.7%","—","4 selections",""))
        self.assertEqual(pages[1][1][0],("Best Bets","—","—","",""))
        with self.assertRaises(m.Unavailable):
            m.scorecard_pages(a,"lifetime")

    def test_roughie_unclassified_probability_and_race_date(self):
        self.assertEqual(m.confidence_arrow("roughie",{"probability":.088,"odds":12}),"→")
        self.assertFalse(m.race_on_day({"meeting":"Gatton","scheduled_start":"2027-01-01T05:12:00Z"},"2027-01-01"))
        self.assertTrue(m.race_on_day({"meeting":"Gatton","scheduled_start":"2027-01-02T05:12:00Z"},"2027-01-02"))
        self.assertFalse(m.race_on_day({"meeting":"Fixture","scheduled_start":"2027-01-01T15:12:00Z"},"2027-01-01"))

    def test_results_ticket_native(self):
        a=MagicMock(day="2026-12-31")
        a.read.return_value=("MONTY RACING\nRESULTS TICKET\nSWEET SPOT & ROUGHIES\nThursday 31 December 2026\n\nSWEET SPOT · $4–$10\nFixture R5 → — 1. Horse $5.00 · WON · paid $5.00\n\n1 won · 0 placed · from 1\nIN MONTY WE TRUST").encode()
        pages=m.result_ticket_pages(a)
        self.assertEqual(pages[0][2][0],("Fixture R5","→  1. Horse $5.00","WON","$5.00"))
        self.assertEqual(len(pages),2)
        a.day="2027-01-01"
        with self.assertRaises(m.Unavailable):
            m.result_ticket_pages(a)

    def test_silk_exact_match_and_native_png(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location("silks",ROOT/"monty_silks.py")
        silk=importlib.util.module_from_spec(spec);spec.loader.exec_module(silk)
        words="LIGHT BLUE, BLACK SLEEVES, CERISE ARMBANDS AND CAP"
        races={"fixture|6":{"2":["Horse",words]}}
        self.assertEqual(silk.find(races,"Fixture",6,2,"Horse"),words)
        self.assertIsNone(silk.find(races,"Fixture",6,2,"Wrong Horse"))
        self.assertIsNone(silk.find(races,"Another",6,2,"Horse"))
        self.assertTrue(silk.jacket(words).startswith(b"\x89PNG"))
        self.assertIsNone(silk.jacket("Unknown colours"))

    def test_native_slip_allowlist_and_no_dispatch(self):
        self.assertFalse(m.safe_path("best-place/"+DAY+"/2R.png",DAY))
        self.assertTrue(m.safe_path("runs/"+DAY+"/a/traditional-best-bets.txt",DAY))
        self.assertFalse(m.safe_path("best-place/"+DAY+"/../../token.png",DAY))
        a=MagicMock(day=DAY)
        a.ledger.return_value={"status":"COMPLETED_ASSESSMENTS"}
        m.verified_refresh(a)
        a.board_bytes.assert_called_once_with("day-board.txt")

    def test_best_bets_native_parser_preserves_published_horses(self):
        a=MagicMock(day=DAY)
        a.board.return_value="MONTY RACING\nSMART TIPPING SLIP\nBEST BETS\nFIXTURE PARK\nR2  BEST BET · MARKET-LED\n  #6 Actual Horse  $1.50\nIN MONTY WE TRUST"
        _,_,rows=m.slip_rows(a,4)
        self.assertEqual(rows,[("Fixture Park R2","6. Actual Horse","$1.50","")])
        a.board.assert_called_once_with("traditional-best-bets.txt")

    def test_black_book_is_today_only_and_no_master_fetch(self):
        a=MagicMock(day=DAY)
        a.ledger.return_value={"runs":[{"run_no":1,"black_book":[]}]}
        _,_,rows=m.slip_rows(a,8)
        self.assertEqual(rows,[])
        a.ledger.assert_called_once_with("slips/"+DAY+".json","monty.slip-runs.v1")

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
        self.assertEqual(len(ids),20)
        self.assertEqual(root.find(".//control[@id='127']").findtext("label"),"Next Race")
        self.assertEqual(root.find(".//control[@id='129']").findtext("onright"),"127")
        categories=[b for b in buttons if 100 <= int(b.get("id")) < 110]
        self.assertEqual([b.findtext("label") for b in categories],[t[0] for t in m.TILES])
        ids.update(c.get("id") for c in root.findall(".//control") if c.get("id"))
        self.assertEqual(root.find("./controls/control[@type='image'][texture='monty-vision-official.jpg']").findtext("aspectratio"),"keep")
        self.assertTrue(any(v.findtext("width")=="960" and v.findtext("height")=="540"
                            for v in root.findall("./controls/control[@type='videowindow']")))
        for b in buttons:
            for d in ("onleft","onright","onup","ondown"):
                self.assertIn(b.findtext(d),ids)
