"""Personal-use, read-only ticker; deliberately independent of Monty."""
import datetime as dt
import email.utils
import json
import math
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

NEWS = "https://www.sbs.com.au/news/topic/australia/feed"
SPORT = "https://www.theguardian.com/au/sport/rss"
WEATHER = ("https://api.open-meteo.com/v1/forecast?latitude=-23.13&longitude=150.74"
           "&current=temperature_2m,weather_code&daily=temperature_2m_max,temperature_2m_min"
           "&timezone=Australia%2FBrisbane&forecast_days=1")
MAX_BYTES = 512 * 1024
REFRESH = 600
MAX_AGE = 48 * 3600


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "BlinkieKodi/PersonalRSS"})
    with urllib.request.urlopen(req, timeout=5) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Feed too large")
    return data


def clean(value):
    # Avoid Kodi markup and control characters in remote labels.
    return re.sub(r"\s+", " ", re.sub(r"[\[\]\x00-\x1f]", " ", str(value))).strip()[:180]


def stamp(value):
    try:
        d = email.utils.parsedate_to_datetime(value)
    except (ValueError, TypeError):
        d = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("No timezone")
    return d.timestamp()


def headlines(data, now):
    if re.search(br"<!\s*(DOCTYPE|ENTITY)", data, re.I):
        raise ValueError("Unsafe RSS")
    root = ET.fromstring(data)
    out = []
    for node in root.findall(".//item") + root.findall(".//{*}entry"):
        title = clean(node.findtext("{*}title", ""))
        published = (node.findtext("{*}pubDate") or node.findtext("{*}published")
                     or node.findtext("{*}updated"))
        try:
            age = now - stamp(published or "")
        except (ValueError, TypeError, OverflowError):
            continue
        if -300 <= age <= MAX_AGE and title and title not in out:
            out.append(title)
        if len(out) == 3:
            break
    return out


def weather(data, now):
    payload = json.loads(data)
    cur, daily = payload["current"], payload["daily"]
    # Brisbane is UTC+10 year-round; Open-Meteo returns local ISO times.
    local = dt.timezone(dt.timedelta(hours=10))
    observed = dt.datetime.fromisoformat(cur["time"]).replace(tzinfo=local)
    age = now - observed.timestamp()
    if not -1800 <= age <= 7200:
        raise ValueError("Weather is stale")
    vals = [float(cur["temperature_2m"]), float(daily["temperature_2m_min"][0]),
            float(daily["temperature_2m_max"][0])]
    if not all(math.isfinite(v) and -50 <= v <= 65 for v in vals):
        raise ValueError("Invalid weather")
    if daily["time"][0] != observed.date().isoformat() or vals[1] > vals[2]:
        raise ValueError("Invalid forecast day")
    code = int(cur["weather_code"])
    condition = ("Clear" if code == 0 else "Cloudy" if code in (1, 2, 3)
                 else "Fog" if code in (45, 48) else "Rain" if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82)
                 else "Thunderstorms" if code in (95, 96, 99) else "Mixed conditions")
    return "Yeppoon {:.0f}°C · {} · Today {:.0f}–{:.0f}°C · open-meteo.com".format(vals[0], condition, vals[1], vals[2])


def collect(stop, get=fetch, now=None):
    """Fetch separately so one provider failing never suppresses the others."""
    now = time.time() if now is None else now
    result = []
    for tag, url, parser, source in (
        ("NEWS", NEWS, headlines, "SBS News"),
        ("WEATHER", WEATHER, weather, ""),
        ("SPORT", SPORT, headlines, "Guardian Australia"),
    ):
        if stop.is_set():
            return ""
        try:
            items = parser(get(url), now)
            if isinstance(items, str):
                items = [items]
        except Exception:
            items = []
        if items:
            for item in items:
                result.append(tag + "  ·  " + item + ("  (" + source + ")" if source else ""))
        else:
            result.append(tag + "  ·  Feed temporarily unavailable")
    return "      |      ".join(result)


def run(stop, publish, get=fetch, interval=REFRESH):
    """Worker lifetime is owned by the dashboard; never touches Monty credentials."""
    previous = None
    while not stop.is_set():
        value = collect(stop, get)
        if stop.is_set():
            return
        if value != previous:
            publish(value)
            previous = value
        stop.wait(interval)
