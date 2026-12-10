"""Regression tests for startup_cost.py's wall-clock watchdog. Not part of the bot.

Every bot here outlives the watchdog on purpose. Each call also has its own, longer timeout, so
a broken watchdog fails the test instead of hanging it.

Usage, from the repository root: python -m unittest discover -s experiments/spikes -v
"""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "experiments/spikes/startup_cost.py"
KIT = ROOT / "vendor/all-in-kit"
BOT = """
from allin.bot import Action, Bot

class Entry(Bot):
    def act(self, state):
        return Action.check()
"""
WATCHDOG_S = 5  # the real workloads before harness-start must fit inside it
OUTER_S = 60


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def measure(self, bot, python=sys.executable):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--python", str(python), "--kit-src", str(KIT / "src"),
             "--bot", str(bot), "--repeats", "1", "--watchdog-s", str(WATCHDOG_S)],
            capture_output=True, text=True, timeout=OUTER_S,
        )

    def write_bot(self, prefix):
        path = self.directory / "hanging_bot.py"
        path.write_text(prefix + BOT, encoding="utf-8")
        return path

    def assert_killed(self, result, workload, detail):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f"FAILED workload {workload}: killed by the watchdog, still running after "
                      f"{WATCHDOG_S} s of wall time ({detail})", result.stderr)
        self.assertNotRegex(result.stdout, rf"(?m)^{workload}\b")  # never reported as a timing

    def test_bot_that_never_replies_ready_fails(self):
        bot = self.write_bot("import time\ntime.sleep(3600)\n")
        self.assert_killed(self.measure(bot), "harness-start", "no ready reply")

    def test_bot_that_replies_ready_but_never_exits_fails(self):
        bot = self.write_bot("import atexit, time\natexit.register(time.sleep, 3600)\n")
        self.assert_killed(self.measure(bot), "harness-start", "it had replied ready")

    def test_interpreter_that_never_returns_fails(self):
        python = self.directory / "python"
        python.write_text("#!/bin/sh\nexec sleep 3600\n", encoding="utf-8")
        python.chmod(0o755)
        result = self.measure(KIT / "examples/starter_bot.py", python)
        self.assert_killed(result, "interpreter-probe", "no ready reply")

    def test_healthy_bot_is_still_timed(self):
        result = self.measure(KIT / "examples/starter_bot.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"(?m)^harness-start +\d")


if __name__ == "__main__":
    unittest.main()
