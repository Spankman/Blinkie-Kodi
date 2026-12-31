"""Read-only private Monty dashboard. No scoring, dispatch or credential logging."""
import datetime as dt
import hashlib
import json
import os
import stat
import tempfile
import time
import threading
from pathlib import Path
import re
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com/repos/Spankman/Monty-Private-Archive/contents/"
REF = "monty-operational-private-results"
BRISBANE = dt.timezone(dt.timedelta(hours=10))
MAX_BYTES = 8 * 1024 * 1024
TILES = (
    ("RMA", "Today's V6 and V7 selections"),
    ("Adelaide Theory", "Daily qualifying selections"),
    ("Place Only", "Place selections"),
    ("Single Race", "Browse meetings and races"),
    ("Best Bets", "Top selections"),
    ("Sweet Spot", "Published selections"),
    ("Roughies", "Value selections"),
    ("Suggested Exotics", "Quinellas, trifectas and first fours"),
    ("Black Book", "Tracked runners"),
    ("Scorecard", "Monty's performance"),
)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Unavailable(Exception):
    pass

# Public app identifier only. Never ship a private token or client secret.
# Must be registered as a private, read-only GitHub App restricted to Monty.
PAIRING_CLIENT_ID = "Iv23liBYsQZQySOHYVfs"
DEVICE_ENDPOINT = "https://github.com/login/device/code"
TOKEN_ENDPOINT = "https://github.com/login/oauth/access_token"
VERIFY_URL = "https://github.com/login/device"


def pairing_request(endpoint, fields):
    if endpoint not in (DEVICE_ENDPOINT, TOKEN_ENDPOINT):
        raise Unavailable("Invalid pairing endpoint")
    req = urllib.request.Request(endpoint, data=urllib.parse.urlencode(fields).encode(),
        headers={"Accept":"application/json","User-Agent":"Blinkie-Kodi-Monty"}, method="POST")
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
        with opener.open(req, timeout=15) as response:
            raw = response.read(16385)
        value = json.loads(raw) if len(raw) <= 16384 else None
        if isinstance(value, dict):
            return value
    except (OSError, ValueError):
        pass
    raise Unavailable("Monty pairing service unavailable")


def paired_credentials(data, now):
    access, refresh = data.get("access_token"), data.get("refresh_token")
    expires, refresh_expires = data.get("expires_in"), data.get("refresh_token_expires_in")
    if (not isinstance(access,str) or not re.fullmatch(r"ghu_[A-Za-z0-9_]{20,255}",access)
            or not isinstance(refresh,str) or not re.fullmatch(r"ghr_[A-Za-z0-9_]{20,255}",refresh)
            or type(expires) is not int or not 0 < expires <= 86400
            or type(refresh_expires) is not int or not 0 < refresh_expires <= 366*86400):
        raise Unavailable("Monty pairing returned an invalid or non-expiring credential")
    return {"access":access, "refresh":refresh, "expires":now+expires,
            "refresh_expires":now+refresh_expires, "client":PAIRING_CLIENT_ID}


def load_pairing(path):
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | getattr(os,"O_NOFOLLOW",0)), "r") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
                return None
            data = json.loads(f.read(16384))
        if (isinstance(data,dict) and data.get("client")==PAIRING_CLIENT_ID
                and re.fullmatch(r"ghu_[A-Za-z0-9_]{20,255}",data.get("access",""))
                and re.fullmatch(r"ghr_[A-Za-z0-9_]{20,255}",data.get("refresh",""))
                and type(data.get("expires")) in (int,float)
                and type(data.get("refresh_expires")) in (int,float)):
            return data
    except (OSError, ValueError, TypeError):
        pass
    return None


