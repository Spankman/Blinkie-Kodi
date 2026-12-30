"""Exercise the real setup ZIP validation without a Kodi runtime or release."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from build import SETUP_ID, package
from artwork import monty_dashboard_media
from validate import validate_setup_package


class SetupPackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.source = root / SETUP_ID
        shutil.copytree(ROOT / "extras" / "setup" / SETUP_ID, self.source,
                        ignore=shutil.ignore_patterns("__pycache__"))
        (self.source / "resources").mkdir(exist_ok=True)
        shutil.copyfile(ROOT / "extras" / "keymaps" / "blinkie-live-tv-back.xml",
                        self.source / "resources" / "blinkie-live-tv-back.xml")
        monty_dashboard_media(self.source / "resources/skins/default/media", ROOT / "artwork/approved/Monty-Vision-Official-Master.jpeg")
        self.archive = root / "candidate.zip"

    def validate(self):
        package(self.source, self.archive)
        with zipfile.ZipFile(self.archive) as archive:
            validate_setup_package(archive)

    def test_actual_candidate_accepts_monty(self):
        self.validate()

    def test_missing_monty_is_rejected(self):
        (self.source / "monty.py").unlink()
        with self.assertRaisesRegex(ValueError, "Unexpected setup package files"):
            self.validate()

    def test_extra_file_is_rejected(self):
        (self.source / "unexpected.py").write_text("pass\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unexpected setup package files"):
            self.validate()

    def test_invalid_monty_is_rejected(self):
        (self.source / "monty.py").write_text("def invalid syntax\n", encoding="utf-8")
        with self.assertRaises(SyntaxError):
            self.validate()

