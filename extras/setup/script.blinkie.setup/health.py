"""Local, non-destructive channel health for Kodi Omega.

Only observes the user's own playback or a channel explicitly selected for a
test. No background stream probes, credentials or direct PVR/provider database writes.
"""
import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

TITLE = "Blinkie Channel Health"
MERGE = "plugin.program.iptv.merge"
MERGE_VERSION = "0.30.20"
COMMON = "script.module.slyguy"
COMMON_VERSION = "0.87.13"
FIELDS = ["channel", "channeltype", "uniqueid", "clientid", "hidden", "locked", "channelnumber"]
FRESH = 7 * 86400
RECHECK = 86400
CLEANUP_FAILURE_STATES = frozenset(("failed", "timeout", "audio", "signal"))
RACING = re.compile(r"^(?:racing[. ]com|sky racing|trackside|racing tv|at the races|racing uk|tab racing)(?:\b|$)", re.I)


def rpc(method, params=None):
    request = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        request["params"] = params
    result = json.loads(xbmc.executeJSONRPC(json.dumps(request)))
    if "error" in result:
        raise RuntimeError(result["error"].get("message", method))
    return result["result"]


def identity(channel):
    """Never key on a display name or a recyclable Kodi DB id alone."""
    name = channel.get("channel")
    client, unique = channel.get("clientid"), channel.get("uniqueid")
    if (channel.get("channeltype") != "tv" or not isinstance(name, str) or not name.strip()
            or type(client) is not int or client < 0 or type(unique) is not int or unique < 0):
        return None
    return client, unique, name


def eligible(channel):
    return bool(identity(channel) and type(channel.get("channelid")) is int
                and not channel.get("hidden") and not channel.get("locked"))


def database():
    folder = Path(xbmcvfs.translatePath(xbmcaddon.Addon("script.blinkie.setup").getAddonInfo("profile")))
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "channel-health.db"


