"""Offline tests for the lab's durable progress evidence (no Kodi required)."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from unittest.mock import MagicMock, patch

import kodi_lab


class LabProgressTests(unittest.TestCase):
    def test_reports_before_and_after_each_blocking_stage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.json"

            def fake_run():
                self.assertEqual(json.loads(path.read_text())["phase"], "python_entry")
                kodi_lab.phase("wait_for_kodi_rpc")
                kodi_lab.check("synthetic_check", True, 1)
                saved = json.loads(path.read_text())
                self.assertEqual(saved["phase"], "wait_for_kodi_rpc")
                self.assertEqual(saved["checks"]["synthetic_check"], {"passed": True, "value": 1})
                self.assertFalse(saved["passed"])

            with patch.object(kodi_lab, "run", fake_run):
                kodi_lab.main(tmp, tmp)
            self.assertFalse((Path(tmp) / "report.json.tmp").exists())

    def test_timeout_keeps_last_phase_and_does_not_claim_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_run():
                kodi_lab.phase("generate_synthetic_clip")
                raise subprocess.TimeoutExpired("synthetic ffmpeg", 90)

            with patch.object(kodi_lab, "run", fake_run):
                with self.assertRaises(subprocess.TimeoutExpired):
                    kodi_lab.main(tmp, tmp)
            saved = json.loads((Path(tmp) / "report.json").read_text())
            self.assertEqual(saved["phase"], "generate_synthetic_clip")
            self.assertIn("TimeoutExpired", saved["error"])
            self.assertFalse(saved["passed"])

    def test_failed_assertion_is_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            def fake_run():
                kodi_lab.phase("wait_for_channel_import")
                kodi_lab.check("all_channels", False, 0)
            with patch.object(kodi_lab, "run", fake_run):
                with self.assertRaises(AssertionError):
                    kodi_lab.main(tmp, tmp)
            saved = json.loads((Path(tmp) / "report.json").read_text())
            self.assertFalse(saved["checks"]["all_channels"]["passed"])
            self.assertFalse(saved["passed"])


class LabProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.profile = root / "userdata"
        self.packages = root / "packages"
        for name in ("skin.blinkie", "script.blinkie.setup"):
            folder = self.packages / name
            folder.mkdir(parents=True)
            with zipfile.ZipFile(folder / (name + "-test.zip"), "w") as z:
                z.writestr(name + "/addon.xml", '<addon id="' + name + '" version="0"/>')
        # Exercise the actual prepare path without invoking Kodi or generating video.
        with patch.multiple(kodi_lab, PROFILE=self.profile, ADDONS=root / "addons",
                            PACKAGES=self.packages, RESULTS=root, COUNT=3, BASE=2), \
                patch.object(kodi_lab.subprocess, "run"):
            kodi_lab.prepare()

    def test_omega_gui_settings_include_required_subsettings_and_valid_update_mode(self):
        root = ET.parse(self.profile / "guisettings.xml").getroot()
        self.assertEqual(root.tag, "settings")
        self.assertEqual(root.get("version"), "2")
        self.assertIsNotNone(root.find("resolutions"))
        self.assertIsNotNone(root.find("viewstates"))
        settings = {el.get("id"): el.text for el in root.findall("setting")}
        self.assertEqual(settings["services.webserver"], "false")
        self.assertEqual(settings["services.esenabled"], "true")
        self.assertEqual(settings["services.esallinterfaces"], "false")
        self.assertEqual(settings["services.zeroconf"], "false")
        self.assertNotIn("services.webserverpassword", settings)
        advanced = ET.parse(self.profile / "advancedsettings.xml").getroot()
        self.assertEqual(advanced.findtext("jsonrpc/tcpport"), str(kodi_lab.RPC_PORT))
        self.assertEqual(settings["general.addonupdates"], "2")
        self.assertEqual(settings["addons.updatemode"], "0")
        self.assertNotIn("pvrmanager.syncchannelgroups", settings)

    def test_gui_subsettings_do_not_leak_into_native_pvr_instances(self):
        folder = self.profile / "addon_data" / "pvr.iptvsimple"
        for index, enabled in ((1, "false"), (2, "true")):
            root = ET.parse(folder / ("instance-settings-%d.xml" % index)).getroot()
            self.assertIsNone(root.find("resolutions"))
            self.assertIsNone(root.find("viewstates"))
            settings = {el.get("id"): el.text for el in root.findall("setting")}
            self.assertEqual(settings["kodi_addon_instance_enabled"], enabled)
        self.assertEqual(settings["m3uUrl"],
                         "http://127.0.0.1:%d/playlist.m3u8" % kodi_lab.PORT)


class NativeRpcTests(unittest.TestCase):
    def fake_connection(self, chunks):
        conn = MagicMock()
        conn.__enter__.return_value = conn
        conn.recv.side_effect = chunks
        return conn

    def test_fragmented_utf8_with_unsolicited_announcement(self):
        notice = b'{"jsonrpc":"2.0","method":"Player.OnStop","params":{}}'
        response = '{"jsonrpc":"2.0","id":1,"result":{"channel":"Café"}}'.encode()
        split = response.index(b'\xc3') + 1
        conn = self.fake_connection([notice + response[:split], response[split:]])
        with patch.object(kodi_lab.socket, "create_connection", return_value=conn) as connect:
            result = kodi_lab.rpc("PVR.GetChannels", {"channelgroupid": "alltv"})
        self.assertEqual(result, {"channel": "Café"})
        connect.assert_called_once_with(("127.0.0.1", kodi_lab.RPC_PORT), timeout=kodi_lab.RPC_TIMEOUT)
        sent = json.loads(conn.sendall.call_args.args[0])
        self.assertEqual(sent, {"jsonrpc": "2.0", "id": 1, "method": "PVR.GetChannels",
                                "params": {"channelgroupid": "alltv"}})

    def test_rpc_error_and_wrong_response_id_fail_closed(self):
        for response, error in (
            (b'{"jsonrpc":"2.0","id":1,"error":{"code":-32601}}', "-32601"),
            (b'{"jsonrpc":"2.0","id":2,"result":true}', "response ID"),
        ):
            with self.subTest(response=response):
                with patch.object(kodi_lab.socket, "create_connection",
                                  return_value=self.fake_connection([response])):
                    with self.assertRaisesRegex(RuntimeError, error):
                        kodi_lab.rpc("JSONRPC.Ping")

    def test_truncated_response_and_bounded_size(self):
        with patch.object(kodi_lab.socket, "create_connection",
                          return_value=self.fake_connection([b'{"jsonrpc":', b""])):
            with self.assertRaisesRegex(ConnectionError, "ended early"):
                kodi_lab.rpc("JSONRPC.Ping")
        with patch.multiple(kodi_lab, RPC_MAX_BYTES=4), \
                patch.object(kodi_lab.socket, "create_connection",
                             return_value=self.fake_connection([b'{"jsonrpc":'])):
            with self.assertRaisesRegex(RuntimeError, "exceeds limit"):
                kodi_lab.rpc("JSONRPC.Ping")
