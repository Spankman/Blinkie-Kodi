"""Optional final-playlist overlay: never writes IPTV Merge, PVR or provider data.

The original merged M3U/EPG remains authoritative. The same IPTV Simple
instance can be pointed at a private, atomically generated M3U; no stream opens.
"""
import collections
import contextlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler
import xml.etree.ElementTree as ET

import duplicates as dup
import smart

TITLE = "Smart Blinkie lineup"
FILENAME = "smart-lineup.m3u8"
SOURCE = "special://profile/addon_data/script.blinkie.setup/" + FILENAME
NATIVE = "special://profile/addon_data/plugin.program.iptv.merge/playlist.m3u8"
PROVIDERS = {"plugin.program.blinkie.countrygroups", "slyguy.samsung.tv.plus", "slyguy.plex.live"}
GROUPS = smart.COUNTRIES | {"News", "Movies", "Entertainment", "Kids", "Documentaries",
                            "Music", "Lifestyle", "Horse Racing", "AFL", "Other Sports",
                            "Samsung TV Plus", "Plex Live", "Source: Samsung TV Plus",
                            "Source: Plex Live"}
ATTR = re.compile(r'(?<!\S)([\w-]+)="([^"]*)"')
TITLE_PART = re.compile(r'^(#EXTINF:(?:[^",\r\n]|"[^"\r\n]*")*?)(,.*)$')
MAX_BYTES = 32 * 1024 * 1024


def parse(raw):
    """Index exact records; preserve headers, properties, URL and untouched bytes."""
    lines = raw.splitlines(keepends=True)
    if not lines or not lines[0].lstrip("\ufeff").startswith("#EXTM3U"):
        raise ValueError("Invalid merged playlist")
    starts = [i for i,line in enumerate(lines) if line.startswith("#EXTINF:")]
    if not starts:
        raise ValueError("Empty merged playlist")
    entries = {}
    uids = collections.Counter()
    for i,end in zip(starts, starts[1:] + [len(lines)]):
        header = lines[i].rstrip("\r\n")
        match = TITLE_PART.fullmatch(header)
        if not match:
            raise ValueError("Unsupported EXTINF")
        attrs = list(ATTR.finditer(match[1]))
        names = [m[1].lower() for m in attrs]
        if len(names) != len(set(names)):
            raise ValueError("Conflicting attributes")
        attrs = {m[1].lower():m for m in attrs}
        urls = [(j,lines[j].strip()) for j in range(i+1,end)
                if lines[j].strip() and not lines[j].lstrip().startswith("#")]
        if len(urls)!=1:
            raise ValueError("Unsupported playlist record")
        j,url=urls[0]
        name=match[2][1:].strip()
        key=dup.stream_key(name,url).hex()
        ids=dup.iplayer_ids(name,url)
        uids.update(ids)
        if key in entries:
            entries[key]=None
            continue
        group=attrs.get("group-title")
        epg=attrs.get("tvg-id")
        radio=attrs.get("radio")
        # Only ordinary TV plugin streams with an explicit EPG and groups.
        if not group or not epg or not url.startswith("plugin://") or (radio and radio[2].lower()=="true"):
            continue
        # Unknown inter-record directives cannot be discarded with a backup.
        if any(lines[x].strip() and not lines[x].startswith("#KODIPROP:") for x in range(i+1,j)):
            continue
        entries[key]=dict(i=i,j=j,name=name,epg=epg[2],groups=set(group[2].split(";"))-{""},
                          span=group.span(2),uids=ids)
    return lines, {k:v for k,v in entries.items() if v and all(uids[u]==1 for u in v["uids"])}


