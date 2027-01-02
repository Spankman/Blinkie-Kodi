"""Real Linux Kodi Omega lab. No user profile, provider access or deployment.
The local Merge-shaped fixture is synthetic, not the actual IPTV Merge service.
The container is network-isolated and only loopback HTTP/RPC is used.
"""
import codecs
import datetime as dt
import http.server
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
import zipfile

RESULTS=None
PACKAGES=None
HOME=Path.home()
PROFILE=HOME/".kodi"/"userdata"
ADDONS=HOME/".kodi"/"addons"
COUNT=2171
BASE=2084
PORT=8097
RPC_PORT=9090
RPC_TIMEOUT=8
RPC_MAX_BYTES=8*1024*1024
groups=["Australia","Canada","New Zealand","United Kingdom","United States"]
report={"scope":"Real Linux Kodi + native PVR, synthetic Merge-shaped local HTTP fixture; not Android or actual provider integration","checks":{}}

def save_report():
    # Persist progress before blocking calls, even if CI later terminates the container.
    tmp=RESULTS/"report.json.tmp"
    tmp.write_text(json.dumps(report,indent=2))
    tmp.replace(RESULTS/"report.json")

def phase(name):
    report["phase"]=name
    save_report()
    print("lab phase:",name,flush=True)

def check(name, condition, value=None):
    report["checks"][name]={"passed":bool(condition),"value":value}
    save_report()
    print(name, condition, value, flush=True)
    if not condition:
        raise AssertionError(name)

def eventually(call, pred=lambda x: bool(x), seconds=90):
    until=time.monotonic()+seconds
    last=None
    while time.monotonic()<until:
        try:
            last=call()
            if pred(last): return last
        except Exception as exc:
            last=repr(exc)
        time.sleep(2)
    raise RuntimeError("condition timed out: "+str(last)[:700])

def rpc(method,params=None):
    # Omega's HTTP server requires a non-loopback network interface. The native
    # JSON-RPC TCP server supports localhost in the --network none sandbox.
    payload={"jsonrpc":"2.0","id":1,"method":method}
    if params is not None: payload["params"]=params
    deadline=time.monotonic()+RPC_TIMEOUT
    decoder=json.JSONDecoder()
    utf8=codecs.getincrementaldecoder("utf-8")()
    pending=""
    received=0
    with socket.create_connection(("127.0.0.1",RPC_PORT),timeout=RPC_TIMEOUT) as conn:
        conn.sendall(json.dumps(payload).encode("utf-8"))
        while True:
            pending=pending.lstrip()
            if pending:
                try:
                    data,end=decoder.raw_decode(pending)
                except json.JSONDecodeError:
                    pass  # A TCP chunk need not contain a complete JSON object.
                else:
                    pending=pending[end:]
                    if not isinstance(data,dict) or data.get("jsonrpc")!="2.0":
                        raise RuntimeError("Invalid native JSON-RPC message")
                    if "id" not in data and isinstance(data.get("method"),str):
                        continue  # Unsolicited Kodi announcement.
                    if data.get("id")!=payload["id"]:
                        raise RuntimeError("Unexpected native JSON-RPC response ID")
                    if "error" in data: raise RuntimeError(str(data["error"]))
                    if "result" not in data: raise RuntimeError("Missing JSON-RPC result")
                    return data["result"]
            remaining=deadline-time.monotonic()
            if remaining<=0: raise TimeoutError("Native JSON-RPC response timed out")
            conn.settimeout(remaining)
            chunk=conn.recv(65536)
            if not chunk: raise ConnectionError("Native JSON-RPC response ended early")
            received+=len(chunk)
            if received>RPC_MAX_BYTES: raise RuntimeError("Native JSON-RPC response exceeds limit")
            pending+=utf8.decode(chunk)

def addon_enabled(addon):
    return rpc("Addons.GetAddonDetails",{"addonid":addon,"properties":["enabled"]})["addon"]["enabled"]

def enable(addon):
    if not addon_enabled(addon):
        rpc("Addons.SetAddonEnabled",{"addonid":addon,"enabled":True})
        eventually(lambda:addon_enabled(addon),seconds=30)

def channels():
    return rpc("PVR.GetChannels",{"channelgroupid":"alltv","properties":["channel","clientid","uniqueid"]})["channels"]

def write_settings(path, values, *, gui=False):
    root=ET.Element("settings",version="2")
    for k,v in values.items(): ET.SubElement(root,"setting",id=k).text=str(v)
    if gui:
        # Omega core settings include required ISubSettings sections. Omitting
        # either makes CSettings reset the entire file, including the RPC port.
        ET.SubElement(root,"resolutions")
        ET.SubElement(root,"viewstates")
    path.parent.mkdir(parents=True,exist_ok=True)
    ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)

def prepare():
    phase("prepare_profile")
    if PROFILE.exists(): raise RuntimeError("Lab requires a fresh isolated profile")
    PROFILE.mkdir(parents=True)
    ADDONS.mkdir(parents=True)
    phase("extract_candidate_packages")
    for name in ("skin.blinkie","script.blinkie.setup"):
        packages=list((PACKAGES/name).glob(name+"-*.zip"))
        if len(packages)!=1: raise RuntimeError("Expected exactly one candidate "+name)
        with zipfile.ZipFile(packages[0]) as package:
            package.extractall(ADDONS)
        report[name]=ET.parse(ADDONS/name/"addon.xml").getroot().get("version")
    phase("write_synthetic_settings_and_lineup")
    write_settings(PROFILE/"guisettings.xml",{
        "services.webserver":"false","services.esenabled":"true",
        "services.esallinterfaces":"false","services.zeroconf":"false",
        "lookandfeel.skin":"skin.estuary",
        "addons.unknownsources":"false","general.addonupdates":"2",
        "addons.updatemode":"0"
    },gui=True)
    advanced=ET.Element("advancedsettings")
    ET.SubElement(ET.SubElement(advanced,"jsonrpc"),"tcpport").text=str(RPC_PORT)
    ET.ElementTree(advanced).write(PROFILE/"advancedsettings.xml",encoding="utf-8",xml_declaration=True)
    folder=PROFILE/"addon_data/plugin.program.iptv.merge"
    folder.mkdir(parents=True)
    guide=folder/"epg.xml"
    playlist=folder/"playlist.m3u8"
    settings_dir=PROFILE/"addon_data/pvr.iptvsimple"
    write_settings(settings_dir/"instance-settings-1.xml",{
        "kodi_addon_instance_name":"Migrated Add-on Config","kodi_addon_instance_enabled":"false",
        "m3uPathType":"1","m3uUrl":""
    })
    write_settings(settings_dir/"instance-settings-2.xml",{
        "kodi_addon_instance_name":"IPTV Merge","kodi_addon_instance_enabled":"true",
        "m3uPathType":"1","m3uUrl":f"http://127.0.0.1:{PORT}/playlist.m3u8",
        "m3uPath":f"http://127.0.0.1:{PORT}/playlist.m3u8","m3uCache":"false",
        "m3uRefreshMode":"1","m3uRefreshIntervalMins":"5","epgPathType":"0","epgPath":str(guide),
        "epgCache":"false","startNum":"1"
    })
    lines=['#EXTM3U x-tvg-url="'+str(guide)+'"']
    tv=ET.Element("tv")
    now=dt.datetime.now(dt.timezone.utc).replace(minute=0,second=0,microsecond=0)
    def fmt(t): return t.strftime("%Y%m%d%H%M%S +0000")
    for i in range(COUNT):
        alias=i if i<BASE else i-BASE
        name={0:"Sky Racing 1 HD",1:"Sky Racing 2 HD"}.get(i,f"Lab Channel {alias:04d}")
        region=groups[i%len(groups)]
        provider="Samsung TV Plus" if i<BASE else "Plex Live"
        lines.extend([f'#EXTINF:-1 tvg-id="lab-{i}" group-title="{region};{provider};News", {name}',
                      f"http://127.0.0.1:{PORT}/stream.ts?channel={i}"])
        ch=ET.SubElement(tv,"channel",id=f"lab-{i}")
        ET.SubElement(ch,"display-name").text=name
        for hour in range(-1,5):
            p=ET.SubElement(tv,"programme",channel=f"lab-{i}",start=fmt(now+dt.timedelta(hours=hour)),stop=fmt(now+dt.timedelta(hours=hour+1)))
            ET.SubElement(p,"title").text=f"Synthetic show {alias:04d} / {hour}"
    playlist.write_text("\n".join(lines)+"\n")
    ET.ElementTree(tv).write(guide,encoding="utf-8",xml_declaration=True)
    clip=folder/"stream.ts"
    phase("generate_synthetic_clip")
    subprocess.run(["ffmpeg","-nostdin","-hide_banner","-loglevel","error","-f","lavfi","-i","testsrc2=size=320x180:rate=25","-t","60","-c:v","mpeg2video","-f","mpegts",str(clip)],check=True,timeout=90)
    return folder

