"""Read-only guard for approved local Smart Blinkie rules. Fail open to all copies."""
import json
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

def connect(path):
    return sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True,timeout=1)

def load_rules():
    import xbmc
    import xbmcaddon
    import xbmcvfs
    def profile(addon):
        return Path(xbmcvfs.translatePath(xbmcaddon.Addon(addon).getAddonInfo("profile")))
    def rpc(method,params):
        result=json.loads(xbmc.executeJSONRPC(json.dumps(dict(jsonrpc="2.0",id=1,method=method,params=params))))
        return result["result"]
    if xbmcaddon.Addon("plugin.program.iptv.merge").getAddonInfo("version")!="0.30.20":
        return [],[],[]
    if xbmcaddon.Addon("script.module.slyguy").getAddonInfo("version")!="0.87.13":
        return [],[],[]
    with closing(connect(profile("script.blinkie.setup")/"channel-health.db")) as db:
        rules=[json.loads(r[0]) for r in db.execute("SELECT rule FROM smart_consolidation")]
        health={(c,u,n):(s,t) for c,u,n,s,t in db.execute("SELECT client,uid,name,state,checked FROM health")}
    if not rules:
        return [],[],[]
    with closing(connect(profile("script.module.slyguy")/"settings.db")) as db:
        settings={k:json.loads(v) for k,v in db.execute("SELECT key,value FROM settings WHERE addon_id='plugin.program.iptv.merge' AND key IN ('hide_groups','disable_groups')")}
    if settings.get("disable_groups",False):
        return [],[],[]
    hidden=[g.strip() for g in settings.get("hide_groups","").split(";") if g.strip()]
    with closing(connect(profile("plugin.program.iptv.merge")/"data.db")) as db:
        sources=db.execute("SELECT id,group_name,default_visible,skip_playlist_groups FROM playlist WHERE enabled=1 AND path='plugin.program.blinkie.countrygroups' AND source_type=2").fetchall()
        if len(sources)!=1 or not sources[0][2] or sources[0][3]:
            return [],[],[]
        pid,label,_,_=sources[0]
        overridden={r[0] for r in db.execute('SELECT slug FROM "override" WHERE playlist_id=?',(pid,))}
    # Never re-hide a copy newly protected by a Kodi favourite.
    favs=rpc("Favourites.GetFavourites",{"properties":["path","windowparameter"]})["favourites"]
    from urllib.parse import unquote
    fav_uids=set()
    for f in favs:
        path=f.get("windowparameter" if f.get("type")=="window" else "path")
        if not isinstance(path,str):
            return [],[],[]
        if "pvr:" in unquote(path).casefold():
            match=re.fullmatch(r"pvr://channels/(tv|radio)/(?:\*|[^/]+@-?\d+)/(?:(\d+)@)?([A-Za-z0-9.-]+)_(\d+)\.pvr",path)
            if not match:
                return [],[],[]
            if match[1]=="tv":
                fav_uids.add(int(match[4]))
    # Check current group memberships against the approved snapshot.
    group_map={}
    for g in rpc("PVR.GetChannelGroups",{"channeltype":"tv"})["channelgroups"]:
        for c in rpc("PVR.GetChannels",{"channelgroupid":g["channelgroupid"]})["channels"]:
            group_map.setdefault(c["channelid"],set()).add(g["label"])
    # Kodi numeric channel IDs can be recycled after a reload. Resolve current
    # membership by persistent client/UID/name; also guard locked/hidden rows.
    current=rpc("PVR.GetChannels",{"channelgroupid":"alltv",
                "properties":["channel","clientid","uniqueid","hidden","locked"]})["channels"]
    by_uid={}
    for c in current:
        by_uid.setdefault(c["uniqueid"],[]).append(c)
    def protected(b):
        uid=b["identity"][1]
        if uid in fav_uids:
            return True
        matches=by_uid.get(uid,[])
        if not matches:
            return False
        if len(matches)!=1:
            return True
        c=matches[0]
        return (c["clientid"]!=b["identity"][0] or c["channel"]!=b["identity"][2]
                or c.get("hidden") or c.get("locked") or c["channelid"] not in group_map
                or bool(group_map[c["channelid"]]-set(b["kodi_groups"])))
    now=int(time.time())
    valid=[]
    for r in rules:
        k=r["keeper"]
        state,checked=health.get(tuple(k["identity"]),("",0))
        if state not in ("played","confirmed") or not 0<=now-checked<7*86400:
            continue
        live=by_uid.get(k["identity"][1],[])
        if (len(live)!=1 or live[0]["clientid"]!=k["identity"][0] or live[0]["channel"]!=k["identity"][2]
                or live[0].get("hidden") or live[0].get("locked")):
            continue
        if r["pid"]!=pid or any(m["slug"] in overridden for m in [k]+r["backups"]):
            continue
        if any(protected(b) for b in r["backups"]):
            continue
        valid.append(r)
    return valid,[g for g in (label or "").split(";") if g.strip()],hidden
