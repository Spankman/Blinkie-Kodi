"""Read-only native PVR group membership for the selected TV channel."""
import json
import time
import threading
from collections import defaultdict

import xbmc
import xbmcgui

COUNTRIES = set("United Arab Emirates|Austria|Australia|Belgium|Brazil|Canada|Switzerland|Germany|Denmark|Egypt|Spain|Finland|France|United Kingdom|Ireland|India|Italy|South Korea|Luxembourg|Mexico|Netherlands|Norway|New Zealand|Philippines|Portugal|Saudi Arabia|Sweden|Singapore|Thailand|United States".split("|"))
SOURCES = {"Source: Samsung TV Plus", "Source: IPTV AU", "Source: IPTV NZ", "Source: Kayo Sports"}


def rpc(method, params):
    result = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    if "error" in result:
        raise RuntimeError("PVR information unavailable")
    return result["result"]


def channels(group):
    return rpc("PVR.GetChannels", {"channelgroupid": group, "properties": ["channel"]})["channels"]


def metadata():
    all_channels = channels("alltv")
    names = defaultdict(set)
    membership = defaultdict(set)
    for item in all_channels:
        name = item.get("channel") or item.get("label")
        if name:
            names[name].add(item["channelid"])
    groups = rpc("PVR.GetChannelGroups", {"channeltype": "tv"})["channelgroups"]
    for group in groups:
        name = group["label"]
        if name not in COUNTRIES | SOURCES:
            continue
        for item in channels(group["channelgroupid"]):
            membership[item["channelid"]].add(name)
    output = {}
    for name, ids in names.items():
        # Duplicate names are only labelled when every identically named
        # channel has the same group membership. Never guess an origin.
        matches = {frozenset(membership[i]) for i in ids}
        if len(matches) != 1:
            continue
        groups = next(iter(matches))
        countries = sorted(groups & COUNTRIES)
        sources = sorted(g[len("Source: "):] for g in groups & SOURCES)
        if groups:
            output[name] = " | ".join(filter(None, (", ".join(countries), ", ".join(sources))))
    return output


def run():
    home = xbmcgui.Window(10000)
    monitor = xbmc.Monitor()
    cache = {}
    last_refresh = -float("inf")
    previous = ("", "")
    was_active = False
    try:
        from health import Observer, Store
        observer = Observer(Store())
    except Exception:
        observer = None
    last_health = -float("inf")
    last_idle = -float("inf")
    lineup_worker = None
    last_lineup = -float("inf")
    def refresh_lineup():
        try:
            import health
            import lineup
            lineup.update(health,observer.store,monitor=monitor)
        except Exception:
            # Optional feature; fail open where the original can be read.
            pass
    try:
        while not monitor.abortRequested():
            blinkie = xbmc.getSkinDir() == "skin.blinkie"
            now = time.monotonic()
            if observer is not None and blinkie and now - last_health >= 4:
                observer.tick()
                last_health = now
            elif observer is not None and not blinkie:
                observer.reset()
            if (observer is not None and blinkie and now-last_idle>=900
                    and xbmc.getCondVisibility("System.IdleTime(120)")
                    and not home.getProperty("_iptv_merge_running")):
                last_idle=now
                try:
                    import health
                    from smart import record_idle_snapshot
                    record_idle_snapshot(health,observer.store)
                except Exception:
                    pass
            if (observer is not None and now-last_lineup>=120
                    and xbmc.getCondVisibility("System.IdleTime(30)")
                    and not home.getProperty("_iptv_merge_running")
                    and not xbmc.Player().isPlaying()
                    and (lineup_worker is None or not lineup_worker.is_alive())):
                last_lineup=now
                try:
                    import lineup
                    if lineup.config(observer.store)["prepared"]:
                        lineup_worker=threading.Thread(target=refresh_lineup,daemon=True)
                        lineup_worker.start()
                except Exception:
                    pass
            active = blinkie and xbmc.getCondVisibility("Window.IsActive(TVGuide) | Window.IsActive(TVChannels)")
            if active:
                now = time.monotonic()
                if not was_active or now - last_refresh >= 120:
                    try:
                        cache = metadata()
                    except Exception:
                        cache = {}
                    last_refresh = now
                name = xbmc.getInfoLabel("ListItem.ChannelName")
                value = cache.get(name, "")
                current = (name, value)
            else:
                current = ("", "")
            if current != previous:
                home.clearProperty("BlinkieChannelOrigin")
                home.setProperty("BlinkieOriginChannel", current[0])
                home.setProperty("BlinkieChannelOrigin", current[1])
                previous = current
            was_active = active
            if monitor.waitForAbort(0.5 if active else 2):
                break
    finally:
        home.clearProperty("BlinkieOriginChannel")
        home.clearProperty("BlinkieChannelOrigin")


if __name__ == "__main__":
    run()