def inject_synthetic_monty():
    # Inject only into the isolated extracted test copy, never the packaged code.
    # Exercise the native QR dialog with a mock GitHub authorization endpoint,
    # then the production hash and archive parser with synthetic results.
    addon=ADDONS/"script.blinkie.setup"/"monty.py"
    src=addon.read_text()
    fixture='''        archive = None'''
    assert src.count(fixture)==1
    # Preserve the real pairing path, with no network requests and no real credentials.
    src=src.replace("request=pairing_request, clock=time.time", "request=_lab_pairing_request, clock=time.time",1)
    src=src.replace("self.archive = Archive(token)", "self.archive = _lab_archive()",1)
    src=src.replace("r=next_race(Archive(self.archive._token))", "r=next_race(_lab_archive())",1)
    follow="            archive = Archive(self.archive._token)\n"
    assert src.count(follow)==1
    src=src.replace(follow,"            archive = _lab_archive()\n",1)
    auth='''def _lab_pairing_request(endpoint, fields):
    global _lab_pair_started
    if endpoint == DEVICE_ENDPOINT:
        _lab_pair_started = time.monotonic()
        return {"verification_uri":VERIFY_URL,"user_code":"TEST-1234",
                "device_code":"synthetic-device-code-123456789","interval":2,"expires_in":90}
    if time.monotonic()-_lab_pair_started < 14:
        return {"error":"authorization_pending"}
    return {"access_token":"ghu_"+"a"*30,"refresh_token":"ghr_"+"b"*30,
            "expires_in":3600,"refresh_token_expires_in":86400}

'''
    src=src.replace("def pair_token(",auth+"def pair_token(",1)
    helper='''def _lab_archive():
    import io
    day = day_now()
    root = "runs/" + day + "/synthetic/"
    board = b"SYNTHETIC LAB REPORT - no real selections\\nExample Race | Fixture horse"
    names = ("day-board.txt", "traditional-best-bets.txt")
    best = b"MONTY RACING\\nSMART TIPPING SLIP\\nBEST BETS\\nFIXTURE PARK\\nR3 BEST BET\\n#2 Fixture Best $3.50\\nIN MONTY WE TRUST"
    boards = {"day-board.txt":board,"traditional-best-bets.txt":best}
    index = {"date":day, "schema":"monty.private-result-index.v1","status":"COMPLETED_ASSESSMENTS",
             "tickets":{n:root+n for n in names},
             "board_sha256":{n:hashlib.sha256(boards[n]).hexdigest() for n in names}}
    race = {"meeting":"Fixture Park","race":"3","scheduled_start":(dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=8)).isoformat()}
    runner = lambda n,h,o: {"number":n,"horse":h,"odds":o,"probability":.055 if n=="8" else .2}
    assessment = dict(race,model="V6",scope="whole_day",status="SCORED",classification="PROVISIONAL",
                      bet_type="WIN",captured_at=day+"T03:00:00Z",prices_expire_at=day+"T03:05:00Z",
                      selections=[runner("2","Fixture Best",3.5)],roughies=[runner("7","Invalid roughie",3.3)],
                      run_id="synthetic",ranked=[runner("2","Fixture Best",3.5),runner("4","Fixture Sweet",6.5),runner("7","Invalid roughie",3.3)])
    race["assessments"] = [dict(assessment,captured_at=day+"T01:00:00Z"),assessment]
    race2 = dict(race,race="4",scheduled_start=(dt.datetime.fromisoformat(race["scheduled_start"])+dt.timedelta(minutes=3)).isoformat())
    race2["assessments"] = [dict(assessment,race="4",scheduled_start=race2["scheduled_start"],selections=[runner("5","Fixture Next",5.5)],
                                 ranked=[runner("5","Fixture Next",5.5),runner("6","Fixture Alternate",7.0),runner("8","Fixture Roughie",15)])]
    # Both engines share the same snapshot; the challenger has a stronger
    # probability and should win the TV card with V7 in the subtext.
    challenger=dict(runner("9","Fixture Challenger",3.8),probability=.44)
    race2["assessments"].append(dict(race2["assessments"][0],model="V7",classification="RESEARCH ONLY",
        selections=[challenger],ranked=[challenger,runner("5","Fixture Next",5.5),runner("6","Fixture Alternate",7.0),runner("8","Fixture Roughie",15)]))
    sweet = dict(meeting="Fixture Park",race="3",model="V6",primary_number="4",qualification="STANDARD",
                 selections=[runner("4","Fixture Sweet",6.5)])
    exotic = dict(meeting="Fixture Park",race="3",kind="QUINELLA",chance=.24,value=.15,legs=[{"number":"2"},{"number":"4"}])
    horse = dict(meeting="Fixture Park",race="4",number="8",horse="Fixture Roughie",odds=15,model_version="V6",qualification="STANDARD")
    place = dict(meeting="Fixture Park",race="3",number=2,horse="Fixture Best",place_price=1.5,place_chance=.6,value=1.1)
    score = {"rows":{"best_bets":{"winners":2,"settled":3,"selections":4,"strike_rate":.667}}}
    ledgers = {"index/"+day+".json":{"schema":"monty.race_index.v1","date":day,"races":{"fixture":race,"fixture2":race2}},
               "sweet-spot/"+day+".json":{"schema":"monty.sweet-spot-ledger.v1","picks":[sweet]},
               "slips/"+day+".json":{"schema":"monty.slip-runs.v1","runs":[{"run_no":1,"best_exotics":[exotic],"best_place":[place],"black_book":[]}]},
               "daily-roughies/"+day+".json":{"schema":"monty.daily-roughies-ledger.v1","picks":[horse]},
               "scorecards/cumulative.json":{"schema":"monty.scorecard-rollup.v1","simple":{"periods":{"daily/"+day:{"daily":{"V6":score,"V7":score},"individual":{"V6":score,"V7":score}}}}},
               "owner-system/"+day+".json":{"schema":"monty.owner-system-ledger.v1","picks":[dict(race,number="2",horse="Fixture Best",odds=3.5,model_version="V6")]}}
    words="LIGHT BLUE, BLACK SLEEVES, CERISE ARMBANDS AND CAP"
    ledgers["silks/"+day+".json"]={"schema":"monty.silks.v1","date":day,"races":{"fixture park|3":{"2":["Fixture Best",words],"4":["Fixture Sweet","RED, WHITE SLEEVES"]},"fixture park|4":{"9":["Fixture Challenger","GREEN, WHITE CAP"],"8":["Fixture Roughie",words]}}}
    date=dt.date.fromisoformat(day)
    ticket=("MONTY RACING\\nRESULTS TICKET\\nSWEET SPOT & ROUGHIES\\n"+f"{date:%A} {date.day} {date:%B %Y}"+"\\n\\nSWEET SPOT · $4–$10\\nFixture Park R3 → — 4. Fixture Sweet $6.50 · WON · paid $6.50\\n\\n1 won · 0 placed · from 1\\nIN MONTY WE TRUST").encode()
    class Fixture:
        def open(self, request, timeout):
            path = request.full_url.split("/contents/",1)[1].split("?",1)[0]
            if path == "daily/"+day+"/latest.json":
                return io.BytesIO(json.dumps(index).encode())
            if path in (root+n for n in names):
                return io.BytesIO(boards[path.rsplit("/",1)[1]])
            if path == "results/"+day+".txt":
                return io.BytesIO(ticket)
            if path in ledgers:
                return io.BytesIO(json.dumps(ledgers[path]).encode())
            raise OSError("Synthetic lab only")
    return Archive("synthetic-lab-token", day, Fixture())

'''
    addon.write_text(src.replace("def launch():", helper+"def launch():",1))

