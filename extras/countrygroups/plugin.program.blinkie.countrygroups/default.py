"""IPTV Merge adapter: reuse Samsung's own export then add country groups."""
import os
import tempfile
from urllib.parse import quote_plus

from slyguy import plugin
from slyguy.exceptions import PluginError
from slyguy.log import log
from slyguy.session import Session
from slyguy.util import run_plugin

from grouping import transform, region_index, smart_consolidate

SAMSUNG = "plugin://slyguy.samsung.tv.plus/?_="
PROVIDER = SAMSUNG
COUNTRY = None
SOURCE_NAME = "Samsung TV Plus"
TITLE = "Blinkie Country Groups"
METADATA = "https://i.mjh.nz/SamsungTVPlus/.channels.json.gz"


@plugin.route('')
def home(**kwargs):
    folder = plugin.Folder(TITLE)
    if PROVIDER == SAMSUNG:
        folder.add_item(label="Select Samsung TV Plus regions", path=SAMSUNG + "configure_merge")
    return folder


@plugin.route()
@plugin.merge()
def playlist(output, **kwargs):
    # The official Samsung add-on owns region selection, filtering and playback.
    # Do not write into its files or into Kodi's PVR database.
    try:
        metadata = Session().gz_json(METADATA) if PROVIDER == SAMSUNG else None
        index = region_index(metadata) if metadata is not None else None
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(output))) as temp:
            original = os.path.join(temp, "original.m3u8")
            run_plugin(PROVIDER + "playlist&output=" + quote_plus(original))
            with open(original, encoding="utf-8", newline="") as source:
                result, matched, total = transform(source.read(), index=index, country=COUNTRY, sports=True, provider=SOURCE_NAME, categories=True)
            count=manual_count=0
            if PROVIDER == SAMSUNG:
                try:
                    import time
                    from smart_rules import load_rules, incremental_export
                    rules, labels, hidden, context = load_rules(with_context=True)
                    if rules:
                        manual_result,manual_count=smart_consolidate(result,rules,metadata,int(time.time()),labels,hidden)
                        try:
                            rules, new_count=incremental_export(result,rules,metadata,int(time.time()),labels,hidden,context)
                            log.info("Smart Blinkie: {} incremental candidates".format(new_count))
                        except Exception:
                            # Upgrade/disabled automation or invalid local state:
                            # keep the existing approved 0.7.1 rules.
                            pass
                        result, count = smart_consolidate(result, rules, metadata, int(time.time()), labels, hidden)
                        if count<manual_count:
                            result,count=manual_result,manual_count
                        log.info("Smart Blinkie: {} backups omitted from this export".format(count))
                except Exception:
                    # Missing rules, unknown Kodi state, or malformed metadata:
                    # retain the original grouped export, never fail the merge.
                    pass
            staged = os.path.join(temp, "grouped.m3u8")
            with open(staged, "w", encoding="utf-8", newline="") as target:
                target.write(result)
            os.replace(staged, output)
            if PROVIDER == SAMSUNG:
                try:
                    from smart_rules import record_export
                    record_export(total,count,manual_count)
                except Exception:
                    pass
        log.info("Blinkie country groups: {}/{} channels matched".format(matched, total))
    except Exception as exc:
        raise PluginError("Country grouping failed; existing playlist was not replaced: {}".format(exc))


if __name__ == "__main__":
    plugin.dispatch()
