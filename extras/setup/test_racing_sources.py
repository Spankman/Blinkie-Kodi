import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "script.blinkie.setup"))
import duplicates as dup
import lineup
import racing_sources
import smart


def row(i, name, state="played"):
    return dict(name=name, channel={"channelid": i}, health=state,
                customized=False, groups={"Australia"}, provider="slyguy.plex.live",
                stream_key=bytes([i]), fingerprint=str(i), slug=str(i), epg=str(i))


class RacingTests(unittest.TestCase):
    def test_recognise_labels_without_confusing_channels(self):
        for name in ("Sky Racing 1", "AU | SKY RACING 01 HD", "SkyRacing1 FHD", "Sky Channel 1"):
            self.assertEqual(dup.sky_racing_number(name), 1)
        for name in ("Sky Racing 2 SD", "Sky Racing 02", "SKY-RACING-2", "Sky Channel 2"):
            self.assertEqual(dup.sky_racing_number(name), 2)
        for name in ("Sky Racing 10", "Sky Sports 1", "Trackside 1", ""):
            self.assertIsNone(dup.sky_racing_number(name))

    def test_duplicates_and_smart_never_propose_racing_backups(self):
        a,b=row(1,"Sky Racing 1 HD"),row(2,"Sky Racing 1 SD")
        self.assertEqual(dup.plan([[a,b]],{1:{1},2:{1}},set()),[])
        p,u=smart.propose([[a,b]],{}, {1:{1},2:{1}},set(),{1:"Australia"},dup)
        self.assertIsNone(p[0][0])
        self.assertEqual(u,[])

    def test_old_overlay_rule_fails_open(self):
        a,b="Sky Racing 2 HD","Sky Racing 2 FHD"
        u,v="plugin://slyguy.samsung.tv.plus/?id=a","plugin://slyguy.plex.live/?id=b"
        raw='#EXTM3U\n#EXTINF:-1 tvg-id="a" group-title="Australia",{}\n{}\n#EXTINF:-1 tvg-id="b" group-title="Canada",{}\n{}\n'.format(a,u,b,v)
        self.assertEqual(lineup.render(raw,{dup.stream_key(a,u).hex():[dup.stream_key(b,v).hex()]}),(raw,{}))

    def test_picker_preserves_failed_and_untested_sources(self):
        def c(uid,name,**extra):
            return dict(channelid=uid,clientid=1,uniqueid=uid,channel=name,channeltype="tv",**extra)
        a,b,d=c(2,"Sky Racing 1 HD"),c(1,"Sky Racing 1 FHD"),c(3,"Sky Racing 2")
        hidden=c(4,"Sky Racing 1",hidden=True)
        identity=lambda c:(c["clientid"],c["uniqueid"],c["channel"])
        records={identity(a):"unavailable",identity(b):"played"}
        results=racing_sources.choices([a,d,b,hidden,a],1,records,identity,lambda r:r or "untested")
        self.assertEqual([r["channel"]["channelid"] for r in results],[1,2])
        self.assertEqual([r["health"] for r in results],["played","unavailable"])
        self.assertEqual([r["number"] for r in results],[1,2])
        self.assertEqual(racing_sources.choices([d],2,{},identity,lambda r:r or "untested")[0]["health"],"untested")
