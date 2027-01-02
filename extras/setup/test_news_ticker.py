import datetime as dt
import json
from pathlib import Path
import sys
import threading
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).parent / "script.blinkie.setup"))
import news_ticker as n

NOW = dt.datetime(2027, 1, 2, 3, tzinfo=dt.timezone.utc).timestamp()      # 1:00pm in Yeppoon


def rss(*items):
    """items: (title, hours ago)"""
    return ("<rss><channel>" + "".join("<item><title>{}</title><pubDate>{}</pubDate></item>".format(
        t, dt.datetime.fromtimestamp(NOW - h * 3600, dt.timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")) for t, h in items) + "</channel></rss>").encode()


WX = {"current": {"time": "2027-01-02T13:00", "temperature_2m": 28.4, "weather_code": 51, "wind_gusts_10m": 62.6},
      "daily": {"time": ["2027-01-02", "2027-01-03"], "weather_code": [80, 3], "temperature_2m_min": [22, 21], "temperature_2m_max": [29, 30],
                "precipitation_probability_max": [70, 10]}}


def match(state, home, away, hours=0, detail="", **status):
    team = lambda side, t: {"homeAway": side, "score": t[1], "team": {"displayName": t[0], "shortDisplayName": t[0]}}
    when = dt.datetime.fromtimestamp(NOW + hours * 3600, dt.timezone.utc).isoformat()
    return {"date": when, "status": dict(status, type={"state": state, "shortDetail": detail, "description": detail}), "competitions": [{"competitors": [team("home", home), team("away", away)]}]}


def board(*events):
    return json.dumps({"events": events}).encode()


class TickerTests(unittest.TestCase):
    def test_headlines_drop_markup_old_stories_and_unsafe_xml(self):
        self.assertEqual([t for _, t in n.entries(rss(("New [B]", 1), ("Old", 99)), NOW, 24 * n.HOUR)], ["New B"])
        with self.assertRaises(ValueError): n.entries(b"<!DOCTYPE rss><rss/>", NOW, 9)

    def test_weather_now_today_and_tomorrow(self):
        self.assertEqual(n.weather(json.dumps(WX), NOW), ["Yeppoon 28°C, rain, gusts to 63 km/h", "Today 22 to 29°C, 70% chance of rain",
                                                          "Tomorrow 21 to 30°C, cloudy, 10% chance of rain  (Open-Meteo)"])
        with self.assertRaises(ValueError): n.weather(json.dumps(WX), NOW + 10000)

    def test_warnings_put_home_first_boats_last_and_skip_finished_ones(self):
        data = rss(("02/09:22 EST Marine Wind Warning Summary for Queensland", 4), ("02/09:56 EST Final Flood Warning for Warrill Creek", 3),
                   ("02/12:21 EST Flood Watch for the Condamine", 1), ("01/13:53 EST Heatwave Warning (QLD)", 23), ("02/08:00 EST Cancellation Severe Weather Warning", 5))
        self.assertEqual(n.warnings(data, NOW), ["Heatwave Warning (QLD), issued Fri 2:00pm", "Flood Watch for the Condamine, issued 12:00pm",
                                                 "Marine Wind Warning Summary for Queensland, issued 9:00am"])

    def test_local_news_keeps_real_stories(self):
        data = rss(("Mount Isa Magistrates Court list - The Courier Mail", 1), ("Air quality in Mount Isa - IQAir", 2), ("New pool opens - Central Queensland Today", 3), ("Junk - spam.io", 3))
        self.assertEqual(n.local(data, NOW), ["New pool opens (Central Queensland Today)"])

    def test_scores_live_finished_and_coming_up(self):
        data = board(match("in", ("Wellington", "1"), ("Newcastle", "0"), -1, "45'"), match("post", ("Sydney", "3"), ("Macarthur", "1"), -5, "FT"),
                     match("pre", ("Perth", "0"), ("Brisbane", "0"), 5), match("pre", ("Far", "0"), ("Away", "0"), 90), match("post", ("Old", "1"), ("News", "0"), -50),
                     match("post", ("Wet", ""), ("Day", ""), -2, "Abandoned"), {"broken": True})
        self.assertEqual(n.scoreboard(data, NOW, "A-League"), [(0, "A-League: Wellington 1, Newcastle 0 (45')"), (1, "A-League: Sydney 3, Macarthur 1 (full time)"),
                                                              (2, "A-League: Perth v Brisbane, 6:00pm"), (1, "A-League: Wet v Day, abandoned")])

    def test_cricket_shows_overs_and_only_australias_internationals(self):
        data = board(match("in", ("Sydney Thunder", "145/3 (15.2/20 ov)"), ("Perth Scorchers", ""), -1, "Live", summary="Live"))
        self.assertEqual(n.scoreboard(data, NOW, "BBL", True), [(0, "BBL: Sydney Thunder 145/3 (15.2/20 ov) v Perth Scorchers")])
        side = lambda a, b: {"date": "2027-01-02T01:00:00Z", "status": "in", "summary": "Live", "competitors": [{"displayName": a, "score": "88/1 (20 ov)"}, {"displayName": b, "score": ""}]}
        data = json.dumps({"sports": [{"leagues": [{"events": [side("Nepal", "Oman"), side("Australia Women", "India Women"), side("Western Australia", "Tasmania")]}]}]})
        self.assertEqual(n.internationals(data, NOW), [(0, "Cricket: Australia Women 88/1 (20 ov) v India Women")])

    def test_rugby_tests_need_a_big_nation(self):
        data = board(match("post", ("Tunisia", "9"), ("Poland", "3"), -2), match("post", ("Australia", "20"), ("Japan", "3"), -2))
        self.assertEqual(n.scoreboard(data, NOW, "Rugby Test"), [(1, "Rugby Test: Australia 20, Japan 3 (full time)")])

    def test_boxing_is_results_only_and_each_bout_once(self):
        data = rss(("Gaballo stops Ioka in one round - Panay News", 1), ("Reymart Gaballo beats Kazuto Ioka by stoppage - Inquirer", 2), ("Tszyu on beating Lara - BN24", 2),
                   ("Could Tszyu beat Lara? - Fox Sports", 2), ("Dzambekov wins 2026 Knockout of the Year - CBS", 3), ("Opetaia defeats Smith on points - Fox Sports", 4), ("Old beats News - X", 99),
                   ("400 vehicles stopped during Boxing Day checks - Tribune", 1))
        self.assertEqual(n.bouts(data, NOW), ["Gaballo stops Ioka in one round (Panay News)", "Opetaia defeats Smith on points (Fox Sports)"])

    def test_last_nights_results_are_kept_once(self):
        game = match("post", ("Heat", "159/2 (17.4/20 ov, target 156)"), ("Hurricanes", "155/7"), -19, "Result", summary="Heat won by 8 wkts")
        def get(url):
            if "cricket/8044" in url: return board(game) if "dates=20270101" in url else board()
            return b'{"sports": []}' if url == n.CRICKET else board()
        feeds = n.Feeds(get, lambda: NOW)
        self.assertEqual(n.scores(feeds), [(1, "BBL: Heat 159/2 (17.4/20 ov) v Hurricanes 155/7 (Heat won by 8 wkts)")])

    def test_only_the_owners_sports(self):
        self.assertFalse(any(x in path for _, path in n.LEAGUES for x in ("soccer", "basketball", "tennis")))

    def feeds(self, broken=()):
        calls = []
        def get(url):
            calls.append(url)
            if url in broken: raise TimeoutError
            if url == n.WEATHER: return json.dumps(WX).encode()
            if url == n.WARNINGS: return rss()
            if url == n.CRICKET: return b'{"sports": []}'
            if "espn" in url: return board(match("in", ("Home", "2"), ("Away", "1"), -1, "60'")) if "rugby-league" in url else board()
            if url == n.YEPPOON: return rss(("Beach reopens - CQ Today", 2))
            if url == n.SPORT: return rss(("Breaking: Big win", 1), ("Same story", 2), ("Tennis", 3))
            return rss(("Same story", 2), ("Story from " + url[12:15], 3))
        return n.Feeds(get, lambda: NOW), calls

    def content(self, feeds):
        return [(tag, items()) for tag, _, items in n.sections(feeds)]

    def test_running_order_no_repeats_and_breaking_first(self):
        feeds, _ = self.feeds()
        got = self.content(feeds)
        self.assertEqual([t for t, _ in got], ["BREAKING", "WEATHER", "WARNINGS", "LIVE", "SCORES", "JUST IN", "TOP STORIES", "YEPPOON", "MOUNT ISA", "LIVE", "SCORES", "AUSTRALIA", "SPORT", "BOXING RESULTS"])
        self.assertEqual(got[0][1], ["Big win"])
        self.assertEqual(got[2][1], ["No current warnings for Queensland  (BOM)"])
        self.assertEqual(got[3][1], ["NRL: Home 2, Away 1 (60')"])
        self.assertEqual(sum("Same story" in x for _, items in got for x in items), 1)
        self.assertEqual(got[-2][1], ["Tennis  (ABC)"])

    def test_a_dead_warnings_feed_never_reads_as_no_warnings(self):
        feeds, _ = self.feeds(broken=(n.WARNINGS, n.WEATHER))
        got = dict(self.content(feeds))
        self.assertIn("not answering", got["WARNINGS"][0])
        self.assertEqual(got["WEATHER"], [])
        self.assertTrue(got["SPORT"])

    def test_feeds_are_asked_again_only_when_due(self):
        feeds, calls = self.feeds()
        self.content(feeds); first = len(calls); self.content(feeds)
        self.assertEqual(len(calls), first)
        self.assertEqual(len(set(calls)), len(calls))

    def test_long_sections_split_and_every_strip_has_its_tag(self):
        out = n.strips("NEWS", n.GOLD, ["word " * 30] * 6)
        self.assertGreater(len(out), 1)
        for x in out:
            self.assertTrue(x.startswith(n.LEAD + "[COLOR " + n.GOLD + "][B]NEWS[/B][/COLOR]"))
            self.assertLessEqual(n.width(x.strip()), n.STRIP)
        self.assertEqual(n.strips("LIVE", n.RED, []), [])
        self.assertEqual(n.width("[COLOR FF000000][B]ab[/B][/COLOR]"), n.width("ab"))

    def test_each_strip_stays_up_long_enough_to_scroll_through(self):
        feeds, _ = self.feeds(); now, shown = [NOW], []
        class Stop:
            def is_set(self): return len(shown) > 20
            def wait(self, seconds): now[0] += seconds; return self.is_set()
        n.run(Stop(), lambda text: shown.append((now[0], text)), feeds.get, lambda: now[0])
        for (start, text), (end, _) in zip(shown, shown[1:]):
            self.assertAlmostEqual(end - start, n.width(text) / n.SPEED + 1.5, places=3)

    def test_stop_and_total_failure(self):
        stop = threading.Event(); stop.set()
        n.run(stop, lambda t: self.fail(), lambda u: self.fail())
        shown = []
        class Once:
            def is_set(self): return bool(len(shown) > 1)
            def wait(self, seconds): return bool(shown) and seconds == 60
        def dead(url): raise OSError
        n.run(Once(), shown.append, dead)
        self.assertIn("Warnings feed is not answering", shown[0])

    def test_geometry(self):
        root=ET.parse(Path(__file__).parent/"script.blinkie.setup/resources/skins/default/1080i/MontyDashboard.xml").getroot()
        ctrls=root.find("controls")
        ticker=[c for c in ctrls if c.findtext("label")=="$INFO[Window.Property(MontyNewsText)]"]
        self.assertEqual(len(ticker),1)
        self.assertEqual(ticker[0].get("type"),"fadelabel")
        self.assertEqual(len(ticker[0].findall("label")),2)
        self.assertEqual(ticker[0].findtext("scrollout"),"true")
        self.assertEqual(ticker[0].findtext("pauseatend"),"0")
        self.assertEqual(ticker[0].findtext("scrollspeed"),str(n.SPEED))
        self.assertTrue(any(c.findtext("label")=="Smart Tipping Slip  |  Public Monty Selections" for c in ctrls))
        strip=[c for c in ctrls if "MontyNewsTicker" in c.findtext("visible","") and c.findtext("top")=="998"]
        self.assertEqual(len(strip),2)
        for c in ctrls:
            if c.get("type")=="button" and c.get("id")!="124":
                self.assertLessEqual(int(c.findtext("top","0"))+int(c.findtext("height","0")),998)
        logos=[c for c in ctrls if c.findtext("texture")=="monty-vision-official.jpg"]
        self.assertTrue(any(c.findtext("left")=="34" for c in logos))
        self.assertTrue(all("full" in c.findtext("visible","") for c in logos))

if __name__=="__main__": unittest.main()

