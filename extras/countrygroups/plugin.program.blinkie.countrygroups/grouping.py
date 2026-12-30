"""Pure playlist transformation. Match exact provider channel IDs; never guess."""
import re
from collections import defaultdict

# Quoted attributes may contain commas, so find the title separator outside quotes.
ATTRIBUTE = re.compile(r'(?<!\S)([\w-]+)="([^"]*)"')
TITLE_SEPARATOR = re.compile(r'^(#EXTINF:(?:[^",\r\n]|"[^"\r\n]*")*?)(,.*)$')
SYNTHETIC_REGIONS = {"all", "my_channels"}


def region_index(data):
    regions = data.get("regions")
    if not isinstance(regions, dict):
        raise ValueError("Missing provider regions")
    index = defaultdict(set)
    for code, region in regions.items():
        if code.lower() in SYNTHETIC_REGIONS:
            continue
        name = region.get("name", "").strip()
        if not name or any(c in name for c in ';"\r\n'):
            raise ValueError("Invalid provider region name")
        channels = region.get("channels")
        if not isinstance(channels, dict):
            raise ValueError("Invalid provider region channels")
        for channel_id in channels:
            index[channel_id].add(name)
    if not index:
        raise ValueError("Provider country index is empty")
    return index


# Exact provider identifiers and channel names, not event titles or broad
# keywords like "racing" (which would also match motor racing).
HORSE_IDS = {
    "mjh-racing-fast", "mjh-racingwa-fast", "mjh-sky-racing-1",
    "mjh-sky-racing-2", "mjh-sky-racing-thoroughbred", "mjh-trackside-1",
    "mjh-trackside-2", "mjh-trackside-premier",
}
HORSE_NAMES = {
    "racing.com", "racing wa", "sky racing 1", "sky racing #1",
    "sky racing 2", "sky racing #2", "sky racing - thoroughbred central",
    "sky thoroughbred central", "trackside 1", "trackside 2",
    "trackside premier", "trackside premiere", "racing tv", "at the races",
    "fanduel tv", "tvg", "equidia", "sky sports racing",
}
AFL_NAMES = {"fox footy", "fox footy hd", "fox footy 504", "fox 504",
             "afl", "afl tv", "7afl"}


def sports_groups(ids, name):
    name = " ".join(name.casefold().split())
    groups = set()
    if HORSE_IDS.intersection(ids) or name in HORSE_NAMES:
        groups.add("Horse Racing")
    if name in AFL_NAMES:
        groups.add("AFL")
    return groups


# Only classify from existing explicit provider categories; do not infer a
# genre from a programme title or a channel number.
CATEGORY_ALIASES = {
    "news": "News", "news & weather": "News", "weather": "News",
    "movie": "Movies", "movies": "Movies", "film": "Movies", "films": "Movies",
    "entertainment": "Entertainment", "drama": "Entertainment", "comedy": "Entertainment",
    "reality": "Entertainment", "reality-tv": "Entertainment", "variety": "Entertainment",
    "kids": "Kids", "children": "Kids", "family": "Kids",
    "documentary": "Documentaries", "documentaries": "Documentaries", "history": "Documentaries",
    "music": "Music", "lifestyle": "Lifestyle", "cooking": "Lifestyle", "travel": "Lifestyle",
    "sport": "Other Sports", "sports": "Other Sports", "golf": "Other Sports",
    "soccer": "Other Sports", "football": "Other Sports", "motor sports": "Other Sports",
    "motorsport": "Other Sports", "motor racing": "Other Sports",
}


def category_groups(existing, extra):
    result = {CATEGORY_ALIASES.get(" ".join(group.casefold().split())) for group in existing}
    result.discard(None)
    if extra.intersection({"Horse Racing", "AFL"}):
        result.discard("Other Sports")
    return result


def transform(playlist, index=None, country=None, sports=False, provider=None, categories=False):
    if not playlist.lstrip("\ufeff").startswith("#EXTM3U"):
        raise ValueError("Invalid source playlist")
    output = []
    matched = total = 0
    for line in playlist.splitlines(keepends=True):
        if not line.startswith("#EXTINF:"):
            output.append(line)
            continue
        total += 1
        content = line.rstrip("\r\n")
        newline = line[len(content):]
        parts = TITLE_SEPARATOR.fullmatch(content)
        if not parts:
            raise ValueError("Invalid EXTINF record")
        header, title = parts.groups()
        attributes = {m.group(1).lower(): m for m in ATTRIBUTE.finditer(header)}
        channel = attributes.get("tvg-id")
        if not channel:
            raise ValueError("Missing tvg-id")
        countries = set(index.get(channel.group(2), ())) if index is not None else ({country} if country else set())
        if countries:
            matched += 1
        extra = set(countries)
        if provider:
            if any(c in provider for c in ';"\r\n'):
                raise ValueError("Invalid provider name")
            extra.add("Source: " + provider)
        if sports:
            ids = {m.group(2) for key, m in attributes.items() if key in ("tvg-id", "channel-id")}
            name = attributes["tvg-name"].group(2) if "tvg-name" in attributes else title[1:]
            extra.update(sports_groups(ids, name))
        group = attributes.get("group-title")
        groups = group.group(2).split(";") if group else []
        if categories:
            extra.update(category_groups(groups, extra))
        if not extra:
            output.append(line)
            continue
        groups = list(dict.fromkeys(g.strip() for g in groups if g.strip()))
        groups.extend(c for c in sorted(extra) if c not in groups)
        value = ";".join(groups)
        if group:
            start, stop = group.span(2)
            header = header[:start] + value + header[stop:]
        else:
            header += ' group-title="{}"'.format(value)
        output.append(header + title + newline)
    if not total or (index is not None and not matched):
        raise ValueError("No channels matched source metadata")
    return "".join(output), matched, total


