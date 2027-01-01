"""Blinkie Transfer: full local backup delegation, portable private cloud settings.

Portable transfers are a narrow JSON schema, not a zip of userdata. Source
identities are hashed without device-specific playlist numbers. Never upload
provider DBs, URLs, credentials, arbitrary files or Monty data.
"""
import base64
import collections
from contextlib import closing
import hashlib
import json
import re
import sqlite3
import time
from pathlib import Path
import urllib.request
import urllib.error
import urllib.parse

MAX_BYTES = 750_000
MAX_ROWS = 10000
TITLE = "Blinkie Transfer"
BACKUP_ADDON = "script.xbmcbackup"
REPOSITORY = "Spankman/Blinkie-Backup"
# A dedicated private GitHub App must be provisioned by the owner, with
# Contents read/write on only the private backup repository. Never use Monty's app.
CLIENT_ID = ""
API = "https://api.github.com/repos/" + REPOSITORY
FILE = "/contents/blinkie-transfer-v1.json"
HEX = re.compile(r"[0-9a-f]{64}")
ADDON = re.compile(r"[a-zA-Z0-9._-]{1,100}")
SKIN_KEYS = ("BlinkieMovies", "BlinkieTVShows", "BlinkieSports", "BlinkieLiveTV",
             "BlinkieMusic", "BlinkieShortcut1", "BlinkieShortcut2")
BOOL_KEYS = ("BlinkieLiveTVPreview", "BlinkieReduceMotion", "BlinkieUseKodiFanart")
HEALTH_STATES = {"played","confirmed","unavailable"}
TEST_STATES = {"played","audio","signal","timeout","failed","pending","interrupted"}
CHECKPOINT_STATES = {"played","audio","signal","timeout","failed"}

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",",":"),ensure_ascii=True).encode()

def stable_key(provider, name, epg, url):
    return hashlib.sha256(canonical([provider,name,epg,url])).hexdigest()

def allowed_providers():
    import default
    return {key for _,key in default.SOURCES + default.SUBSCRIPTIONS} | {
        "slyguy.samsung.tv.plus","plugin.video.au.freeview","plugin.video.nz.freeview","plugin.program.blinkie.kayo.groups"}

