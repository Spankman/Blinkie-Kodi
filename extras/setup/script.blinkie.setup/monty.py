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
    ("RMA", "Refresh today’s published slips"),
    ("Adelaide Theory", "Today’s qualifying selections"),
    ("Place Only", "Today’s best place selections"),
    ("Next Race", "Next scheduled race"),
    ("Best Bets", "Today’s top selections"),
    ("Sweet Spot", "Today’s published selections"),
    ("Roughies", "Today’s value selections"),
    ("Suggested Exotics", "Today’s best quinellas, trifectas and first fours"),
    ("Black Book", "Today’s tracked runners"),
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
               "scorecards/{}.json", "silks/{}.json", "results/{}.txt", "results/{}-place.txt", "results/{}-at.txt")
    return path in {p.format(day) for p in allowed} or bool(re.fullmatch(
        r"owner-system/" + re.escape(day) + r"/[1-9][0-9]?R\.txt", path)) or bool(re.fullmatch(
        r"runs/" + re.escape(day) + r"/[A-Za-z0-9_-]+/(?:(?:day-board|traditional-best-bets)\.txt|forecast\.json)", path))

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

    def board_bytes(self, name):
        if name not in ("day-board.txt", "traditional-best-bets.txt"):
            raise Unavailable("Unknown published board")
        index = self.ledger("daily/{}/latest.json".format(self.day), "monty.private-result-index.v1")
        path = (index.get("tickets") or {}).get(name)
        digest = (index.get("board_sha256") or {}).get(name)
        if not isinstance(path, str) or not isinstance(digest, str):
            # Monty's later price checks replace the daily index without a board.
            # The board behind the last slip sent is still on file: use that.
            return self.slip_board_bytes(name)
        data = self.read(path)
        if hashlib.sha256(data).hexdigest() != digest:
            raise Unavailable("Board hash mismatch; refresh after publication")
        return data

    def slip_board_bytes(self, name):
        """Board saved with the newest published slip run; its folder comes from the dated slip ledger."""
        runs = [g for g in self.ledger("slips/{}.json".format(self.day), "monty.slip-runs.v1").get("runs") or []
                if isinstance(g, dict) and str(g.get("run_no")).isdigit()]
        folder = max(runs, key=lambda g: int(g["run_no"])).get("board") if runs else None
        if not isinstance(folder, str) or not re.fullmatch(r"runs/" + re.escape(self.day) + r"/[A-Za-z0-9_-]+/", folder):
            raise Unavailable("Verified board not published")
        data = self.read(folder + name)
        try:
            lines = data.decode("utf-8").splitlines()
        except UnicodeError:
            raise Unavailable("Unreadable board") from None
        day = dt.date.fromisoformat(self.day)
        if not any(line.strip().startswith("{} {:%B %Y}".format(day.day, day)) for line in lines[:5]):
            raise Unavailable("Wrong-date published board")
        return data

    def full_ranked(self, race, assessment):
        """Read only full forecast hash-bound to the same indexed model run."""
        model = assessment.get("model")
        if model not in ("V6", "V7"):
            raise Unavailable("Unsupported model")
        run = assessment.get("run_id")
        if not isinstance(run, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", run):
            raise Unavailable("No matching published run")
        index = self.ledger("daily/{}/latest.json".format(self.day), "monty.private-result-index.v1")
        path = "runs/{}/{}/forecast.json".format(self.day, run)
        digest = index.get("forecast_sha256")
        if (index.get("status") != "COMPLETED_ASSESSMENTS" or index.get("run_id") != run
                or index.get("forecast_path") != path or not isinstance(digest, str)
                or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise Unavailable("Matching full forecast not published")
        raw = self.read(path)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise Unavailable("Forecast hash mismatch")
        try:
            obj = json.loads(raw)
            if (obj.get("schema") != "monty.operations.v1" or obj.get("date") != self.day
                    or obj.get("run_id") != run or obj.get("status") != "COMPLETED_ASSESSMENTS"):
                raise ValueError()
            matches = [r for r in obj.get("races", []) if isinstance(r, dict) and _race_matches(r, race)
                       and r.get("country") == "AU" and r.get("scheduled_start") == race.get("scheduled_start")]
            if len(matches) != 1:
                raise ValueError()
            r = matches[0]
            v = r.get("models", {}).get(model, {})
            if v.get("status") != "SCORED" or v.get("model_version") != model or not isinstance(v.get("ranked_runners"), list):
                raise ValueError()
            # Exclude all explicit scratchings from the same race snapshot.
            scratched = {str(p.get("number")) for p in r.get("scratchings", []) if isinstance(p, dict)}
            return valid_ranked({"ranked":[p for p in v["ranked_runners"] if isinstance(p, dict)
                                           and str(p.get("number")) not in scratched]})
        except (ValueError, TypeError, AttributeError):
            raise Unavailable("Unrecognised full forecast") from None

    def board(self, name):
        data = self.board_bytes(name)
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

def _utc(value):
    try:
        t = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return t if t.tzinfo else None
    except (AttributeError, TypeError, ValueError):
        return None

def _price_note(expiry, now):
    t = _utc(expiry)
    return "Published quote within expiry" if t and t > now else "Historical / unverified price"

def _race_matches(p, race):
    return (str(p.get("meeting", "")).strip().casefold() == str(race.get("meeting", "")).strip().casefold()
            and str(p.get("race", "")) == str(race.get("race", "")))

def _pick_text(p):
    if not isinstance(p, dict) or not p.get("horse") or p.get("number") is None:
        return "No published selection"
    try:
        price = float(p.get("odds"))
        odds = "  |  $" + format(price, ".2f") if 1 <= price < 10000 else ""
    except (ValueError, TypeError):
        odds = ""
    return "#" + clean(p["number"]) + "  " + clean(p["horse"]) + odds

def _latest_for_race(rows, race, model=None):
    matched = [p for p in rows if isinstance(p, dict) and _race_matches(p, race)
               and (model is None or p.get("model", p.get("model_version", p.get("engine"))) == model)]
    def order(p):
        n = p.get("run_no")
        return (int(n) if str(n).isdigit() else 0,
                _utc(p.get("captured_at") or p.get("assessed_at") or p.get("price_observed_at"))
                or dt.datetime.min.replace(tzinfo=dt.timezone.utc))
    return max(matched, key=order, default=None)

def slip_accent(key):
    return {1: "green", 2: "blue", 8: "charcoal"}.get(key, "maroon")


# Chance an exotic must beat before Monty gives it an up arrow.
EXOTIC_FLOORS = {"QUINELLA": 0.18, "TRIFECTA": 0.15}


def _number(value):
    return value if type(value) in (int, float) and -1e9 < value < 1e9 else None


def exotic_note(p):
    """Chance and value, as printed under each exotic on Monty's slip."""
    chance, value = _number(p.get("chance")), _number(p.get("value"))
    bits = []
    if chance is not None and 0 <= chance <= 1:
        bits.append(format(chance*100, ".0f")+"% chance")
    if value is not None:
        bits.append("value "+format(value*100, "+.0f")+"%")
    return " · ".join(bits)


def first_published(runs, field, key):
    """Once Monty publishes a pick it stays as first shown; a later run can only add others."""
    first = {}
    for g in sorted(runs, key=lambda g: int(g["run_no"])):
        for p in g.get(field) or []:
            if isinstance(p, dict):
                first.setdefault(key(p), dict(p, run_no=g["run_no"]))
    return list(first.values())


def day_exotics(runs):
    rows = first_published(runs, "best_exotics", lambda p: (str(p.get("kind")).upper(), str(p.get("meeting", "")).casefold(), str(p.get("race", ""))))
    return sorted(rows, key=lambda p: {"QUINELLA": 0, "TRIFECTA": 1}.get(str(p.get("kind")).upper(), 2))


def pair_note(p):
    """The roughie's pair-with runner, as printed on Monty's slip."""
    mate = p.get("paired_with")
    if not isinstance(mate, dict) or mate.get("number") is None or not mate.get("horse"):
        return ""
    price = _price_value(mate.get("odds"))
    return "Pair with "+_horse(mate)+(" "+price if price != "—" else "")+"  (Q / A2 / SRM)"


def published_arrows(archive, picks):
    """Arrows already printed on the private slip, keyed by (meeting, race, number). The rule itself stays private."""
    runs = [int(p["run_no"]) for p in picks if isinstance(p, dict) and str(p.get("run_no")).isdigit()]
    out = {}
    for run in sorted(set(runs)):
        try:
            text = archive.read("owner-system/{}/{}R.txt".format(archive.day, run)).decode("utf-8")
        except (Unavailable, UnicodeError):
            continue
        race = None
        for line in text.splitlines():
            head = re.match(r"^(\S.*?) R(\d+)  WIN\b", line)
            runner = re.match(r"^\s+#(\d+) .+?\$[0-9.]+ ([↑→↓])", line)
            if head:
                race = (head[1].casefold(), head[2])
            elif runner and race:
                out[race+(runner[1],)] = runner[2]
    return out


def confidence_arrow(category, entry, rank_only=False):
    """Render the existing Monty confidence notation; never invent a tier."""
    # A runner Blinkie fills in from the rankings is not a Monty tip, so it never carries his arrow.
    if rank_only:
        return ""
    if category == "place":
        # "value" is chance x price: 1.20 means +20%. Same cut-offs as Monty's Best Place slip.
        value = _number(entry.get("value"))
        if value is None:
            return ""
        return "↓" if entry.get("top_up") or value < 1 else "↑" if value >= 1.2 else "→"
    if category == "exotic":
        # "value" here is already the edge: 0.20 means +20%. Same cut-offs as Monty's exotics.
        value, chance = _number(entry.get("value")), _number(entry.get("chance"))
        if value is None or chance is None:
            return ""
        floor = EXOTIC_FLOORS.get(str(entry.get("kind")).upper(), 1)
        return "↓" if value < 0 else "↑" if value >= .2 and chance > floor else "→"
    tier = str(entry.get("qualification") or entry.get("classification") or "").strip().upper()
    if tier in ("STANDARD", "OFFICIAL", "QUALIFIED"):
        return "↑"
    if category == "roughie":
        try:
            ev = entry.get("numerical_expected_value")
            if ev is None:
                ev = float(entry.get("probability", entry.get("model_probability"))) * float(entry.get("odds")) - 1
            ev = float(ev)
            if not -10000 < ev < 10000 or abs(ev) < 1e-10:
                return ""
            return "→" if ev > 0 else "↓"
        except (ValueError, TypeError):
            return ""
    if tier in ("RELAXED", "PROVISIONAL", "LOWER CONFIDENCE"):
        return "→"
    return ""


def arrow_label(label, arrow):
    return arrow + "  " + label if arrow else label


def roughie_odds(p):
    try:
        return isinstance(p, dict) and 10 <= float(p.get("odds")) < 10000
    except (TypeError, ValueError):
        return False


def valid_ranked(assessment):
    """Published model order only; exclude invalid/explicitly scratched runners."""
    result, seen = [], set()
    for p in assessment.get("ranked", []):
        if not isinstance(p, dict) or p.get("scratched") is True or str(p.get("status", "")).upper() in ("SCRATCHED", "WITHDRAWN", "NON_RUNNER"):
            continue
        number = str(p.get("number", ""))
        try:
            odds = float(p.get("odds"))
        except (ValueError, TypeError):
            continue
        if not number.isdigit() or int(number) < 1 or number in seen or not p.get("horse") or not 1 < odds < 10000:
            continue
        result.append(p)
        seen.add(number)
    return result


def _probability(p):
    try:
        v = float(p.get("probability", p.get("model_probability")))
        return v if 0 < v <= 1 else None
    except (TypeError, ValueError):
        return None


def _assessment_pair(race):
    """Newest matched pre-race snapshot; never revive a blocked assessment."""
    minimum = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    def key(a):
        return (_utc(a.get("captured_at")) or minimum, a.get("scope") == "single_race")
    latest = []
    for model in ("V6", "V7"):
        a = max((a for a in race.get("assessments", []) if isinstance(a, dict)
                 and a.get("model") == model and _race_matches(a, race)
                 and (not race.get("scheduled_start") or not a.get("scheduled_start")
                      or a["scheduled_start"] == race["scheduled_start"])), key=key, default=None)
        if a:
            latest.append(a)
    if len(latest) == 2:
        x,y=latest
        if (x.get("run_id") != y.get("run_id") or x.get("price_observed_at") != y.get("price_observed_at")
                or not x.get("run_id") and key(x) != key(y)):
            latest=[max(latest,key=key)]
    return latest


# Owner 1 Jan 2027: fill-ins may stay on Next Race, but must never look like one of Monty's picks.
NOT_A_TIP = "NOT A MONTY TIP  |  next on his rankings  |  check prices"


def single_race_slip(archive, race, now=None, identities=None):
    """Compare published model selections, not race outcomes or recomputed forecasts."""
    now = now or dt.datetime.now(dt.timezone.utc)
    assessments = _assessment_pair(race)
    active = [a for a in assessments if a.get("status")=="SCORED" and a.get("bet_type")=="WIN"]
    title = clean(race.get("meeting")) + "  |  Race " + clean(race.get("race"))
    subtitle = "Published estimates · check prices"
    blank = ("No published selection", "Not qualified or not published")
    unavailable = ("Unavailable", "Published ledger could not be read")
    cards = [blank, blank, blank, blank]
    arrows = ["", "", "", ""]
    used = set()
    ranked = {a["model"]:valid_ranked(a) for a in active}
    expanded = set()
    def expand():
        for a in active:
            model=a["model"]
            if model in expanded:
                continue
            expanded.add(model)
            try:
                full=archive.full_ranked(race,a)
                if isinstance(full,list):
                    ranked[model]=full
            except Unavailable:
                pass

    def optional(path, schema):
        try:
            return archive.ledger(path.format(archive.day), schema)
        except Unavailable:
            return None

    def record(p, a, source=None, rank_only=False):
        if not valid_ranked({"ranked":[p]}):
            return None
        return (p,a,source or p,rank_only)

    def score(candidate, category):
        p,a,source,rank_only=candidate
        n=str(p["number"])
        quotes=[]
        for model, rows in ranked.items():
            matching=next((q for q in rows if str(q["number"])==n and q["horse"]==p["horse"]
                           and float(q["odds"])==float(p["odds"])),None)
            v=_probability(matching or {})
            if v is None and model==a.get("model"):
                v=_probability(p)
            if v is not None:
                quotes.append(v)
        prob=sum(quotes)/len(quotes) if quotes else None
        # Highest combined win probability for best bet; expected value for
        # price-banded categories, with deterministic published order on ties.
        value=prob if category=="best" else prob*float(p["odds"])-1 if prob is not None else None
        return (value is not None, value if value is not None else -1, len(quotes))

    def choose(candidates, category, lo=1, hi=10000):
        acceptable=[c for c in candidates if c and str(c[0]["number"]) not in used
                    and lo<=float(c[0]["odds"])<=hi]
        return max(acceptable,key=lambda c:score(c,category),default=None)

    def put(i, candidate, category):
        p,a,source,rank_only=candidate
        quote=_price_note(source.get("price_valid_until") or a.get("prices_expire_at"),now)
        cards[i]=(_pick_text(p), model_note(a, NOT_A_TIP if rank_only else quote))
        arrows[i]=confidence_arrow(category,dict(p, **source),rank_only=rank_only)
        if identities is not None:
            identities[i]=[p]
        used.add(str(p["number"]))

    best=choose([record(a["selections"][0],a,a) for a in active
                 if len(a.get("selections",[]))==1],"best")
    if best:
        put(0,best,"best")
    elif assessments:
        cards[0]=("No published win selection","No available assessment")

    sweet=optional("sweet-spot/{}.json","monty.sweet-spot-ledger.v1")
    if sweet is None:
        cards[1]=unavailable
    candidates=[]
    for a in active:
        p=_latest_for_race((sweet or {}).get("picks",[]),race,a["model"])
        if p:
            primaries=[q for q in p.get("selections",[]) if str(q.get("number"))==str(p.get("primary_number"))]
            if len(primaries)==1:
                candidates.append(record(primaries[0],a,p))
    pick=choose(candidates,"sweet",4,10)
    if pick:
        put(1,pick,"sweet")
    elif best:
        pick=choose([record(q,a,rank_only=True) for a in active for q in ranked[a["model"]]],"sweet",4,10)
        if not pick:
            expand()
            pick=choose([record(q,a,rank_only=True) for a in active for q in ranked[a["model"]]],"sweet",4,10)
        if pick:
            put(1,pick,"sweet")
        else:
            cards[1]=("No $4–$10 ranked runner","No qualifying alternative in published ranks")

    roughies=optional("daily-roughies/{}.json","monty.daily-roughies-ledger.v1")
    if roughies is None:
        cards[2]=unavailable
    candidates=[]
    for a in active:
        candidates.extend(record(q,a) for q in a.get("roughies",[]))
        p=_latest_for_race((roughies or {}).get("picks",[]),race,a["model"])
        if p and (not p.get("run_id") or p.get("run_id")==a.get("run_id")):
            candidates.append(record(p,a,p))
    pick=choose(candidates,"roughie",10,9999)
    if pick:
        put(2,pick,"roughie")
    elif best:
        # Check both complete rankings when available, not just the top four.
        expand()
        candidates=[record(q,a,rank_only=True) for a in active for q in ranked[a["model"]]]
        pick=choose(candidates,"roughie",10,9999)
        if pick:
            put(2,pick,"roughie")
        else:
            cards[2]=("No qualifying roughie","No $10+ runner in available ranks")

    slips=optional("slips/{}.json","monty.slip-runs.v1")
    if slips is None:
        cards[3]=unavailable
    candidates=[]
    runs=[g for g in (slips or {}).get("runs",[]) if isinstance(g,dict) and str(g.get("run_no")).isdigit()]
    for p in day_exotics(runs):
        if _race_matches(p,race) and p.get("kind") and p.get("legs") and all(
                isinstance(q,dict) and q.get("number") is not None for q in p["legs"]):
            candidates.append(p)
    def exotic_score(p):
        def finite(v):
            try:
                f=float(v)
                return f if -1e10<f<1e10 else float("-inf")
            except (TypeError,ValueError):
                return float("-inf")
        return (int(p["run_no"]) if str(p.get("run_no")).isdigit() else 0,finite(p.get("score")),finite(p.get("value")))
    p=max(candidates,key=exotic_score,default=None)
    if p:
        numbers=" – ".join(clean(q["number"]) for q in p["legs"])
        cards[3]=(clean(p["kind"]).replace("_"," ").title()+"  |  "+numbers,model_note(p,"  |  ".join(x for x in (exotic_note(p),"Published exotic  |  Historical / unverified quote") if x)))
        if identities is not None:
            identities[3]=p["legs"]
        arrows[3]=confidence_arrow("exotic",p)
    elif best:
        primary,a,_,_=best
        # Use the winning assessment's published rank order for the ranked
        # combination; do not pretend win probabilities are exotic chances.
        original=ranked[a["model"]]
        alternatives=[q for q in original if str(q["number"])!=str(primary["number"])]
        if alternatives and any(str(q["number"])==str(primary["number"]) for q in original):
            legs=[primary,alternatives[0]]
            for q in alternatives[1:3]:
                if all(float(x["odds"])<4 for x in legs):
                    legs.append(q)
                else:
                    break
            kind={2:"Quinella",3:"Boxed trifecta",4:"Boxed first four"}[len(legs)]
            cards[3]=(kind+"  |  "+" – ".join(clean(q["number"]) for q in legs),model_note(a,NOT_A_TIP))
            if identities is not None:
                identities[3]=legs
            arrows[3]=confidence_arrow("exotic",{},rank_only=True)
    return title,subtitle,[(arrow_label(value,arrows[i]), note) for i,(value,note) in enumerate(cards)]

# Owner-confirmed incorrect meeting in the published 1 January card.
# Date-scoped only: no permanent venue blacklist.
REPORTED_INVALID_MEETINGS = {"2027-01-01": {"gatton"}}

def race_on_day(r, day):
    start=_utc(r.get("scheduled_start"))
    return (start is not None and start.astimezone(BRISBANE).date().isoformat()==day
            and (not r.get("date") or r["date"]==day)
            and str(r.get("meeting","")).strip().casefold() not in REPORTED_INVALID_MEETINGS.get(day,set())
            and str(r.get("status","")).upper() not in ("ABANDONED","CANCELLED","CANCELED"))

def next_race(archive, now=None, after=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    o = archive.ledger("index/{}.json".format(archive.day), "monty.race_index.v1")
    choices = []
    cutoff = _utc(after.get("scheduled_start")) if after else None
    previous = (cutoff, clean(after.get("meeting")), clean(after.get("race"))) if cutoff and cutoff > now else None
    for r in o.get("races", {}).values():
        if not isinstance(r, dict) or r.get("country", "AU") != "AU" or not race_on_day(r,archive.day):
            continue
        start = _utc(r.get("scheduled_start"))
        if start and start > now and r.get("meeting") and r.get("race"):
            key = (start, clean(r["meeting"]), clean(r["race"]))
            if previous and (key <= previous or key[1:] == previous[1:]):
                continue
            choices.append((*key, r))
    return min(choices, key=lambda x:x[:3])[3] if choices else None

def next_race_label(r, now=None):
    if not r:
        return "No upcoming published race"
    now = now or dt.datetime.now(dt.timezone.utc)
    start = _utc(r.get("scheduled_start"))
    if not start or start <= now:
        return "Updating next race"
    seconds = int((start-now).total_seconds())
    return "{} R{}  ·  {:02d}:{:02d}".format(clean(r.get("meeting")),clean(r.get("race")),seconds//60,seconds%60)

def _runs(archive):
    o = archive.ledger("slips/{}.json".format(archive.day), "monty.slip-runs.v1")
    return sorted((g for g in o.get("runs",[]) if isinstance(g,dict) and str(g.get("run_no")).isdigit()),
                  key=lambda g:int(g["run_no"]))

def verified_refresh(archive):
    index = archive.ledger("daily/{}/latest.json".format(archive.day),"monty.private-result-index.v1")
    # The day board is a verified source. Do not claim a manual RMA ran.
    # A later price check can leave the index without a completed assessment while today's slips are still good.
    try:
        archive.board_bytes("day-board.txt")
        return index, True
    except Unavailable:
        if index.get("status") != "COMPLETED_ASSESSMENTS":
            raise Unavailable("Today's Monty assessment has not completed") from None
        # A new assessment can be published before its board is attached.
        # Require the dated structured index before reporting availability.
        race_index=archive.ledger("index/{}.json".format(archive.day),"monty.race_index.v1")
        if not race_index.get("races"):
            raise Unavailable("Published assessment exists, but no verified board or race index is available")
        return index, False

def _price_value(value):
    try:
        f = float(value)
        return "$" + format(f,".2f") if 1 <= f < 10000 else "—"
    except (ValueError,TypeError):
        return "—"

def _label_race(p):
    return clean(p.get("meeting"))+" R"+clean(p.get("race"))

def _horse(p):
    return clean(p.get("number"))+". "+clean(p.get("horse"))

def _dedup(rows):
    # Cumulative ledgers can contain repeated runs. Preserve latest per
    # meeting/race/runner, without mixing categories or generating new tips.
    result={}
    for p in rows:
        if not isinstance(p,dict):
            continue
        k=(str(p.get("meeting","")).casefold(),str(p.get("race","")),str(p.get("number",p.get("primary_number",p.get("kind","")))))
        run=int(p.get("run_no")) if str(p.get("run_no")).isdigit() else 0
        if k not in result or run >= result[k][0]:
            result[k]=(run,p)
    return [p for _,p in result.values()]

def model_note(p,note=""):
    model=next((p.get(k) for k in ("model","model_version","engine") if p.get(k) in ("V6","V7")),None)
    return "  |  ".join(x for x in (model,note) if x)

def slip_rows(archive,key):
    day=archive.day
    notice="Published selections · historical prices — recheck"
    rows=[]
    if key==1:
        o=archive.ledger("owner-system/{}.json".format(day),"monty.owner-system-ledger.v1")
        records=_dedup(o.get("picks",[]))
        arrows=published_arrows(archive,records)
        for p in records:
            key_=(str(p.get("meeting","")).casefold(),str(p.get("race","")),str(p.get("number","")))
            rows.append((_label_race(p),arrow_label(_horse(p),arrows.get(key_,"")),_price_value(p.get("odds")),model_note(p)))
    elif key in (2,7,8):
        field={2:"best_place",7:"best_exotics",8:"black_book"}[key]
        records=_dedup([dict(p,run_no=g["run_no"]) for g in _runs(archive) for p in g.get(field,[]) if isinstance(p,dict)])
        if key==7:
            records=day_exotics(_runs(archive))
        for p in records:
            if key==7:
                legs=p.get("legs",[])
                numbers=" – ".join(clean(q.get("number")) for q in legs if isinstance(q,dict))
                names=" · ".join(_horse(q) for q in legs if isinstance(q,dict))
                rows.append((_label_race(p),arrow_label(clean(p.get("kind")).title(),confidence_arrow("exotic",p)),numbers,model_note(p," · ".join(x for x in (exotic_note(p),names or "Published exotic") if x))))
            else:
                note="Tracked runner today"
                if key==2:
                    chance,value=p.get("place_chance"),p.get("value")
                    bits=[]
                    if type(chance) in (int,float) and 0<=chance<=1:bits.append(format(chance*100,".0f")+"% top-3")
                    if _number(value) is not None:bits.append("value "+format((value-1)*100,"+.0f")+"%")
                    note=" · ".join(bits) or "Estimated place quote"
                rows.append((_label_race(p),arrow_label(_horse(p),confidence_arrow("place" if key==2 else "blackbook",p)),_price_value(p.get("place_price") if key==2 else p.get("odds")),model_note(p,note)))
        if key==8:
            notice="Today's published tracked runners only"
        elif key==2:
            notice="Estimated place quotes · recheck before use"
    elif key==4:
        board=archive.board("traditional-best-bets.txt")
        meeting=None
        race=None
        qualifier=""
        for line in board.splitlines():
            line=line.strip()
            if re.fullmatch(r"[A-Z][A-Z &()'.-]+",line) and line not in ("MONTY RACING","SMART TIPPING SLIP","BEST BETS","IN MONTY WE TRUST"):
                meeting=line.title()
            elif re.match(r"R[0-9]+\s+BEST BET",line):
                race=line.split()[0]
                qualifier=line[len(race):].strip()
            elif meeting and race:
                m=re.fullmatch(r"#([0-9]+)\s+(.+?)\s+\$([0-9]+(?:\.[0-9]+)?)(?:\s+.*)?",line)
                if m:
                    tier=next((t for t in ("RELAXED","PROVISIONAL","STANDARD","OFFICIAL","QUALIFIED") if re.search(r"\b"+t+r"\b",qualifier.upper())), "")
                    rows.append((meeting+" "+race,arrow_label(m.group(1)+". "+clean(m.group(2)),confidence_arrow("best",{"qualification":tier})),_price_value(m.group(3)),model_note({"model":next((v for v in ("V6","V7") if re.search(r"\b"+v+r"\b",qualifier)),None)})))
                    race=None
        if not rows:
            raise Unavailable("Verified Best Bets board has no supported selection rows")
    elif key==5:
        o=archive.ledger("sweet-spot/{}.json".format(day),"monty.sweet-spot-ledger.v1")
        for p in _dedup(o.get("picks",[])):
            q=[x for x in p.get("selections",[]) if str(x.get("number"))==str(p.get("primary_number"))]
            if len(q)==1:
                rows.append((_label_race(p),arrow_label(_horse(q[0]),confidence_arrow("sweet",p)),_price_value(q[0].get("odds")),model_note(p)))
    elif key==6:
        o=archive.ledger("daily-roughies/{}.json".format(day),"monty.daily-roughies-ledger.v1")
        for p in _dedup(o.get("picks",[])):
            if roughie_odds(p):
                rows.append((_label_race(p),arrow_label(_horse(p),confidence_arrow("roughie",p)),_price_value(p.get("odds")),model_note(p,pair_note(p))))
    else:
        raise Unavailable("No structured published slip")
    rows=[r for r in rows if r[0].rsplit(" R",1)[0].casefold() not in REPORTED_INVALID_MEETINGS.get(day,set())]
    return TILES[key][0]+" — "+day,notice,rows

SCORE_ROWS=(("best_bets","Best Bets"),("roughies","Roughies"),("quinellas","Quinellas"),
            ("trifectas","Trifectas"),("first_fours","First Fours"))

def _score_cell(row):
    if not isinstance(row,dict):
        return "—", ""
    s,w,n=row.get("settled"),row.get("winners"),row.get("selections")
    if any(type(x) is not int or x<0 for x in (s,w,n)) or w>s or s>n:
        return "—", ""
    rate=row.get("strike_rate")
    pct=format(rate*100,".1f")+"%" if type(rate) in (int,float) and 0<=rate<=1 else "—"
    return "{}/{} · {}".format(w,s,pct), "{} selections".format(n)

def result_ticket_pages(archive, suffix=""):
    if suffix not in ("","-place","-at"):
        raise Unavailable("Unsupported results ticket")
    try:
        raw=archive.read("results/"+archive.day+suffix+".txt").decode("utf-8")
    except UnicodeError:
        raise Unavailable("Unreadable results ticket") from None
    lines=raw.splitlines()
    day=dt.date.fromisoformat(archive.day)
    expected=f"{day:%A} {day.day} {day:%B %Y}"
    if len(lines)<5 or lines[:2]!=["MONTY RACING","RESULTS TICKET"] or lines[3]!=expected:
        raise Unavailable("Wrong-date or unrecognised published results ticket")
    sections=[]
    heading=None
    rows=[]
    summary=None
    previous=""
    for line in lines[4:]:
        if not line.strip() or line.strip()=="IN MONTY WE TRUST":
            continue
        if re.match(r"^\d+ (?:won|placed)\b",line):
            summary=line
            continue
        m=re.match(r"^(.+? R\d+)(?: ([↑→↓]|AT))? — (.+?) · (.+)$",line)
        if m:
            meeting,arrow,selection,result=m.groups()
            previous=meeting
            result,sep,paid=result.partition(" · paid ")
            rows.append((clean(meeting),arrow_label(clean(selection),arrow if arrow in ("↑","→","↓") else ""),clean(result),clean(paid) if sep else ""))
        elif line.startswith("    ") and previous:
            selection,sep,result=line.strip().partition(" · ")
            rows.append((clean(previous),clean(selection),clean(result) if sep else "", "Related selection"))
        elif line==line.upper() and not line.startswith(" "):
            if heading:
                sections.append((heading,rows))
            heading=clean(line)
            rows=[]
            previous=""
        elif heading:
            rows.append(("",clean(line),"",""))
    if heading:
        sections.append((heading,rows))
    pages=[]
    for section,rows in sections:
        for i in range(0,len(rows),5):
            pages.append(("Results ticket · "+clean(lines[2]),archive.day+" · "+section,rows[i:i+5],("Meeting","Selection","Result")))
    if summary:
        bits=summary.split(" · ")
        sr=[("",clean(bits[i]),"",clean(bits[i+1]) if i+1<len(bits) else "") for i in range(0,len(bits),2)]
        pages.extend(("Results ticket · Summary",archive.day+" · "+clean(lines[2]),sr[i:i+5],("","Official totals","")) for i in range(0,len(sr),5))
    if not pages:
        raise Unavailable("No published results rows")
    return pages

def scorecard_pages(archive, period):
    o=archive.ledger("scorecards/cumulative.json","monty.scorecard-rollup.v1")
    p=o.get("simple",{}).get("periods",{}).get(period)
    if not isinstance(p,dict):
        raise Unavailable("Official scorecard not yet published for that period")
    pages=[]
    for scope,title in (("daily","Daily bundle"),("individual","Single race")):
        models=p.get(scope,{})
        rows=[]
        for k,label in SCORE_ROWS:
            v6,n6=_score_cell(models.get("V6",{}).get("rows",{}).get(k))
            v7,n7=_score_cell(models.get("V7",{}).get("rows",{}).get(k))
            rows.append((label,v6,v7,n6,n7))
        pages.append((title,rows))
    subtitle="Wins / settled · strike rate · total selections"
    return subtitle,pages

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
        current_race = None
        initialized = False
        pages = []
        page = 0
        stop_poll = None
        ticker = None

        def silk_image(self, archive, meeting, race, p):
            # Private data stays in memory; only colour-rendered PNGs on disk.
            try:
                import monty_silks
                import xbmcvfs
                cache=getattr(self,"silk_cache",{})
                if archive.day not in cache:
                    cache={archive.day:{}}
                    self.silk_cache=cache
                    cache[archive.day]=archive.ledger("silks/"+archive.day+".json","monty.silks.v1").get("races",{})
                words=monty_silks.find(cache[archive.day],meeting,race,p.get("number"),p.get("horse"))
                if not words:
                    return ""
                folder=Path(xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile")))/"monty-silks"
                folder.mkdir(parents=True,exist_ok=True)
                name=folder/(hashlib.sha256(("v2:"+words).encode()).hexdigest()+".png")
                if not name.exists():
                    png=monty_silks.jacket(words)
                    if not png:return ""
                    name.write_bytes(png)
                return str(name)
            except Exception:
                return ""

        def set_silks(self, rows, archive):
            # Clear stale graphics before changing race/page.
            any_image=False
            for i in range(5):
                meeting,race,picks=rows[i] if i<len(rows) else ("","",[])
                for j in range(4):
                    image=self.silk_image(archive,meeting,race,picks[j]) if j<len(picks) else ""
                    self.setProperty("MontySilk{}{}".format(i,j),image)
                    any_image=any_image or bool(image)
            self.setProperty("MontySilkCredit","Silks: Krok Odds" if any_image else "")

        def show_page(self, number):
            self.page = max(0,min(number,len(self.pages)-1))
            title,subtitle,rows,headers=self.pages[self.page]
            self.clearProperty("MontySingle")
            self.setProperty("MontySheet","table")
            self.setProperty("MontyAccent",getattr(self,"score_accent","maroon") if self.last_tile==109 else slip_accent(self.last_tile-100))
            self.setProperty("MontyScore","true" if headers==("Category","V6","V7") else "false")
            self.setProperty("MontyResults","true" if headers==("Meeting","Selection","Result") else "false")
            self.setProperty("MontyResultsSummary","true" if headers==("","Official totals","") else "false")
            self.getControl(120).setLabel(title)
            self.getControl(140).setLabel(subtitle)
            for j,value in enumerate(headers):
                self.getControl(141+j).setLabel(value)
            for i in range(5):
                row=rows[i] if i<len(rows) else ("","","","")
                for j,value in enumerate(row[:4]):
                    self.getControl(150+i*4+j).setLabel(value)
                self.getControl(180+i).setLabel(row[4] if len(row)>4 else "")
                if headers==("Meeting","Selection","Result"):
                    for j,value in enumerate(row[:4]):
                        self.getControl(300+i*4+j).setLabel(("Paid "+value) if j==3 and value and value!="Related selection" else value)
                if headers==("","Official totals",""):
                    self.getControl(320+i*2).setLabel(row[1])
                    self.getControl(321+i*2).setLabel(row[3])
            identities=[]
            for i in range(5):
                row=rows[i] if i<len(rows) else ("","","","")
                meet=re.fullmatch(r"(.+) R(\d+)",row[0])
                horse=re.match(r"(?:[↑→↓]\s+)?(?:\+\s+)?(\d+)\. (.+?)(?: \$[0-9].*)?$",row[1])
                identities.append((meet[1],meet[2],[{"number":horse[1],"horse":horse[2]}]) if meet and horse else ("","",[]))
                self.setProperty("MontyResultColor"+str(i), self.getProperty("AppearanceFF287A44" if row[2].startswith("WON") else "AppearanceFF484848") if getattr(self,"custom_appearance",False) else ("FF26723D" if row[2].startswith("WON") else "FF343434"))
            self.set_silks(identities,getattr(self,"page_archive",self.archive))
            self.setProperty("MontyPageCount",str(len(self.pages)))
            self.getControl(128).setLabel("Page {} of {}".format(self.page+1,len(self.pages)))
            self.change_view("result",122)

        def watch_next(self):
            r=None
            last=0
            displayed=None
            while not self.stop_poll.is_set():
                try:
                    if self.archive and (time.monotonic()-last>=60 or not last or (time.monotonic()-last>=10 and r and _utc(r.get("scheduled_start"))<=dt.datetime.now(dt.timezone.utc))):
                        last=time.monotonic()
                        r=next_race(Archive(self.archive._token))
                    if self.archive and self.mode == "menu":
                        label=next_race_label(r)
                        if label != displayed:
                            self.getControl(139).setLabel(label)
                            displayed=label
                except Exception:
                    pass
                self.stop_poll.wait(5)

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
            from appearance import PREFIX
            self.custom_appearance=xbmc.getCondVisibility("Skin.HasSetting("+PREFIX+"Custom)")
            self.setProperty("AppearanceCustom","true" if self.custom_appearance else "false")
            self.setProperty("AppearanceOriginalTileTint","00FFFFFF" if self.custom_appearance else "FFFFFFFF")
            for role in ("Gold","Rule","Focus","Surface"):
                self.setProperty("AppearanceRole"+role,xbmc.getInfoLabel("Skin.String("+PREFIX+role+")") if self.custom_appearance else "FFFFFFFF")
            roles = {'FF101010': 'Ink', 'FF202020': 'Ink', 'FF383838': 'Muted', 'FF414141': 'Muted', 'FF484848': 'Muted', 'FF494949': 'Muted', 'FF4B4B4B': 'Muted', 'FF505050': 'Muted', 'FF545454': 'Muted', 'FF800020': 'Maroon', 'FF205CB6': 'Blue', 'FF287A44': 'Green', 'FF383B40': 'Charcoal', 'FFA8862C': 'Gold', 'FFB6B6B6': 'Rule', 'FF6B6B6B': 'Rule', 'FFD9D9D9': 'Rule', 'FFE8E8E8': 'Background', 'FFEDEDED': 'Surface', 'FFF7F7F7': 'Row'}
            for original,role in roles.items():
                value=xbmc.getInfoLabel("Skin.String("+PREFIX+role+")") if self.custom_appearance else ""
                self.setProperty("Appearance"+original,value or original)
            for prop,role,fallback in (("AppearanceCard","Tile","monty-card.png"),("AppearanceCardFocus","FocusTile","monty-card-focus.png")):
                value=xbmc.getInfoLabel("Skin.String("+PREFIX+role+")") if self.custom_appearance else ""
                self.setProperty(prop,value or fallback)
            if not self.initialized:
                self.initialized = True
                self.change_view("menu", 100)
                import xbmcvfs
                profile=Path(xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile")))
                cached=load_pairing(profile/"monty-pairing.json")
                if cached and time.time()<cached["expires"]-120:
                    self.archive=Archive(cached["access"])
                    self.paired=True
                self.stop_poll=threading.Event()
                self.ticker=threading.Thread(target=self.watch_next,daemon=True)
                self.ticker.start()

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

        def show_single_race(self, after=None, focus=129):
            if self.archive.day != day_now():
                self.archive.day = day_now()
            race=next_race(self.archive, after=after)
            if not race:
                raise Unavailable("No upcoming race in today's published Monty index")
            identities={}
            title, subtitle, cards = single_race_slip(self.archive, race, identities=identities)
            self.set_silks([(race["meeting"],race["race"],identities.get(i,[])) for i in range(4)],self.archive)
            self.getControl(120).setLabel(title)
            self.clearProperty("MontySheet")
            self.setProperty("MontySingle", "true")
            self.setProperty("MontyAccent",slip_accent(3))
            self.getControl(130).setLabel(subtitle)
            for i, (value, note) in enumerate(cards):
                self.getControl(131 + i * 2).setLabel(value)
                self.getControl(132 + i * 2).setLabel(note)
            self.current_race = race
            self.change_view("result", focus)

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
            if control in (125,126):
                self.show_page(self.page+(-1 if control==125 else 1))
                return
            if control in (122,129):
                self.change_view("menu", self.last_tile)
                return
            if control == 127:
                if self.mode == "result" and self.last_tile == 103 and self.archive:
                    try:
                        self.show_single_race(after=self.current_race, focus=127)
                    except Unavailable as exc:
                        dialog.ok("Monty Racing", str(exc))
                    except Exception:
                        dialog.ok("Monty Racing", "Could not display the next published race. No substitute generated.")
                return
            if not 100 <= control < 110:
                return
            self.last_tile = control
            try:
                import xbmcvfs
                profile = Path(xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile")))
                if not self.archive or self.paired:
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
                if key == 0:
                    progress=xbmcgui.DialogProgress()
                    progress.create("Monty Racing", "Refreshing today’s published slips…")
                    try:
                        _,board_verified=verified_refresh(self.archive)
                    finally:
                        progress.close()
                    if board_verified:
                        dialog.ok("RMA confirmed", "Published RMA board verified. Make your selections. Each category loads the latest published slip. No new capture was requested.")
                    else:
                        dialog.ok("RMA published", "Today's assessment index is available; its verified board is not published yet. Open individual categories to see available slips. No new capture was requested.")
                    self.change_view("menu",100)
                    return
                if key == 3:
                    self.show_single_race()
                    return
                self.page_archive=self.archive
                if key == 9:
                    yesterday = (dt.date.fromisoformat(self.archive.day) - dt.timedelta(days=1)).isoformat()
                    selected = dialog.select("Published scorecard", ["Today — " + self.archive.day,
                                              "Previous day — " + yesterday, "Cumulative model performance",
                                              "Previous day — Place Only", "Previous day — Adelaide Theory",
                                              "Today — Place Only", "Today — Adelaide Theory"])
                    if selected < 0:
                        return
                    self.score_accent={3:"blue",4:"green",5:"blue",6:"green"}.get(selected,"maroon")
                    if selected==2:
                        subtitle,pages=scorecard_pages(self.archive,"lifetime")
                        self.pages=[("Scorecard · "+title,"Cumulative | "+subtitle,rows,("Category","V6","V7")) for title,rows in pages]
                    else:
                        self.page_archive=self.archive if selected in (0,5,6) else Archive(self.archive._token,yesterday)
                        self.pages=result_ticket_pages(self.page_archive,{3:"-place",4:"-at",5:"-place",6:"-at"}.get(selected,""))
                    self.show_page(0)
                    return
                title,subtitle,rows=slip_rows(self.archive,key)
                self.pages=[(title,subtitle,rows[i:i+5],("Meeting","Selection","Place" if key==2 else "Odds" if key!=7 else "Legs"))
                            for i in range(0,len(rows),5)] or [(title,"No published selections today",[],("Meeting","Selection","Place" if key==2 else "Legs" if key==7 else "Odds"))]
                self.setProperty("MontyAccent",slip_accent(key))
                self.show_page(0)
            except Unavailable as exc:
                dialog.ok("Monty Racing", str(exc))
            except Exception:
                # Do not expose raw responses, request headers, or credentials.
                dialog.ok("Monty Racing", "Could not display the published result. No substitute generated.")
    window = Dashboard("MontyDashboard.xml", xbmcaddon.Addon().getAddonInfo("path"), "default", "1080i")
    window.doModal()
    if window.stop_poll:
        window.stop_poll.set()
    if window.ticker:
        window.ticker.join(timeout=16)
    window.archive = None
    del window
