"""Owner 2 Jan 2027: the race screen moves on by itself at jump time. Synthetic data, with Kodi's window faked."""
import datetime as dt
import sys
import time
import types
import unittest
from unittest.mock import MagicMock, patch

from test_monty import m

NOW = dt.datetime.now(dt.timezone.utc)


def race(number, minutes, horse="Fixture"):
    start = (NOW + dt.timedelta(minutes=minutes)).isoformat()
    runner = dict(number=str(number), horse=horse + " " + str(number), odds=3.5, probability=.3)
    key = dict(meeting="Fixture Park", race=str(number), scheduled_start=start)
    return dict(key, assessments=[dict(key, model="V6", status="SCORED", bet_type="WIN", run_id="a", captured_at=NOW.isoformat(),
                                       selections=[runner], roughies=[], ranked=[runner])])


class RaceScreen(unittest.TestCase):
    def setUp(self):
        self.labels, self.races, self.reads = {}, {}, 0
        outer = self

        class Window:
            def __init__(self, *args): outer.window = self
            def doModal(self): pass
            def getControl(self, number): return types.SimpleNamespace(setLabel=lambda value: outer.labels.__setitem__(number, value))
            def setProperty(self, *args): pass
            def clearProperty(self, *args): pass
            def setFocusId(self, number): outer.focus.append(number)
            def getFocusId(self): return outer.focus[-1] if outer.focus else 0
        self.focus = []

        class Archive:
            day, _token = m.day_now(), "synthetic"
            def __init__(self, *args): pass
            def ledger(self, path, schema=None):
                if path.startswith("index/"):
                    outer.reads += 1
                    if outer.races is None:
                        raise m.Unavailable("offline")
                    return {"races": {str(i): r for i, r in enumerate(outer.races)}}
                return {"picks": [], "runs": [], "races": {}}
        kodi = dict(xbmc=MagicMock(), xbmcaddon=MagicMock(), xbmcgui=MagicMock(WindowXML=Window), xbmcvfs=MagicMock())
        for patcher in (patch.dict(sys.modules, kodi), patch.object(m, "Archive", Archive), patch.object(m, "day_now", lambda: Archive.day),
                        patch.object(m, "race_on_day", lambda r, day: True)):
            patcher.start(); self.addCleanup(patcher.stop)
        import inspect
        source = inspect.getsource(m.launch)
        try:
            m.launch()
        except AttributeError:
            pass                                    # closing tidies worker threads that were never started
        self.assertIn("follow_race", source)
        self.window.archive, self.window.last_tile = Archive(), 103

    def open_first(self, *races):
        self.races = list(races)
        self.window.show_single_race()
        self.window.race_checked = float("-inf")
        self.focus.clear()

    def jump(self, seconds=61):
        """Make the race on screen have jumped this long ago."""
        start = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=seconds)).isoformat()
        self.window.current_race["scheduled_start"] = start

    def test_stays_put_before_the_jump_then_moves_on_without_touching_focus(self):
        self.open_first(race(1, 5), race(2, 10))
        self.window.follow_race()
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 1  ·  "))
        self.jump(); self.window.race_checked = time.monotonic() - 11
        self.window.follow_race()
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 2  ·  "))
        self.assertIn("Fixture 2", self.labels[131])
        self.assertEqual(self.focus, [])

    def test_holds_for_a_minute_but_the_button_still_works(self):
        self.open_first(race(1, 5), race(2, 10))
        self.jump(55); self.window.follow_race()
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 1"))
        self.window.mode = "result"
        self.window.onClick(127)
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 2"))

    def test_new_picks_appear_on_the_race_already_open(self):
        self.open_first(race(1, 5))
        self.races = [race(1, 5, "Later")]
        self.window.follow_race()
        self.assertIn("Later 1", self.labels[131])

    def test_a_race_he_skipped_ahead_to_stays_until_it_jumps(self):
        self.open_first(race(1, 5), race(2, 10), race(3, 15))
        self.window.show_single_race(after=self.window.current_race)
        self.window.race_checked = float("-inf")
        self.window.follow_race()
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 2"))

    def test_last_race_says_so_and_stops_asking_every_ten_seconds(self):
        self.open_first(race(1, 5))
        self.jump(); self.window.follow_race()
        self.assertEqual(self.labels[130], "This race has jumped · no more races today")
        before = self.reads
        self.window.race_checked = time.monotonic() - 11
        self.window.follow_race()
        self.assertEqual(self.reads, before)

    def test_failed_read_keeps_the_screen_and_is_tried_again(self):
        self.open_first(race(1, 5), race(2, 10))
        good = self.races; self.jump(); self.races = None
        with self.assertRaises(m.Unavailable):      # the watcher swallows this
            self.window.follow_race()
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 1"))
        self.races = good; self.window.race_checked = time.monotonic() - 11
        self.window.follow_race()
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 2"))

    def test_other_screens_are_left_alone_but_enlarged_video_is_kept_up_to_date(self):
        self.open_first(race(1, 5), race(2, 10)); self.jump()
        for mode, tile, previous in (("menu", 103, "menu"), ("result", 104, "menu"), ("full", 103, "menu")):
            self.window.mode, self.window.last_tile, self.window.previous_mode = mode, tile, previous
            self.window.follow_race()
            self.assertTrue(self.labels[120].startswith("Fixture Park Race 1"))
        self.window.mode, self.window.last_tile, self.window.previous_mode = "full", 103, "result"
        self.window.follow_race()
        self.assertTrue(self.labels[120].startswith("Fixture Park Race 2"))
        self.assertEqual(self.window.mode, "full")

    def test_title_uses_brisbane_time(self):
        for start, want in (("2027-01-02T02:04:00Z", "12:04pm"), ("2027-01-01T23:30:00Z", "9:30am"), ("2027-01-02T10:05:00Z", "8:05pm")):
            self.assertEqual(m.race_title(dict(meeting="Gawler", race="1", scheduled_start=start)), "Gawler Race 1  ·  " + want)
        self.assertEqual(m.race_title(dict(meeting="Gawler", race="1")), "Gawler Race 1")