def read_channel_rows(health, profile, providers):
    """Read local Merge DB, hash raw inputs in memory; never export a slug or URL."""
    health.merge_idle()
    by_slug={r["slug"]:r for r in health.merge_rows()}
    result=[]
    with closing(sqlite3.connect((profile/"data.db").resolve().as_uri()+"?mode=ro",uri=True,timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        data=db.execute("""SELECT c.slug,c.epg_id,c.groups,c.custom,c.is_live,c.url,p.path,p.source_type,
            o.fields,o.attribs,o.properties,o.headers
            FROM channel c JOIN playlist p ON c.playlist_id=p.id
            LEFT JOIN "override" o ON o.slug=c.slug WHERE c.radio=0 AND p.enabled=1""")
        import duplicates, default
        for slug,epg,groups,custom,live,url,provider,kind,fields,attrs,props,headers in data:
            r=by_slug.get(slug)
            if not r or kind!=2 or provider not in providers or custom or not live:
                continue
            aliases=next((group for group in default.ALIASES if provider in group), {provider})
            if not isinstance(url,str) or urllib.parse.urlsplit(url).scheme!="plugin" or urllib.parse.urlsplit(url).netloc not in aliases:
                continue
            override=json.loads(fields or "{}")
            # Existing visible-only native override is safe. Other customizations
            # need the full local backup, not a guessed portable restoration.
            if set(override)-{"visible"} or any(json.loads(v or "{}") for v in (attrs,props,headers)):
                continue
            groups=json.loads(groups or "[]")
            if not isinstance(groups,list) or not all(isinstance(g,str) for g in groups):
                continue
            r.update(groups=frozenset(groups),key=stable_key(provider,r["name"],epg,url),provider=provider,
                     stream_key=duplicates.stream_key(r["name"],url))
            result.append(r)
            if len(result)>MAX_ROWS:
                raise ValueError("Too many source rows for a portable backup.")
    health.merge_idle()
    counts=collections.Counter(r["key"] for r in result)
    return {r["key"]:r for r in result if counts[r["key"]]==1}

def matched_rows(health, store, profile, rows):
    import duplicates
    channels=health.channels()
    client=duplicates.simple_client(health,profile)
    index,collisions=duplicates.playlist_identities(profile/"playlist.m3u8")
    visible=[r for r in rows.values() if r["visible"]]
    duplicates.match_channels(visible,channels,health,store.records(),int(time.time()),index,collisions,client)
    return channels

def _pair(value, states, now):
    return (isinstance(value,list) and len(value)==2 and isinstance(value[0],str) and value[0] in states and
            type(value[1]) is int and 0<=value[1]<=now+60)

def shortcut_ok(v):
    return isinstance(v,str) and bool(ADDON.fullmatch(v)) and (
        v=="favourites" or v.startswith(("plugin.","script.","resource.","slyguy.")))

def validate(data, providers, now=None):
    import appearance
    now=int(time.time() if now is None else now)
    if not isinstance(data,dict) or set(data)!={"version","created","providers","palette","shortcuts","flags","channels"} or data["version"]!=1:
        raise ValueError("Unsupported portable backup format.")
    if type(data["created"]) is not int or not 0<data["created"]<=now+60:
        raise ValueError("Invalid backup date.")
    if not isinstance(data["providers"],list) or not all(isinstance(v,str) for v in data["providers"]) or len(data["providers"])!=len(set(data["providers"])) or not set(data["providers"])<=providers:
        raise ValueError("Unrecognised provider list.")
    if not isinstance(data["palette"],str) or data["palette"] not in appearance.FOCUS_HUES:
        raise ValueError("Invalid appearance palette.")
    shortcuts,flags=data["shortcuts"],data["flags"]
    if not isinstance(shortcuts,dict) or set(shortcuts)!=set(SKIN_KEYS) or any(not isinstance(v,str) or (v and not shortcut_ok(v)) for v in shortcuts.values()):
        raise ValueError("Invalid shortcut target.")
    if not isinstance(flags,dict) or set(flags)!=set(BOOL_KEYS) or any(type(v) is not bool for v in flags.values()):
        raise ValueError("Invalid skin flags.")
    rows=data["channels"]
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:
        raise ValueError("Invalid channel list.")
    seen=set()
    for row in rows:
        if (not isinstance(row,dict) or set(row)!={"key","pause","health","test","checkpoint"}
                or not isinstance(row["key"],str) or not HEX.fullmatch(row["key"]) or row["key"] in seen
                or type(row["pause"]) is not bool
                or (row["health"] is not None and not _pair(row["health"],HEALTH_STATES,now))
                or (row["test"] is not None and not _pair(row["test"],TEST_STATES,now))
                or (row["checkpoint"] is not None and (not isinstance(row["checkpoint"],str) or row["checkpoint"] not in CHECKPOINT_STATES))):
            raise ValueError("Invalid or duplicate channel evidence.")
        seen.add(row["key"])
    if len(canonical(data))>MAX_BYTES:
        raise ValueError("Portable backup exceeds size limit.")
    return data

def pack(data, providers):
    validate(data,providers)
    return canonical({"data":data,"sha256":hashlib.sha256(canonical(data)).hexdigest()})

def unpack(raw, providers):
    if len(raw)>MAX_BYTES+256:
        raise ValueError("Backup exceeds size limit.")
    envelope=json.loads(raw)
    if not isinstance(envelope,dict) or set(envelope)!={"data","sha256"}:
        raise ValueError("Invalid backup envelope.")
    if envelope["sha256"]!=hashlib.sha256(canonical(envelope["data"])).hexdigest():
        raise ValueError("Backup checksum mismatch.")
    return validate(envelope["data"],providers)

def capture(health, store, profile, providers, palette, shortcuts, flags, registered):
    import duplicates
    rows=read_channel_rows(health,profile,providers)
    matched_rows(health,store,profile,rows)
    paused={(slug,fingerprint) for slug,fingerprint,*_ in store.paused()}
    records,attempts,checkpoint=store.records(),store.duplicate_attempts(),store.ready_checkpoint()
    result=[]
    for key,r in rows.items():
        ident=health.identity(r["channel"]) if r.get("channel") else None
        p=not r["visible"] and (r["slug"],r["fingerprint"]) in paused
        h,t=records.get(ident),attempts.get(ident)
        saved=checkpoint.get(ident)
        c=saved[1] if saved and saved[0]==duplicates.cleanup_source(r) else None
        if p or h or t or c:
            result.append({"key":key,"pause":p,"health":list(h) if h else None,
                           "test":list(t) if t else None,"checkpoint":c})
    return validate({"version":1,"created":int(time.time()),"providers":sorted(set(registered)&providers),
                     "palette":palette,"shortcuts":shortcuts,"flags":flags,"channels":result},providers)

def restore_channels(data, health, store, profile, providers):
    """Restore only exact, unambiguous, current source matches. Native hides
    obey the existing favourite and group guards; no writes to provider DB."""
    import duplicates
    rows=read_channel_rows(health,profile,providers)
    channels=matched_rows(health,store,profile,rows)
    relevant={r["channel"]["channelid"] for r in rows.values() if r.get("channel")}
    import lineup
    names={}
    memberships,protected=duplicates.protections(health,channels,relevant,names)
    allowed={duplicates.normalized(g) for g in lineup.GROUPS|{"All channels"}}
    result={"restored":0,"paused":0,"already_paused":0,"skipped":0}
    old=store.records()
    for rec in data["channels"]:
        r=rows.get(rec["key"])
        if not r:
            result["skipped"]+=1
            continue
        if rec["pause"] and not r["visible"]:
            result["already_paused"]+=1
            continue
        c=r.get("channel")
        if not c:
            result["skipped"]+=1
            continue
        ident=health.identity(c)
        if rec["pause"]:
            cid=c["channelid"]
            # A source's current protected/unknown groups cannot be assumed
            # equivalent across devices. Only standard known group membership.
            if (cid in protected or not memberships.get(cid)
                    or duplicates.protected_racing(r["name"]) or health.RACING.search(r["name"])
                    or health.status(old.get(ident)) in ("played","confirmed")
                    or any(duplicates.normalized(g) not in allowed or duplicates.normalized(g)=="horse racing" for g in r["groups"])
                    or any(duplicates.normalized(names.get(g,"")) not in allowed or duplicates.normalized(names.get(g,""))=="horse racing"
                           for g in memberships[cid])):
                result["skipped"]+=1
                continue
            # A full merge layout must already exist. Native visibility toggle
            # verifies exact current slug/fingerprint. Journal before change.
            health.merge_idle()
            health.checked_channel(c)
            store.remember_pause(r)
            health.toggle_merge(r,False)
            result["paused"]+=1
            continue
        # Imported test evidence is historical on this hardware. Never seed
        # current device's working-keeper proof or automatic cleanup counters.
        result["restored"]+=1
    return result

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def api_request(url, token=None, payload=None, method=None, form=False):
    if url not in (API,API+FILE,"https://github.com/login/device/code","https://github.com/login/oauth/access_token"):
        raise ValueError("Unexpected transfer endpoint.")
    headers={"Accept":"application/json","User-Agent":"Blinkie-Transfer"}
    if token:
        if not re.fullmatch(r"ghu_[A-Za-z0-9_]{20,255}",token):
            raise ValueError("Invalid dedicated app credential.")
        headers["Authorization"]="Bearer "+token
    body=None
    if payload is not None:
        body=urllib.parse.urlencode(payload).encode() if form else canonical(payload)
        headers["Content-Type"]="application/x-www-form-urlencoded" if form else "application/json"
    req=urllib.request.Request(url,data=body,headers=headers,method=method)
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.ProxyHandler({}))
    try:
        with opener.open(req,timeout=20) as response:
            raw=response.read(2*MAX_BYTES+1)
        if len(raw)>2*MAX_BYTES:
            raise ValueError("Oversized GitHub response.")
        return json.loads(raw)
    except urllib.error.HTTPError as exc:
        if exc.code==404 and url==API+FILE and method in (None,"GET"):
            return None
        raise ValueError("GitHub transfer denied or unavailable.") from None

def private_repo(token, request=api_request):
    repo=request(API,token=token)
    if (not isinstance(repo,dict) or repo.get("full_name")!=REPOSITORY or repo.get("private") is not True
            or repo.get("visibility")!="private" or repo.get("default_branch")!="main"):
        raise ValueError("Backup destination is not the approved private repository.")
    return repo

def upload(raw,token,request=api_request):
    if len(raw)>MAX_BYTES+256:
        raise ValueError("Backup too large.")
    private_repo(token,request)
    previous=request(API+FILE,token=token)
    body={"message":"Blinkie portable backup","content":base64.b64encode(raw).decode(),"branch":"main"}
    if previous is not None:
        sha=previous.get("sha")
        if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{40}",sha):
            raise ValueError("Invalid current backup revision.")
        body["sha"]=sha
    result=request(API+FILE,token=token,payload=body,method="PUT")
    if not isinstance(result,dict) or not isinstance(result.get("content"),dict):
        raise ValueError("GitHub did not confirm the backup.")

def download(token,request=api_request):
    private_repo(token,request)
    result=request(API+FILE,token=token)
    if not isinstance(result,dict) or result.get("encoding")!="base64" or not isinstance(result.get("content"),str):
        raise ValueError("No supported portable backup found.")
    return base64.b64decode("".join(result["content"].splitlines()),validate=True)

def pair(gui, monitor):
    if not CLIENT_ID:
        raise ValueError("Private GitHub backup pairing is not provisioned yet. Use the local full backup meanwhile.")
    device_url="https://github.com/login/device/code"
    token_url="https://github.com/login/oauth/access_token"
    r=api_request(device_url,payload={"client_id":CLIENT_ID},form=True,method="POST")
    code,device=r.get("user_code"),r.get("device_code")
    if (r.get("verification_uri")!="https://github.com/login/device" or not isinstance(code,str)
            or not re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4}",code) or not isinstance(device,str)
            or not re.fullmatch(r"[A-Za-z0-9_-]{20,256}",device)):
        raise ValueError("Invalid pairing response.")
    interval,expires=r.get("interval"),r.get("expires_in")
    if type(interval) is not int or not 1<=interval<=60 or type(expires) is not int or not 1<=expires<=1800:
        raise ValueError("Invalid pairing timing.")
    d=gui.DialogProgress()
    d.create(TITLE,"On your phone open github.com/login/device and enter "+code)
    end=time.monotonic()+expires
    try:
        while time.monotonic()<end:
            for _ in range(interval):
                if d.iscanceled() or monitor.waitForAbort(1):
                    return None
            if time.monotonic()>=end:
                break
            result=api_request(token_url,payload={"client_id":CLIENT_ID,"device_code":device,
                "grant_type":"urn:ietf:params:oauth:grant-type:device_code"},method="POST",form=True)
            if result.get("error")=="slow_down":
                interval+=5
            elif result.get("error")=="authorization_pending":
                continue
            elif not result.get("error"):
                token=result.get("access_token")
                if isinstance(token,str) and re.fullmatch(r"ghu_[A-Za-z0-9_]{20,255}",token):
                    return token
            else:
                break
        raise ValueError("Device pairing expired or was declined.")
    finally:
        d.close()

