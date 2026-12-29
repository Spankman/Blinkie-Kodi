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


def add_country_groups(playlist, index):
    if not playlist.lstrip("\ufeff").startswith("#EXTM3U"):
        raise ValueError("Invalid Samsung playlist")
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
            raise ValueError("Invalid Samsung EXTINF record")
        header, title = parts.groups()
        attributes = {m.group(1).lower(): m for m in ATTRIBUTE.finditer(header)}
        channel = attributes.get("tvg-id")
        if not channel:
            raise ValueError("Missing Samsung tvg-id")
        countries = index.get(channel.group(2))
        if not countries:
            output.append(line)
            continue
        matched += 1
        group = attributes.get("group-title")
        groups = group.group(2).split(";") if group else []
        groups = list(dict.fromkeys(g.strip() for g in groups if g.strip()))
        groups.extend(c for c in sorted(countries) if c not in groups)
        value = ";".join(groups)
        if group:
            start, stop = group.span(2)
            header = header[:start] + value + header[stop:]
        else:
            header += ' group-title="{}"'.format(value)
        output.append(header + title + newline)
    if not total or not matched:
        raise ValueError("No Samsung channels matched provider country metadata")
    return "".join(output), matched, total
