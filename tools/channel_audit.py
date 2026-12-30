"""Report-only provider catalogue intelligence. Never fetch stream URLs."""
import argparse
import collections
import gzip
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / "extras/setup/script.blinkie.setup"))
from duplicates import duplicate_key, name_quality, normalized

MAX_BYTES = 128 * 1024 * 1024
REGIONS = ("au","ca","nz","gb","us")


def read(path):
    with gzip.open(path,"rb") as f:
        raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:
        raise ValueError("Catalogue exceeds safe decompressed size")
    return json.loads(raw)


def items(samsung,plex,regions):
    result=[]
    for region in regions:
        for key,row in samsung["regions"][region]["channels"].items():
            result.append(("Samsung",key,row["name"],(region,),row.get("programs")))
    for key,row in plex["channels"].items():
        selected=tuple(sorted(set(regions)&set(row["regions"])))
        if selected:
            result.append(("Plex",key,row["name"],selected,row.get("programs")))
    identities=[(p,k) for p,k,*_ in result]
    if len(set(identities))!=len(identities):
        raise ValueError("Repeated provider IDs: inspect source before further decisions")
    if not result:
        raise ValueError("Empty catalogue")
    return result


def signature(programs,now):
    """Advisory matching exact title/start tuples only, never proof of content."""
    if not isinstance(programs,list):
        return None
    try:
        seq=tuple((p[0],normalized(p[1])) for p in programs
                  if isinstance(p,list) and len(p)>=2 and type(p[0]) is int
                  and isinstance(p[1],str) and now<=p[0]<=now+86400)
    except (ValueError, TypeError):
        return None
    if (len(seq)<5 or len({p[1] for p in seq if p[1]})<3
            or any(not p[1] for p in seq) or seq[-1][0]-seq[0][0]<10800
            or any(a[0]>=b[0] for a,b in zip(seq,seq[1:]))):
        return None
    return seq


def audit(entries,now):
    by_name=collections.defaultdict(list)
    for provider,key,name,regions,programs in entries:
        by_name[duplicate_key(name)].append((provider,key,name,regions,signature(programs,now)))
    groups=[]
    matched=0
    for name,group in sorted(by_name.items()):
        if len(group)<2:
            continue
        by_schedule=collections.defaultdict(list)
        for p,k,n,r,s in group:
            if s:
                by_schedule[s].append((p,k,n,r))
        confirmed=[]
        for cluster in by_schedule.values():
            if len(cluster)<2:
                continue
            matched+=len(cluster)-1
            confirmed.append([{"provider":p,"id":k,"name":n,"regions":r,
                               "quality_priority":name_quality(n)[1]} for p,k,n,r in
                              sorted(cluster,key=lambda x:(name_quality(x[2])[1],x[0],x[1]))])
        groups.append({"normalized_name":name,"entries":len(group),
                       "matching_schedule_candidates":confirmed})
    return {"report_only":True,"as_of":now,"entries":len(entries),
            "providers":dict(collections.Counter(x[0] for x in entries)),
            "name_groups":len(groups),"name_excess":sum(g["entries"]-1 for g in groups),
            "schedule_excess":matched,"groups":groups,
            "limitations":"Metadata only; no playback checks, country equivalence, or automatic exclusions."}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samsung",type=Path,required=True)
    parser.add_argument("--plex",type=Path,required=True)
    parser.add_argument("--regions",nargs="+",choices=REGIONS,default=list(REGIONS))
    parser.add_argument("--as-of",type=int,default=int(time.time()))
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    if len(set(a.regions))!=len(a.regions):
        parser.error("Duplicate region")
    result=audit(items(read(a.samsung),read(a.plex),a.regions),a.as_of)
    result["regions"]=a.regions
    # No stream URL, headers, account details, guide text or local playback history.
    a.output.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="groups"},indent=2))

if __name__=="__main__":
    main()
