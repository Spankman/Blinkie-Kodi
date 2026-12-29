"""Local, non-destructive channel health for Kodi Omega.

Only observes the user's own playback or a channel explicitly selected for a
test. No background stream probes, credentials, PVR edits or provider writes.
"""
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

TITLE = "Blinkie Channel Health"
FIELDS = ["channel", "channeltype", "uniqueid", "clientid", "hidden", "locked", "channelnumber"]
FRESH = 7 * 86400
RECHECK = 86400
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


def action_menu(channel, store, d):
    choice = d.select(channel["channel"], ["Watch channel", "Test / recheck playback",
                                         "Mark unavailable (I already tried it)", "Clear health result"])
    if choice == 0:
        if d.yesno(TITLE, "Switch to {}?".format(channel["channel"])):
            start_channel(channel)
            return True
    elif choice == 1:
        test_channel(channel, store, d)
    elif choice == 2:
        if d.yesno(TITLE, "Mark {} unavailable in Channel Health only? The TV guide and favourites stay unchanged.".format(channel["channel"])):
            checked_channel(channel)
            store.save(identity(channel), "unavailable")
    elif choice == 3:
        store.clear(identity(channel))
    return False


def menu():
    d = xbmcgui.Dialog()
    try:
        store = Store()
        while True:
            all_channels = channels()
            records = store.records()
            now = time.time()
            state = lambda c: status(records.get(identity(c)), now)
            working = [c for c in all_channels if state(c) in ("played", "confirmed")]
            unavailable = [c for c in all_channels if state(c) == "unavailable"]
            recheck = [c for c in all_channels if state(c) == "recheck"]
            untested = [c for c in all_channels if state(c) == "untested"]
            choice = d.select(TITLE, ["Working Channels ({})".format(len(working)),
                                      "Unavailable Channels ({})".format(len(unavailable)),
                                      "Recheck due ({})".format(len(recheck)),
                                      "Untested ({})".format(len(untested)),
                                      "Horse Racing", "Find any channel", "About Channel Health"])
            if choice < 0:
                return
            if choice == 6:
                d.ok(TITLE, "Working means recent observed playback or your confirmation, not a guarantee. Unavailable is manually marked and becomes due for recheck after 24 hours; working results expire after 7 days. No channels are hidden, deleted or opened in the background. Country groups and favourites are unchanged.")
                continue
            if choice == 4:
                items = racing_channels(all_channels)
            elif choice == 5:
                term = d.input("Find channel").strip().casefold()
                if not term:
                    continue
                items = [c for c in all_channels if term in c["channel"].casefold()]
            else:
                items = (working, unavailable, recheck, untested)[choice]
            items = ranked(items, records, now)
            if not items:
                d.ok(TITLE, "No matching channels yet.")
                continue
            selected = d.select(TITLE, [label(c, state(c)) for c in items])
            if selected >= 0 and action_menu(items[selected], store, d):
                return
    except Exception as exc:
        d.ok(TITLE, "Could not complete Channel Health: {}".format(exc))
