"""Local, opt-in duplicate review. No stream probes or external network requests."""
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
from pathlib import Path

PROVIDERS = {"slyguy.plex.live", "slyguy.samsung.tv.plus", "plugin.program.blinkie.countrygroups"}
MAX_BATCH = 10
MAX_EPG_BYTES = 160 * 1024 * 1024
MAX_SCAN_SECONDS = 30
TITLE = "Blinkie Duplicate Channels"


def normalized(value):
    # Preserve punctuation and numbers (e.g. +1 and HD remain distinct).
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def timestamp(value):
    if not re.fullmatch(r"\d{14} [+-]\d{4}", value or ""):
        raise ValueError("Missing timezone or incomplete XMLTV time")
    return int(dt.datetime.strptime(value, "%Y%m%d%H%M%S %z").timestamp())


class BoundedReader:
    def __init__(self, stream, check):
        self.stream, self.check, self.total = stream, check, 0

    def read(self, size):
        self.check()
        block = self.stream.read(size)
        self.total += len(block)
        if self.total > MAX_EPG_BYTES:
            raise RuntimeError("Guide exceeds the safe scan size; no channels changed.")
        return block


def schedules(path, ids, now, cancelled=lambda: False):
    """Read only the next 24 hours; clear elements to bound memory."""
    deadline = time.monotonic() + MAX_SCAN_SECONDS
    results = collections.defaultdict(set)
    invalid = set()
    def check():
        if cancelled() or time.monotonic() > deadline:
            raise RuntimeError("Guide scan cancelled or timed out; no channels changed.")
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rb") as stream:
        root = None
        depth = 0
        for event, elem in ET.iterparse(BoundedReader(stream, check), events=("start", "end")):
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
                    try:
                        start, end = timestamp(elem.get("start")), timestamp(elem.get("stop"))
                        title = normalized(elem.findtext("title") or "")
                        subtitle = normalized(elem.findtext("sub-title") or "")
                        episode = normalized(elem.findtext("episode-num") or "")
                        if end <= start or not title:
                            raise ValueError("Incomplete programme")
                        if start >= now and end <= now + 86400:
                            results[cid].add((start, end, title, subtitle, episode))
                    except ValueError:
                        invalid.add(cid)
                root.remove(elem)
            depth -= 1
    # Reject inconsistent overlapping EPG entries, generic repeated slates,
    # and schedules too short to provide substantive evidence.
    valid = {}
    for cid, items in results.items():
        seq = tuple(sorted(items))
        if (cid not in invalid and len(seq) >= 4
                and len({x[2:5] for x in seq}) >= 3
                and seq[-1][1] - seq[0][0] >= 3 * 3600
                and all(a[1] == b[0] for a, b in zip(seq, seq[1:]))):
            valid[cid] = seq
    return valid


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
                if Path(health.xbmcvfs.translatePath(source)).resolve() == expected:
                    matches.append(cid)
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
        names[normalized(row["name"])].append(row)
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


def plan(verified, memberships, protected):
    """Only hide a redundant copy when a fresh working keeper covers all groups."""
    choices = []
    for group in verified:
        ordered = sorted(group, key=rank)
        keeper = next((r for r in ordered if r["health"] in ("confirmed", "played")
                       and r["channel"] is not None), None)
        if not keeper:
            continue
        kid = keeper["channel"]["channelid"]
        if kid not in memberships:
            continue
        for row in ordered:
            if row is keeper or row["channel"] is None or row["customized"]:
                continue
            cid = row["channel"]["channelid"]
            if (cid == kid or cid in protected or cid not in memberships
                    or not row["groups"] <= keeper["groups"]
                    or not memberships[cid] <= memberships[kid]):
                continue
            choices.append((keeper, row))
    return choices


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


def protections(health, channels, relevant):
    """Keep individually identified native favourites and favourite groups."""
    protected = native_favourite_ids(health, channels, relevant)
    result = health.rpc("PVR.GetChannelGroups", {"channeltype": "tv"})
    memberships = {cid: set() for cid in relevant}
    for group in result["channelgroups"]:
        gid, label = group["channelgroupid"], group["label"]
        members = health.rpc("PVR.GetChannels", {"channelgroupid": gid})["channels"]
        for c in members:
            cid = c["channelid"]
            if cid in memberships:
                memberships[cid].add(gid)
                if re.search(r"favou?rites?", label, re.I):
                    protected.add(cid)
    # Unknown memberships are unsafe; only channel IDs observed in Kodi groups qualify.
    return {cid: g for cid, g in memberships.items() if g}, protected