class Layout(unittest.TestCase):
    """Owner 2 Jan 2027: live picture 25% bigger, everything else arranged around it."""
    def setUp(self):
        import xml.etree.ElementTree as ET
        from pathlib import Path
        self.root = ET.parse(Path(__file__).parent / "script.blinkie.setup/resources/skins/default/1080i/MontyDashboard.xml").getroot()
        self.controls = [c for c in self.root.find("controls") if c.find("left") is not None]

    def box(self, c):
        return tuple(int(c.findtext(k)) for k in ("left", "top", "width", "height"))

    def test_clock_is_in_the_top_right_corner_clear_of_the_logo(self):
        clocks = [c for c in self.controls if "System.Time" in c.findtext("label", "")]
        self.assertEqual([int(c.findtext("left")) + int(c.findtext("width")) for c in clocks], [1890, 1890])
        header = next(c for c in self.controls if c.findtext("texture") == "monty-vision-official.jpg" and self.box(c)[1] < 170)
        x,y,w,h = self.box(header)
        self.assertLessEqual(y+h, 170)
        self.assertTrue(all(x+w <= self.box(clock)[0] for clock in clocks))
        self.assertTrue(all("MontyView),full" in c.findtext("visible") for c in clocks))

    def test_nothing_sits_on_the_picture(self):
        video = [self.box(c) for c in self.controls if c.get("type") == "videowindow" and self.box(c)[2] < 1920]
        self.assertEqual(video, [(690, 170, 1200, 675)])
        for c in self.controls:
            x, y, w, h = self.box(c)
            if c.get("type") == "videowindow" or w == 1920 or (x, y) in ((690, 170), (710, 470)):
                continue
            inside = x < 1890 and x + w > 690 and y < 845 and y + h > 170
            self.assertFalse(inside, (c.get("type"), c.get("id"), x, y, w, h))

    def test_every_box_is_drawn_like_the_race_boxes(self):
        textures = [c.findtext("texture") or "" for c in self.controls]
        self.assertFalse([t for t in textures if "appearance-shape" in t])
        self.assertEqual(sum("AppearanceCardFocus" in t for t in textures), 19)

    def test_the_whole_bottom_row_lines_up(self):
        boxes = [self.box(c) for c in self.controls if c.get("id") in ("110", "111", "112", "113", "122", "127", "129")]
        self.assertEqual({(y, h) for _, y, _, h in boxes}, {(914, 66)})

    def test_video_buttons_are_one_row_the_remote_can_walk(self):
        by = {c.get("id"): c for c in self.controls if c.get("id")}
        row = [by[i] for i in ("110", "111", "112", "113")]
        self.assertEqual(len({self.box(c)[1] for c in row}), 1)
        self.assertEqual([c.findtext("onright") for c in row], ["111", "112", "113", "110"])
        self.assertEqual([c.findtext("onleft") for c in row[1:]], ["110", "111", "112"])
        self.assertEqual([by[i].findtext("ondown") for i in ("108", "109")], ["110", "110"])


if __name__ == "__main__":
    unittest.main()