def render(raw, rules):
    lines,entries=parse(raw)
    removed=set()
    used=set()
    applied={}
    for keeper,backups in rules.items():
        keys=[keeper]+list(backups)
        if len(keys)!=len(set(keys)) or used.intersection(keys):
            raise ValueError("Overlapping lineup rule")
        used.update(keys)
        if any(k not in entries for k in keys):
            continue
        if any(dup.protected_racing(entries[x]["name"]) for x in keys):
            continue
        k=entries[keeper]
        groups=set().union(*(entries[x]["groups"] for x in keys))
        if any(not g.strip() or any(c in g for c in ';"\r\n') for g in groups):
            continue
        a,b=k["span"]
        lines[k["i"]]=lines[k["i"]][:a]+";".join(sorted(groups))+lines[k["i"]][b:]
        for key in backups:
            e=entries[key]
            removed.update(range(e["i"],e["j"]+1))
        applied[keeper]=list(backups)
    return "".join(line for i,line in enumerate(lines) if i not in removed),applied


def state_path(store):
    return Path(store.path).parent / FILENAME


def config(store):
    with contextlib.closing(store.connect()) as db,db:
        db.execute("CREATE TABLE IF NOT EXISTS smart_lineup (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")
        row=db.execute("SELECT data FROM smart_lineup WHERE id=1").fetchone()
        return json.loads(row[0]) if row else {"enabled":False,"prepared":False,"rules":{},"seen":[],"omitted":[],"auto":False}


def save(store,state):
    with contextlib.closing(store.connect()) as db,db:
        db.execute("INSERT OR REPLACE INTO smart_lineup VALUES (1,?)",(json.dumps(state,sort_keys=True),))


@contextlib.contextmanager
def lock(store):
    import fcntl
    path=state_path(store).with_suffix(".lock")
    with path.open("a") as handle:
        try:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Smart lineup is updating. Try again shortly.")
        try:
            yield
        finally:
            fcntl.flock(handle,fcntl.LOCK_UN)


def atomic_write(path,text):
    if path.is_file() and path.read_bytes()==text.encode("utf-8"):
        return
    temp=None
    try:
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",newline="",dir=path.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,path)
    finally:
        if temp and temp.exists():
            temp.unlink()


