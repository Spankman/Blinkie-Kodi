"""Smart Blinkie 0.7: read-only lineup proposals and private local diagnostics."""
import collections
import hashlib
import json
import re
import time
from contextlib import closing
from pathlib import Path

TITLE = "Smart Blinkie"
COUNTRIES = set("United Arab Emirates|Austria|Australia|Belgium|Brazil|Canada|Switzerland|Germany|Denmark|Egypt|Spain|Finland|France|United Kingdom|Ireland|India|Italy|South Korea|Luxembourg|Mexico|Netherlands|Norway|New Zealand|Philippines|Portugal|Saudi Arabia|Sweden|Singapore|Thailand|United States".split("|"))
WORKING = {"played", "confirmed"}
MAX_LOG_BYTES = 4 * 1024 * 1024

def source_id(row):
    """Opaque identity, tied to exact original stream + playlist fingerprint."""
    digest = row.get("stream_key")
    if not isinstance(digest, bytes) or not row.get("fingerprint") or not row.get("provider"):
        return None
    return hashlib.sha256(json.dumps([row["provider"], row["fingerprint"], digest.hex()],
                                      separators=(",", ":")).encode()).hexdigest()


class Register:
    def __init__(self, store):
        self.store = store

    def connect(self):
        conn = self.store.connect()
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS smart_keeper (
                member TEXT PRIMARY KEY, keeper TEXT NOT NULL, checked INTEGER NOT NULL)""")
            conn.commit()
            return conn
        except Exception:
            conn.close()
            raise

    def preferences(self):
        with closing(self.connect()) as conn:
            return dict(conn.execute("SELECT member,keeper FROM smart_keeper"))

    def save(self, proposals, now):
        # Never erase old choices merely because a provider's lineup changed.
        with closing(self.connect()) as conn, conn:
            conn.executemany("INSERT OR REPLACE INTO smart_keeper VALUES (?,?,?)",
                             [(member,keeper,now) for member,keeper in proposals])


def propose(groups, preferences, memberships, protected, group_names, dup):
    """Current verified EPG groups only. No name-only suppression, no mutation."""
    results, updates = [], []
    for group in groups:
        if any(dup.protected_racing(row.get("name")) for row in group):
            results.append((None, group, [], "Sky Racing sources are protected"))
            continue
        mapped = [row for row in group if row.get("channel") and source_id(row)]
        by_id = {source_id(row):row for row in mapped}
        if len(by_id) < 2 or len(by_id) != len(mapped):
            continue
        previous = {preferences[key] for key in by_id if key in preferences}
        # Conflicting remembered choices or a missing former keeper require review.
        if len(previous) > 1 or (previous and not previous <= by_id.keys()):
            results.append((None, mapped, [], "Remembered keeper changed; review required"))
            continue
        keeper = by_id[next(iter(previous))] if previous else next(
            (r for r in sorted(mapped, key=dup.test_rank) if r["health"] in WORKING), None)
        if keeper is None or keeper["health"] not in WORKING:
            results.append((None, mapped, [], "Keeper needs fresh working evidence"))
            continue
        kid = keeper["channel"]["channelid"]
        if kid not in memberships or keeper.get("customized"):
            results.append((None, mapped, [], "Keeper groups or customisation require review"))
            continue
        # Keep preferred source across merges. New members may join only after
        # fresh schedule verification; the stored mapping alone proves nothing.
        updated = [(key,source_id(keeper)) for key in by_id]
        updates.extend(updated)
        union = set(keeper["groups"])
        backups = []
        for row in mapped:
            if row is keeper:
                continue
            cid = row["channel"]["channelid"]
            if cid in protected or row.get("customized") or cid not in memberships or cid == kid:
                continue
            # Country memberships can be proposed for transfer, but unknown
            # or Kodi-only groups remain protected in this report-only release.
            extra = row["groups"] - keeper["groups"]
            missing = {g for g in extra if not dup.provider_group(row,g)}
            if missing - COUNTRIES:
                continue
            kodi_extra = memberships[cid] - memberships[kid]
            if any(group_names.get(g) not in missing and
                   not (dup.provider_group(row,group_names.get(g)) and
                        any(dup.provider_group(row,x) for x in row["groups"]))
                   for g in kodi_extra):
                continue
            union.update(missing)
            backups.append(row)
        results.append((keeper, backups, sorted(union - keeper["groups"]), "Proposed only"))
    return results, updates


ADAPTER = "plugin.program.blinkie.countrygroups"


class Consolidation:
    """Local reversible export rules, independent of native paused channels."""
    def __init__(self, store):
        self.store = store

    def connect(self):
        conn = self.store.connect()
        conn.execute("CREATE TABLE IF NOT EXISTS smart_consolidation (keeper TEXT PRIMARY KEY, rule TEXT NOT NULL)")
        conn.commit()
        return conn

    def rules(self):
        with closing(self.connect()) as conn:
            return {k:json.loads(r) for k,r in conn.execute("SELECT keeper,rule FROM smart_consolidation")}

    def save(self, rules):
        with closing(self.connect()) as conn, conn:
            conn.executemany("INSERT OR REPLACE INTO smart_consolidation VALUES (?,?)",
                             [(k,json.dumps(r,sort_keys=True)) for k,r in rules.items()])

    def restore(self, key):
        with closing(self.connect()) as conn, conn:
            conn.execute("DELETE FROM smart_consolidation WHERE keeper=?",(key,))
            # Preserve seen IDs: explicitly restored automatic copies are not
            # approved again merely because the user later reuses this keeper.
            if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='smart_auto_state'").fetchone():
                row=conn.execute("SELECT links FROM smart_auto_state WHERE id=1").fetchone()
                if row:
                    links={epg:m for epg,m in json.loads(row[0]).items() if m["keeper"]!=key}
                    conn.execute("UPDATE smart_auto_state SET links=? WHERE id=1",(json.dumps(links,sort_keys=True),))


def export_plans(proposals, membership, names, health, existing):
    """Only exact same Samsung adapter source. Keep cross-provider copies."""
    planned={}
    occupied={m["key"] for r in existing.values() for m in [r["keeper"]]+r["backups"]}
    def member(row):
        key=row["stream_key"].hex()
        cid=row["channel"]["channelid"]
        ident=health.identity(row["channel"])
        if not ident or not row["epg"] or cid not in membership:
            raise ValueError("Unmapped source")
        return dict(key=key,epg=row["epg"],groups=sorted(row["groups"]),
                    identity=list(ident),cid=cid,slug=row["slug"],
                    kodi_groups=sorted(names[g] for g in membership[cid]))
    for keeper, backups, _, _ in proposals:
        if not keeper or keeper["provider"]!=ADAPTER or not backups:
            continue
        pid=int(keeper["slug"].split(".")[0])
        key=keeper["stream_key"].hex()
        old=existing.get(key)
        if key in occupied and not old:
            continue
        k=member(keeper)
        if old:
            # Original export groups are retained for validation. A later scan
            # can extend a remembered rule only if the previously merged union
            # is present. Never overwrite a previously approved backup.
            expected=set().union(*(set(m["groups"]) for m in [old["keeper"]]+old["backups"]))
            if (old["pid"]!=pid or any(k[x]!=old["keeper"][x] for x in ("key","epg","slug","identity"))
                    or set(k["groups"])!=expected):
                continue
            k=old["keeper"]
        added=[]
        for b in backups:
            if b["provider"]!=ADAPTER or int(b["slug"].split(".")[0])!=pid:
                continue
            m=member(b)
            if m["key"] not in occupied:
                added.append(m)
        if added:
            planned[key]=dict(pid=pid,keeper=k,backups=(old["backups"] if old else [])+added)
            occupied.update([key]+[m["key"] for m in added])
    return planned


def apply_export(health,store,d,reg,ledger,dup):
    if health.xbmcaddon.Addon(ADAPTER).getAddonInfo("version")!="0.4.3":
        d.ok(TITLE,"Update Blinkie Country Groups to 0.4.3 before applying. Nothing changed.")
        return False
    def fresh():
        health.merge_idle()
        if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
            raise RuntimeError("Stop playback before applying.")
        (_,groups),channels,warning=dup.snapshot(health,store,d)
        if warning:
            raise RuntimeError(warning)
        names={}
        membership,protected=dup.protections(health,channels,dup.mapped_ids(groups),names)
        proposals,updates=propose(groups,reg.preferences(),membership,protected,names,dup)
        existing=ledger.rules()
        return export_plans(proposals,membership,names,health,existing),existing,updates
    planned,existing,updates=fresh()
    count=sum(len(r["backups"])-len(existing.get(k,{}).get("backups",[])) for k,r in planned.items())
    if not count:
        d.ok(TITLE,"No new safe Samsung adapter rules. Other sources or unresolved copies stay visible.")
        return False
    if not d.yesno(TITLE,"Save rules for {} proposed Samsung backups and preserve their groups? "
                  "The next merge rechecks exact source and current schedules; uncertain copies stay visible. "
                  "Restore rules from Smart Blinkie.".format(count)):
        return False
    again,old,updates=fresh()
    if planned!=again or existing!=old:
        raise RuntimeError("Lineup or rules changed; review again. Nothing changed.")
    health.merge_idle()
    reg.save(updates,int(time.time()))
    ledger.save(again)
    return health.offer_merge(d,"{} backup rules saved. Run IPTV Merge now? "
                              "The actual omitted count depends on fresh provider evidence.".format(count))


def native_pairs(proposals,membership,protected,names,dup,existing):
    # Native pause is safe only when no group transfer is needed. Never hide
    # a member or keeper of a still active export rule.
    reserved={m["key"] for r in existing.values() for m in [r["keeper"]]+r["backups"]}
    pairs=[]
    for k,backups,_,_ in proposals:
        if not k or not k.get("stream_key"):
            continue
        for b in backups:
            if not b.get("stream_key") or b["stream_key"].hex() in reserved:
                continue
            if "slyguy.plex.live" not in (k["provider"],b["provider"]):
                continue
            if dup.backup_reason(k,b,membership,protected,names) is None:
                pairs.append((k,b))
    return pairs


def apply_native(health,store,d,reg,ledger,dup):
    health.merge_idle()
    if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
        raise RuntimeError("Stop playback before applying.")
    (_,groups),channels,warning=dup.snapshot(health,store,d)
    if warning:
        raise RuntimeError(warning)
    names={}
    membership,protected=dup.protections(health,channels,dup.mapped_ids(groups),names)
    proposals,updates=propose(groups,reg.preferences(),membership,protected,names,dup)
    pairs=native_pairs(proposals,membership,protected,names,dup,ledger.rules())
    if not pairs:
        d.ok(TITLE,"No safe Plex or cross-provider exclusions with existing group coverage. Distinct or uncovered groups remain visible.")
        return False
    reg.save(updates,int(time.time()))
    return dup.confirm_exclusions(health,store,d,pairs)=="merge"


def auto_setting(store):
    with closing(store.connect()) as conn,conn:
        conn.execute("CREATE TABLE IF NOT EXISTS smart_auto_config (id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL)")
        row=conn.execute("SELECT enabled FROM smart_auto_config WHERE id=1").fetchone()
        return bool(row and row[0])


def toggle_auto(health,store,d):
    enabled=auto_setting(store)
    if enabled:
        question="Disable incremental automatic Samsung rules? Previously auto-added copies return on the next merge. Explicitly approved rules remain."
    else:
        question="Automatically consolidate genuinely new Samsung copies of approved working keepers on future merges? First merge establishes a baseline; existing unknown copies stay visible. Fresh matching schedules and protection checks are still required. Disable here to restore automatic copies."
    if not d.yesno(TITLE,question):
        return False
    health.merge_idle()
    with closing(store.connect()) as conn,conn:
        conn.execute("INSERT OR REPLACE INTO smart_auto_config VALUES (1,?)",(int(not enabled),))
        # Start each enabled period with a fresh baseline, preserving the
        # history of IDs already seen and clearing previous automatic links.
        if conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='smart_auto_state'").fetchone():
            conn.execute("UPDATE smart_auto_state SET pid=-1,links='{}' WHERE id=1")
    return health.offer_merge(d,"Incremental mode {}. Run IPTV Merge now?".format("enabled" if not enabled else "disabled"))


def record_idle_snapshot(health,store):
    # No tuning, endpoint requests, guide parsing or source changes. Only
    # summarise existing local records when Kodi is idle.
    health.merge_idle()
    if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
        return False
    channels=health.channels()
    if not channels:
        return False
    now=int(time.time())
    records=store.records()
    counts=collections.Counter(health.status(records.get(health.identity(c)),now) for c in channels)
    try:
        path=Path(health.xbmcvfs.translatePath("special://logpath/"))/"kodi.log"
        errors=dict(log_counts(path))
    except OSError:
        errors={}
    with closing(store.connect()) as conn,conn:
        conn.execute("CREATE TABLE IF NOT EXISTS smart_idle_summary (id INTEGER PRIMARY KEY, checked INTEGER, summary TEXT)")
        conn.execute("INSERT OR REPLACE INTO smart_idle_summary VALUES (1,?,?)",(now,json.dumps(dict(counts=counts,errors=errors))))
    return True


def show_idle_snapshot(store,d):
    with closing(store.connect()) as conn:
        try:
            row=conn.execute("SELECT checked,summary FROM smart_idle_summary WHERE id=1").fetchone()
        except Exception:
            row=None
    if not row:
        d.ok(TITLE,"No idle summary yet. Leave Kodi idle for at least two minutes. No streams will be opened.")
        return
    summary=json.loads(row[1])
    d.ok(TITLE,time.strftime("%d %b %H:%M",time.localtime(row[0]))+"\n"+
         "\n".join("{}: {}".format(k,v) for k,v in sorted(summary["counts"].items()))+
         "\nSaved evidence only. No active playback tests or confirmed dead channels.")


def show_export_status(store,d):
    with closing(store.connect()) as conn:
        try:
            row=conn.execute("SELECT checked,total,omitted,incremental FROM smart_export_status WHERE id=1").fetchone()
        except Exception:
            row=None
    if not row:
        d.ok(TITLE,"No export report yet. Run a normal IPTV Merge.")
        return
    checked,total,omitted,auto=row
    d.ok(TITLE,"Samsung export at {}\n{} original entries | {} omitted | {} incremental\n"
         "This is the adapter export, not confirmation that Kodi has refreshed its channel list.".format(
             time.strftime("%d %b %H:%M",time.localtime(checked)),total,omitted,auto))


def restore_export(health,d,ledger):
    while True:
        rules=ledger.rules()
        if not rules:
            d.ok(TITLE,"No smart export rules saved.")
            return False
        keys=sorted(rules,key=lambda k:rules[k]["keeper"]["identity"][2])
        pick=d.select("Restore smart backups",["{} | {} backups".format(
            rules[k]["keeper"]["identity"][2],len(rules[k]["backups"])) for k in keys])
        if pick<0:
            return False
        if d.yesno(TITLE,"Restore all copies for this keeper on the next merge?"):
            health.merge_idle()
            ledger.restore(keys[pick])
            return health.offer_merge(d,"Rule removed. Run IPTV Merge to restore the original copies?")


# Only aggregate classifications; raw log lines, URLs and tokens are never stored or displayed.
LOG_PATTERNS = (
    ("HTTP 401/403 (access denied; cause uncertain)", re.compile(r"\b(?:HTTP(?:/[\d.]+)?(?: error| code| status)?[ :]+|returned error[ :]+)(?:401|403)\b", re.I)),
    ("HTTP 404/410 (resource unavailable)", re.compile(r"\b(?:HTTP(?:/[\d.]+)?(?: error| code| status)?[ :]+|returned error[ :]+)(?:404|410)\b", re.I)),
    ("HTTP 429 (rate limited)", re.compile(r"\b(?:HTTP(?:/[\d.]+)?(?: error| code| status)?[ :]+|returned error[ :]+)429\b", re.I)),
    ("Timeout messages", re.compile(r"\b(?:timed out|timeout)\b", re.I)),
    ("Network/DNS errors", re.compile(r"could not resolve|connection refused|network is unreachable|failed to connect", re.I)),
    ("Playback/decoder errors", re.compile(r"playback failed|error opening stream|failed to open (?:demuxer|codec)|CVideoPlayer.*(?:error|failed)", re.I)),
)

def _count_lines(file):
    counts = collections.Counter()
    for line in file:
        value = line.decode("utf-8","replace")
        for label,pattern in LOG_PATTERNS:
            if pattern.search(value):
                counts[label] += 1
    return counts


def log_counts(path):
    with Path(path).open("rb") as f:
        size = f.seek(0,2)
        f.seek(max(0,size-MAX_LOG_BYTES))
        if size > MAX_LOG_BYTES:
            f.readline()  # omit possibly partial line
        return _count_lines(f)


def log_marker(health):
    try:
        path = Path(health.xbmcvfs.translatePath("special://logpath/")) / "kodi.log"
        st = path.stat()
        return path,st.st_dev,st.st_ino,st.st_size
    except (OSError,TypeError,ValueError):
        return None


def tune_findings(marker):
    """A log window is temporal correlation, not proof of channel root cause."""
    if marker is None:
        return {}
    path,dev,ino,offset=marker
    try:
        with path.open("rb") as f:
            import os
            st=os.fstat(f.fileno())
            if (st.st_dev,st.st_ino)!=(dev,ino) or not 0<=st.st_size-offset<=MAX_LOG_BYTES:
                return {}
            f.seek(offset)
            return dict(_count_lines(f.read(st.st_size-offset).splitlines()))
    except OSError:
        return {}


def record_findings(store,key,state,marker):
    findings=tune_findings(marker)
    # Save only known labels and counts; never persist log text.
    try:
        with closing(store.connect()) as conn, conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS smart_diagnostics (
                client INTEGER, uid INTEGER, name TEXT, state TEXT, checked INTEGER,
                findings TEXT, PRIMARY KEY(client,uid,name))""")
            conn.execute("INSERT OR REPLACE INTO smart_diagnostics VALUES (?,?,?,?,?,?)",
                         (*key,state,int(time.time()),json.dumps(findings)))
    except (OSError,TypeError,ValueError):
        pass
    except Exception:
        # Diagnostics are best-effort; never interrupt scanning.
        pass