def snapshot(health, store, d):
    addon = health.merge_addon()
    profile = Path(health.xbmcvfs.translatePath(addon.getAddonInfo("profile")))
    rows = read_rows(health, profile)
    candidates = collections.Counter(normalized(r["name"]) for r in rows)
    ids = {r["epg"] for r in rows if candidates[normalized(r["name"])] > 1 and r["epg"]}
    now = int(time.time())
    guide = {}
    if ids:
        files = [p for p in (profile / "epg.xml", profile / "epg.xml.gz") if p.is_file()]
        if len(files) != 1:
            raise RuntimeError("No single current local guide found. Run IPTV Merge first.")
        path = files[0]
        if now - path.stat().st_mtime > 86400:
            raise RuntimeError("Guide older than 24 hours. Run IPTV Merge first.")
        stamp = path.stat().st_mtime_ns
        progress = health.xbmcgui.DialogProgress()
        progress.create(TITLE, "Comparing local programme schedules. No streams are opened.")
        try:
            guide = schedules(path, ids, now, progress.iscanceled)
        finally:
            progress.close()
        if path.stat().st_mtime_ns != stamp:
            raise RuntimeError("Guide changed during scan. Please retry.")
    health.merge_idle()
    channels = health.channels()
    if ids:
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


def menu(health, store, d):
    try:
        (names, verified), channels, warning = snapshot(health, store, d)
        if warning:
            d.ok(TITLE, warning + " Review remains available; no automatic exclusions.")
        count = sum(len(g)-1 for g in names.values())
        evidence = sum(len(g)-1 for g in verified)
        mapped = sum(r["channel"] is not None for g in verified for r in g)
        options = ["Review matching schedules ({})".format(evidence),
                   "Review name matches ({})".format(count),
                   "Check safe backup exclusions ({} mapped entries)".format(mapped)]
        choice = d.select(TITLE, options)
        if choice == 0 or choice == 1:
            items = verified if choice == 0 else list(names.values())
            if not items:
                d.ok(TITLE, "No matches found.")
                return
            selected = d.select("Matching schedules" if choice == 0 else "Name matches only",
                                ["{} ({} copies)".format(g[0]["name"], len(g)) for g in items])
            if selected >= 0:
                g = sorted(items[selected], key=rank)
                d.select("Sources and health (read only)",
                         ["{} · #{} · {} · {}".format(r["source"], (r["channel"].get("channelnumber") if r["channel"] else r["number"]) or "?", r["health"], ", ".join(sorted(r["groups"]))) for r in g])
        elif choice == 2:
            if health.xbmc.Player().isPlaying():
                d.ok(TITLE, "Stop playback before checking exclusions.")
                return
            relevant = {r["channel"]["channelid"] for g in verified for r in g if r["channel"]}
            if not relevant:
                d.ok(TITLE, "No unambiguous matching Kodi channels using final playlist identities. Nothing changed. Try running IPTV Merge and waiting for PVR import.")
                return
            membership, protected = protections(health, channels, relevant)
            pairs = plan(verified, membership, protected)
            if not pairs:
                d.ok(TITLE, "No safe exclusions yet. A fresh working copy must cover every group. Different regional feeds remain visible.")
                return
            pairs = pairs[:MAX_BATCH]
            lines = "\n".join("{} · #{} → #{}".format(b["name"], b["channel"].get("channelnumber"), k["channel"].get("channelnumber")) for k,b in pairs)
            if d.yesno(TITLE, "Hide {} matching-guide backup(s) on the next normal merge?\n{}\nRestore via Paused channels. No immediate merge.".format(len(pairs), lines)):
                # Re-scan after confirmation, including favourites and memberships.
                (_, verified2), channels2, warning2 = snapshot(health, store, d)
                if warning2:
                    raise RuntimeError("Client identity changed; review again. Nothing changed.")
                membership2, protected2 = protections(health, channels2, relevant)
                fresh = {(k["slug"], b["slug"], k["fingerprint"], b["fingerprint"]): (k,b)
                         for k,b in plan(verified2, membership2, protected2)}
                keys = [(k["slug"],b["slug"],k["fingerprint"],b["fingerprint"]) for k,b in pairs]
                if not all(key in fresh for key in keys):
                    raise RuntimeError("Evidence changed; review again. Nothing changed.")
                done = apply(health, store, [fresh[key] for key in keys])
                d.ok(TITLE, "{} backups paused. Run Merge when ready; restore any backup from Paused channels.".format(done))
    except Exception as exc:
        d.ok(TITLE, "Scan stopped. Any recorded pauses remain reversible in Paused channels. {}".format(exc))