class Store:
    def __init__(self, path=None):
        self.path = path if path is not None else database()

    def connect(self):
        conn = sqlite3.connect(str(self.path), timeout=3)
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS health (
                client INTEGER NOT NULL, uid INTEGER NOT NULL, name TEXT NOT NULL,
                state TEXT NOT NULL, checked INTEGER NOT NULL,
                PRIMARY KEY (client, uid, name))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS paused (
                slug TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, name TEXT NOT NULL,
                source TEXT NOT NULL, paused INTEGER NOT NULL)""")
            conn.execute("""CREATE TABLE IF NOT EXISTS duplicate_tests (
                client INTEGER NOT NULL, uid INTEGER NOT NULL, name TEXT NOT NULL,
                state TEXT NOT NULL, checked INTEGER NOT NULL,
                PRIMARY KEY (client, uid, name))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS cleanup_failures (
                client INTEGER NOT NULL, uid INTEGER NOT NULL, name TEXT NOT NULL,
                source_key TEXT NOT NULL, first INTEGER NOT NULL, last INTEGER NOT NULL,
                count INTEGER NOT NULL,
                PRIMARY KEY (client, uid, name))""")
            conn.execute("""CREATE TABLE IF NOT EXISTS ready_checkpoint (
                client INTEGER NOT NULL, uid INTEGER NOT NULL, name TEXT NOT NULL,
                source_key TEXT NOT NULL, state TEXT NOT NULL,
                PRIMARY KEY (client, uid, name))""")
            conn.execute("CREATE TABLE IF NOT EXISTS lineup_merge (id INTEGER PRIMARY KEY, report TEXT NOT NULL)")
            conn.commit()
            return conn
        except Exception:
            conn.close()
            raise

    def records(self):
        with closing(self.connect()) as conn:
            return {(client, uid, name): (state, checked) for client, uid, name, state, checked
                    in conn.execute("SELECT client,uid,name,state,checked FROM health")}

    def save(self, key, state, now=None, observed=False):
        if not key or state not in ("played", "confirmed", "unavailable"):
            return
        now = int(time.time() if now is None else now)
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if state in ("played","confirmed"):
                conn.execute("DELETE FROM cleanup_failures WHERE client=? AND uid=? AND name=?", key)
            if observed:
                # A provider may play a placeholder slate. Do not overwrite
                # a user's explicit failure or confirmation with passive evidence.
                old = conn.execute("SELECT state,checked FROM health WHERE client=? AND uid=? AND name=?", key).fetchone()
                if old and (old[0] == "unavailable" or (old[0] == "confirmed" and now - old[1] < FRESH)):
                    return
            conn.execute("INSERT OR REPLACE INTO health VALUES (?,?,?,?,?)", (*key, state, now))

    def clear(self, key):
        with closing(self.connect()) as conn, conn:
            conn.execute("DELETE FROM health WHERE client=? AND uid=? AND name=?", key)


    def duplicate_attempts(self):
        with closing(self.connect()) as conn:
            return {(client, uid, name): (state, checked)
                    for client, uid, name, state, checked in conn.execute(
                        "SELECT client,uid,name,state,checked FROM duplicate_tests")}

    def save_duplicate_attempt(self, key, state, now=None):
        if not key or state not in ("played", "audio", "signal", "timeout", "failed", "pending", "interrupted"):
            return
        now = int(time.time() if now is None else now)
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO duplicate_tests VALUES (?,?,?,?,?)", (*key, state, now))

    def ready_checkpoint(self):
        with closing(self.connect()) as conn:
            return {(client,uid,name):(source,state) for client,uid,name,source,state in conn.execute(
                "SELECT client,uid,name,source_key,state FROM ready_checkpoint")}

    def save_ready_checkpoint(self,key,source,state):
        if not key or state not in ("played","audio","signal","timeout","failed"):
            return
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO ready_checkpoint VALUES (?,?,?,?,?)",
                         (*key,source or "",state))

    def clear_ready_checkpoint(self):
        with closing(self.connect()) as conn, conn:
            conn.execute("DELETE FROM ready_checkpoint")

    def cleanup_failures(self):
        with closing(self.connect()) as conn:
            return {(client,uid,name):(source,first,last,count)
                    for client,uid,name,source,first,last,count in conn.execute(
                        "SELECT client,uid,name,source_key,first,last,count FROM cleanup_failures")}

    def record_cleanup_result(self, key, source, state, safe, now=None):
        # One completed, safely settled failed TV playback is enough.
        # A pending or interrupted tune never qualifies.
        if not key or not source or not safe:
            return
        now = int(time.time() if now is None else now)
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            if state == "played":
                conn.execute("DELETE FROM cleanup_failures WHERE client=? AND uid=? AND name=?", key)
                return
            if state not in CLEANUP_FAILURE_STATES:
                return
            conn.execute("INSERT OR REPLACE INTO cleanup_failures VALUES (?,?,?,?,?,?,?)",
                         (*key,source,now,now,1))

    def save_merge_report(self, report):
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO lineup_merge VALUES (1,?)", (json.dumps(report),))

    def merge_report(self):
        with closing(self.connect()) as conn:
            row = conn.execute("SELECT report FROM lineup_merge WHERE id=1").fetchone()
            return json.loads(row[0]) if row else None

    def paused(self):
        with closing(self.connect()) as conn:
            return list(conn.execute("SELECT slug,fingerprint,name,source,paused FROM paused ORDER BY name"))

    def remember_pause(self, row):
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO paused VALUES (?,?,?,?,?)",
                         (row["slug"], row["fingerprint"], row["name"], row["source"], int(time.time())))

    def forget_pause(self, slug):
        with closing(self.connect()) as conn, conn:
            row = conn.execute("SELECT fingerprint FROM paused WHERE slug=?", (slug,)).fetchone()
            if row:
                # Restoration is explicit: do not immediately re-pause using
                # the old test. A new completed test can still fail.
                prefix = row[0] + ":"
                keys = conn.execute("SELECT client,uid,name FROM cleanup_failures WHERE substr(source_key,1,?)=?",
                                    (len(prefix),prefix)).fetchall()
                for key in keys:
                    conn.execute("DELETE FROM duplicate_tests WHERE client=? AND uid=? AND name=?",key)
                    conn.execute("DELETE FROM ready_checkpoint WHERE client=? AND uid=? AND name=?",key)
                    conn.execute("DELETE FROM cleanup_failures WHERE client=? AND uid=? AND name=?",key)
            conn.execute("DELETE FROM paused WHERE slug=?", (slug,))


def slyguy_setting(key, default, path=None):
    """SlyGuy 0.87.13 stores JSON settings in its own SQLite database."""
    if path is None:
        common = xbmcaddon.Addon(COMMON)
        if common.getAddonInfo("version") != COMMON_VERSION:
            raise RuntimeError("This shortcut supports SlyGuy Common 0.87.13. Use IPTV Merge > Settings > Add-on instead.")
        path = Path(xbmcvfs.translatePath(common.getAddonInfo("profile"))) / "settings.db"
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        conn.execute("PRAGMA query_only=ON")
        row = conn.execute("SELECT value FROM settings WHERE addon_id=? AND key=?", (MERGE, key)).fetchone()
    value = json.loads(row[0]) if row else default
    if type(value) is not type(default):
        raise RuntimeError("Unexpected IPTV Merge setting type. Use its native settings menu.")
    return value


def merge_addon():
    addon = xbmcaddon.Addon(MERGE)
    if addon.getAddonInfo("version") != MERGE_VERSION:
        raise RuntimeError("Pause integration is verified for IPTV Merge 0.30.20 only. Use IPTV Merge > Manage TV to hide or show channels on other versions.")
    url = slyguy_setting("http_url", "")
    if url:
        parsed = urlsplit(url)
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.username or parsed.password:
            raise RuntimeError("Remote IPTV Merge is not supported by Channel Health.")
    return addon


def merge_idle():
    if xbmcgui.Window(10000).getProperty("_iptv_merge_running"):
        raise RuntimeError("IPTV Merge is busy. Wait for the current merge to finish.")


def offer_merge(d, message="Run IPTV Merge to refresh channels and the programme guide?"):
    """Offer the native Run Merge action; return True only when requested.

    Leave the Blinkie dialogs before native progress/PVR refresh. The native
    route controls the job; do not claim the asynchronous merge has completed.
    """
    if not d.yesno(TITLE, message, nolabel="Merge later", yeslabel="Merge now"):
        return False
    try:
        launch_merge()
        return True
    except Exception as exc:
        d.ok(TITLE, "Merge not launched. Your saved changes remain reversible. {}".format(exc))
        return False


def launch_merge():
    merge_addon()
    merge_idle()
    if xbmc.Player().isPlaying() or rpc("Player.GetActivePlayers"):
        raise RuntimeError("Stop playback before merging.")
    xbmc.executebuiltin("RunPlugin(plugin://{}/?_=merge)".format(MERGE))


def merged_playlist_stamp():
    addon = merge_addon()
    path = Path(xbmcvfs.translatePath(addon.getAddonInfo("profile"))) / "playlist.m3u8"
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return None


def remember_lineup_merge(store, before, excluded):
    store.save_merge_report({"before": len(before), "excluded": [list(identity(c)) for c in before
                             if c["channelid"] in excluded and identity(c)],
                             "stamp": merged_playlist_stamp()})


def lineup_status(store, all_channels):
    attempts = store.duplicate_attempts()
    records = store.records()
    working = sum(status(records.get(identity(c))) in ("played","confirmed") for c in all_channels)
    tested = sum(identity(c) in attempts for c in all_channels)
    paused = store.paused()
    duplicate = sum("(duplicate backup)" in x[3] for x in paused)
    failed = sum("playback failure)" in x[3] for x in paused)
    lines = ["Eligible visible TV channels: {} | Recent working: {} | Recorded tests: {}".format(len(all_channels),working,tested),
             "Paused duplicates: {} | Paused playback failures: {} | Total paused: {}".format(duplicate,failed,len(paused))]
    report = store.merge_report()
    if report:
        present = {identity(c) for c in all_channels}
        outstanding = sum(tuple(k) in present for k in report["excluded"])
        try:
            merge_idle()
            refreshed = report["stamp"] is not None and merged_playlist_stamp() not in (None, report["stamp"])
        except (OSError, RuntimeError):
            refreshed = False
        lines.append("Last cleanup: {} before | {} now | {} of {} exclusions still visible.".format(
            report["before"],len(all_channels),outstanding,len(report["excluded"])))
        lines.append("Merge/PVR exclusion verified." if refreshed and not outstanding else
                     "Merge/PVR refresh not yet confirmed. Recheck after IPTV Merge finishes.")
    return "\n".join(lines)


def merge_rows(path=None):
    # Only query the documented installed-version schema; never write it.
    if path is None:
        addon = merge_addon()
        merge_idle()
        path = Path(xbmcvfs.translatePath(addon.getAddonInfo("profile"))) / "data.db"
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        conn.execute("PRAGMA query_only=ON")
        rows = conn.execute("""SELECT c.slug,c.name,c.chno,c.visible,c.epg_id,c.playlist_id,
            p.path,p.source_type,p.group_name,o.fields
            FROM channel c JOIN playlist p ON c.playlist_id=p.id
            LEFT JOIN "override" o ON o.slug=c.slug
            WHERE c.radio=0 AND p.enabled=1""")
        result = []
        for slug, name, number, visible, epg, pid, path, source_type, group, fields in rows:
            overrides = json.loads(fields) if fields else {}
            name = overrides.get("name", name)
            if not isinstance(name, str) or not name or not re.fullmatch(r"[0-9]+\.[A-Za-z0-9+/]{6}(?:\.[0-9]+)?", slug):
                continue
            # Source URL/path may contain credentials. Hash it; never display or store it.
            fingerprint = hashlib.sha256(json.dumps([pid, path, name, overrides.get("epg_id", epg)],
                                                    ensure_ascii=False).encode("utf-8")).hexdigest()
            source = group or (path if source_type == 2 and re.fullmatch(r"[A-Za-z0-9._-]+", path) else "Playlist")
            result.append(dict(slug=slug, fingerprint=fingerprint, name=name,
                               source="{} [source {}]".format(source, pid),
                               number=overrides.get("chno", number),
                               visible=bool(overrides.get("visible", visible))))
        return result


def matching_rows(rows, name):
    # Never infer identity from a fuzzy/partial name: user must confirm the
    # exact IPTV Merge source. Duplicate names in one source are ambiguous.
    exact = [r for r in rows if r["name"] == name]
    return [r for r in exact if sum(x["source"] == r["source"] for x in exact) == 1]


def toggle_merge(row, visible):
    merge_idle()
    current = next((r for r in merge_rows() if r["slug"] == row["slug"]), None)
    if not current or current["fingerprint"] != row["fingerprint"]:
        raise RuntimeError("The playlist changed; reopen Channel Health.")
    if current["visible"] == visible:
        return
    url = "plugin://{}/?{}".format(MERGE, urlencode(
        {"_": "edit_channel_value", "slug": current["slug"], "method": "toggle_visible"}))
    xbmcvfs.listdir(url)
    updated = next((r for r in merge_rows() if r["slug"] == row["slug"]), None)
    if not updated or updated["fingerprint"] != row["fingerprint"] or updated["visible"] != visible:
        raise RuntimeError("Could not verify the visibility change. Check IPTV Merge > Manage TV.")


def pause_failed(channel, store, d):
    if store.records().get(identity(channel), ("", 0))[0] != "unavailable":
        d.ok(TITLE, "Mark this channel unavailable first.")
        return
    if not d.yesno(TITLE, "Exclude this failed channel from future merged TV guides? It will stay paused until you restore it. No merge is started now."):
        return
    try:
        checked_channel(channel)
        candidates = [r for r in matching_rows(merge_rows(), channel["channel"]) if r["visible"]]
        if not candidates:
            d.ok(TITLE, "No unambiguous, visible IPTV Merge source matches this channel. Use IPTV Merge > Manage TV to hide it manually.")
            return
        selected = d.select("Confirm the exact IPTV Merge source (cancel if unsure)",
                            ["{} · {} · #{}".format(r["name"], r["source"], r["number"] or "?") for r in candidates])
        if selected < 0:
            return
        row = candidates[selected]
        if not d.yesno(TITLE, "Hide {} from {}? Only this source entry is affected.".format(row["name"], row["source"])):
            return
        store.remember_pause(row)
        toggle_merge(row, False)
        return offer_merge(d, "Channel paused. Run IPTV Merge now to apply the change? Restore it from Paused channels.")
    except Exception as exc:
        d.ok(TITLE, "Health result saved; pause not verified. {}".format(exc))


def restore_menu(store, d):
    while True:
        records = store.paused()
        if not records:
            d.ok(TITLE, "No recorded pauses.")
            return False
        choice = d.select("Paused channels (select to restore)",
                          ["{} · {}".format(name, source) for _, _, name, source, _ in records])
        if choice < 0:
            return False
        slug, fingerprint, name, source, _ = records[choice]
        row = next((r for r in merge_rows() if r["slug"] == slug and r["fingerprint"] == fingerprint), None)
        if not row:
            d.ok(TITLE, "That exact source entry is no longer present. It was not changed.")
            continue
        if d.yesno(TITLE, "Restore {} from {} for a later manual test?".format(name, source)):
            toggle_merge(row, True)
            store.forget_pause(slug)
            if offer_merge(d, "Channel restored. Run IPTV Merge now to refresh the guide? Its health result remains until rechecked."):
                return True


def prune_epg(d):
    merge_addon()
    merge_idle()
    if xbmc.Player().isPlaying():
        d.ok(TITLE, "Stop playback before changing guide refresh settings.")
        return
    key = "remove_epg_orphans"
    if slyguy_setting(key, False):
        d.ok(TITLE, "Unused guide entries are already excluded.")
        return
    if d.yesno(TITLE, "Exclude EPG entries without a visible matching channel? This applies to the entire merged guide. Provider feeds are still downloaded normally; only unused output is removed. No immediate merge."):
        merge_idle()
        if not slyguy_setting(key, False):
            url = "plugin://{}/?{}".format(MERGE, urlencode({"_": "setting_select", "id": key}))
            xbmcvfs.listdir(url)
        if not slyguy_setting(key, False):
            raise RuntimeError("Could not verify the setting. In IPTV Merge > Settings > Add-on, turn on Remove EPG entries without matching playlist tvg-id.")
        return offer_merge(d, "Guide cleanup saved. Run IPTV Merge now to apply it?")


def status(record, now=None):
    if not record:
        return "untested"
    state, checked = record
    age = max(0, (time.time() if now is None else now) - checked)
    if state == "unavailable":
        return "recheck" if age >= RECHECK else "unavailable"
    if state in ("played", "confirmed"):
        return state if age < FRESH else "recheck"
    return "untested"


def current_sample():
    """Return the exact live TV channel and advancing video position."""
    player = xbmc.Player()
    if not player.isPlayingVideo():
        return None
    active = rpc("Player.GetActivePlayers")
    video = next((p for p in active if p.get("type") == "video"), None)
    if not video:
        return None
    item = rpc("Player.GetItem", {"playerid": video["playerid"]})["item"]
    if item.get("type") != "channel" or type(item.get("id")) is not int:
        return None
    channel = rpc("PVR.GetChannelDetails", {"channelid": item["id"], "properties": FIELDS})["channeldetails"]
    if channel.get("channelid") != item["id"] or not eligible(channel):
        return None
    props = rpc("Player.GetProperties", {"playerid": video["playerid"], "properties": ["speed"]})
    if props.get("speed") != 1:
        return None
    # Recheck exact item after gathering details to avoid a channel-switch race.
    item2 = rpc("Player.GetItem", {"playerid": video["playerid"]})["item"]
    if item2.get("type") != "channel" or item2.get("id") != item["id"]:
        return None
    return identity(channel), float(player.getTime())


class Observer:
    def __init__(self, store):
        self.store = store
        self.reset()

    def reset(self):
        self.key, self.first, self.last, self.started, self.last_time, self.saved = None, None, None, None, None, False

    def sample(self, sample, now=None):
        now = time.monotonic() if now is None else now
        if sample is None:
            self.reset()
            return
        key, position = sample
        if key != self.key or self.last is None or position < self.last or now - self.last_time > 10:
            self.key, self.first, self.last, self.started, self.last_time, self.saved = key, position, position, now, now, False
            return
        self.last, self.last_time = position, now
        if not self.saved and now - self.started >= 10 and position - self.first >= 8:
            self.store.save(key, "played", observed=True)
            self.saved = True

    def tick(self):
        try:
            self.sample(current_sample())
        except Exception:
            self.reset()


def channels(group="alltv"):
    result = rpc("PVR.GetChannels", {"channelgroupid": group, "properties": FIELDS})["channels"]
    return [c for c in result if eligible(c)]


def racing_channels(all_channels):
    ids = set()
    groups = rpc("PVR.GetChannelGroups", {"channeltype": "tv"})["channelgroups"]
    for group in groups:
        if group.get("label") == "Horse Racing":
            ids.update(c["channelid"] for c in channels(group["channelgroupid"]))
    return [c for c in all_channels if c["channelid"] in ids or RACING.search(c["channel"])]


def label(channel, state):
    number = channel.get("channelnumber")
    return "{}{} [#{}; {}]".format((str(number) + " · ") if number else "",
                                     channel["channel"], channel["channelid"], state)


def ranked(items, records, now=None):
    order = {"confirmed": 0, "played": 1, "untested": 2, "recheck": 3, "unavailable": 4}
    return sorted(items, key=lambda c: (
        order[status(records.get(identity(c)), now)],
        not bool(re.match(r"^racing[. ]com\b", c["channel"], re.I)),
        c["channel"].casefold(), c["channelid"]))


def checked_channel(channel):
    current = rpc("PVR.GetChannelDetails", {"channelid": channel["channelid"], "properties": FIELDS})["channeldetails"]
    if not eligible(current) or identity(current) != identity(channel):
        raise RuntimeError("This channel changed since the list was opened. Reopen Channel Health.")
    return current


def start_channel(channel):
    checked_channel(channel)
    response = rpc("Player.Open", {"item": {"channelid": channel["channelid"]}})
    if response != "OK":
        raise RuntimeError("Kodi did not accept the playback request")


def new_playback_probe():
    """Kodi Omega AV-start and terminal callbacks; keep the instance alive."""
    class Probe(xbmc.Player):
        def __init__(self):
            super().__init__()
            self.av_started = False
            self.terminal = None

        def onAVStarted(self):
            self.av_started = True

        def onPlayBackError(self):
            self.terminal = "failed"

        def onPlayBackStopped(self):
            if self.terminal != "failed":
                self.terminal = "stopped"

        def onPlayBackEnded(self):
            if self.terminal != "failed":
                self.terminal = "ended"

    return Probe()


def test_channel(channel, store, d):
    if not d.yesno(TITLE, "Test {}? This will switch away from any current playback. Only this selected channel will be opened.".format(channel["channel"])):
        return
    try:
        start_channel(channel)
    except Exception as exc:
        d.ok(TITLE, "Playback request failed: {}. No automatic failure label was saved.".format(exc))
        return
    monitor = xbmc.Monitor()
    progress = xbmcgui.DialogProgress()
    progress.create(TITLE, "Waiting for " + channel["channel"])
    try:
        for i in range(20):
            if progress.iscanceled() or monitor.waitForAbort(1):
                return
            progress.update((i + 1) * 5, "Waiting for picture: " + channel["channel"])
            # Give the user a chance to see the picture behind the prompt.
    finally:
        progress.close()
    answer = d.select("Did {} actually play?".format(channel["channel"]),
                      ["Yes - picture and sound worked", "No - unavailable or failed", "Not sure / don't record"])
    if answer in (0, 1):
        checked_channel(channel)
        store.save(identity(channel), "confirmed" if answer == 0 else "unavailable")
        if answer == 1:
            return pause_failed(channel, store, d)


def action_menu(channel, store, d):
    """Back returns to the originating list; watching/launching Merge exits."""
    while True:
        choice = d.select(channel["channel"], ["Watch channel", "Test / recheck playback",
                                             "Mark unavailable (I already tried it)", "Clear health result",
                                             "Pause failed channel from guide"])
        if choice < 0:
            return False
        try:
            if choice == 0:
                if d.yesno(TITLE, "Switch to {}?".format(channel["channel"])):
                    start_channel(channel)
                    return True
            elif choice == 1:
                if test_channel(channel, store, d):
                    return True
            elif choice == 2:
                if d.yesno(TITLE, "Mark {} unavailable in Channel Health only? The TV guide and favourites stay unchanged.".format(channel["channel"])):
                    checked_channel(channel)
                    store.save(identity(channel), "unavailable")
                    if pause_failed(channel, store, d):
                        return True
            elif choice == 3:
                store.clear(identity(channel))
            elif choice == 4:
                if pause_failed(channel, store, d):
                    return True
        except Exception as exc:
            d.ok(TITLE, str(exc))


def channel_list(store, d, title, filter_items):
    """Refresh results on return from details, retaining the selected identity."""
    selected_key = None
    while True:
        records = store.records()
        now = time.time()
        state = lambda c: status(records.get(identity(c)), now)
        items = ranked(filter_items(channels(), state), records, now)
        if not items:
            d.ok(TITLE, "No matching channels yet.")
            return False
        preselect = next((i for i,c in enumerate(items) if identity(c) == selected_key), 0)
        choice = d.select(title, [label(c, state(c)) for c in items], preselect=preselect)
        if choice < 0:
            return False
        selected_key = identity(items[choice])
        if action_menu(items[choice], store, d):
            return True


def menu():
    d = xbmcgui.Dialog()
    try:
        store = Store()
        previous = 0
        while True:
            all_channels = channels()
            records = store.records()
            now = time.time()
            state = lambda c: status(records.get(identity(c)), now)
            counts = {key: sum(state(c) in states for c in all_channels) for key,states in
                      (("working", ("played","confirmed")), ("unavailable", ("unavailable",)),
                       ("untested", ("untested",)), ("recheck", ("recheck",)))}
            options = [
                ("cleanup", "Automatic Channel Cleanup"),
                ("smart", "Smart Blinkie / channel intelligence"),
                ("find", "Find a channel"),
                ("working", "Working channels ({})".format(counts["working"])),
                ("unavailable", "Unavailable channels ({})".format(counts["unavailable"])),
                ("untested", "Untested channels ({})".format(counts["untested"])),
                ("recheck", "Recheck due ({})".format(counts["recheck"])),
                ("racing", "Horse Racing"),
                ("duplicates", "Duplicate channels / backups"),
                ("restore", "Paused channels / restore ({})".format(len(store.paused()))),
                ("guide", "Clean up programme guide"),
                ("merge", "Run IPTV Merge now"),
                ("about", "About Channel Health"),
                ("ready", "Prepare TV lineup (one step)"),
                ("saved", "Apply saved cleanup now (no playback tests)"),
                ("lineupstatus", "Lineup status / verify merge"),
            ]
            choice = d.select(TITLE, [label for _,label in options], preselect=previous)
            if choice < 0:
                return
            previous = choice
            key, title = options[choice]
            try:
                if key == "smart":
                    import smart
                    import sys
                    if smart.menu(sys.modules[__name__], store, d):
                        return
                elif key in ("duplicates", "cleanup", "ready"):
                    import duplicates
                    import sys
                    action = {"ready":duplicates.ready_lineup,"cleanup":duplicates.cleanup_menu,"duplicates":duplicates.menu}[key]
                    if action(sys.modules[__name__], store, d):
                        return
                elif key == "saved":
                    import duplicates
                    import sys
                    if duplicates.ready_lineup(sys.modules[__name__], store, d, saved_only=True):
                        return
                elif key == "lineupstatus":
                    d.ok(TITLE, lineup_status(store, all_channels))
                elif key == "restore":
                    if restore_menu(store, d):
                        return
                elif key == "guide":
                    if prune_epg(d):
                        return
                elif key == "merge":
                    if offer_merge(d):
                        return
                elif key == "about":
                    d.ok(TITLE, "Working means recent observed playback or your confirmation, not a guarantee. Unavailable is manually marked and becomes due for recheck after 24 hours; working results expire after 7 days. No background retests. Paused channels are omitted by normal merges until restored. No channels are permanently deleted.")
                elif key == "find":
                    term = d.input("Find channel").strip().casefold()
                    if term and channel_list(store, d, "Search results", lambda items,state:
                                            [c for c in items if term in c["channel"].casefold()]):
                        return
                elif key == "racing":
                    if channel_list(store, d, title, lambda items,state: racing_channels(items)):
                        return
                else:
                    states = ("played","confirmed") if key == "working" else (key,)
                    if channel_list(store, d, title.split(" (")[0], lambda items,state:
                                    [c for c in items if state(c) in states]):
                        return
            except Exception as exc:
                d.ok(TITLE, "Could not complete this action: {}".format(exc))
    except Exception as exc:
        d.ok(TITLE, "Could not complete Channel Health: {}".format(exc))