def save_pairing(path, data):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".monty-pair-",dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:
            os.fchmod(f.fileno(),0o600)
            json.dump(data,f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def pair_token(path, gui, monitor, request=pairing_request, clock=time.time, present=None):
    if not PAIRING_CLIENT_ID:
        raise Unavailable("Monty phone pairing is not configured yet.")
    cached = load_pairing(path)
    now = clock()
    if cached and now < cached["expires"]-120:
        return cached["access"]
    if cached and now < cached["refresh_expires"]-120:
        result = request(TOKEN_ENDPOINT, {"client_id":PAIRING_CLIENT_ID,
                    "grant_type":"refresh_token","refresh_token":cached["refresh"]})
        if not result.get("error"):
            data = paired_credentials(result,clock())
            save_pairing(path,data)
            return data["access"]
        if result.get("error") not in ("bad_refresh_token","expired_token","invalid_grant"):
            raise Unavailable("Could not refresh Monty pairing. Please retry later.")
    result = request(DEVICE_ENDPOINT, {"client_id":PAIRING_CLIENT_ID})
    code, device = result.get("user_code"), result.get("device_code")
    interval, expires = result.get("interval"), result.get("expires_in")
    if (result.get("verification_uri") != VERIFY_URL or not isinstance(code,str)
            or not re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}",code)
            or not isinstance(device,str) or not re.fullmatch(r"[A-Za-z0-9_-]{20,256}",device)
            or type(interval) is not int or not 1 <= interval <= 60
            or type(expires) is not int or not 1 <= expires <= 1800):
        raise Unavailable("Invalid Monty pairing response")
    end = clock()+expires

    def poll(cancelled):
        delay = interval
        while clock() < end:
            next_poll = min(end,clock()+delay)
            while clock() < next_poll:
                if cancelled() or monitor.waitForAbort(max(0,min(1,next_poll-clock()))):
                    return None
            if cancelled() or monitor.abortRequested():
                return None
            if clock() >= end:
                break
            result = request(TOKEN_ENDPOINT,{"client_id":PAIRING_CLIENT_ID,"device_code":device,
                "grant_type":"urn:ietf:params:oauth:grant-type:device_code"})
            if cancelled() or monitor.abortRequested():
                return None
            if not result.get("error"):
                data = paired_credentials(result,clock())
                save_pairing(path,data)
                return data["access"]
            if result["error"] == "slow_down":
                delay += 5
            elif result["error"] != "authorization_pending":
                raise Unavailable("Monty pairing was declined or expired.")
        raise Unavailable("Monty pairing expired. Select a category to try again.")

    if present is not None:
        return present(code, poll)
    # Keep a text-only fallback for callers that cannot render the QR dialog.
    progress = gui.DialogProgress()
    progress.create("Monty — pair this device", "On your phone open " + VERIFY_URL + " and enter " + code)
    try:
        return poll(progress.iscanceled)
    finally:
        progress.close()


def qr_pairing(gui, addon_path, code, poll):
    """Native modal QR dialog; polling never blocks the remote-control UI."""
    cancelled = threading.Event()
    result = {}
    class PairingDialog(gui.WindowXMLDialog):
        worker = None

        def onInit(self):
            self.getControl(201).setLabel(code)
            self.setFocusId(202)
            if self.worker is None:
                self.worker = threading.Thread(target=self.run_poll,daemon=True)
                self.worker.start()

        def run_poll(self):
            try:
                result["token"] = poll(cancelled.is_set)
            except Exception as exc:
                result["error"] = exc
            finally:
                if not cancelled.is_set():
                    self.close()

        def cancel_pairing(self):
            cancelled.set()
            self.close()

        def onClick(self, control):
            if control == 202:
                self.cancel_pairing()

        def onAction(self, action):
            if action.getId() in (9,10,92):
                self.cancel_pairing()

    window = PairingDialog("MontyPairing.xml",addon_path,"default","1080i")
    try:
        window.doModal()
    finally:
        cancelled.set()
        if window.worker is not None:
            window.worker.join(timeout=17)
    if "error" in result:
        raise result["error"]
    return result.get("token")


def day_now():
    return dt.datetime.now(BRISBANE).date().isoformat()

def safe_path(path, day):
    # Only approved result ledgers and allowlisted daily board text.
    if path in {"black-book/master.json", "scorecards/cumulative.json"}:
        return True
    allowed = ("daily/{}/latest.json", "index/{}.json", "sweet-spot/{}.json",
               "daily-roughies/{}.json", "owner-system/{}.json", "slips/{}.json",
               "scorecards/{}.json")
    return path in {p.format(day) for p in allowed} or bool(re.fullmatch(
        r"runs/" + re.escape(day) + r"/[A-Za-z0-9_-]+/(?:day-board|traditional-best-bets)\.txt", path))