def apply_appearance(base,xbmc,profile):
    import appearance
    prefix=appearance.PREFIX
    if base==appearance.DEFAULT:
        xbmc.executebuiltin("Skin.Reset("+prefix+"Custom)",True)
        return
    p=appearance.palette(base)
    appearance.write_tiles(profile/"appearance"/("v1-"+base),p)
    for role,value in p.items():
        xbmc.executebuiltin("Skin.SetString("+prefix+role+","+appearance.argb(value)+")",True)
    xbmc.executebuiltin("Skin.SetString("+prefix+"Overlay,FF"+base+")",True)
    for role,name in (("Tile","tile"),("FocusTile","focus"),("Panel","panel"),("Bar","bar")):
        path="special://profile/addon_data/script.blinkie.setup/appearance/v1-"+base+"/"+name+".png"
        xbmc.executebuiltin("Skin.SetString("+prefix+role+","+path+")",True)
    xbmc.executebuiltin("Skin.SetBool("+prefix+"Custom)",True)

def full_local(restore, setup, xbmc, d):
    if not d.yesno(TITLE,("Restore replaces Kodi settings from a trusted backup. Back up the destination first. " if restore else
                        "Full local backups may contain account data. Use only your own USB stick or trusted home network. ")
                       +"Kodi's official Backup add-on will open. Choose Restore and select your archive if restoring; otherwise configure a private destination, select all file categories and choose Backup. Continue?"):
        return
    setup.install(BACKUP_ADDON)
    # The native menu allows archive/sets selection instead of guessing paths.
    xbmc.executebuiltin("RunScript("+BACKUP_ADDON+")")