def stamp(path):
    s=path.stat()
    return (s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def native_url(health):
    """Only the exact Merge-owned loopback endpoint, never an external URL."""
    base=health.slyguy_setting("http_url","")
    if not base:
        if health.slyguy_setting("http_method",True):
            # HTTP is configured but its service has not yet published an URL.
            raise RuntimeError("Waiting for IPTV Merge HTTP service.")
        return ""
    match=re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/",base)
    if not match or int(match[1])>65535:
        raise RuntimeError("Unrecognised IPTV Merge HTTP endpoint.")
    return base+"playlist.m3u8"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise RuntimeError("IPTV Merge endpoint redirected.")


def fetch_native(url):
    # Normal playlist GET, not /run_merge: Merge itself decides when to update.
    # Bypass proxies and disallow all redirects; no channel URLs are requested.
    opener=build_opener(ProxyHandler({}),NoRedirect())
    with opener.open(url,timeout=120) as response:
        if response.status!=200:
            raise RuntimeError("IPTV Merge playlist is unavailable.")
        raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise RuntimeError("Merged playlist is too large.")
    return raw


def original(health):
    health.merge_idle()
    addon=health.merge_addon()
    folder=Path(health.xbmcvfs.translatePath(addon.getAddonInfo("profile")))
    # Both native modes write the standard local file. In HTTP mode request
    # the original playlist through Merge's serialised GET to keep its lazy
    # automatic merge schedule alive after Kodi selects our local overlay.
    configured=health.slyguy_setting("output_dir","").strip()
    if configured and Path(health.xbmcvfs.translatePath(configured)).resolve()!=folder.resolve():
        raise RuntimeError("Smart lineup requires the standard local IPTV Merge output.")
    url=native_url(health)
    served=fetch_native(url) if url else None
    path=folder/"playlist.m3u8"
    before=stamp(path)
    if before[2]>MAX_BYTES:
        raise RuntimeError("Merged playlist is too large.")
    data=path.read_bytes()
    if before!=stamp(path) or (served is not None and served!=data):
        raise RuntimeError("Playlist changed while reading.")
    raw=data.decode("utf-8")
    if url:
        # HTTP merges do not set the legacy busy property. Require a complete
        # served file and the guide published after that playlist before use.
        guides=[p for p in (folder/"epg.xml",folder/"epg.xml.gz") if p.is_file()]
        if (len(guides)!=1 or guides[0].stat().st_mtime_ns<before[3]
                or before!=stamp(path) or url!=native_url(health)):
            raise RuntimeError("Waiting for the matching IPTV Merge guide.")
    health.merge_idle()
    return folder,path,before,raw


def client(health,folder,store):
    """Exactly one existing Omega instance, never modify its settings."""
    addon=health.xbmcaddon.Addon("pvr.iptvsimple")
    if not re.fullmatch(r"21\.\d+\.\d+(?:[-+~].*)?",addon.getAddonInfo("version")):
        raise RuntimeError("Smart lineup requires IPTV Simple 21.x.")
    clients=health.rpc("PVR.GetClients")["clients"]
    if len(clients)!=1 or clients[0].get("addonid")!="pvr.iptvsimple":
        raise RuntimeError("Exactly one IPTV Simple client is required.")
    c=clients[0]
    if type(c.get("instanceid")) is not int or type(c.get("clientid")) is not int:
        raise RuntimeError("Missing IPTV Simple identity.")
    settings=Path(health.xbmcvfs.translatePath(addon.getAddonInfo("profile")))/("instance-settings-{}.xml".format(c["instanceid"]))
    root=ET.parse(settings).getroot()
    values={e.get("id"):e.text or "" for e in root.findall("setting")}
    if values.get("m3uPathType")=="1":
        url=native_url(health)
        if not url or values.get("m3uUrl")!=url:
            raise RuntimeError("Unrecognised IPTV Simple playlist. No change made.")
        return c["clientid"],False
    if values.get("m3uPathType")!="0":
        raise RuntimeError("Select a local playlist in IPTV Simple.")
    current=Path(health.xbmcvfs.translatePath(values.get("m3uPath",""))).resolve()
    if current not in ((folder/"playlist.m3u8").resolve(),state_path(store).resolve()):
        raise RuntimeError("Unrecognised IPTV Simple playlist. No change made.")
    return c["clientid"], current==state_path(store).resolve()


def favourite_uids(health):
    result=set()
    for item in health.rpc("Favourites.GetFavourites",{"properties":["path","windowparameter"]})["favourites"]:
        path=item.get("windowparameter" if item.get("type")=="window" else "path")
        if not isinstance(path,str):
            raise RuntimeError("Cannot resolve favourites.")
        if "pvr:" not in unquote(path).casefold():
            continue
        m=re.fullmatch(r"pvr://channels/(tv|radio)/(?:\*|[^/]+@-?\d+)/(?:(\d+)@)?([A-Za-z0-9.-]+)_(\d+)\.pvr",path)
        if not m:
            raise RuntimeError("Cannot resolve PVR favourite.")
        if m[1]=="tv":
            result.add(int(m[4]))
    return result


def collect(health,store,folder,raw,cid,now,cancelled,progress):
    _,entries=parse(raw)
    rows=dup.read_rows(health,folder)
    counts=collections.Counter(r["stream_key"].hex() for r in rows if r.get("stream_key"))
    by_key={}
    for row in rows:
        if not row.get("stream_key") or row["provider"] not in PROVIDERS or row.get("customized"):
            continue
        key=row["stream_key"].hex()
        e=entries.get(key)
        if (not e or counts[key]!=1 or row["epg"]!=e["epg"] or set(row["groups"])!=e["groups"]):
            continue
        by_key[key]=row
    live=health.rpc("PVR.GetChannels",{"channelgroupid":"alltv","properties":health.FIELDS})["channels"]
    by_uid=collections.defaultdict(list)
    for c in live:
        if c["clientid"]==cid:
            by_uid[c["uniqueid"]].append(c)
    ids={i["channelid"] for i in live}
    names={}
    memberships,protected=dup.protections(health,live,ids,names)
    fav=favourite_uids(health)
    records=store.records()
    reserved={m["key"] for r in smart.Consolidation(store).rules().values() for m in [r["keeper"]]+r["backups"]}
    mapped={}
    for key,r in by_key.items():
        e=entries[key]
        candidates=[c for uid in e["uids"] for c in by_uid.get(uid,[])]
        visible=None
        if candidates:
            if len(candidates)!=1:
                continue
            c=candidates[0]
            if not health.eligible(c) or c["channel"]!=r["name"].strip() or c["channelid"] not in memberships:
                continue
            visible=c
        group_names={names[g] for g in memberships.get(visible["channelid"],())} if visible else set()
        # Kodi's all-TV group is known; all other Kodi-only memberships are protected.
        blocking=bool(e["uids"]&fav or (visible and visible["channelid"] in protected))
        extra=group_names-e["groups"]-{"All channels"}
        mapped[key]=dict(row=r,entry=e,live=visible,blocked=blocking or bool(extra),
                         groups=sorted(e["groups"]),reserved=key in reserved,
                         working=bool(visible and health.status(records.get(health.identity(visible)),now) in smart.WORKING),
                         source=smart.source_id(r))
    counts=collections.Counter(dup.duplicate_key(m["row"]["name"]) for m in mapped.values())
    wanted={m["entry"]["epg"] for m in mapped.values() if counts[dup.duplicate_key(m["row"]["name"])]>1}
    guides=[p for p in (folder/"epg.xml",folder/"epg.xml.gz") if p.is_file()]
    if len(guides)!=1 or not 0<=now-guides[0].stat().st_mtime<86400:
        raise RuntimeError("Fresh merged guide required.")
    guide=guides[0]
    guide_before=stamp(guide)
    signatures=dup.schedules(guide,wanted,now,cancelled,progress,dup._GUIDE_CACHE) if wanted else {}
    for m in mapped.values():
        m["sig"]=signatures.get(m["entry"]["epg"])
    return mapped,guide,guide_before


def validate_live(health,store,folder,mapped,active,cid):
    """Check the same exact source, keeper evidence and Kodi protections again."""
    live=health.rpc("PVR.GetChannels",{"channelgroupid":"alltv","properties":health.FIELDS})["channels"]
    by_uid=collections.defaultdict(list)
    for c in live:
        if c["clientid"]==cid:
            by_uid[c["uniqueid"]].append(c)
    names={}
    memberships,protected=dup.protections(health,live,{c["channelid"] for c in live},names)
    fav=favourite_uids(health)
    records=store.records()
    rows=collections.defaultdict(list)
    for r in dup.read_rows(health,folder):
        if r.get("stream_key"):
            rows[r["stream_key"].hex()].append(r)
    now=int(time.time())
    for k,backups in active.items():
        for key in [k]+backups:
            m=mapped[key]
            matches=rows[key]
            if (len(matches)!=1 or matches[0].get("customized") or smart.source_id(matches[0])!=m["source"]
                    or matches[0]["epg"]!=m["entry"]["epg"] or set(matches[0]["groups"])!=set(m["groups"])):
                raise RuntimeError("Provider identity or groups changed.")
            candidates=[c for uid in m["entry"]["uids"] for c in by_uid.get(uid,[])]
            if m["live"]:
                if (len(candidates)!=1 or not health.eligible(candidates[0])
                        or health.identity(candidates[0])!=health.identity(m["live"])):
                    raise RuntimeError("Kodi channel identity changed.")
            elif candidates:
                # An apparently absent backup became visible: reconsider with
                # its current memberships before suppressing it.
                raise RuntimeError("Kodi lineup changed; retry.")
            if key==k:
                if not candidates or health.status(records.get(health.identity(candidates[0])),now) not in smart.WORKING:
                    raise RuntimeError("Keeper needs fresh playback evidence.")
            else:
                if m["entry"]["uids"]&fav:
                    raise RuntimeError("A backup is a favourite.")
                if candidates:
                    c=candidates[0]["channelid"]
                    if (c in protected or c not in memberships
                            or {names[g] for g in memberships[c]}-set(m["groups"])-{"All channels"}):
                        raise RuntimeError("A backup has protected Kodi groups.")

def member(m):
    return dict(source=m["source"],groups=m["groups"],epg=m["entry"]["epg"])


def valid_pair(k,b):
    return (not dup.protected_racing(k["row"].get("name"))
            and not dup.protected_racing(b["row"].get("name"))
            and k["working"] and not b["blocked"] and not b["reserved"]
            and k["source"] and b["source"] and k["source"]!=b["source"]
            and "slyguy.plex.live" in (k["row"]["provider"],b["row"]["provider"])
            and dup.duplicate_key(k["row"]["name"])==dup.duplicate_key(b["row"]["name"])
            and k["entry"]["epg"]!=b["entry"]["epg"]
            and bool(k["sig"]) and k["sig"]==b["sig"]
            and not (set(b["groups"])-set(k["groups"])-GROUPS))


def plan(mapped,state,preferences,review=False):
    """Existing rules fail open on changed identity/group/schedule/keeper health.
    New copies must have been observed in Kodi; never hide unseen favourite IDs.
    """
    approved=state["rules"]
    seen=set(state["seen"])
    omitted=set(state["omitted"])
    occupied={b for r in approved.values() for b in r["backups"]}
    rules={}
    active={}
    additions=0
    # Saved backups may be absent from Kodi only if our last export omitted them.
    for k,r in approved.items():
        keeper=mapped.get(k)
        if not keeper or member(keeper)!=r["keeper"]:
            continue
        for b,expected in r["backups"].items():
            backup=mapped.get(b)
            if (backup and member(backup)==expected and valid_pair(keeper,backup)
                    and (backup["live"] or b in omitted)):
                active.setdefault(k,[]).append(b)
    groups=collections.defaultdict(list)
    for key,m in mapped.items():
        if m["sig"]:
            groups[(dup.duplicate_key(m["row"]["name"]),m["sig"])].append(key)
    for keys in groups.values():
        if len(keys)<2:
            continue
        previous={preferences[mapped[x]["source"]] for x in keys if mapped[x]["source"] in preferences}
        saved=[x for x in keys if x in approved]
        if saved:
            candidates=saved if len(saved)==1 else []
        elif review and len(previous)<=1:
            candidates=[x for x in keys if mapped[x]["working"] and (not previous or mapped[x]["source"] in previous)]
            candidates.sort(key=lambda x:dup.test_rank(mapped[x]["row"]))
            candidates=candidates[:1]
        else:
            candidates=[]
        if len(candidates)!=1:
            continue
        k=candidates[0]
        keeper=mapped[k]
        if k in occupied or (k in approved and member(keeper)!=approved[k]["keeper"]):
            continue
        for b in keys:
            if b==k or b in approved or b in occupied:
                continue
            backup=mapped[b]
            if not backup["live"] or not valid_pair(keeper,backup):
                continue
            if not review and (not state["auto"] or b in seen or k not in approved):
                continue
            rules.setdefault(k,dict(keeper=member(keeper),backups={} ))["backups"][b]=member(backup)
            occupied.add(b)
            active.setdefault(k,[]).append(b)
            additions+=1
    return rules,active,additions


def update(health,store,review=False,d=None,monitor=None):
    with lock(store):
        state=config(store)
        folder,path,prior,raw=original(health)
        cid,selected=client(health,folder,store)
        out=state_path(store)
        if not state["prepared"]:
            if not review:
                return
            atomic_write(out,raw)
            state["prepared"]=True
            save(store,state)
        if review and not selected:
            return "Select the prepared smart playlist in the existing IPTV Simple instance first."
        if not selected or not state["enabled"] and not review:
            atomic_write(out,raw)
            state["omitted"]=[]
            save(store,state)
            return "mirror"
        scan_cancelled=False
        try:
            if health.slyguy_setting("disable_groups",False):
                raise RuntimeError("IPTV Merge groups disabled.")
            hidden={x.strip() for x in health.slyguy_setting("hide_groups","").split(";") if x.strip()}
            now=int(time.time())
            cancelled=(lambda:monitor.abortRequested() or health.xbmc.Player().isPlaying()) if monitor else (lambda:False)
            progress=lambda pct,msg:None
            if review:
                dialog=health.xbmcgui.DialogProgress()
                dialog.create(TITLE,"Comparing the local guide. No streams opened.")
                try:
                    mapped,guide,guide_stamp=collect(health,store,folder,raw,cid,now,dialog.iscanceled,dialog.update)
                finally:
                    scan_cancelled=dialog.iscanceled()
                    dialog.close()
                if scan_cancelled:
                    return "Scan cancelled. No changes."
            else:
                mapped,guide,guide_stamp=collect(health,store,folder,raw,cid,now,cancelled,progress)
            if hidden:
                for m in mapped.values():
                    if hidden.intersection(m["groups"]):
                        m["blocked"]=True
                        m["working"]=False
            new,active,count=plan(mapped,state,smart.Register(store).preferences(),review)
            if review:
                if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
                    raise RuntimeError("Stop playback before applying.")
                if not count:
                    return "No new verified Plex/Samsung backups to consolidate."
                if not d.yesno(TITLE,"Consolidate {} additional matching-guide backups, preserving country and category groups? Original streams remain in IPTV Merge. No playback tests.".format(count)):
                    return "No changes."
            health.merge_idle()
            if cancelled() or stamp(path)!=prior or stamp(guide)!=guide_stamp or health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
                raise RuntimeError("Original playlist or guide changed; retry.")
            # Recheck protections after the potentially lengthy EPG scan and
            # user confirmation. Refuse if a setting or identity changed.
            if client(health,folder,store)!=(cid,True) or health.slyguy_setting("disable_groups",False):
                raise RuntimeError("IPTV Simple or group settings changed.")
            if hidden!={x.strip() for x in health.slyguy_setting("hide_groups","").split(";") if x.strip()}:
                raise RuntimeError("Hidden group settings changed.")
            validate_live(health,store,folder,mapped,active,cid)
            health.merge_idle()
            if stamp(path)!=prior or stamp(guide)!=guide_stamp:
                raise RuntimeError("Playlist or guide changed.")
            result,applied=render(raw,active)
            if applied!=active:
                raise RuntimeError("Could not verify all planned entries.")
            for k,r in new.items():
                state["rules"].setdefault(k,dict(keeper=r["keeper"],backups={} ))["backups"].update(r["backups"])
            state["enabled"]=True
            state["seen"]=sorted(set(state["seen"])|{k for k,m in mapped.items() if m["live"]})
            state["omitted"]=sorted(b for bs in applied.values() for b in bs)
            state["last"]=dict(checked=now,omitted=len(state["omitted"]),new=count)
            # Save before publishing. If write fails, fallback retains all original entries.
            save(store,state)
            atomic_write(out,result)
            return "{} backups omitted | {} new rules. IPTV Simple refreshes its lineup on its normal refresh interval.".format(len(state["omitted"]),count)
        except Exception:
            if scan_cancelled:
                return "Scan cancelled. No changes."
            # Always prefer the complete latest original over an uncertain curated file.
            folder,path,prior,raw=original(health)
            atomic_write(out,raw)
            state["omitted"]=[]
            state["last"]=dict(checked=int(time.time()),omitted=0,new=0)
            save(store,state)
            raise


def rollback_instruction(health):
    url=native_url(health)
    if url:
        return "Remote path (Internet address), M3U playlist URL:\n"+url
    return "Local M3U playlist path:\n"+NATIVE


def menu(health,store,d):
    while True:
        state=config(store)
        choice=d.select(TITLE,["Prepare smart playlist / setup instructions",
                              "Review and apply Plex / Samsung consolidation",
                              "Automatic new matching copies: "+("ON" if state["auto"] else "OFF"),
                              "Last smart lineup result",
                              "Restore a keeper’s backups",
                              "Restore all original copies / disable consolidation"])
        if choice<0:
            return False
        try:
            if choice==0:
                with lock(store):
                    folder,path,_,raw=original(health)
                    _,selected=client(health,folder,store)
                    if not selected or not state["enabled"]:
                        atomic_write(state_path(store),raw)
                        state["prepared"]=True
                        save(store,state)
                d.ok(TITLE,"Prepared. In IPTV Simple's EXISTING instance, change only the local M3U playlist path to:\n"+
                     SOURCE+"\nKeep the EPG and existing instance. For rollback select:\n"+rollback_instruction(health))
            elif choice==1:
                if not state["prepared"]:
                    d.ok(TITLE,"Prepare the playlist first.")
                    continue
                d.ok(TITLE,update(health,store,True,d) or "No changes.")
            elif choice==2:
                with lock(store):
                    state=config(store)
                    if not state["enabled"] or not state["rules"]:
                        d.ok(TITLE,"Apply verified rules before enabling automation.")
                        continue
                    if d.yesno(TITLE,"{} automatic new matching copies? Existing approved rules remain. New copies must match current schedules and a working keeper.".format("Disable" if state["auto"] else "Enable")):
                        state["auto"]=not state["auto"]
                        save(store,state)
            elif choice==3:
                last=state.get("last",{})
                d.ok(TITLE,"{} saved rules | {} omitted in last successful export. IPTV Simple refresh may still be pending.".format(len(state["rules"]),last.get("omitted",0)))
            elif choice==4:
                keys=list(state["rules"])
                if not keys:
                    d.ok(TITLE,"No saved overlay rules.")
                    continue
                # Names are read from original file, never expose playback URLs.
                _,_,_,raw=original(health)
                _,entries=parse(raw)
                chosen=d.select("Restore backups",[entries.get(k,{}).get("name","Unavailable keeper")+" | "+str(len(state["rules"][k]["backups"]))+" backups" for k in keys])
                if chosen<0 or not d.yesno(TITLE,"Restore this keeper's backups? They will not be automatically approved again."):
                    continue
                with lock(store):
                    state=config(store)
                    rule=state["rules"].pop(keys[chosen],None)
                    if rule:
                        state["seen"]=sorted(set(state["seen"])|set(rule["backups"]))
                    # Restore the complete original immediately; other rules
                    # can be reapplied by the service after the next idle check.
                    _,_,_,raw=original(health)
                    atomic_write(state_path(store),raw)
                    state["omitted"]=[b for b in state["omitted"] if not rule or b not in rule["backups"]]
                    state["last"]=dict(checked=int(time.time()),omitted=0,new=0)
                    save(store,state)
                d.ok(TITLE,"Copies restored. Other rules are reconsidered on the next idle refresh.")
            elif choice==5:
                if not d.yesno(TITLE,"Restore all original merged copies and disable Smart lineup? The original provider settings remain unchanged."):
                    continue
                with lock(store):
                    folder,path,_,raw=original(health)
                    state.update(enabled=False,auto=False,rules={},omitted=[],last=dict(checked=int(time.time()),omitted=0,new=0))
                    atomic_write(state_path(store),raw)
                    save(store,state)
                d.ok(TITLE,"Original copies restored in Smart lineup. To stop using the overlay entirely, restore IPTV Simple's original source:\n"+rollback_instruction(health))
        except Exception as exc:
            d.ok(TITLE,"Smart lineup stopped safely. "+str(exc))
