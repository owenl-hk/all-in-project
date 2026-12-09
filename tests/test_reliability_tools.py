import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from experiments.check_submission import MAX_ZIP_BYTES, check_submission, find_python311
from experiments.decision_timing import summarize


class SubmissionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def make_zip(self, **files):
        path = self.root / "bot.zip"
        with ZipFile(path, "w") as archive:
            for name, source in files.items():
                archive.writestr(name, source)
        return path

    def test_single_file_allows_documented_libraries(self):
        path = self.root / "entry.py"
        path.write_text("import math, numpy\nfrom allin.bot import Action\n", encoding="utf-8")
        self.assertEqual(check_submission(path), [])

    def test_single_file_rejects_other_packages_and_unshipped_helpers(self):
        path = self.root / "entry.py"
        path.write_text("import pokerkit\nimport helper\n", encoding="utf-8")
        issues = check_submission(path)
        self.assertEqual(len(issues), 2)
        self.assertIn("'pokerkit'", issues[0])
        self.assertIn("'helper'", issues[1])

    def test_rejects_python_312_only_syntax(self):
        path = self.root / "entry.py"
        path.write_text("type Chips = int\n", encoding="utf-8")
        self.assertIn("incompatible Python source", check_submission(path)[0])

    def test_python_311_rejects_f_string_reusing_quotes(self):
        if find_python311() is None:
            self.skipTest("python3.11 is not available")
        path = self.root / "entry.py"
        path.write_text('label = f"{ "chips" }"\n', encoding="utf-8")
        self.assertIn("incompatible Python source", check_submission(path)[0])

    def test_warns_when_authoritative_syntax_check_is_unavailable(self):
        path = self.root / "entry.py"
        path.write_text("import math\n", encoding="utf-8")
        with patch("experiments.check_submission.find_python311", return_value=None):
            with self.assertWarnsRegex(UserWarning, "does not verify Python 3.11 compatibility"):
                self.assertEqual(check_submission(path), [])

    def test_zip_checks_bundled_sources(self):
        files = {"bot.py": "import helper", "helper.py": "from allin.bot import Action",
                 "lookup.bin": b"\x00"}
        self.assertEqual(check_submission(self.make_zip(**files)), [])
        files["helper.py"] = "from requests import get"
        self.assertIn("helper.py:1: import 'requests'", check_submission(self.make_zip(**files))[0])

    def test_zip_requires_top_level_bot(self):
        self.assertIn("at its top level", check_submission(self.make_zip(**{"src/bot.py": ""}))[0])

    def test_zip_size_limit(self):
        path = self.make_zip(**{"bot.py": ""})
        with path.open("r+b") as file:
            file.truncate(MAX_ZIP_BYTES + 1)
        self.assertIn("exceeds", check_submission(path)[0])


class DecisionTimingTests(unittest.TestCase):
    def test_summary_uses_microseconds_and_nearest_rank_p95(self):
        samples = [2_000_000, 1_000_000, *range(18_000, 0, -1000)]
        self.assertEqual(summarize(samples), {
            "count": 20,
            "p50_us": 10.5,
            "p95_us": 1000.0,
            "max_us": 2000.0,
            "over_1ms": 1,
        })

    def test_cli_sends_bot_prints_to_stderr_and_keeps_stdout_json(self):
        source = """\
from allin.bot import Action, Bot

print("loading bot")

class LoggingBot(Bot):
    def __init__(self):
        print("constructing bot")

    def act(self, state):
        print("making decision")
        return Action.call()
"""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "logging_bot.py"
            path.write_text(source, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", "-m", "experiments.decision_timing",
                 str(path), "--iterations", "2"],
                capture_output=True,
                text=True,
                timeout=10,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["overall"]["count"], 6)
        self.assertEqual(result.stderr.splitlines().count("loading bot"), 1)
        self.assertEqual(result.stderr.splitlines().count("constructing bot"), 2)
        self.assertEqual(result.stderr.splitlines().count("making decision"), 9)
