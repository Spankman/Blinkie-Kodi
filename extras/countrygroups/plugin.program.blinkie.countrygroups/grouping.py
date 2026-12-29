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
