"""Offline tests for the lab's durable progress evidence (no Kodi required)."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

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