def inject_synthetic_news():
    # Only the extracted lab copy is changed. No network, real or private news.
    addon=ADDONS/"script.blinkie.setup"/"news_ticker.py"
    # Runs at the real speed: the strips change on a timer that depends on it.
    with addon.open("a") as f:
        f.write("""
def _lab_news_fetch(url):
    now=dt.datetime.now(dt.timezone.utc)
    if url == WEATHER:
        days=[(now.astimezone(BRISBANE).date()+dt.timedelta(days=i)).isoformat() for i in (0,1)]
        return json.dumps({"current":{"time":now.astimezone(BRISBANE).strftime("%Y-%m-%dT%H:%M"),"temperature_2m":28,"weather_code":2,"wind_gusts_10m":20},"daily":{"time":days,"weather_code":[2,61],"temperature_2m_min":[22,21],"temperature_2m_max":[30,29],"precipitation_probability_max":[20,60]}}).encode()
    if url == CRICKET:
        return b'{"sports":[]}'
    if url.startswith(SCORES.split("{}")[0]):
        team=lambda side,name,score: {"homeAway":side,"score":score,"team":{"displayName":name,"shortDisplayName":name}}
        kind={"type":{"state":"in","shortDetail":"45'","description":"Live"}}
        return json.dumps({"events":[{"date":now.isoformat(),"status":kind,"competitions":[{"competitors":[team("home","Synthetic Home","2"),team("away","Synthetic Away","1")]}]}] if "rugby-league" in url else []}).encode()
    label="Synthetic Australian sporting headline" if url == SPORT else "Synthetic Australian news headline"
    if url in (YEPPOON,MOUNT_ISA): label="Synthetic local headline from town - Example Paper"
    return ("<rss><channel><item><title>"+label+"</title><pubDate>"+email.utils.format_datetime(now)+"</pubDate></item></channel></rss>").encode()
_lab_news_run=run
def run(stop,screen):
    # Keep a diary of when each line started and was cleared, so a failed check explains itself.
    show=screen.show
    def noted(i,text,tail):
        with open("/tmp/monty-ticker-diary.txt","a") as f:
            f.write("%.1f %s %s %d\\n"%(time.monotonic(),"AB"[i],"clear" if not text else "tail" if tail else "start",width(text)))
        show(i,text,tail)
    screen.show=noted
    # And what Kodi says each line is on: its text, its blank tail, or nothing.
    import xbmc
    inner,state=screen.on,{}
    def on():
        up=inner()
        for i in (0,1):
            label=xbmc.getInfoLabel("Control.GetLabel(%d)"%(390+i))
            now="text" if label.strip() else "blank" if label else "none"
            if state.get(i)!=(now,up):
                state[i]=(now,up)
                with open("/tmp/monty-ticker-diary.txt","a") as f:
                    f.write("%.1f %s is %s%s\\n"%(time.monotonic(),"AB"[i],now,"" if up else " hidden"))
        return up
    screen.on=on
    with open("/tmp/monty-ticker-diary.txt","a") as f: f.write("speed %.1f\\n"%screen.speed())
    return _lab_news_run(stop,screen,get=_lab_news_fetch)
""")


def inject_synthetic_cleanup():
    # Native PVR playback is real; substitute only the provider identity adapter.
    # Production mutation safety is tested separately with offline fake providers.
    addon=ADDONS/"script.blinkie.setup"/"duplicates.py"
    with addon.open("a") as f:
        f.write("""\n\ndef collect_ready(health, store, d):
    selected=[]
    for name in ("Lab Channel 0002", "Lab Channel 0003"):
        selected.append(min((c for c in health.channels() if c["channel"]==name), key=lambda c:c["channelid"]))
    return [], selected, [], {}, set(), {}
""")