def launch(restore=False):
    import xbmc, xbmcgui, xbmcaddon, xbmcvfs
    import default as setup
    import health, appearance
    d=xbmcgui.Dialog()
    choice=d.select("Restore Blinkie" if restore else "Back up Blinkie",
                    ["Full local Kodi "+("restore" if restore else "backup")+" (USB / home network)",
                     "Private GitHub portable "+("restore" if restore else "backup")])
    if choice<0:
        return
    try:
        if xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers") or setup.merge_busy():
            raise ValueError("Stop playback and finish any IPTV Merge before continuing.")
        if choice==0:
            full_local(restore,setup,xbmc,d)
            return
        token=pair(xbmcgui,xbmc.Monitor())
        if not token:
            return
        providers=allowed_providers()
        store=health.Store()
        profile=setup.merge_profile()
        registry=setup.registrations()
        if restore:
            data=unpack(download(token),providers)
            missing=set(data["providers"])-set(registry)
            if missing:
                d.ok(TITLE,"First configure the same source apps and regions on this box, then run IPTV Merge. Missing: "+", ".join(sorted(missing)))
                return
            if not d.yesno(TITLE,"Restore matching published local channel records and appearance? Unmatched, favourite and ambiguous source entries will be skipped. No passwords, provider sessions, unrelated Kodi add-ons or Monty data are imported."):
                return
            result=restore_channels(data,health,store,profile,providers)
            target=Path(xbmcvfs.translatePath(xbmcaddon.Addon("script.blinkie.setup").getAddonInfo("profile")))
            apply_appearance(data["palette"],xbmc,target)
            for key,value in data["shortcuts"].items():
                if value and (value=="favourites" or setup.installed(value)):
                    xbmc.executebuiltin("Skin.SetString("+key+","+value+")",True)
                elif not value:
                    xbmc.executebuiltin("Skin.Reset("+key+")",True)
            for key,value in data["flags"].items():
                xbmc.executebuiltin(("Skin.SetBool(" if value else "Skin.Reset(")+key+")",True)
            msg="Restored matching records: {restored}; paused: {paused}; already hidden: {already_paused}; skipped: {skipped}.".format(**result)
            if result["paused"]:
                health.offer_merge(d,msg+" Run IPTV Merge now?")
            else:
                d.ok(TITLE,msg)
        else:
            if not d.yesno(TITLE,"Send only compatible channel-identity digests, health/test states, approved source IDs and appearance/shortcut IDs to your dedicated private backup repository? Full Kodi configuration, credentials and provider sessions stay local."):
                return
            palette=appearance.DEFAULT
            if xbmc.getCondVisibility("Skin.HasSetting(BlinkieAppearanceCustom)"):
                palette=xbmc.getInfoLabel("Skin.String(BlinkieAppearanceBackground)")[2:].upper()
            shortcuts={k:xbmc.getInfoLabel("Skin.String("+k+")") for k in SKIN_KEYS}
            shortcuts={k:v if shortcut_ok(v) else "" for k,v in shortcuts.items()}
            flags={k:xbmc.getCondVisibility("Skin.HasSetting("+k+")") for k in BOOL_KEYS}
            data=capture(health,store,profile,providers,palette,shortcuts,flags,registry)
            upload(pack(data,providers),token)
            d.ok(TITLE,"Private portable backup saved. "+str(len(data["channels"]))+" exact source records. Original box unchanged.")
    except Exception as exc:
        # Never log or display raw transport exceptions (could contain URL/data).
        d.ok(TITLE,str(exc) if isinstance(exc,ValueError) else "Transfer stopped safely. Check your source setup and retry; any completed native pauses remain reversible.")