def clean(value):
    # Prevent remote data from becoming Kodi markup or control codes.
    if value is None:
        return "—"
    return "".join(c for c in str(value) if c.isprintable()).replace("[", "(").replace("]", ")")[:500]

def safe_text(value):
    return "\n".join(clean(line) for line in value.splitlines())

class Archive:
    def __init__(self, token, day=None, opener=None):
        self._token = token
        self.day = day or day_now()
        if dt.date.fromisoformat(self.day).isoformat() != self.day:
            raise ValueError("Invalid date")
        self._opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def read(self, path):
        if not safe_path(path, self.day):
            raise Unavailable("Unapproved result path")
        url = API + urllib.parse.quote(path, safe="/") + "?ref=" + REF
        req = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github.raw+json",
            "Authorization": "Bearer " + self._token,
            "User-Agent": "Blinkie-Kodi-Monty",
            "X-GitHub-Api-Version": "2022-11-28",
        }, method="GET")
        try:
            with self._opener.open(req, timeout=15) as r:
                data = r.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise Unavailable("Result exceeds safe size")
            return data
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise Unavailable("No published result or archive access missing") from None
            if exc.code in (401, 403):
                raise Unavailable("Read-only archive access denied or rate limited") from None
            raise Unavailable("Archive request failed") from None
        except (OSError, ValueError):
            raise Unavailable("Archive unavailable") from None

    def ledger(self, path, schema=None):
        try:
            obj = json.loads(self.read(path))
            if not isinstance(obj, dict) or (schema and obj.get("schema") != schema):
                raise ValueError()
            if "date" in obj and path != "black-book/master.json" and obj["date"] != self.day:
                raise ValueError()
            return obj
        except (ValueError, TypeError):
            raise Unavailable("Unrecognised or wrong-date Monty result") from None

    def board(self, name):
        index = self.ledger("daily/{}/latest.json".format(self.day), "monty.private-result-index.v1")
        path = index.get("tickets", {}).get(name)
        digest = index.get("board_sha256", {}).get(name)
        if not isinstance(path, str) or not isinstance(digest, str):
            raise Unavailable("Verified board not published")
        data = self.read(path)
        if hashlib.sha256(data).hexdigest() != digest:
            raise Unavailable("Board hash mismatch; refresh after publication")
        try:
            return safe_text(data.decode("utf-8"))
        except UnicodeError:
            raise Unavailable("Unreadable board") from None

def row(p, fields):
    if not isinstance(p, dict):
        raise Unavailable("Unrecognised Monty row")
    return " | ".join(clean(p.get(k)) for k in fields)

def picks(published, fields):
    if not isinstance(published, list):
        raise Unavailable("Unrecognised Monty selection list")
    return "\n".join(row(p, fields) for p in published) or "No selections in the published result."

def sweet_rows(published):
    rows = []
    for p in published:
        if not isinstance(p, dict):
            raise Unavailable("Unrecognised Sweet Spot row")
        primary = p.get("primary_number")
        matched = [s for s in p.get("selections", []) if s.get("number") == primary]
        if len(matched) != 1:
            raise Unavailable("Published Sweet Spot primary could not be resolved")
        s = matched[0]
        rows.append(row(p, ("meeting", "race", "model", "qualification")) +
                    " | " + row(s, ("number", "horse", "odds")))
    return "\n".join(rows) or "No selections in the published result."