def run():
    folder=prepare()
    inject_synthetic_monty()
    inject_synthetic_news()
    inject_synthetic_cleanup()
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self,*a,**k): super().__init__(*a,directory=str(folder),**k)
        def log_message(self,*a): pass
    phase("start_loopback_fixture")
    server=http.server.ThreadingHTTPServer(("127.0.0.1",PORT),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    out=(RESULTS/"kodi-stdout.txt").open("w")
    phase("start_kodi")
    process=subprocess.Popen(["kodi","--standalone","--debug"],stdout=out,stderr=subprocess.STDOUT)
    try:
        phase("wait_for_kodi_rpc")
        version=eventually(lambda:rpc("Application.GetProperties",{"properties":["version"]})["version"],seconds=120)
        check("real_kodi_21_2",version.get("major")==21 and version.get("minor")==2,version)
        update_mode=rpc("Settings.GetSettingValue",{"setting":"general.addonupdates"})["value"]
        check("lab_auto_updates_disabled",update_mode==2,update_mode)
        phase("enable_native_pvr")
        enable("pvr.iptvsimple")
        pvr=rpc("Addons.GetAddonDetails",{"addonid":"pvr.iptvsimple","properties":["version","enabled"]})["addon"]
        check("real_iptv_simple_omega",pvr["version"].startswith("21."),pvr)
        phase("wait_for_channel_import")
        live=eventually(channels,lambda c:len(c)==COUNT,seconds=180)
        check("all_2171_channels_imported",len(live)==COUNT,len(live))
        clients=rpc("PVR.GetClients")["clients"]
        check("single_active_merge_instance",len(clients)==1 and clients[0]["addonid"]=="pvr.iptvsimple" and clients[0]["instanceid"]==2,clients)
        identities={(c["clientid"],c["uniqueid"]) for c in live}
        check("unique_channel_identities",len(identities)==COUNT,len(identities))
        group_names={g["label"] for g in rpc("PVR.GetChannelGroups",{"channeltype":"tv"})["channelgroups"]}
        check("country_and_provider_groups",set(groups+["Samsung TV Plus","Plex Live","News"])<=group_names,sorted(group_names))
        first=live[0]["channelid"]
        phase("wait_for_guide")
        guide=eventually(lambda:rpc("PVR.GetBroadcasts",{"channelid":first})["broadcasts"],seconds=120)
        check("guide_loaded",len(guide)>0,len(guide))
        phase("play_synthetic_channel")
        rpc("Player.Open",{"item":{"channelid":first}})
        playing=eventually(lambda:rpc("Player.GetActivePlayers"),lambda p:any(v["type"]=="video" for v in p),seconds=60)
        check("synthetic_live_playback",bool(playing),playing)
        for player in playing: rpc("Player.Stop",{"playerid":player["playerid"]})
        phase("activate_candidate_skin")
        enable("script.blinkie.setup")
        enable("skin.blinkie")
        # Start a second Kodi process using the real persisted synthetic profile.
        # A queued add-on confirmation can make a settings RPC appear successful
        # while Estuary remains on screen. A restart removes that false positive.
        rpc("Application.Quit")
        process.wait(timeout=30)
        settings=PROFILE/"guisettings.xml"
        root=ET.parse(settings)
        node=root.find(".//setting[@id='lookandfeel.skin']")
        if node is None:
            node=ET.SubElement(root.getroot(),"setting",id="lookandfeel.skin")
        node.text="skin.blinkie"
        node.attrib.pop("default",None)
        root.write(settings,encoding="utf-8",xml_declaration=True)
        process=subprocess.Popen(["kodi","--standalone","--debug"],stdout=out,stderr=subprocess.STDOUT)
        eventually(lambda:rpc("Application.GetProperties",{"properties":["version"]}),seconds=120)
        skin=eventually(lambda:rpc("Settings.GetSettingValue",{"setting":"lookandfeel.skin"})["value"],lambda v:v=="skin.blinkie",seconds=30)
        check("candidate_skin_setting",skin=="skin.blinkie",skin)
        phase("capture_home_and_monty")
        def focused():
            return rpc("XBMC.GetInfoLabels",{"labels":["System.CurrentControl"]}).get("System.CurrentControl","")
        # Kodi can report a changed setting before it actually reloads the skin.
        # Resolve enable/skin-confirmation prompts in this isolated profile only.
        until=time.monotonic()+75
        while time.monotonic()<until:
            control=focused()
            if control=="Home":
                break
            if control=="No":
                rpc("Input.Left")
                if focused()=="Yes":
                    rpc("Input.Select")
            elif control=="Yes":
                rpc("Input.Select")
            else:
                rpc("Input.Back")
                rpc("GUI.ActivateWindow",{"window":"home"})
            time.sleep(2)
        check("blinkie_actual_home_focus",focused()=="Home",focused())
        def light_fraction(path, crop=None):
            args=["convert",str(path)]
            if crop:
                args.extend(["-crop",crop,"+repage"])
            raw=subprocess.check_output([*args,"-depth","8","rgb:-"],timeout=15)
            return sum(1 for i in range(0,len(raw),3) if min(raw[i:i+3])>=210)/(len(raw)//3)
        home_shot=RESULTS/"home.png"
        subprocess.run(["import","-window","root",str(home_shot)],check=True,timeout=15)
        frac=light_fraction(home_shot)
        check("home_paper_background_visible",frac>.40,round(frac,3))
        # Capture short sequence of the real Home window, independently compare
        # each portrait region rather than the clock or other changing controls.
        hw,hh=map(int,subprocess.check_output(["identify","-format","%w %h",str(home_shot)],text=True).split())
        frames=[home_shot]
        for n in range(3):
            time.sleep(.7)
            frame=RESULTS/("home-motion-%d.png"%n)
            subprocess.run(["import","-window","root",str(frame)],check=True,timeout=15)
            frames.append(frame)
        for i,name in enumerate(("scooter","blinkie","chilli")):
            x=1360+158*i
            crop_dog=f"{150*hw//1920}x{160*hh//1080}+{x*hw//1920}+{28*hh//1080}"
            raw_frames=[subprocess.check_output(["convert",str(frame),"-crop",crop_dog,"+repage","-depth","8","rgb:-"],timeout=15) for frame in frames]
            delta=max(sum(1 for a,b in zip(raw_frames[0],r) if abs(a-b)>20) for r in raw_frames[1:])
            check("home_"+name+"_portrait_motion",delta>50,delta)
        # Walk every Home tile, checking its actual native focus and visible
        # large card (the static validator checks corresponding label and texture).
        def focus_card(i):
            ids=[f"Control.HasFocus({9100+i})",f"Control.IsVisible({9400+i})",
                 f"Control.IsVisible({9450+i})"]
            values=rpc("XBMC.GetInfoBooleans",{"booleans":ids})
            return all(values.get(key,False) for key in ids)
        check("large_home_card",eventually(lambda:focus_card(16),seconds=15))
        rpc("Input.Right")
        check("large_monty_card",eventually(lambda:focus_card(17),seconds=15))
        rpc("Input.Left")
        rpc("Input.Down")
        for row in range(9):
            pair=(18,19) if row==8 else ((row*2,row*2+1) if row%2==0 else (row*2+1,row*2))
            for step,i in enumerate(pair):
                if step: rpc("Input.Right" if row%2==0 else "Input.Left")
                check(f"large_focus_card_{i}",eventually(lambda:focus_card(i),seconds=15),focused())
                if i in (18,19):
                    subprocess.run(["import","-window","root",str(RESULTS/f"transfer-focus-{i}.png")],check=True,timeout=15)
                    rpc("Input.Select")
                    active="Window.IsActive(12000)"
                    check(f"transfer_menu_{i}",eventually(lambda:rpc("XBMC.GetInfoBooleans",{"booleans":[active]}).get(active,False),seconds=15))
                    rpc("Input.Back")
                    check(f"transfer_cancel_{i}",eventually(lambda:focus_card(i),seconds=15))
                if i==15:
                    subprocess.run(["import","-window","root",str(RESULTS/"appearance-focus-card.png")],check=True,timeout=15)
            rpc("Input.Down")
        check("home_card_navigation_returns",eventually(lambda:focus_card(16),seconds=15))
        # Home tile, preview, persisted light palette, Monty inheritance, reset.
        rpc("Input.Up")
        rpc("Input.Right")
        current=eventually(focused,lambda value:value=="Appearance",seconds=15)
        check("appearance_home_tile",current=="Appearance",current)
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="Original grey",seconds=15)
        check("appearance_dialog_open",current=="Original grey",current)
        for direction in ("Down","Down","Right"):
            rpc("Input."+direction)
        check("appearance_light_preset",focused()=="Mist blue",focused())
        rpc("Input.Select")
        time.sleep(1)
        subprocess.run(["import","-window","root",str(RESULTS/"appearance-preview.png")],check=True,timeout=15)
        for direction in ("Down","Down","Down","Down"):
            rpc("Input."+direction)
        check("appearance_apply_focus",focused()=="Apply",focused())
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="Appearance",seconds=15)
        check("appearance_return_home",current=="Appearance",current)
        time.sleep(2)
        light_home=RESULTS/"appearance-light-home.png"
        subprocess.run(["import","-window","root",str(light_home)],check=True,timeout=15)
        def pixel(path,x,y):
            return tuple(subprocess.check_output(["convert",str(path),"-crop",f"1x1+{x*hw//1920}+{y*hh//1080}","+repage","-depth","8","rgb:-"],timeout=15))
        def close_colour(actual,target,tol=4):
            return len(actual)==3 and all(abs(a-b)<=tol for a,b in zip(actual,target))
        selected=(221,233,240)
        c=pixel(light_home,20,1000)
        check("appearance_light_home_colour",close_colour(c,selected),c)
        # Focus fill must be visible (not the plain background).
        # A scrollable Home can show Appearance one row higher. Check the
        # actual focus-fill colour at either legal row position, rather than
        # testing a hard-coded coordinate that may now belong to Restore.
        samples=[pixel(light_home,920,y) for y in (850,935)]
        check("appearance_home_card_present",any(close_colour(c,(169,192,207)) for c in samples),samples)
        rpc("Input.Down")
        rpc("Input.Down")
        rpc("Input.Right")
        check("appearance_monty_focus",focused()=="Monty Racing",focused())
        rpc("Input.Select")
        eventually(focused,lambda value:value=="RMA",seconds=25)
        light_monty=RESULTS/"appearance-light-monty.png"
        subprocess.run(["import","-window","root",str(light_monty)],check=True,timeout=15)
        c=pixel(light_monty,20,20)
        check("appearance_light_monty_colour",close_colour(c,selected),c)
        c=pixel(light_monty,430,300)
        check("appearance_monty_card_present",not close_colour(c,selected),c)
        rpc("Input.Back")
        eventually(focused,lambda value:value=="Monty Racing",seconds=15)
        for direction in ("Left","Up","Right"):
            rpc("Input."+direction)
        rpc("Input.Select")
        eventually(focused,lambda value:value=="Original grey",seconds=15)
        for direction in ("Down","Down","Down","Down","Down","Down"):
            rpc("Input."+direction)
        check("appearance_restore_default_focus",focused()=="Restore default",focused())
        rpc("Input.Select")
        rpc("Input.Right")
        rpc("Input.Select")
        eventually(focused,lambda value:value=="Appearance",seconds=15)
        # Return to default Home focus before the rest of the regression.
        if focused()=="Appearance":
            rpc("Input.Down")
            rpc("Input.Down")
        check("appearance_reset_home_focus",focused()=="Home",focused())
        time.sleep(1)
        reset_shot=RESULTS/"appearance-reset-home.png"
        subprocess.run(["import","-window","root",str(reset_shot)],check=True,timeout=15)
        c=pixel(reset_shot,20,1000)
        check("appearance_restore_default_colour",close_colour(c,pixel(home_shot,20,1000)),c)
        # Select each style using the native Appearance dialog. Only synthetic
        # Monty data is used; no paid capture, external credentials or home runner.
        def open_appearance():
            rpc("Addons.ExecuteAddon",{"addonid":"script.blinkie.setup","params":["appearance"],"wait":False})
            check("styles_dialog",eventually(focused,lambda v:v=="Original grey",seconds=15)=="Original grey")
            for _ in range(5): rpc("Input.Down")
            check("styles_classic_row",focused()=="Classic Blinkie",focused())
        for n,(style,label,base) in enumerate((
                ("signature","Signature Club",(244,242,236)),
                ("coastal","Coastal Luxe",(224,238,232)),
                ("grandstand","Grandstand",(221,226,232)),
                ("trackside","Trackside Live",(246,250,247))),1):
            open_appearance()
            for _ in range(n): rpc("Input.Right")
            check("style_"+style+"_focus",focused()==label,focused())
            rpc("Input.Select")
            rpc("Input.Down")
            if focused()=="Cancel":rpc("Input.Left")
            check("style_"+style+"_apply",focused()=="Apply",focused())
            rpc("Input.Select")
            check("style_"+style+"_home",eventually(focused,lambda v:v=="Home",seconds=15)=="Home")
            time.sleep(1)
            style_shot=RESULTS/("style-"+style+"-home.png")
            subprocess.run(["import","-window","root",str(style_shot)],check=True,timeout=15)
            check("style_"+style+"_home_palette",close_colour(pixel(style_shot,20,1000),base))
            rpc("Input.Right")
            check("style_"+style+"_monty_tile",eventually(lambda:focus_card(17),seconds=15))
            rpc("Input.Select")
            check("style_"+style+"_monty",eventually(focused,lambda v:v=="RMA",seconds=25)=="RMA")
            mshot=RESULTS/("style-"+style+"-monty.png")
            subprocess.run(["import","-window","root",str(mshot)],check=True,timeout=15)
            check("style_"+style+"_monty_palette",close_colour(pixel(mshot,20,20),base))
            rpc("Input.Back")
            eventually(focused,lambda v:v=="Monty Racing",seconds=15)
            rpc("Input.Left")
            eventually(focused,lambda v:v=="Home",seconds=15)
        open_appearance()
        rpc("Input.Select") # Classic Blinkie remembers the original user's palette.
        rpc("Input.Down")
        rpc("Input.Select") # Reset to factory grey, then Apply.
        rpc("Input.Right")
        rpc("Input.Select")
        eventually(focused,lambda v:v=="Home",seconds=15)
        time.sleep(1)
        restored=RESULTS/"style-classic-restored.png"
        subprocess.run(["import","-window","root",str(restored)],check=True,timeout=15)
        check("style_classic_restored",close_colour(pixel(restored,20,1000),pixel(home_shot,20,1000)))
        rpc("Input.Right")
        current=eventually(focused,lambda value:value=="Monty Racing",seconds=15)
        check("home_remote_monty_tile",current=="Monty Racing",current)
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="RMA",seconds=25)
        check("monty_dashboard_runtime_focus",current=="RMA",current)
        def ticker_text():
            return " ".join(rpc("XBMC.GetInfoLabels",{"labels":["Window.Property(MontyNewsA)","Window.Property(MontyNewsB)"]}).values())
        value=eventually(ticker_text,lambda v:"Yeppoon 28" in v or "Synthetic" in v,seconds=20)
        check("monty_ticker_starts",bool(value),value[:250])
        shot=RESULTS/"monty-dashboard.png"
        subprocess.run(["import","-window","root",str(shot)],check=True,timeout=15)
        rgb=subprocess.check_output(["convert",str(shot),"-depth","8","rgb:-"],timeout=15)
        gold=sum(1 for i in range(0,len(rgb),3) if 150<=rgb[i]<=205 and 105<=rgb[i+1]<=170 and 40<=rgb[i+2]<=105 and rgb[i]>rgb[i+1]+15 and rgb[i+1]>rgb[i+2]+25)
        check("monty_metallic_gold_visible",gold>1000,gold)
        ticker_crop=f"{1740*hw//1920}x{52*hh//1080}+{116*hw//1920}+{1004*hh//1080}"
        def ticker_pixels(path):
            return subprocess.check_output(["convert",str(path),"-crop",ticker_crop,"+repage","-depth","8","rgb:-"],timeout=15)
        time.sleep(8)                     # the first line scrolls in from the right
        subprocess.run(["import","-window","root",str(shot)],check=True,timeout=15)
        ticker_first_pixels=ticker_pixels(shot)
        dark=sum(1 for i in range(0,len(ticker_first_pixels),3) if max(ticker_first_pixels[i:i+3])<65)/(len(ticker_first_pixels)//3)
        check("monty_ticker_dark_strip",dark>.65,round(dark,3))
        time.sleep(3)
        ticker_shot=RESULTS/"monty-ticker-scroll.png"
        subprocess.run(["import","-window","root",str(ticker_shot)],check=True,timeout=15)
        ticker_second_pixels=ticker_pixels(ticker_shot)
        changed=sum(a!=b for a,b in zip(ticker_first_pixels,ticker_second_pixels))/len(ticker_first_pixels)
        check("monty_ticker_scroll_moves",changed>.015,round(changed,3))
        # Each section is its own strip. Watch long enough to see them change, each one moving.
        phase("monty_ticker_sections")
        seen,moving,bare=set(),[],0
        def extent(pixels):
            """Left and right ends of the bright text, in skin pixels, and the widest hole in between."""
            w=1740*hw//1920; rows=len(pixels)//3//w
            lit=[x for x in range(0,w,2) if any(max(pixels[(y*w+x)*3:(y*w+x)*3+3])>120 for y in range(0,rows,2))]
            hole=max([b-a for a,b in zip(lit,lit[1:])] or [0])
            return "%d-%d/%d"%(lit[0]*1920/hw,lit[-1]*1920/hw,hole*1920/hw) if lit else "empty"
        ends=[]
        def text_right_half(pixels):
            """Share of bright pixels in the right-hand half: a new line must already be coming in there."""
            w=1740*hw//1920
            half=[max(pixels[(y*w+x)*3:(y*w+x)*3+3])>120 for y in range(0,len(pixels)//3//w,2) for x in range(w//2,w,2)]
            return sum(half)/len(half)
        until=time.monotonic()+200
        while time.monotonic()<until:
            text=ticker_text()
            seen.update(w for w in ("Yeppoon 28","Synthetic Australian news headline","Synthetic Australian sporting headline","Synthetic local headline","LIVE") if w in text)
            if len(seen)==5 and len(moving)>=40: break
            pair=[]
            for i in range(2):
                late_shot=RESULTS/f"monty-ticker-loop-{i}.png"
                subprocess.run(["import","-window","root",str(late_shot)],check=True,timeout=15)
                pair.append(ticker_pixels(late_shot))
                time.sleep(1)
            bare+=text_right_half(pair[0])<.002
            ends.append("%.1f %s"%(time.monotonic(),extent(pair[0])))
            moving.append(sum(a!=b for a,b in zip(*pair))/len(pair[0]))
        diary=Path("/tmp/monty-ticker-diary.txt")
        print("ticker diary:",diary.read_text().replace("\n","; ") if diary.exists() else "none")
        print("ticker ends:",hw,hh,"; ".join(ends))
        print("ticker looks:",len(moving),"bare:",bare,"moving:",[round(x,3) for x in moving])
        check("monty_ticker_shows_every_section",len(seen)==5,sorted(seen))
        check("monty_ticker_keeps_moving",sum(x>.015 for x in moving)>=len(moving)*.85,[round(x,3) for x in moving])
        check("monty_ticker_lines_follow_on",bare<=5,f"{bare} of {len(moving)} looks had an empty right half")
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="Cancel",seconds=20)
        check("monty_pairing_cancel_focus",current=="Cancel",current)
        pairing_shot=RESULTS/"monty-pairing-qr.png"
        subprocess.run(["import","-window","root",str(pairing_shot)],check=True,timeout=15)
        qcrop=f"{518*hw//1920}x{518*hh//1080}+{332*hw//1920}+{300*hh//1080}"
        displayed=subprocess.check_output(["convert",str(pairing_shot),"-crop",qcrop,"+repage","-resize","37x37!","-threshold","50%","-depth","8","gray:-"],timeout=15)
        qr=ADDONS/"script.blinkie.setup"/"resources/skins/default/media/monty-pairing-qr.png"
        reference=subprocess.check_output(["convert",str(qr),"-resize","37x37!","-threshold","50%","-depth","8","gray:-"],timeout=15)
        match=sum(a==b for a,b in zip(displayed,reference))/len(reference)
        check("monty_pairing_qr_pixels",match>.95,round(match,3))
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="RMA",seconds=20)
        check("monty_pairing_cancel_returns",current=="RMA",current)
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="Cancel",seconds=20)
        check("monty_pairing_retry_opens",current=="Cancel",current)
        current=eventually(focused,lambda value:value=="OK",seconds=40)
        check("monty_pairing_approval_refresh_confirmed",current=="OK",current)
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="RMA",seconds=15)
        check("monty_pairing_return_to_menu",current=="RMA",current)
        rpc("Input.Right")
        current=eventually(focused,lambda value:value=="Adelaide Theory",seconds=10)
        check("monty_dashboard_remote_right",current=="Adelaide Theory",current)
        # Only the isolated synthetic test profile is configured preview-first.
        rpc("Settings.SetSettingValue", {"setting":"pvrplayback.switchtofullscreenchanneltypes","value":0})
        rpc("Input.Right")
        current=eventually(focused,lambda value:value=="Sky Racing 1",seconds=10)
        check("monty_remote_sky1",current=="Sky Racing 1",current)
        rpc("Input.Select")
        eventually(focused,lambda value:"Source 1" in value,seconds=12)
        rpc("Input.Select")
        def channel_label():
            return rpc("XBMC.GetInfoLabels",{"labels":["VideoPlayer.ChannelName"]}).get("VideoPlayer.ChannelName","")
        current=eventually(channel_label,lambda value:value=="Sky Racing 1 HD",seconds=30)
        check("monty_sky_fixture_playing",current=="Sky Racing 1 HD",current)
        time.sleep(3)
        live_shot=RESULTS/"monty-live-preview.png"
        subprocess.run(["import","-window","root",str(live_shot)],check=True,timeout=15)
        width,height=map(int,subprocess.check_output(["identify","-format","%w %h",str(live_shot)],text=True).split())
        crop=f"{1140*width//1920}x{615*height//1080}+{720*width//1920}+{200*height//1080}"
        # The generated test clip is a moving colourful pattern, not white cards.
        raw=subprocess.check_output(["convert",str(live_shot),"-crop",crop,"+repage","-depth","8","rgb:-"],timeout=15)
        colorful=sum(1 for i in range(0,len(raw),3) if max(raw[i:i+3])-min(raw[i:i+3])>80)/(len(raw)//3)
        check("monty_quarter_preview_contains_video",colorful>.25,round(colorful,3))
        check("monty_menu_retained_while_playing",focused()=="Sky Racing 1",focused())
        rpc("Input.Right")
        eventually(focused,lambda value:value=="Sky Racing 2",seconds=10)
        rpc("Input.Select")
        eventually(focused,lambda value:"Source 1" in value,seconds=12)
        rpc("Input.Select")
        current=eventually(channel_label,lambda value:value=="Sky Racing 2 HD",seconds=30)
        check("monty_sky2_fixture_switch",current=="Sky Racing 2 HD",current)
        rpc("Input.Left")
        eventually(focused,lambda value:value=="Sky Racing 1",seconds=10)
        rpc("Input.Left")
        eventually(focused,lambda value:value=="Adelaide Theory",seconds=10)
        rpc("Input.Select")
        time.sleep(2)
        subprocess.run(["import","-window","root",str(RESULTS/"monty-report-transition.png")],check=True,timeout=15)
        current=eventually(focused,lambda value:value=="Back to Monty categories",seconds=15)
        check("monty_report_runtime_focus",current=="Back to Monty categories",current)
        time.sleep(1)
        report_shot=RESULTS/"monty-report-preview.png"
        subprocess.run(["import","-window","root",str(report_shot)],check=True,timeout=15)
        crop_left=f"{642*width//1920}x{600*height//1080}+{30*width//1920}+{251*height//1080}"
        raw=subprocess.check_output(["convert",str(report_shot),"-crop",crop_left,"+repage","-depth","8","rgb:-"],timeout=15)
        ink=sum(1 for i in range(0,len(raw),3) if max(raw[i:i+3])<90)
        check("monty_report_text_visible",ink>100,ink)
        stripe=f"{610*width//1920}x{8*height//1080}+{45*width//1920}+{164*height//1080}"
        rgb=subprocess.check_output(["convert",str(report_shot),"-crop",stripe,"+repage","-depth","8","rgb:-"],timeout=15)
        green=sum(1 for j in range(0,len(rgb),3) if all(abs(rgb[j+k]-(40,122,68)[k])<12 for k in range(3)))
        check("monty_adelaide_green_accent",green>len(rgb)//9,green)
        raw=subprocess.check_output(["convert",str(report_shot),"-crop",crop,"+repage","-depth","8","rgb:-"],timeout=15)
        colorful=sum(1 for i in range(0,len(raw),3) if max(raw[i:i+3])-min(raw[i:i+3])>80)/(len(raw)//3)
        check("monty_report_retains_video",colorful>.25,round(colorful,3))
        rpc("Input.Right")
        eventually(focused,lambda value:value=="Sky Racing 1",seconds=10)
        rpc("Input.Right")
        eventually(focused,lambda value:value=="Sky Racing 2",seconds=10)
        rpc("Input.Right")
        eventually(focused,lambda value:value=="Enlarge video",seconds=10)
        rpc("Input.Select")
        time.sleep(2)
        full_shot=RESULTS/"monty-enlarged-video.png"
        subprocess.run(["import","-window","root",str(full_shot)],check=True,timeout=15)
        raw=subprocess.check_output(["convert",str(full_shot),"-depth","8","rgb:-"],timeout=15)
        colorful=sum(1 for i in range(0,len(raw),3) if max(raw[i:i+3])-min(raw[i:i+3])>80)/(len(raw)//3)
        check("monty_enlarged_video",colorful>.5,round(colorful,3))
        fullscreen_strip=ticker_pixels(full_shot)
        dark=sum(1 for i in range(0,len(fullscreen_strip),3) if max(fullscreen_strip[i:i+3])<65)/(len(fullscreen_strip)//3)
        check("monty_ticker_hidden_in_fullscreen",dark<.65,round(dark,3))
        rpc("Input.Back")
        current=eventually(focused,lambda value:value=="Enlarge video",seconds=15)
        check("monty_return_from_enlarged",current=="Enlarge video",current)
        rpc("Input.Back")
        eventually(focused,lambda value:value=="Adelaide Theory",seconds=10)
        rpc("Input.Down")
        eventually(focused,lambda value:value=="Next Race",seconds=10)
        rpc("Input.Select")
        eventually(focused,lambda value:value=="Back to Monty categories",seconds=20)
        time.sleep(2)
        slip_shot=RESULTS/"monty-single-race-slip.png"
        subprocess.run(["import","-window","root",str(slip_shot)],check=True,timeout=15)
        for i in range(4):
            c=f"{600*width//1920}x{132*height//1080}+{45*width//1920}+{(286+i*155)*height//1080}"
            pixels=subprocess.check_output(["convert",str(slip_shot),"-crop",c,"+repage","-depth","8","rgb:-"],timeout=15)
            ink=sum(1 for j in range(0,len(pixels),3) if max(pixels[j:j+3])<90)
            check("monty_single_race_card_"+str(i+1),ink>100,ink)
        raw=subprocess.check_output(["convert",str(slip_shot),"-crop",crop,"+repage","-depth","8","rgb:-"],timeout=15)
        colorful=sum(1 for i in range(0,len(raw),3) if max(raw[i:i+3])-min(raw[i:i+3])>80)/(len(raw)//3)
        check("monty_single_race_retains_video",colorful>.25,round(colorful,3))
        rpc("Input.Right")
        eventually(focused,lambda value:value=="Next Race",seconds=10)
        rpc("Input.Select")
        current=eventually(focused,lambda value:value=="Next Race",seconds=20)
        check("monty_next_race_in_slip",current=="Next Race",current)
        time.sleep(2)
        next_shot=RESULTS/"monty-next-race-in-slip.png"
        subprocess.run(["import","-window","root",str(next_shot)],check=True,timeout=15)
        raw=subprocess.check_output(["convert",str(next_shot),"-crop",crop,"+repage","-depth","8","rgb:-"],timeout=15)
        colorful=sum(1 for i in range(0,len(raw),3) if max(raw[i:i+3])-min(raw[i:i+3])>80)/(len(raw)//3)
        check("monty_next_race_retains_video",colorful>.25,round(colorful,3))
        rpc("Input.Back")
        # Both controls share the display label; wait for the actual menu tile
        # instead of accepting the still-focused in-slip button before redraw.
        eventually(lambda:rpc("XBMC.GetInfoBooleans",{"booleans":["Control.HasFocus(103)"]}).get("Control.HasFocus(103)",False),seconds=15)
        check("monty_next_race_returns_to_menu",focused()=="Next Race",focused())
        # Every category uses native Kodi labels rather than a pasted PNG.
        def see_slip(label, name):
            eventually(focused,lambda value:value==label,seconds=10)
            rpc("Input.Select")
            eventually(focused,lambda value:value=="Back to Monty categories",seconds=20)
            time.sleep(1)
            shot=RESULTS/("monty-"+name+"-native.png")
            subprocess.run(["import","-window","root",str(shot)],check=True,timeout=15)
            pix=subprocess.check_output(["convert",str(shot),"-crop",crop_left,"+repage","-depth","8","rgb:-"],timeout=15)
            ink=sum(1 for j in range(0,len(pix),3) if max(pix[j:j+3])<90)
            check("monty_native_"+name,ink>100,ink)
            expected={"place":(32,92,182),"black-book":(56,59,64)}.get(name,(128,0,32))
            stripe=f"{610*width//1920}x{8*height//1080}+{45*width//1920}+{164*height//1080}"
            rgb=subprocess.check_output(["convert",str(shot),"-crop",stripe,"+repage","-depth","8","rgb:-"],timeout=15)
            hit=sum(1 for j in range(0,len(rgb),3) if all(abs(rgb[j+k]-expected[k])<12 for k in range(3)))
            check("monty_accent_"+name,hit>len(rgb)//9,hit)
            rpc("Input.Back")
            eventually(focused,lambda value:value==label,seconds=10)
        rpc("Input.Down")
        see_slip("Sweet Spot","sweet")
        rpc("Input.Down")
        see_slip("Suggested Exotics","exotics")
        rpc("Input.Up")
        rpc("Input.Up")
        rpc("Input.Left")
        see_slip("Place Only","place")
        rpc("Input.Down")
        see_slip("Best Bets","best")
        rpc("Input.Down")
        see_slip("Roughies","roughies")
        rpc("Input.Down")
        see_slip("Black Book","black-book")
        rpc("Input.Right")
        eventually(focused,lambda value:value=="Scorecard",seconds=10)
        rpc("Input.Select")
        eventually(focused,lambda value:value.startswith("Today"),seconds=15)
        rpc("Input.Select")
        eventually(focused,lambda value:value=="Back to Monty categories",seconds=20)
        time.sleep(1)
        subprocess.run(["import","-window","root",str(RESULTS/"monty-scorecard-native.png")],check=True,timeout=15)
        rpc("Input.Up")
        eventually(focused,lambda value:value=="Previous page",seconds=10)
        rpc("Input.Right")
        eventually(focused,lambda value:value=="Next page",seconds=10)
        rpc("Input.Select")
        eventually(focused,lambda value:value=="Back to Monty categories",seconds=15)
        time.sleep(1)
        subprocess.run(["import","-window","root",str(RESULTS/"monty-scorecard-individual-native.png")],check=True,timeout=15)
        check("monty_native_scorecard_pages",True,"Daily and individual pages rendered")
        rpc("Input.Back")
        eventually(focused,lambda value:value=="Scorecard",seconds=10)
        for player in rpc("Player.GetActivePlayers"): rpc("Player.Stop",{"playerid":player["playerid"]})
        rpc("Input.Back")
        eventually(focused,lambda value:value=="Monty Racing",seconds=15)
        rpc("GUI.ActivateWindow",{"window":"tvchannels"})
        time.sleep(4)
        phase("capture_tv_channels")
        subprocess.run(["import","-window","root",str(RESULTS/"tv-channels.png")],check=True,timeout=15)
        frac=light_fraction(RESULTS/"tv-channels.png","600x540+670+85")
        check("channels_detail_panel_paper",frac>.45,round(frac,3))
        # Preview is enabled on the first Home load, even for an upgraded profile.
        # Assert real moving pixels in the enlarged window, not just layout XML.
        rpc("Player.Open",{"item":{"channelid":first}})
        eventually(channel_label,lambda value:bool(value),seconds=30)
        def video_fraction(shot, x,y,w,h):
            crop=f"{w*width//1920}x{h*height//1080}+{x*width//1920}+{y*height//1080}"
            rgb=subprocess.check_output(["convert",str(shot),"-crop",crop,"+repage","-depth","8","rgb:-"],timeout=15)
            return sum(1 for i in range(0,len(rgb),3) if max(rgb[i:i+3])-min(rgb[i:i+3])>80)/(len(rgb)//3),rgb
        def preview_motion(view, box):
            shots=[]
            for n in range(2):
                time.sleep(2)
                shot=RESULTS/(view+"-live-preview-"+str(n)+".png")
                subprocess.run(["import","-window","root",str(shot)],check=True,timeout=15)
                shots.append(video_fraction(shot,*box))
            check(view+"_live_preview_video",min(x[0] for x in shots)>.25,[round(x[0],3) for x in shots])
            delta=sum(1 for a,b in zip(shots[0][1],shots[1][1]) if abs(a-b)>20)
            check(view+"_live_preview_moving",delta>1000,delta)
        phase("channels_large_native_preview")
        preview_motion("channels",(1255,145,610,340))
        rpc("GUI.ActivateWindow",{"window":"tvguide"})
        time.sleep(3)
        phase("guide_native_preview")
        preview_motion("guide",(1425,655,440,250))
        for player in rpc("Player.GetActivePlayers"): rpc("Player.Stop",{"playerid":player["playerid"]})
        time.sleep(3)
        subprocess.run(["import","-window","root",str(RESULTS/"tv-guide.png")],check=True,timeout=15)
        frac=light_fraction(RESULTS/"tv-guide.png")
        check("guide_paper_cells_visible",frac>.45,round(frac,3))
        rpc("GUI.ActivateWindow",{"window":"settings"})
        time.sleep(3)
        subprocess.run(["import","-window","root",str(RESULTS/"settings.png")],check=True,timeout=15)
        frac=light_fraction(RESULTS/"settings.png")
        check("settings_paper_cards_visible",frac>.55,round(frac,3))
        phase("one_step_cleanup_runtime")
        rpc("Addons.ExecuteAddon",{"addonid":"script.blinkie.setup","params":["ready-lineup"],"wait":False})
        current=eventually(focused,lambda v:v in ("Yes","No"),seconds=25)
        if current=="No":
            rpc("Input.Left")
            if focused()!="Yes": rpc("Input.Right")
        check("ready_lineup_single_confirmation",focused()=="Yes",focused())
        rpc("Input.Select")
        def cleanup_evidence():
            db=PROFILE/"addon_data/script.blinkie.setup/channel-health.db"
            if not db.exists(): return []
            with sqlite3.connect(str(db)) as c:
                return c.execute("SELECT name,state FROM health WHERE name IN ('Lab Channel 0002','Lab Channel 0003') AND state='played' ORDER BY name").fetchall()
        evidence=eventually(cleanup_evidence,lambda rows:len(rows)==2,seconds=100)
        check("ready_lineup_sequential_native_playback",len(evidence)==2,evidence)
        eventually(lambda:rpc("Player.GetActivePlayers"),lambda p:not p,seconds=30)
        check("ready_lineup_no_residual_player",not rpc("Player.GetActivePlayers"))
        eventually(focused,lambda v:v=="OK",seconds=30)
        rpc("Input.Select")
        phase("cleanup_after_checks")
    finally:
        try: rpc("Application.Quit")
        except Exception: pass
        try: process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.terminate()
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        server.shutdown()
        out.close()
        log=HOME/".kodi/temp/kodi.log"
        if log.exists(): shutil.copyfile(log,RESULTS/"kodi.log")
    report["passed"]=True
    phase("completed")

def main(results, packages):
    global RESULTS, PACKAGES
    RESULTS, PACKAGES=Path(results),Path(packages)
    report.update(checks={},passed=False)
    report.pop("error",None)
    phase("python_entry")
    try:
        run()
    except Exception as exc:
        report["passed"]=False
        report["error"]=f"{type(exc).__name__}: {exc}"
        raise
    finally:
        save_report()

if __name__=="__main__":
    main(*sys.argv[1:])




