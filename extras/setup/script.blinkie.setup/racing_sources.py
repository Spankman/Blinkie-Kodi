"""TV-remote source model for Monty; uses only already configured PVR channels."""
import duplicates


def choices(channels, number, records, identity, status):
    if number not in (1, 2):
        raise ValueError("Choose Sky Racing 1 or 2")
    candidates = []
    seen = set()
    for channel in channels:
        if channel.get("channeltype") != "tv" or channel.get("hidden") or channel.get("locked"):
            continue
        if duplicates.sky_racing_number(channel.get("channel")) != number:
            continue
        key = identity(channel)
        if key is None or key in seen or type(channel.get("channelid")) is not int:
            continue
        seen.add(key)
        candidates.append((key, channel))
    # Do not renumber on health changes; order by stable client/unique ID.
    return [
        {"number": i, "channel": c, "identity": key,
         "health": status(records.get(key)),
         "label": "Source {} · {} · {}".format(i, c["channel"], status(records.get(key)))}
        for i, (key, c) in enumerate(sorted(candidates, key=lambda item: item[0]), 1)
    ]