def assessment_text(a, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    expiry = a.get("prices_expire_at")
    try:
        fresh = dt.datetime.fromisoformat(expiry.replace("Z", "+00:00")) > now
    except (AttributeError, TypeError, ValueError):
        fresh = False
    return ("\n" + row(a, ("model", "scope", "status", "bet_type", "classification")) +
            "\nRun: " + clean(a.get("run_id")) +
            "\nPrice observed: " + clean(a.get("price_observed_at")) +
            "\nPrice validity: " + ("Within published expiry" if fresh else "EXPIRED / UNVERIFIED — historical quote") +
            "\n" + picks(a.get("selections", []), ("number", "horse", "odds")) + "\n")

def category(archive, key):
    day = archive.day
    if key == 0:
        return "TRADITIONAL BEST BETS\n" + archive.board("traditional-best-bets.txt") + "\n\n" + archive.board("day-board.txt")
    if key == 4:
        return archive.board("traditional-best-bets.txt")
    if key == 1:
        o = archive.ledger("owner-system/{}.json".format(day), "monty.owner-system-ledger.v1")
        return picks(o.get("picks"), ("meeting", "race", "number", "horse", "odds"))
    if key == 5:
        o = archive.ledger("sweet-spot/{}.json".format(day), "monty.sweet-spot-ledger.v1")
        return sweet_rows(o.get("picks", []))
    if key == 6:
        o = archive.ledger("daily-roughies/{}.json".format(day), "monty.daily-roughies-ledger.v1")
        return picks(o.get("picks"), ("meeting", "race", "number", "horse", "odds", "qualification", "model_version", "price_valid_until"))
    if key in (2, 7):
        o = archive.ledger("slips/{}.json".format(day), "monty.slip-runs.v1")
        groups = o.get("runs")
        if not isinstance(groups, list) or not groups:
            raise Unavailable("No published slip runs")
        field = "best_place" if key == 2 else "best_exotics"
        fields = ("meeting", "race", "number", "horse", "place_price") if key == 2 else ("meeting", "race", "kind", "legs")
        return "\n\n".join("Published run " + clean(g.get("run_no")) + "\n" + picks(g.get(field), fields) for g in groups)
    if key == 8:
        o = archive.ledger("black-book/master.json", "monty.black-book-master.v1")
        return picks([p for p in o.get("horses", []) if p.get("active") is True], ("horse", "next_start"))
    if key == 9:
        o = archive.ledger("scorecards/{}.json".format(day), "monty.scorecard.v1")
        return "Official published scorecard — " + clean(o.get("date")) + "\n" + "\n".join(
            clean(k) + " | " + row(v, ("settled", "hits", "strike_rate"))
            for k, v in o.get("groups", {}).items() if k.endswith("ALL | ALL"))
    raise Unavailable("Unknown category")

def rollup(archive):
    o = archive.ledger("scorecards/cumulative.json", "monty.scorecard-rollup.v1")
    simple = o.get("simple", {})
    life = simple.get("periods", {}).get("lifetime", {})
    blocks = ["CUMULATIVE PUBLISHED SCORECARD",
              clean(simple.get("first_date")) + " to " + clean(simple.get("last_date"))]
    for key, title in (("daily", "DAILY BUNDLE"), ("individual", "SINGLE RACE")):
        for model in ("V6", "V7"):
            rows = life.get(key, {}).get(model, {}).get("rows", {})
            if not rows:
                continue
            blocks.append(title + " — " + model)
            for label, v in rows.items():
                blocks.append(clean(label).replace("_"," ").title() +
                              " | Selections: " + clean(v.get("selections")) +
                              " | Winners: " + clean(v.get("winners")) +
                              " | Settled: " + clean(v.get("settled")) +
                              " | Strike: " + clean(v.get("strike_rate")))
    if len(blocks) == 2:
        raise Unavailable("Cumulative scorecard has no recognised model tables")
    return "\n".join(blocks)

def launch():
    import xbmc
    import xbmcaddon
    import xbmcgui
    dialog = xbmcgui.Dialog()
    class Dashboard(xbmcgui.WindowXML):
        archive = None
        paired = False
        mode = "menu"
        previous_mode = "menu"
        last_tile = 100
        initialized = False

        def change_view(self, mode, focus):
            self.mode = mode
            self.setProperty("MontyView", mode)
            if focus is not None:
                # A property-driven visibility change is applied on the next
                # GUI render. Focusing a newly-visible control before that tick
                # leaves the remote with no selected control.
                stable = 0
                for _ in range(16):
                    xbmc.sleep(100)
                    try:
                        if self.getFocusId() == focus:
                            stable += 1
                            if stable >= 3:
                                break
                        else:
                            stable = 0
                            self.setFocusId(focus)
                    except RuntimeError:
                        stable = 0

        def onInit(self):
            if not self.initialized:
                self.initialized = True
                self.change_view("menu", 100)

        def onAction(self, action):
            if action.getId() in (9, 10, 92):
                if self.mode == "full":
                    self.change_view(self.previous_mode, 112)
                elif self.mode == "result":
                    self.change_view("menu", self.last_tile)
                else:
                    self.close()

        def source(self, number):
            import health
            import racing_sources
            try:
                candidates = racing_sources.choices(health.channels(), number, health.Store().records(),
                                                     health.identity, health.status)
                if not candidates:
                    dialog.ok("Monty Racing", "No configured Sky Racing {} source. Add an authorised source in Live TV first.".format(number))
                    return
                selected = dialog.select("Sky Racing {} — select source".format(number),
                                         [item["label"] for item in candidates])
                if selected < 0:
                    return
                health.start_channel(candidates[selected]["channel"])
            except Exception:
                dialog.ok("Monty Racing", "Could not open the configured racing channel.")

        def onClick(self, control):
            if control in (110, 111):
                self.source(control - 109)
                return
            if control == 112:
                if xbmc.getCondVisibility("PVR.IsPlayingTV + Player.HasVideo"):
                    self.previous_mode = self.mode
                    self.change_view("full", 124)
                else:
                    dialog.ok("Monty Racing", "Start a live TV channel first.")
                return
            if control == 113:
                if xbmc.getCondVisibility("PVR.IsPlayingTV"):
                    xbmc.Player().stop()
                return
            if control == 124:
                self.change_view(self.previous_mode, 112)
                return
            if control == 122:
                self.change_view("menu", self.last_tile)
                return
            if not 100 <= control < 110:
                return
            self.last_tile = control
            try:
                if not self.archive or self.paired:
                    import xbmcvfs
                    profile = Path(xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile")))
                    token = pair_token(profile / "monty-pairing.json", xbmcgui, xbmc.Monitor(),
                                       present=lambda code,poll: qr_pairing(xbmcgui, xbmcaddon.Addon().getAddonInfo("path"),code,poll))
                    if not token:
                        return
                    self.change_view("menu", self.last_tile)
                    self.archive = Archive(token)
                    self.paired = True
                key = control - 100
                if self.archive.day != day_now():
                    self.archive.day = day_now()
                if key == 3:
                    o = self.archive.ledger("index/{}.json".format(self.archive.day), "monty.race_index.v1")
                    entries = list(o.get("races", {}).values())
                    meetings = sorted({clean(x.get("meeting")) for x in entries})
                    m = dialog.select("Monty — select meeting", meetings)
                    if m < 0:
                        return
                    entries = [x for x in entries if clean(x.get("meeting")) == meetings[m]]
                    entries.sort(key=lambda x: int(x.get("race")) if str(x.get("race")).isdigit() else 999)
                    n = dialog.select(meetings[m], ["Race " + clean(x.get("race")) for x in entries])
                    if n < 0:
                        return
                    content = "\n".join(assessment_text(a) for a in entries[n].get("assessments", []))
                elif key == 9:
                    yesterday = (dt.date.fromisoformat(self.archive.day) - dt.timedelta(days=1)).isoformat()
                    selected = dialog.select("Published scorecard", ["Today — " + self.archive.day,
                                              "Previous day — " + yesterday, "Cumulative"])
                    if selected < 0:
                        return
                    if selected == 1:
                        prior = Archive(self.archive._token, yesterday)
                        content = category(prior, key)
                    elif selected == 2:
                        content = rollup(self.archive)
                    else:
                        content = category(self.archive, key)
                else:
                    content = category(self.archive, key)
                self.getControl(120).setLabel(TILES[key][0] + " — " + ("published report" if key==9 else self.archive.day))
                self.getControl(121).setText(
                    "Published Monty archive | Quotes may have expired. Not a new assessment.\n\n" + (content or "No published selections."))
                self.change_view("result", 122)
            except Unavailable as exc:
                dialog.ok("Monty Racing", str(exc))
            except Exception:
                # Do not expose raw responses, request headers, or credentials.
                dialog.ok("Monty Racing", "Could not display the published result. No substitute generated.")
    window = Dashboard("MontyDashboard.xml", xbmcaddon.Addon().getAddonInfo("path"), "default", "1080i")
    window.doModal()
    window.archive = None
    del window