def saved_findings(store):
    try:
        with closing(store.connect()) as conn:
            rows=conn.execute("SELECT client,uid,name,state,findings FROM smart_diagnostics")
            allowed={label for label,_ in LOG_PATTERNS}
            return {(c,u,n):(state,{k:v for k,v in json.loads(raw).items()
                                          if k in allowed and type(v) is int and v>=0})
                    for c,u,n,state,raw in rows}
    except Exception:
        return {}


def diagnostics(health, store, d):
    attempts = store.duplicate_attempts()
    channels = health.channels()
    # Exact local channel identity. Counts are latest saved outcomes, not total events.
    current = [(c, attempts[health.identity(c)]) for c in channels if health.identity(c) in attempts]
    counts = collections.Counter(a[0] for _,a in current)
    summary = "Saved test outcomes: " + ", ".join("{} {}".format(v,k) for k,v in sorted(counts.items()))
    labels = ["Latest saved outcomes", "Recent Kodi log error counts",
              "Per-channel diagnostic observations", "Review unresolved channels"]
    while True:
        choice = d.select("Playback diagnostics", labels)
        if choice < 0:
            return False
        if choice == 0:
            d.ok(TITLE, summary if current else "No saved test outcomes.")
        elif choice == 1:
            try:
                path = Path(health.xbmcvfs.translatePath("special://logpath/")) / "kodi.log"
                findings = log_counts(path)
                d.ok(TITLE, "Current log (last 4 MiB; not attributed to specific channels):\n" +
                     ("\n".join("{}: {}".format(k,v) for k,v in findings.items()) or "No recognised error messages."))
            except OSError:
                d.ok(TITLE, "Current local log is unavailable.")
        elif choice == 2:
            findings = saved_findings(store)
            items = [(c,findings[health.identity(c)]) for c in channels if health.identity(c) in findings]
            if not items:
                d.ok(TITLE,"No diagnostic windows recorded yet. Previous test results are still saved.")
                continue
            picked = d.select("Diagnostic observations (not confirmed causes)",
                              [health.label(c,state) for c,(state,_) in items])
            if picked >= 0:
                _,(state,counts) = items[picked]
                d.ok(TITLE, state + "\n" + ("\n".join("{}: {}".format(k,v) for k,v in counts.items())
                    or "No recognised log error during test."))
        else:
            import duplicates
            if duplicates.cleanup_review(health,store,d):
                return True


