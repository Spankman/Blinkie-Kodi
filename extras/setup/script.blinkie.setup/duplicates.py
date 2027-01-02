"""Local duplicate review and explicit, bounded Kodi playback checks."""
import collections
import datetime as dt
import gzip
import hashlib
import re
import sqlite3
from urllib.parse import unquote, urlsplit
import time
import unicodedata
import xml.etree.ElementTree as ET
from contextlib import closing
from functools import lru_cache
from pathlib import Path

# Only the source's own exact provider label may be dropped. All other
# playlist/Kodi groups preserve the existing coverage requirement.
PROVIDER_GROUPS = {
    "slyguy.plex.live": "plex live",
    "slyguy.samsung.tv.plus": "samsung tv plus",
    "plugin.program.blinkie.countrygroups": "samsung tv plus",
}
PROVIDERS = set(PROVIDER_GROUPS)
MAX_BATCH = 50
MAX_PLAYBACK_TESTS = 50
CLEANUP_TESTS = 100
CLEANUP_COOLDOWN = 86400
FAILURE_EVIDENCE_AGE = 7 * 86400
FIRST_FAILURE_STATES = frozenset(("failed", "timeout", "audio", "signal"))
QUIET_TICKS = 2
PLAYBACK_SECONDS = 10
RETRY_SECONDS = 15
SUSTAIN_SECONDS = 3
RETEST_COOLDOWN = 15 * 60
MAX_EPG_BYTES = 768 * 1024 * 1024  # decompressed bytes; streamed, not loaded into RAM
MAX_SCAN_SECONDS = 240
MAX_SCHEDULE_ITEMS = 300_000
GUIDE_CACHE_SECONDS = 600
TITLE = "Blinkie Duplicate Channels"


def normalized(value):
    # Preserve punctuation and numbers (e.g. +1 and HD remain distinct).
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


QUALITY_LABELS = {"hd": 0, "720p": 0, "fhd": 1, "full hd": 1, "1080p": 1,
                  "sd": 2, "480p": 2, "576p": 2}
_QUALITY = "|".join(sorted(QUALITY_LABELS, key=len, reverse=True))


def name_quality(value):
    """Strip only explicit trailing quality labels; never regions or timeshifts."""
    name = normalized(value)
    match = re.fullmatch(r"(.+?)(?:\s+|\s*[-–:]\s*)(" + _QUALITY + r")", name)
    if not match:
        match = re.fullmatch(r"(.+?)\s*\((" + _QUALITY + r")\)", name)
    if not match:
        match = re.fullmatch(r"(.+?)\s*\[(" + _QUALITY + r")\]", name)
    return (match[1].strip(), QUALITY_LABELS[match[2]]) if match else (name, 3)


def duplicate_key(value):
    return name_quality(value)[0]


def sky_racing_number(value):
    """Conservatively identify Sky Racing 1/2, including regional/quality labels."""
    if not isinstance(value, str):
        return None
    matches = set(re.findall(r"(?<![a-z0-9])sky[\W_]*(?:racing|channel)[\W_]*0?([12])(?!\d)", normalized(value)))
    return int(next(iter(matches))) if len(matches) == 1 else None


def protected_racing(value):
    """Ambiguous Sky Racing labels also fail open: never automatically hide them."""
    return isinstance(value, str) and bool(re.search(
        r"(?<![a-z0-9])sky[\W_]*racing[\W_]*0?[12](?!\d)", normalized(value)))


def quality(row):
    return name_quality(row["name"])[1]


def test_rank(row):
    return (quality(row), rank(row))


@lru_cache(maxsize=32768)
def timestamp(value):
    # Many thousands of programmes share the same start/stop times. A bounded
    # cache avoids repeatedly invoking Python's relatively expensive strptime.
    if not re.fullmatch(r"\d{14} [+-]\d{4}", value or ""):
        raise ValueError("Missing timezone or incomplete XMLTV time")
    return int(dt.datetime.strptime(value, "%Y%m%d%H%M%S %z").timestamp())


def guide_stamp(path):
    stat = path.stat()
    return (str(path.resolve()), stat.st_dev, stat.st_ino, stat.st_size,
            stat.st_mtime_ns, stat.st_ctime_ns)


class BoundedReader:
    def __init__(self, stream, check):
        self.stream, self.check, self.total = stream, check, 0

    def read(self, size):
        block = self.stream.read(size)
        self.total += len(block)
        if self.total > MAX_EPG_BYTES:
            raise RuntimeError("Guide exceeds the safe scan size; no channels changed.")
        self.check(self.total)
        return block