def add_country_groups(playlist, index):
    return transform(playlist, index=index)


# Smart Blinkie: atomically combine only approved, exact Samsung export entries.
# The original provider playlist is regenerated on every merge; no stream or
# provider database is modified. All invalid or stale rules fall back to copies.
def smart_signature(programs, now):
    if not isinstance(programs, list):
        return None
    seq = tuple((p[0], " ".join(p[1].casefold().split())) for p in programs
                if isinstance(p, list) and len(p) >= 2 and type(p[0]) is int
                and isinstance(p[1], str) and now <= p[0] <= now + 86400)
    if (len(seq) < 5 or len({p[1] for p in seq if p[1]}) < 3
            or any(not p[1] for p in seq) or seq[-1][0] - seq[0][0] < 10800
            or any(a[0] >= b[0] for a, b in zip(seq, seq[1:]))):
        return None
    return seq


def smart_consolidate(playlist, rules, metadata, now, playlist_groups=(), hidden_groups=()):
    import hashlib
    # Samsung's verified export format contains exactly EXTINF + plugin URL.
    # If it changes, leave the whole playlist untouched.
    lines = playlist.splitlines(keepends=True)
    if not lines or lines[0].strip() != "#EXTM3U" or (len(lines)-1) % 2:
        return playlist, 0
    entries = {}
    ids = set()
    for i in range(1, len(lines), 2):
        parts = TITLE_SEPARATOR.fullmatch(lines[i].rstrip("\r\n"))
        url = lines[i+1].strip()
        if not parts or not url.startswith("plugin://slyguy.samsung.tv.plus/"):
            return playlist, 0
        header, title = parts.groups()
        attrs = {m.group(1).lower():m for m in ATTRIBUTE.finditer(header)}
        if "tvg-id" not in attrs or "group-title" not in attrs:
            return playlist, 0
        epg = attrs["tvg-id"].group(2)
        digest = hashlib.sha256((title[1:].strip()+"\0"+url).encode()).hexdigest()
        if digest in entries or epg in ids:
            return playlist, 0
        ids.add(epg)
        groups = set(attrs["group-title"].group(2).split(";")) - {""}
        entries[digest] = (i,epg,groups,header,title,attrs["group-title"])
    wanted = {m["epg"] for r in rules for m in [r["keeper"]]+r["backups"]}
    schedules = {}
    for region in metadata.get("regions", {}).values():
        for epg,row in region.get("channels", {}).items():
            if epg not in wanted:
                continue
            sig = smart_signature(row.get("programs"),now)
            if epg in schedules and schedules[epg] != sig:
                schedules[epg] = None
            else:
                schedules[epg] = sig
    removed=set()
    seen=set()
    for rule in rules:
        keeper = rule["keeper"]
        keys = [keeper["key"]] + [b["key"] for b in rule["backups"]]
        if len(set(keys)) != len(keys) or seen.intersection(keys):
            return playlist, 0
        seen.update(keys)
        if any(k not in entries for k in keys):
            continue
        k = entries[keys[0]]
        sig = schedules.get(k[1])
        if not sig or any(schedules.get(entries[x][1]) != sig for x in keys):
            continue
        # Exact approved identity AND original group memberships. A changed
        # source is never silently removed. Country union is applied before omit.
        members = [keeper] + rule["backups"]
        if any(entries[m["key"]][1] != m["epg"] or
               entries[m["key"]][2].union(playlist_groups) != set(m["groups"])
               for m in members):
            continue
        union = set().union(*(entries[x][2] for x in keys))
        if union.union(playlist_groups).intersection(hidden_groups):
            continue
        if any(any(c in g for c in ';"\r\n') for g in union):
            continue
        i,_,_,header,title,group=k
        start,end=group.span(2)
        newline=lines[i][len(lines[i].rstrip("\r\n")):]
        lines[i]=header[:start]+";".join(sorted(union))+header[end:]+title+newline
        for key in keys[1:]:
            j=entries[key][0]
            removed.update((j,j+1))
    return "".join(line for i,line in enumerate(lines) if i not in removed),len(removed)//2
