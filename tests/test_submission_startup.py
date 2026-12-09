import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from experiments.check_submission import find_python311, inspect_submission, probe_runtime


STARTER = Path(__file__).resolve().parents[1] / "vendor/all-in-kit/examples/starter_bot.py"
BOT = """\
from allin.bot import Action, Bot

class Entry(Bot):
    def act(self, state):
        return Action.check()
"""


def write_cases(directory):
    for filename, source in {
        "compression_bot.py": "import compression.zstd\n",
        "scoring_bot.py": "from allin.scoring import icm\n",
        "numpy_bot.py": "import numpy\nassert numpy.arange(3).sum() == 3\n",
        "slow_shutdown_bot.py": "import atexit, time\natexit.register(time.sleep, 30)\n",
    }.items():
        (directory / filename).write_text(source + BOT, encoding="utf-8")
    for name, statement in (
        ("relative", "from .helpers import VALUE"),
        ("absolute", "from helpers import VALUE"),
    ):
        with ZipFile(directory / f"{name}.zip", "w") as archive:
            archive.writestr("bot.py", statement + "\nassert VALUE == 7\n" + BOT)
            archive.writestr("helpers.py", "VALUE = 7\n")


class StartupPreflightTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.directory = Path(tmp.name)
        write_cases(cls.directory)
        cls.runtime = probe_runtime(sys.executable)

    def cli(self, path, target, startup=True):
        flags = ["--startup"] if startup else []
        return subprocess.run(
            [sys.executable, "-B", "-m", "experiments.check_submission",
             str(path), "--python", str(target), *flags],
            capture_output=True, text=True, timeout=20,
        )

    def check_boot(self, path, expected, *, static="passed"):
        result = self.cli(self.directory / path, sys.executable)
        self.assertIn("Local preflight; the private uploader remains authoritative.", result.stdout)
        self.assertIn(f"Static checks: {static}", result.stdout)
        self.assertIn(f"Startup: {expected}", result.stdout)
        self.assertEqual(result.returncode, 0 if expected == "passed" else 1, result.stdout + result.stderr)
        return result.stdout

    def test_python_311_static_check_rejects_compression_zstd(self):
        target = os.environ.get("ALLIN_PREFLIGHT_PYTHON311") or find_python311()
        if target is None:
            self.skipTest("Python 3.11 target unavailable")
        result = self.cli(self.directory / "compression_bot.py", target, startup=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Target: Python 3.11.", result.stdout)
        self.assertIn("Static checks: failed", result.stdout)
        self.assertIn("import 'compression.zstd' is not allowed or bundled", result.stdout)

    def test_zip_relative_import_fails_in_pinned_file_loader(self):
        output = self.check_boot("relative.zip", "failed")
        self.assertIn("attempted relative import with no known parent package", output)

    def test_zip_absolute_sibling_import_starts(self):
        self.check_boot("absolute.zip", "passed")

    def test_simulator_only_scoring_fails_without_pokerkit(self):
        output = self.check_boot("scoring_bot.py", "failed")
        self.assertIn("No module named 'pokerkit'", output)

    def test_official_starter_starts(self):
        self.check_boot(STARTER, "passed")

    def test_numpy_starts(self):
        self.check_boot("numpy_bot.py", "passed")

    def test_missing_target_is_unverified(self):
        result = self.cli(STARTER, self.directory / "missing-python")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Target: unverified", result.stdout)
        self.assertIn("Static checks: unverified", result.stdout)
        self.assertIn("Startup: unverified", result.stdout)

    def test_startup_timeout_is_a_failed_startup(self):
        path = self.directory / "slow_bot.py"
        path.write_text("import time\ntime.sleep(30)\n" + BOT, encoding="utf-8")
        with patch("experiments.check_submission.SUBPROCESS_TIMEOUT", 1):
            static, issues, startup = inspect_submission(path, self.runtime, startup=True)
        self.assertEqual((static, issues), ("passed", []))
        self.assertEqual(startup[:2], ("failed", "no ready reply within 1 s"))

    def test_ready_is_a_success_even_if_shutdown_times_out(self):
        output = self.check_boot("slow_shutdown_bot.py", "passed")
        self.assertIn("Startup: passed (pinned harness replied ready)", output)
        self.assertRegex(output, r"Shutdown: timed out after .+; process terminated")