def scan_schedules(path, ids, now, end_window, cancelled, progress):
    """Stream the XML; retain only candidate programme tuples in a bounded window."""
    deadline = time.monotonic() + MAX_SCAN_SECONDS
    results = collections.defaultdict(set)
    invalid = set()
    items_count = 0
    next_poll = 0
    next_report = 0
    source_size = max(1, path.stat().st_size)
    with path.open("rb") as raw:
        stream = gzip.GzipFile(fileobj=raw) if path.suffix == ".gz" else raw
        def check(total, force=False):
            nonlocal next_poll, next_report
            current = time.monotonic()
            if current > deadline:
                raise RuntimeError("Guide scan timed out after {} seconds; no channels changed.".format(MAX_SCAN_SECONDS))
            # Kodi dialog calls are expensive on Android. Check on a short
            # interval, not on every 16 KiB XML parser read.
            if force or current >= next_poll:
                next_poll = current + 0.25
                if cancelled():
                    raise RuntimeError("Guide scan cancelled; no channels changed.")
            if force or current >= next_report:
                next_report = current + 1
                progress(min(99, int(raw.tell() * 100 / source_size)),
                         "Reading guide: {} MiB processed. No streams opened.".format(total // (1024*1024)))
        reader = BoundedReader(stream, check)
        try:
            check(0, force=True)
            root = None
            depth = 0
            for event, elem in ET.iterparse(reader, events=("start", "end")):
                if event == "start":
                    depth += 1
                    if root is None:
                        root = elem
                        if elem.tag != "tv":
                            raise ValueError("Not an XMLTV guide")
                    continue
                if depth == 2:
                    if elem.tag == "programme" and elem.get("channel") in ids:
                        cid = elem.get("channel")
                        if cid not in invalid:
                            try:
                                start, end = timestamp(elem.get("start")), timestamp(elem.get("stop"))
                                title = normalized(elem.findtext("title") or "")
                                if end <= start or not title:
                                    raise ValueError("Incomplete programme")
                                if start >= now and end <= end_window:
                                    subtitle = normalized(elem.findtext("sub-title") or "")
                                    episode = normalized(elem.findtext("episode-num") or "")
                                    item = (start, end, title, subtitle, episode)
                                    if item not in results[cid]:
                                        items_count += 1
                                        if items_count > MAX_SCHEDULE_ITEMS:
                                            raise RuntimeError("Too many candidate programme entries; no channels changed.")
                                        results[cid].add(item)
                            except ValueError:
                                invalid.add(cid)
                                items_count -= len(results.pop(cid, ()))
                    root.remove(elem)
                    elem.clear()
                depth -= 1
            check(reader.total, force=True)
        finally:
            if stream is not raw:
                stream.close()
    return results, invalid


def valid_schedules(results, invalid, ids, now):
    # Preserve the same exact 24-hour schedule evidence rules on fresh and
    # cached scans, including all invalid-entry and continuity checks.
    valid = {}
    for cid, items in results.items():
        if cid not in ids or cid in invalid:
            continue
        seq = tuple(sorted(x for x in items if x[0] >= now and x[1] <= now + 86400))
        if (len(seq) >= 4 and len({x[2:5] for x in seq}) >= 3
                and seq[-1][1] - seq[0][0] >= 3 * 3600
                and all(a[1] == b[0] for a, b in zip(seq, seq[1:]))):
            valid[cid] = seq
    return valid


class GuideCache:
    """One in-memory scan, reusable for a short window on the exact same file."""
    def __init__(self):
        self.entry = None

    def scan(self, path, ids, now, cancelled, progress):
        stamp = guide_stamp(path)
        ids = frozenset(ids)
        if cancelled():
            raise RuntimeError("Guide scan cancelled; no channels changed.")
        if self.entry is not None:
            old_stamp, old_ids, start, created, results, invalid = self.entry
            if (stamp == old_stamp and ids <= old_ids
                    and 0 <= now - start <= GUIDE_CACHE_SECONDS
                    and 0 <= time.monotonic() - created <= GUIDE_CACHE_SECONDS):
                progress(99, "Reusing current guide; checking matching schedules.")
                valid = valid_schedules(results, invalid, ids, now)
                if guide_stamp(path) != stamp:
                    self.entry = None
                    raise RuntimeError("Guide changed during scan. Please retry.")
                if cancelled():
                    raise RuntimeError("Guide scan cancelled; no channels changed.")
                return valid
        self.entry = None
        created = time.monotonic()
        results, invalid = scan_schedules(path, ids, now, now + 86400 + GUIDE_CACHE_SECONDS,
                                          cancelled, progress)
        if guide_stamp(path) != stamp:
            raise RuntimeError("Guide changed during scan. Please retry.")
        valid = valid_schedules(results, invalid, ids, now)
        if guide_stamp(path) != stamp:
            raise RuntimeError("Guide changed during scan. Please retry.")
        if cancelled():
            raise RuntimeError("Guide scan cancelled; no channels changed.")
        self.entry = (stamp, ids, now, created, results, invalid)
        return valid


_GUIDE_CACHE = GuideCache()


def schedules(path, ids, now, cancelled=lambda: False, progress=lambda pct, msg: None, cache=None):
    """Validate matching schedules, optionally reusing a bounded local cache."""
    return (cache if cache is not None else GuideCache()).scan(path, ids, now, cancelled, progress)


def read_rows(health, profile):
    """Read exact identities, EPG and groups using verified Merge schema."""
    health.merge_idle()
    rows = {r["slug"]: r for r in health.merge_rows()}
    with closing(sqlite3.connect((profile / "data.db").resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        conn.execute("PRAGMA query_only=ON")
        data = conn.execute("""SELECT c.slug,c.epg_id,c.groups,c.custom,c.is_live,c.url,
            p.path,p.source_type,o.fields,o.attribs,o.properties,o.headers
            FROM channel c JOIN playlist p ON c.playlist_id=p.id
            LEFT JOIN "override" o ON o.slug=c.slug
            WHERE c.radio=0 AND p.enabled=1""")
        import json
        result = []
        for slug, epg, groups, custom, live, url, provider, kind, fields, attrs, props, headers in data:
            row = rows.get(slug)
            if not row or not row["visible"] or kind != 2 or provider not in PROVIDERS or custom or not live:
                continue
            override = json.loads(fields or "{}")
            groups = override.get("groups", json.loads(groups or "[]"))
            if not isinstance(groups, list) or not all(isinstance(g, str) for g in groups):
                raise ValueError("Unexpected playlist groups")
            row.update(epg=override.get("epg_id", epg), groups=frozenset(groups),
                       provider=provider, stream_key=stream_key(row["name"], url) if isinstance(url, str) and urlsplit(url).scheme == "plugin" else None, customized=bool(override or any(json.loads(x or "{}") for x in (attrs, props, headers))))
            result.append(row)
    health.merge_idle()
    return result


def stream_key(name, url):
    # Only a digest is retained; never log or display provider URLs.
    return hashlib.sha256((name.strip() + "\0" + url.strip()).encode("utf-8")).digest()


def iplayer_ids(name, url):
    """IPTV Simple Omega Channels::GenerateChannelId, 32 bit hash * 33.
    Account for platform char signedness; reject ambiguous matches below.
    """
    data = (name.strip() + url.strip()).encode("utf-8")
    values = set()
    for signed in (False, True):
        value = 0
        for b in data:
            if signed and b >= 128:
                b -= 256
            value = (value * 33 + b) & 0xffffffff
        if value != 0x80000000:
            values.add(abs(value - 0x100000000 if value >= 0x80000000 else value))
    return values


def m3u_name(line):
    # IPTV Simple uses the comma separating the quoted attributes and name.
    quoted = False
    for i, c in enumerate(line):
        if c == '"':
            quoted = not quoted
        elif c == "," and not quoted:
            return line[i+1:].strip()
    raise ValueError("Invalid merged playlist entry")


def playlist_identities(path):
    """Scan final local M3U, not the database channel number. Fail closed."""
    if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise RuntimeError("Local playlist unavailable or too large. Run IPTV Merge first.")
    index = collections.defaultdict(list)
    collisions = collections.Counter()
    with path.open("r", encoding="utf-8-sig") as file:
        if not file.readline().startswith("#EXTM3U"):
            raise ValueError("Invalid merged playlist")
        name = None
        for raw in file:
            line = raw.strip()
            if line.startswith("#EXTINF:"):
                if name is not None:
                    raise ValueError("Incomplete merged playlist item")
                name = m3u_name(line)
            elif line and not line.startswith("#") and name is not None:
                ids = iplayer_ids(name, line)
                index[stream_key(name, line)].append(ids)
                collisions.update(ids)
                name = None
        if name is not None:
            raise ValueError("Incomplete merged playlist item")
    return index, collisions


class ClientIdentityUnavailable(RuntimeError):
    """Review is still safe, but exclusions require exact client provenance."""


def simple_client(health, profile):
    addon = health.xbmcaddon.Addon("pvr.iptvsimple")
    if not re.fullmatch(r"21\.\d+\.\d+(?:[-+~].*)?", addon.getAddonInfo("version")):
        raise ClientIdentityUnavailable("Stable identity lookup supports IPTV Simple Omega (21.x) only.")
    # Kodi 21.2 PVR.GetClients returns addonid, clientid and instanceid.
    clients = health.rpc("PVR.GetClients")["clients"]
    simple = [c for c in clients if c.get("addonid") == "pvr.iptvsimple"]
    if not simple:
        raise ClientIdentityUnavailable("Kodi reports no IPTV Simple clients.")
    folder = Path(health.xbmcvfs.translatePath(addon.getAddonInfo("profile")))
    expected = (profile / "playlist.m3u8").resolve()
    http = health.slyguy_setting("http_url", "")
    matches = []
    for client in simple:
        iid, cid = client.get("instanceid"), client.get("clientid")
        if type(iid) is not int or iid < 1 or type(cid) is not int or cid < 1:
            raise ClientIdentityUnavailable("Kodi did not provide a valid IPTV Simple instance identity.")
        path = folder / "instance-settings-{}.xml".format(iid)
        try:
            if path.stat().st_size > 1024 * 1024:
                raise ValueError("Oversized instance settings")
            root = ET.parse(path).getroot()
            settings = {}
            for elem in root.findall("setting"):
                key = elem.get("id")
                if key in settings:
                    raise ValueError("Duplicate instance setting")
                settings[key] = elem.text or ""
        except (OSError, ValueError, ET.ParseError):
            raise ClientIdentityUnavailable("Cannot read all IPTV Simple instance settings safely.")
        kind = settings.get("m3uPathType", "1")
        if kind == "0":
            source = settings.get("m3uPath", "")
            if source and (source.startswith("special://") or source.startswith("/")):
                actual=Path(health.xbmcvfs.translatePath(source)).resolve()
                if actual == expected:
                    matches.append(cid)
                else:
                    # Explicitly prepared local overlay uses the same instance
                    # and stream identities. Original merge remains authoritative.
                    try:
                        import lineup
                        store=health.Store()
                        if actual==lineup.state_path(store).resolve() and lineup.config(store)["prepared"]:
                            matches.append(cid)
                    except Exception:
                        pass
        elif kind == "1" and http:
            url = urlsplit(http)
            if (url.scheme == "http" and url.hostname == "127.0.0.1"
                    and not url.username and not url.password
                    and url.path == "/" and not url.query and not url.fragment
                    and settings.get("m3uUrl") == http + "playlist.m3u8"):
                matches.append(cid)
    if len(matches) != 1:
        raise ClientIdentityUnavailable("Found {} IPTV Simple instance(s), {} matching the IPTV Merge playlist.".format(len(simple), len(matches)))
    return matches[0]


def match_channels(rows, channels, health, records, now, index, collisions, client):
    """Require exact playlist row + unique computed PVR identity + exact name."""
    by_pvr = collections.defaultdict(list)
    by_row = collections.Counter(r.get("stream_key") for r in rows)
    for c in channels:
        if c.get("clientid") == client:
            by_pvr[c["uniqueid"]].append(c)
    for r in rows:
        key = r.get("stream_key")
        entries = index.get(key, [])
        matches = []
        if key and len(entries) == 1 and by_row[key] == 1:
            for uid in entries[0]:
                if collisions[uid] == 1 and len(by_pvr[uid]) == 1:
                    c = by_pvr[uid][0]
                    if c["channel"] == r["name"].strip():
                        matches.append(c)
        if len(matches) == 1:
            r["channel"] = matches[0]
            r["health"] = health.status(records.get(health.identity(matches[0])), now)
        else:
            r["channel"], r["health"] = None, "unmapped"


def clusters(rows, guide):
    names = collections.defaultdict(list)
    for row in rows:
        names[duplicate_key(row["name"])].append(row)
    duplicates = {name: group for name, group in names.items() if len(group) > 1}
    verified = []
    for group in duplicates.values():
        by_schedule = collections.defaultdict(list)
        for row in group:
            signature = guide.get(row["epg"])
            if signature:
                by_schedule[signature].append(row)
        verified.extend(g for g in by_schedule.values() if len(g) > 1)
    return duplicates, verified


def australia(row):
    return any(normalized(g) in {"australia", "au", "australian tv"} for g in row["groups"])


def rank(row):
    return ({"confirmed": 0, "played": 1, "untested": 2, "recheck": 3,
             "unavailable": 4}.get(row["health"], 5), not australia(row), row["slug"])


def keeper_reason(row, memberships):
    if row["channel"] is None:
        return "Keeper identity is not mapped"
    if row["channel"]["channelid"] not in memberships:
        return "Keeper Kodi groups are unknown"
    if row["health"] not in ("confirmed", "played"):
        return "Keeper needs fresh working playback (" + row["health"] + ")"
    return None


def provider_group(row, label):
    """Recognise the row's own known provider label, not arbitrary group names."""
    expected = PROVIDER_GROUPS.get(row.get("provider"))
    return bool(expected and isinstance(label, str) and normalized(label) == expected)


def backup_reason(keeper, row, memberships, protected, group_names=None):
    if row is keeper:
        return "Keep this copy"
    if protected_racing(row.get("name")) or protected_racing(keeper.get("name")):
        return "Sky Racing source protected"
    if row["channel"] is None:
        return "Channel identity is not mapped"
    if row["customized"]:
        return "Customised channel is protected"
    cid = row["channel"]["channelid"]
    if cid in protected:
        return "Favourite is protected"
    if cid not in memberships:
        return "Kodi groups are unknown"
    reason = keeper_reason(keeper, memberships)
    if reason:
        return reason
    if quality(row) < quality(keeper):
        return "Preferred quality label is protected"
    kid = keeper["channel"]["channelid"]
    if cid == kid:
        return "Same Kodi identity - unsafe to hide"
    missing = row["groups"] - keeper["groups"]
    # Provider browsing may lose this duplicate, but country, genre, custom
    # and unrecognised groups must still be covered by the working copy.
    missing = {g for g in missing if not provider_group(row, g)}
    if missing:
        return "Keeper lacks playlist groups: " + ", ".join(sorted(missing))
    names = group_names or {}
    missing_kodi = memberships[cid] - memberships[kid]
    # Only exempt a named Kodi group when the same provider label is present
    # in the backing playlist. Unknown or Kodi-only groups stay protected.
    has_provider_label = any(provider_group(row, g) for g in row["groups"])
    missing_kodi = {gid for gid in missing_kodi
                    if not (has_provider_label and provider_group(row, names.get(gid)))}
    if missing_kodi:
        return "Keeper lacks Kodi groups: " + ", ".join(names.get(x, str(x)) for x in sorted(missing_kodi))
    return None


def keeper_pairs(group, keeper, memberships, protected, group_names=None):
    return [(keeper, row) for row in sorted(group, key=rank)
            if backup_reason(keeper, row, memberships, protected, group_names) is None]


def best_keeper(group, memberships, protected, group_names=None):
    # Prefer the highest-priority working label that has safe exclusions.
    # Preserve coverage and existing ranking within that quality tier.
    return min(group, key=lambda r: (
        not bool(keeper_pairs(group, r, memberships, protected, group_names)), quality(r),
        -len(keeper_pairs(group, r, memberships, protected, group_names)), rank(r)))


def plan(verified, memberships, protected, group_names=None):
    """Only hide redundant copies when a fresh working keeper covers non-provider groups."""
    return [pair for group in verified
            for pair in keeper_pairs(group, best_keeper(group, memberships, protected, group_names),
                                     memberships, protected, group_names)]


def mapped_ids(verified):
    return {r["channel"]["channelid"] for group in verified for r in group if r["channel"]}


def source_label(row):
    return "{} · {} · #{} · {} · {}".format(
        row["name"], row["source"], (row["channel"].get("channelnumber") if row["channel"] else row["number"]) or "?",
        row["health"], ", ".join(sorted(row["groups"])) or "No playlist group")


def explain_group(d, group, keeper, membership, protected, group_names=None):
    labels = []
    for row in sorted(group, key=rank):
        reason = ((keeper_reason(row, membership) or "Selected keeper") if row is keeper
                  else (backup_reason(keeper, row, membership, protected, group_names) or "Eligible backup"))
        labels.append(reason + " | " + source_label(row))
    previous = 0
    while True:
        selected = d.select("Why copies are kept / eligible", labels, preselect=previous)
        if selected < 0:
            return
        previous = selected
        d.ok(TITLE, labels[selected])


def test_candidates(verified, limit=MAX_PLAYBACK_TESTS):
    seen = set()
    result = []
    for group in verified:
        for row in sorted(group, key=test_rank):
            c = row["channel"]
            if c and row["health"] not in ("confirmed", "played") and c["channelid"] not in seen:
                seen.add(c["channelid"])
                result.append(row)
    return result[:limit] if limit is not None else result


def active_test_player(health, channel):
    """Return exact active test player; never stop unrelated playback."""
    active = health.rpc("Player.GetActivePlayers")
    if not active:
        return None
    ids = []
    for player in active:
        if player.get("type") not in ("video", "audio"):
            raise RuntimeError("Other playback detected; test stopped.")
        pid = player["playerid"]
        item = health.rpc("Player.GetItem", {"playerid": pid})["item"]
        if item.get("type") != "channel" or item.get("id") != channel["channelid"]:
            raise RuntimeError("Different playback detected; test stopped.")
        ids.append((player["type"], pid))
    health.checked_channel(channel)
    # Kodi may report an audio alias for an audio-only TV feed.
    return next((pid for kind, pid in ids if kind == "video"), ids[0][1])


def stream_signal(health, probe, pid):
    """Media evidence independent of live timeshift clock, not just Player.Open."""
    if (health.xbmc.getCondVisibility("Player.Caching")
            or health.xbmc.getCondVisibility("Player.Paused")
            or not probe.isPlaying()):
        return None
    props = health.rpc("Player.GetProperties", {"playerid": pid,
                       "properties": ["currentvideostream", "currentaudiostream"]})
    video = props.get("currentvideostream") or {}
    audio = props.get("currentaudiostream") or {}
    if (probe.isPlayingVideo() and type(video.get("index")) is int
            and video["index"] >= 0 and (video.get("width") or 0) > 0
            and (video.get("height") or 0) > 0 and video.get("codec")):
        return "played"
    if (type(audio.get("index")) is int and audio["index"] >= 0 and audio.get("codec")
            and (audio.get("channels") or 0) > 0):
        return "audio"
    if probe.av_started:
        return "signal"
    return None


def check_playback(health, store, channel, progress, monitor, cancelled, seconds=PLAYBACK_SECONDS):
    """Return (outcome, safe_to_continue); valid video is required for a keeper."""
    health.merge_idle()
    if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
        raise RuntimeError("Stop playback before starting the test.")
    key = health.identity(health.checked_channel(channel))
    if not key:
        raise RuntimeError("Cannot verify test channel identity.")
    if cancelled():
        return "cancelled", False
    probe = health.new_playback_probe()
    state = "timeout"
    stopped = False
    stable = None
    started = None
    seen_active = False
    idle_ticks = 0
    terminated = False
    health.start_channel(channel)
    try:
        for tick in range(1, seconds + SUSTAIN_SECONDS + 1):
            if cancelled() or monitor.waitForAbort(1):
                state = "cancelled"
                break
            progress(tick)
            pid = active_test_player(health, channel)
            # Kodi Player callbacks are global and may arrive from the previous
            # tune. Never let such a callback interrupt the current active item.
            if pid is not None:
                seen_active = True
                idle_ticks = 0
                probe.terminal = None
            elif seen_active and not probe.isPlaying():
                idle_ticks += 1
                # A transient stop during tuning is not a terminal outcome.
                # Allow the full loading window for the same channel to recover.
                if tick >= seconds and idle_ticks >= 2 and probe.terminal in ("failed", "stopped", "ended"):
                    state = "failed" if probe.terminal == "failed" else "interrupted"
                    terminated = True
                    break
            else:
                idle_ticks = 0
            signal = stream_signal(health, probe, pid) if pid is not None else None
            if signal != stable:
                stable, started = signal, tick if signal else None
            if (started is not None and tick - started >= SUSTAIN_SECONDS
                    and (signal == "played" or tick >= seconds)):
                state = stable
                break
            # A signal beginning during the loading window gets its full
            # three-second confirmation period, but never extend indefinitely.
            if tick >= seconds and started is None:
                break
    finally:
        pid = active_test_player(health, channel)
        if pid is not None:
            if health.rpc("Player.Stop", {"playerid": pid}) != "OK":
                raise RuntimeError("Could not stop test playback. Stop it before continuing.")
            stopped = True
    # A callback alone cannot establish that this tune has finished.
    safe = stopped or terminated
    if not safe and state == "timeout":
        state = "pending"
    if state == "played":
        store.save(key, "played", observed=True)
    # Cancellation while opening may leave an outstanding asynchronous tune.
    store.save_duplicate_attempt(key, "pending" if state == "cancelled" and not safe else state)
    if safe and state != "cancelled":
        quiet = 0
        for i in range(8):
            if not health.xbmc.Player().isPlaying() and not health.rpc("Player.GetActivePlayers"):
                quiet += 1
                if quiet >= QUIET_TICKS:
                    break
            else:
                quiet = 0
                # Never stop unrelated playback.
                active_test_player(health, channel)
            if i == 7 or cancelled() or monitor.waitForAbort(1):
                safe = False
                break
    return state, safe and state != "cancelled"


def recent_attempt(health, row, attempts, now, cooldown=RETEST_COOLDOWN):
    record = attempts.get(health.identity(row["channel"]))
    return record if record and 0 <= now - record[1] < cooldown else None


def automatic_candidates(health, verified, attempts, now, cooldown=RETEST_COOLDOWN):
    """Queue preferred copies until an already-working keeper is encountered."""
    queue, seen = [], set()
    skipped = 0
    for group_id, group in enumerate(verified):
        keeper = False
        for row in sorted(group, key=test_rank):
            channel = row["channel"]
            if not channel or channel["channelid"] in seen:
                continue
            seen.add(channel["channelid"])
            if row["health"] in ("confirmed", "played"):
                keeper = True
            elif keeper or recent_attempt(health, row, attempts, now, cooldown):
                skipped += 1
            else:
                queue.append((group_id, row))
    return queue, skipped


def auto_test(health, store, d, verified):
    candidates = test_candidates(verified, limit=None)
    if not candidates:
        d.ok(TITLE, "No mapped matching-schedule candidates need testing.")
        return
    if health.xbmc.Player().isPlaying():
        d.ok(TITLE, "Stop playback before testing duplicates.")
        return
    attempts = store.duplicate_attempts()
    now = time.time()
    if any(state == "pending" and 0 <= now - checked < RETRY_SECONDS
           for state, checked in attempts.values()):
        d.ok(TITLE, "A previous tune may still be pending. Wait 15 seconds and stop any remaining playback before retrying.")
        return
    automatic, skipped = automatic_candidates(health, verified, attempts, now)
    labels = []
    for row in candidates:
        prior = recent_attempt(health, row, attempts, now)
        labels.append(source_label(row) + (" | Recent test: " + prior[0] if prior else ""))
    choice = d.select("Choose playback tests",
                      ["Automatic batch (HD first, up to {})".format(MAX_PLAYBACK_TESTS)] + labels)
    if choice < 0:
        return
    queue = automatic if choice == 0 else [(0, candidates[choice-1])]
    skipped = skipped if choice == 0 else 0
    cap = min(len(queue), MAX_PLAYBACK_TESTS)
    seconds = PLAYBACK_SECONDS if choice == 0 else RETRY_SECONDS
    if not queue:
        d.ok(TITLE, "Working copies or recent tests already cover this batch. Select an individual channel to recheck.")
        return
    if not d.yesno(TITLE, "Test up to {} channels? HD first; stop testing a group once a copy works. "
                   "Up to {} seconds to load, then 3 seconds to confirm. No channels hidden.".format(cap, seconds)):
        return
    return run_queue(health, store, d, queue, skipped, cap, seconds)


def settle_pending(health, channel, progress, monitor):
    """Give a late native tune time to resolve; stop only the exact tested channel.

    A settled timeout is unusable TV playback evidence. Abort on other
    playback or an unresolved busy state instead of launching overlapping tunes.
    """
    quiet = 0
    late = False
    for _ in range(60):
        if progress.iscanceled() or monitor.abortRequested():
            return False
        pid = active_test_player(health, channel)
        if pid is not None:
            late = True
            if health.rpc("Player.Stop", {"playerid": pid}) != "OK":
                return False
            quiet = 0
        elif (health.xbmc.Player().isPlaying()
              or health.xbmc.getCondVisibility("Player.Caching | Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)")):
            quiet = 0
        else:
            quiet += 1
            if quiet >= 30:
                return "late" if late else True
        if monitor.waitForAbort(1):
            return False
    return False


def run_queue(health, store, d, queue, skipped, cap, seconds, observer=None, summary=True, unattended=False):
    """Sequential bounded batch. Persist each result before moving to the next."""
    progress = health.xbmcgui.DialogProgress()
    monitor = health.xbmc.Monitor()
    progress.create(TITLE, "Testing duplicate playback")
    results = collections.Counter()
    retries = 0
    completed_groups = set()
    halt = ""
    remaining = len(queue)
    try:
        for group_id, row in queue:
            if group_id in completed_groups:
                skipped += 1
                remaining -= 1
                continue
            if sum(results.values()) >= cap:
                # Still count later copies of a successful group as skipped.
                continue
            if progress.iscanceled() or monitor.abortRequested():
                halt = "Cancelled."
                break
            i = sum(results.values())
            remaining -= 1
            try:
                def report(tick):
                    progress.update(min(99, int(100 * (i + min(tick/(seconds+SUSTAIN_SECONDS), 1)) / cap)),
                                    "Testing {}/{}: {}".format(i+1, cap, row["name"]))
                try:
                    import smart
                    marker = smart.log_marker(health)
                except (ImportError, AttributeError):
                    smart, marker = None, None
                outcome, safe = check_playback(health, store, row["channel"], report,
                                               monitor, progress.iscanceled, seconds)
                if outcome == "interrupted" and safe and not progress.iscanceled() and not monitor.abortRequested():
                    retries += 1
                    if smart:
                        marker = smart.log_marker(health)
                    outcome, safe = check_playback(health, store, row["channel"], report,
                                                   monitor, progress.iscanceled, RETRY_SECONDS)
                if unattended and outcome == "pending" and not safe:
                    progress.update(min(99, int(100 * i / cap)),
                                    "Waiting for slow channel to settle: " + row["name"])
                    settled = settle_pending(health, row["channel"], progress, monitor)
                    if settled:
                        outcome, safe = ("interrupted" if settled == "late" else "timeout"), True
                        store.save_duplicate_attempt(health.identity(row["channel"]), outcome)
                if smart and outcome not in ("played","cancelled"):
                    smart.record_findings(store, health.identity(row["channel"]), outcome, marker)
            except Exception as exc:
                results["interrupted"] += 1
                halt = "Stopped: " + str(exc)
                break
            if observer is not None:
                try:
                    observer(row, outcome, safe)
                except Exception:
                    halt = "Could not persist cleanup evidence. No further tuning."
                    break
            results[outcome] += 1
            if outcome == "played" and health.status(store.records().get(
                    health.identity(row["channel"]))) in ("played", "confirmed"):
                completed_groups.add(group_id)
            if not safe:
                halt = ("Tune may still be pending; stop any remaining playback before restarting."
                        if outcome == "pending" else "Test stopped before next channel.")
                break
    finally:
        progress.close()
    if summary:
        d.ok(TITLE, "Video: {} | Audio/AV: {}\nErrors: {} | Timed out: {}\n"
             "Interrupted: {} | Not tested: {}\nSkipped: {} | No channels hidden.".format(
                 results["played"], results["audio"] + results["signal"], results["failed"],
                 results["timeout"] + results["pending"], results["cancelled"] + results["interrupted"],
                 remaining, skipped))
    if retries:
        health.xbmc.log("Blinkie playback: {} interrupted tunes retried".format(retries), health.xbmc.LOGINFO)
    if halt and summary:
        d.ok(TITLE, halt)
    return not bool(halt)

def native_favourite_ids(health, channels, relevant):
    """Protect exact Kodi Omega PVR identities, not display names or group IDs."""
    message = "Cannot safely resolve a Kodi favourite; exclusions remain disabled."
    result = health.rpc("Favourites.GetFavourites", {"properties": ["path", "windowparameter"]})
    if not isinstance(result.get("favourites"), list):
        raise RuntimeError(message)
    targets = []
    for favourite in result["favourites"]:
        if not isinstance(favourite, dict):
            raise RuntimeError(message)
        kind = favourite.get("type")
        if kind not in ("media", "window", "script", "androidapp"):
            raise RuntimeError(message)
        path = favourite.get("windowparameter" if kind == "window" else "path")
        if not isinstance(path, str) or (not path.strip() and kind != "window"):
            raise RuntimeError(message)
        # Non-PVR favourites (movies, plugins, apps, etc.) are unaffected.
        # Do not treat a quoted, encoded or embedded PVR target as unrelated.
        if "pvr:" not in unquote(path).casefold():
            continue
        match = re.fullmatch(
            r"pvr://channels/(tv|radio)/(?:\*|[^/]+@-?\d+)/(?:(\d+)@)?([A-Za-z0-9.-]+)_(\d+)\.pvr",
            path)
        if not match:
            raise RuntimeError(message)
        medium, instance, addon, uid = match.groups()
        if medium == "tv":
            targets.append((addon, int(instance) if instance is not None else None, int(uid)))
    if not targets:
        return set()
    clients = health.rpc("PVR.GetClients").get("clients")
    if not isinstance(clients, list):
        raise RuntimeError(message)
    protected = set()
    for addon, instance, uid in targets:
        matching = []
        for client in clients:
            if not isinstance(client, dict):
                raise RuntimeError(message)
            if client.get("addonid") != addon:
                continue
            iid, cid = client.get("instanceid"), client.get("clientid")
            if type(iid) is not int or iid < 0 or type(cid) is not int or cid < 0:
                raise RuntimeError(message)
            # Old singleton paths omit the instance; conservatively protect
            # any matching UID across instances of that same add-on.
            if instance is None or iid == instance:
                matching.append(cid)
        if not matching or (instance is not None and len(matching) != 1):
            raise RuntimeError(message)
        for channel in channels:
            if channel.get("channelid") in relevant:
                if any(type(channel.get(key)) is not int for key in ("clientid", "uniqueid")):
                    raise RuntimeError(message)
                if channel["clientid"] in matching and channel["uniqueid"] == uid:
                    protected.add(channel["channelid"])
    return protected


def protections(health, channels, relevant, group_names=None):
    """Keep individually identified native favourites and favourite groups."""
    protected = native_favourite_ids(health, channels, relevant)
    result = health.rpc("PVR.GetChannelGroups", {"channeltype": "tv"})
    memberships = {cid: set() for cid in relevant}
    for group in result["channelgroups"]:
        gid, label = group["channelgroupid"], group["label"]
        if group_names is not None:
            group_names[gid] = label
        members = health.rpc("PVR.GetChannels", {"channelgroupid": gid})["channels"]
        for c in members:
            cid = c["channelid"]
            if cid in memberships:
                memberships[cid].add(gid)
                if re.search(r"favou?rites?", label, re.I):
                    protected.add(cid)
    # Unknown memberships are unsafe; only channel IDs observed in Kodi groups qualify.
    return {cid: g for cid, g in memberships.items() if g}, protected


def snapshot(health, store, d, all_rows=None):
    addon = health.merge_addon()
    profile = Path(health.xbmcvfs.translatePath(addon.getAddonInfo("profile")))
    rows = read_rows(health, profile)
    candidates = collections.Counter(duplicate_key(r["name"]) for r in rows)
    ids = {r["epg"] for r in rows if candidates[duplicate_key(r["name"])] > 1 and r["epg"]}
    now = int(time.time())
    guide = {}
    if ids:
        files = [p for p in (profile / "epg.xml", profile / "epg.xml.gz") if p.is_file()]
        if len(files) != 1:
            raise RuntimeError("No single current local guide found. Run IPTV Merge first.")
        path = files[0]
        if now - path.stat().st_mtime > 86400:
            raise RuntimeError("Guide older than 24 hours. Run IPTV Merge first.")
        stamp = guide_stamp(path)
        progress = health.xbmcgui.DialogProgress()
        progress.create(TITLE, "Comparing local programme schedules. No streams are opened.")
        try:
            guide = schedules(path, ids, now, progress.iscanceled, progress.update, _GUIDE_CACHE)
            progress.update(100, "Guide compared. Checking exact channel identities.")
        finally:
            progress.close()
        if guide_stamp(path) != stamp:
            raise RuntimeError("Guide changed during scan. Please retry.")
    health.merge_idle()
    channels = health.channels()
    if ids or all_rows is not None:
        playlist = profile / "playlist.m3u8"
        stamp = playlist.stat().st_mtime_ns if playlist.is_file() else None
        index, collisions = playlist_identities(playlist)
        if playlist.stat().st_mtime_ns != stamp:
            raise RuntimeError("Playlist changed during scan. Please retry.")
        try:
            client = simple_client(health, profile)
        except ClientIdentityUnavailable as exc:
            warning = str(exc)
        else:
            match_channels(rows, channels, health, store.records(), now, index, collisions, client)
            if all_rows is not None:
                all_rows.extend(rows)
            return clusters(rows, guide), channels, None
    else:
        warning = None
    for row in rows:
        row["channel"], row["health"] = None, "unmapped"
    return clusters(rows, guide), channels, warning


def apply(health, store, pairs):
    if health.xbmc.Player().isPlaying():
        raise RuntimeError("Stop playback first; nothing changed.")
    done = 0
    for keeper, backup in pairs[:MAX_BATCH]:
        if protected_racing(keeper.get("name")) or protected_racing(backup.get("name")):
            raise RuntimeError("Sky Racing sources cannot be automatically excluded.")
        health.merge_idle()
        if health.xbmc.Player().isPlaying():
            raise RuntimeError("Playback started; remaining backups unchanged.")
        # Verify exact identities and fresh working keeper again.
        health.checked_channel(keeper["channel"])
        health.checked_channel(backup["channel"])
        if health.status(store.records().get(health.identity(keeper["channel"]))) not in ("played", "confirmed"):
            raise RuntimeError("Keeper no longer has fresh working evidence.")
        current = {r["slug"]: r for r in health.merge_rows()}
        if any(not current.get(r["slug"]) or not current[r["slug"]]["visible"]
               or current[r["slug"]]["fingerprint"] != r["fingerprint"] for r in (keeper, backup)):
            raise RuntimeError("Playlist changed; rescan before continuing.")
        if any(x[0] == backup["slug"] for x in store.paused()):
            raise RuntimeError("Backup already has a recorded pause; rescan.")
        # Journal before change: a crash cannot leave an unrecorded hidden backup.
        store.remember_pause(dict(backup, source=backup["source"] + " (duplicate backup)"))
        health.toggle_merge(backup, False)
        done += 1
    return done


def confirm_exclusions(health, store, d, pairs):
    if not pairs:
        d.ok(TITLE, "No safe exclusions for this keeper. Review reasons or test playback first.")
        return
    pairs = pairs[:MAX_BATCH]
    lines = "\n".join("{} #{} → {} #{}".format(b["name"], b["channel"].get("channelnumber"),
                                                  k["name"], k["channel"].get("channelnumber")) for k,b in pairs[:4])
    if len(pairs) > 4:
        lines += "\n... and {} more".format(len(pairs)-4)
    if not d.yesno(TITLE, "Hide {} matching-guide backup(s) on the next normal merge?\n{}\n"
                   "Copies may disappear from their provider groups. Restore via Paused channels. "
                   "No immediate merge.".format(len(pairs), lines)):
        return
    # Re-scan after confirmation; a manual keeper must remain the exact same
    # source and have fresh evidence. Do not silently swap in another keeper.
    (_, verified2), channels2, warning2 = snapshot(health, store, d)
    if warning2:
        raise RuntimeError("Client identity changed; review again. Nothing changed.")
    group_names2 = {}
    membership2, protected2 = protections(health, channels2, mapped_ids(verified2), group_names2)
    fresh = {}
    for group in verified2:
        for keeper in group:
            for k,b in keeper_pairs(group, keeper, membership2, protected2, group_names2):
                fresh[pair_key(k,b)] = (k,b)
    keys = [pair_key(k,b) for k,b in pairs]
    if not all(key in fresh for key in keys):
        raise RuntimeError("Evidence changed; review again. Nothing changed.")
    done = apply(health, store, [fresh[key] for key in keys])
    if health.offer_merge(d, "{} backups paused. Run IPTV Merge now to apply the changes? "
                          "Restore any backup from Paused channels.".format(done)):
        return "merge"
    return "changed"


def pair_key(keeper, backup):
    # Include stable Kodi identity as well as source fingerprints.
    return tuple((r["slug"], r["fingerprint"], r["channel"].get("clientid"),
                  r["channel"].get("uniqueid"), r["channel"]["channelid"]) for r in (keeper, backup))


def review_groups(d, items, title, verified, name_only=False):
    """Back moves from detail to copies to the matching-groups list."""
    proven = {r["slug"] for group in verified for r in group}
    previous = 0
    while True:
        if not items:
            d.ok(TITLE, "No matches found.")
            return
        selected = d.select(title, ["{} ({} copies)".format(g[0]["name"], len(g)) for g in items],
                            preselect=previous)
        if selected < 0:
            return
        previous = selected
        group = sorted(items[selected], key=rank)
        labels = [source_label(r) + (
            (" | Matching schedule found" if r["slug"] in proven
             else " | Name only - matching schedule not verified") if name_only else "")
                  for r in group]
        previous_copy = 0
        while True:
            picked = d.select("Sources and health (read only)", labels, preselect=previous_copy)
            if picked < 0:
                break
            previous_copy = picked
            d.ok(TITLE, labels[picked])


def keeper_menu(health, store, d, verified, membership, protected, group_names, manual):
    previous = 0
    while True:
        selected = d.select("Matching schedules",
                            ["{} ({} copies)".format(g[0]["name"], len(g)) for g in verified],
                            preselect=previous)
        if selected < 0:
            return None
        previous = selected
        group = sorted(verified[selected], key=rank)
        if not manual:
            explain_group(d, group, best_keeper(group, membership, protected, group_names),
                          membership, protected, group_names)
            continue
        previous_copy = 0
        while True:
            picked = d.select("Choose the copy to retain", [source_label(r) for r in group],
                              preselect=previous_copy)
            if picked < 0:
                break
            previous_copy = picked
            keeper = group[picked]
            while True:
                action = d.select("Keeper: " + keeper["name"],
                                  ["Review keeper and backups", "Hide eligible backups"])
                if action < 0:
                    break
                if action == 0:
                    explain_group(d, group, keeper, membership, protected, group_names)
                elif action == 1:
                    result = confirm_exclusions(health, store, d,
                                                keeper_pairs(group, keeper, membership, protected, group_names))
                    if result:
                        return result


def cleanup_queue(health, store, verified, channels, now):
    """Verified duplicate groups first, then independent channels; persist evidence across batches."""
    records = store.records()
    known = mapped_ids(verified)
    groups = list(verified)
    for channel in channels:
        if channel["channelid"] not in known:
            groups.append([{"name": channel["channel"], "slug": str(channel["channelid"]),
                            "groups": frozenset(), "channel": channel,
                            "health": health.status(records.get(health.identity(channel)), now)}])
    return automatic_candidates(health, groups, store.duplicate_attempts(), now, CLEANUP_COOLDOWN)


def cleanup_review(health, store, d):
    """Review suspects as playback evidence, never label them dead automatically."""
    attempts = store.duplicate_attempts()
    records = store.records()
    now = time.time()
    items = []
    for channel in health.channels():
        key = health.identity(channel)
        attempt = attempts.get(key)
        if (attempt and 0 <= now - attempt[1] < CLEANUP_COOLDOWN
                and attempt[0] in ("timeout", "failed", "pending", "interrupted", "audio", "signal")
                and health.status(records.get(key), now) not in ("played", "confirmed")):
            items.append((channel, attempt[0]))
    if not items:
        d.ok(TITLE, "No recent unresolved playback tests.")
        return False
    while True:
        choice = d.select("Review possible unavailable channels",
                          [health.label(c, state) for c, state in items])
        if choice < 0:
            return False
        if health.action_menu(items[choice][0], store, d):
            return True


def cleanup_source(row):
    stream = row.get("stream_key")
    fingerprint = row.get("fingerprint")
    if isinstance(stream, bytes) and len(stream)==32 and isinstance(fingerprint,str) and fingerprint:
        return fingerprint + ":" + stream.hex()
    return None


def import_saved_failures(health, store, rows, now):
    """Reuse old safe exact-source checkpoints; never infer safety from an attempt alone."""
    attempts = store.duplicate_attempts()
    checkpoints = store.ready_checkpoint()
    records = store.records()
    failures = store.cleanup_failures()
    for row in rows:
        c = row.get("channel")
        source = cleanup_source(row)
        if not c or not source:
            continue
        key = health.identity(c)
        saved, attempt = checkpoints.get(key), attempts.get(key)
        if (saved and saved[0] == source and saved[1] in ("failed","timeout")
                and attempt and attempt[0] == saved[1]
                and 0 <= now-attempt[1] < FAILURE_EVIDENCE_AGE
                and health.status(records.get(key),now) not in ("played","confirmed")
                and not (failures.get(key) and failures[key][0] == source
                         and failures[key][2] >= attempt[1])):
            store.record_cleanup_result(key, source, saved[1], True, now=attempt[1])


def ready_queue(health, store, rows, channels, pairs, now, checkpoint=None):
    """One queue for all due visible channels; omit only proven redundant copies."""
    mapped={r["channel"]["channelid"]:r for r in rows if r.get("channel")}
    backups={b["channel"]["channelid"] for _,b in pairs}
    records, attempts = store.records(), store.duplicate_attempts()
    failures = store.cleanup_failures()
    queue, skipped = [], 0
    for c in channels:
        cid=c["channelid"]
        key=health.identity(c)
        old=attempts.get(key)
        source=cleanup_source(mapped.get(cid,{})) or ""
        saved=(checkpoint or {}).get(key)
        failure=failures.get(key)
        exact_failure=bool(source and failure and failure[0]==source and failure[3]>=1
                           and 0<=now-failure[2]<FAILURE_EVIDENCE_AGE)
        # Old attempts without safe exact-source evidence must be tested once,
        # not skipped just because they timed out under the previous policy.
        needs_recheck=bool(source and old and old[0] in FIRST_FAILURE_STATES and not exact_failure)
        cooldown=RETEST_COOLDOWN if old and old[0]=="failed" else CLEANUP_COOLDOWN
        if (cid in backups or health.status(records.get(key),now) in ("played","confirmed")
                or exact_failure
                or (not needs_recheck and saved and saved[0]==source)
                or (not needs_recheck and old and old[0] not in ("pending","interrupted","cancelled")
                    and 0<=now-old[1]<cooldown)):
            skipped+=1
            continue
        row=mapped.get(cid,{"name":c["channel"],"channel":c})
        # Do not stop testing distinct group coverage when another copy plays.
        queue.append((cid,row))
    queue.sort(key=lambda item:(item[1].get("provider") is None, quality(item[1]), item[0]))
    return queue,skipped


def failed_rows(health, store, rows, memberships, protected, names, now):
    import lineup
    allowed={normalized(g) for g in lineup.GROUPS|{"All channels"}}
    failures=store.cleanup_failures()
    records=store.records()
    result=[]
    for row in rows:
        c=row.get("channel")
        if not c or row.get("customized") or row.get("provider") not in PROVIDERS:
            continue
        cid=c["channelid"]
        if (cid in protected or cid not in memberships or protected_racing(row["name"])
                or health.RACING.search(row["name"]) or
                any(normalized(g) not in allowed or normalized(g)=="horse racing" for g in row["groups"])
                or any(normalized(names.get(g,"")) not in allowed or normalized(names.get(g,""))=="horse racing"
                       for g in memberships[cid])):
            continue
        source=cleanup_source(row)
        key=health.identity(c)
        f=failures.get(key)
        if (not source or not f or f[0]!=source or f[3]<1
                or not 0<=now-f[2]<FAILURE_EVIDENCE_AGE
                or health.status(records.get(key),now) in ("played","confirmed")):
            continue
        result.append(row)
    return result


def apply_failed(health, store, rows):
    """Quarantine only revalidated exact mapped failures; no permanent deletion."""
    done=0
    for row in rows[:MAX_BATCH]:
        health.merge_idle()
        if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
            raise RuntimeError("Playback started; remaining channels unchanged.")
        health.checked_channel(row["channel"])
        profile=Path(health.xbmcvfs.translatePath(health.merge_addon().getAddonInfo("profile")))
        live={r["slug"]:r for r in read_rows(health,profile)}.get(row["slug"])
        if (not live or cleanup_source(live)!=cleanup_source(row) or live["customized"]
                or live["groups"]!=row["groups"]):
            raise RuntimeError("Exact source changed; rerun Prepare TV lineup.")
        if health.status(store.records().get(health.identity(row["channel"]))) in ("played","confirmed"):
            raise RuntimeError("Source now has working playback evidence; left visible.")
        current={r["slug"]:r for r in health.merge_rows()}.get(row["slug"])
        if not current or not current["visible"] or current["fingerprint"]!=row["fingerprint"]:
            raise RuntimeError("Source changed; rerun Prepare TV lineup.")
        if any(x[0]==row["slug"] for x in store.paused()):
            raise RuntimeError("Source already paused; rerun Prepare TV lineup.")
        store.remember_pause(dict(row,source=row["source"]+" (first playback failure)"))
        health.toggle_merge(row,False)
        done+=1
    return done


def collect_ready(health,store,d):
    rows=[]
    (_,verified),channels,warning=snapshot(health,store,d,all_rows=rows)
    if warning:
        raise RuntimeError(warning)
    names={}
    relevant={r["channel"]["channelid"] for r in rows if r.get("channel")}
    memberships,protected=protections(health,channels,relevant,names)
    return rows,channels,plan(verified,memberships,protected,names),memberships,protected,names


def ready_lineup(health, store, d, saved_only=False):
    """One opt-in workflow; resumable evidence and bounded safe mutations."""
    health.merge_idle()
    if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
        d.ok(TITLE,"Stop playback first, then select Prepare TV lineup.")
        return False
    if not d.yesno("Prepare TV lineup",
        ("Apply saved exact-source failures and safe duplicate exclusions without opening any streams. " if saved_only else "Test due TV channels and pause supported sources after ONE safely completed test without usable TV video. ") + "Favourites, custom groups, protected racing feeds and uncertain identities stay visible. All pauses are reversible. Cancel anytime; progress is saved. A normal IPTV Merge is requested after changes. Start now?"):
        return False
    now=time.time()
    if any(state=="pending" and 0<=now-checked<RETRY_SECONDS for state,checked in store.duplicate_attempts().values()):
        d.ok(TITLE,"A tune may still be pending. Wait 15 seconds before resuming.")
        return False
    rows,channels,pairs,_,_,_=collect_ready(health,store,d)
    import_saved_failures(health,store,rows,now)
    queue,skipped=ready_queue(health,store,rows,channels,pairs,now,store.ready_checkpoint())
    def remember(row,outcome,safe):
        source=cleanup_source(row)
        if source:
            store.record_cleanup_result(health.identity(row["channel"]),source,outcome,safe)
        if safe:
            store.save_ready_checkpoint(health.identity(row["channel"]),source,outcome)
    if queue and not saved_only:
        if not run_queue(health,store,d,queue,skipped,len(queue),PLAYBACK_SECONDS,observer=remember,summary=False,unattended=True):
            # Never mutate the lineup during pending, cancelled or unrelated playback.
            d.ok(TITLE,"Scan safely stopped. Progress saved; select Prepare TV lineup to resume. No new exclusions.")
            return False
    duplicates=dead=0
    applied_ids=set()
    before=list(channels)
    max_changes=len(channels)
    # Re-derive rules and all protection data before every bounded mutation.
    # Never schedule another native merge until all safe batches are journalled.
    while True:
        rows,channels,pairs,memberships,protected,names=collect_ready(health,store,d)
        if pairs:
            batch=pairs[:MAX_BATCH]
            ids={b["channel"]["channelid"] for _,b in batch}
            if ids & applied_ids or len(applied_ids|ids)>max_changes:
                raise RuntimeError("Source state changed during cleanup; stopped.")
            n=apply(health,store,batch)
            if not n:
                raise RuntimeError("No duplicate cleanup progress; stopped.")
            duplicates+=n
            applied_ids.update(ids)
            continue
        failures=failed_rows(health,store,rows,memberships,protected,names,time.time())
        if failures:
            batch=failures[:MAX_BATCH]
            ids={r["channel"]["channelid"] for r in batch}
            if ids & applied_ids or len(applied_ids|ids)>max_changes:
                raise RuntimeError("Source state changed during cleanup; stopped.")
            n=apply_failed(health,store,batch)
            if not n:
                raise RuntimeError("No failure cleanup progress; stopped.")
            dead+=n
            applied_ids.update(ids)
            continue
        break
    # PVR still has the pre-merge list. Exclude planned pauses from these
    # counts, clearly reporting evidence rather than confirmed post-merge totals.
    remaining=[c for c in channels if c["channelid"] not in applied_ids]
    due=len(ready_queue(health,store,rows,remaining,[],time.time())[0])
    records=store.records()
    working=sum(health.status(records.get(health.identity(c))) in ("played","confirmed") for c in remaining)
    unknown=len(remaining)-working
    d.ok("Prepare TV lineup",
         "Working evidence: {} | Safe duplicate pauses: {} | First-test failure pauses: {}. "
         "Remaining without fresh working evidence: {} ({} due now). Uncertain and unsupported sources remain visible. "
         "No automatic second test; interrupted and unverified sources stay visible. "
         "All pauses are reversible. {}".format(working,duplicates,dead,unknown,due,
         "Starting normal IPTV Merge; verify the refreshed guide afterwards." if duplicates+dead else "No new exclusions."))
    if not saved_only:
        store.clear_ready_checkpoint()
    if duplicates+dead:
        health.remember_lineup_merge(store,before,applied_ids)
        health.launch_merge()
        return True
    return False


def cleanup_menu(health, store, d):
    previous = 0
    while True:
        choice = d.select("Automatic Channel Cleanup", [
            "Start / resume combined scan (up to {})".format(CLEANUP_TESTS),
            "Review safe duplicate exclusions",
            "Review possible unavailable channels",
            "Paused channels / restore",
            "Run IPTV Merge now"], preselect=previous)
        if choice < 0:
            return False
        previous = choice
        if choice == 2:
            if cleanup_review(health, store, d):
                return True
        elif choice == 3:
            if health.restore_menu(store, d):
                return True
        elif choice == 4:
            if health.offer_merge(d):
                return True
        else:
            if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
                d.ok(TITLE, "Stop playback before scanning.")
                continue
            (_, verified), channels, warning = snapshot(health, store, d)
            if warning:
                d.ok(TITLE, warning + " Combined scan disabled; no channels changed.")
                continue
            if choice == 0:
                now = time.time()
                if any(state == "pending" and 0 <= now - checked < RETRY_SECONDS
                       for state, checked in store.duplicate_attempts().values()):
                    d.ok(TITLE, "A tune may still be pending. Wait 15 seconds before resuming.")
                    continue
                queue, skipped = cleanup_queue(health, store, verified, channels, now)
                if not queue:
                    d.ok(TITLE, "No new tests due. Review duplicate exclusions and possible unavailable channels.")
                    continue
                cap = min(len(queue), CLEANUP_TESTS)
                if d.yesno(TITLE, "Test up to {} channels, duplicates first (HD preferred). "
                           "Results are saved as you go. Cancel anytime. No channels hidden until review.".format(cap)):
                    run_queue(health, store, d, queue, skipped, cap, PLAYBACK_SECONDS)
            else:
                names = {}
                membership, protected = protections(health, channels, mapped_ids(verified), names)
                pairs = plan(verified, membership, protected, names)
                if confirm_exclusions(health, store, d, pairs) == "merge":
                    return True


def menu(health, store, d):
    """Keep the duplicate menu open on Back; refresh evidence after mutations."""
    previous = 0
    data = None
    while True:
        try:
            if data is None:
                data = snapshot(health, store, d)
                if data[2]:
                    d.ok(TITLE, data[2] + " Review remains available; no automatic exclusions.")
            (names, verified), channels, warning = data
            count = sum(len(g)-1 for g in names.values())
            evidence = sum(len(g)-1 for g in verified)
            mapped = sum(r["channel"] is not None for g in verified for r in g)
            options = [
                ("test", "Test duplicate playback (up to {})".format(MAX_PLAYBACK_TESTS)),
                ("exclude", "Check safe backup exclusions ({} mapped entries)".format(mapped)),
                ("schedules", "Review matching schedules ({})".format(evidence)),
                ("names", "Review name matches ({})".format(count)),
                ("manual", "Choose keeper manually"),
                ("why", "Why are duplicates kept?"),
            ]
            choice = d.select(TITLE, [label for _,label in options], preselect=previous)
            if choice < 0:
                return False
            previous = choice
            key = options[choice][0]
            if key in ("schedules", "names"):
                review_groups(d, verified if key == "schedules" else list(names.values()),
                              "Matching schedules" if key == "schedules" else "Name matches only",
                              verified, name_only=key == "names")
            elif key == "test":
                if warning:
                    d.ok(TITLE, "Client identity uncertain; testing disabled.")
                    continue
                auto_test(health, store, d, verified)
                data = None
            elif key in ("exclude", "manual", "why"):
                if health.xbmc.Player().isPlaying():
                    d.ok(TITLE, "Stop playback before checking exclusions.")
                    continue
                relevant = mapped_ids(verified)
                if warning or not relevant:
                    d.ok(TITLE, "No unambiguous matching Kodi channels using final playlist identities. Nothing changed. Try running IPTV Merge and waiting for PVR import.")
                    continue
                group_names = {}
                membership, protected = protections(health, channels, relevant, group_names)
                if key == "exclude":
                    pairs = plan(verified, membership, protected, group_names)
                    if not pairs:
                        d.ok(TITLE, "No safe exclusions yet. Use Test duplicate playback or Why are duplicates kept? to see what is blocking them.")
                        continue
                    result = confirm_exclusions(health, store, d, pairs)
                else:
                    result = keeper_menu(health, store, d, verified, membership, protected,
                                         group_names, manual=key == "manual")
                if result == "merge":
                    return True
                if result == "changed":
                    data = None
        except Exception as exc:
            d.ok(TITLE, "Scan stopped. Any recorded pauses remain reversible in Paused channels. {}".format(exc))
            return False