def menu(health, store, d):
    import duplicates
    previous = 0
    while True:
        choice = d.select(TITLE, ["Build / review smart lineup (no changes)",
                                  "Playback diagnostics",
                                  "Remembered keeper count",
                                  "Apply safe Samsung duplicate rules",
                                  "Restore smart backups",
                                  "Apply safe Plex / cross-provider backups",
                                  "Automatic new Samsung copies: "+("ON" if auto_setting(store) else "OFF"),
                                  "Background health summary",
                                  "Last Samsung consolidation result",
                                  "Smart Plex / Samsung lineup (new)"], preselect=previous)
        if choice < 0:
            return False
        previous = choice
        reg = Register(store)
        if choice == 3:
            if apply_export(health,store,d,reg,Consolidation(store),duplicates):
                return True
        elif choice == 4:
            if restore_export(health,d,Consolidation(store)):
                return True
        elif choice == 5:
            if apply_native(health,store,d,reg,Consolidation(store),duplicates):
                return True
        elif choice == 6:
            if toggle_auto(health,store,d):
                return True
        elif choice == 7:
            show_idle_snapshot(store,d)
        elif choice == 8:
            show_export_status(store,d)
        elif choice == 9:
            import lineup
            lineup.menu(health,store,d)
        elif choice == 2:
            d.ok(TITLE, "{} exact source entries linked to preferred keepers. "
                 "Never used to hide a channel without fresh evidence.".format(len(reg.preferences())))
        elif choice == 1:
            if diagnostics(health,store,d):
                return True
        else:
            if health.xbmc.Player().isPlaying() or health.rpc("Player.GetActivePlayers"):
                d.ok(TITLE,"Stop playback before comparing the lineup.")
                continue
            (_, groups), channels, warning = duplicates.snapshot(health,store,d)
            if warning:
                d.ok(TITLE,warning)
                continue
            names = {}
            membership, protected = duplicates.protections(health,channels,duplicates.mapped_ids(groups),names)
            proposals, updates = propose(groups,reg.preferences(),membership,protected,names,duplicates)
            reg.save(updates,int(time.time()))
            eligible = [(keeper, backups, extra) for keeper,backups,extra,_ in proposals if keeper and backups]
            d.ok(TITLE, "{} working preferred channels | {} proposed backups\n"
                 "{} keepers need extra country groups.\nNo channels hidden. No streams opened.".format(
                     sum(k is not None for k,_,_,_ in proposals), sum(len(b) for _,b,_ in eligible),
                     sum(bool(e) for _,_,e in eligible)))
            if eligible:
                while True:
                    selected = d.select("Proposed smart lineup", ["{} | {} backups{}".format(k["name"],len(b),
                                          " | +" + ", ".join(e) if e else "") for k,b,e in eligible])
                    if selected < 0:
                        break
                    k,b,e=eligible[selected]
                    d.ok(TITLE, "Keep: {}\nProposed backups: {}\nAdd country groups: {}\nReport only.".format(
                         duplicates.source_label(k),len(b),", ".join(e) or "None"))
