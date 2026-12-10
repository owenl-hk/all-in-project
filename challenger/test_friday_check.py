import contextlib
from dataclasses import replace
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from allin.hand import ADJUSTED, Problem

from challenger.validation import friday_check


ENTRY = Path(__file__).resolve().parent / "entry"


class FridayCheckTests(unittest.TestCase):
    def test_silent_starter_fallback_fails_command_even_with_clean_kit(self):
        load = friday_check.load_bot_class

        def inject_failure(entry):
            cls = load(entry)

            def unsupported(self, state):
                raise ValueError("unsupported game state")

            cls._decide = unsupported
            return cls

        output = io.StringIO()
        with (
            TemporaryDirectory() as tmp,
            patch.object(friday_check, "load_bot_class", side_effect=inject_failure),
            patch.object(friday_check, "startup_check"),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            code = friday_check.main([str(ENTRY), "--output", str(Path(tmp) / "fallback.zip")])
        lines = output.getvalue()
        self.assertEqual(code, 1, lines)
        self.assertRegex(lines, r"Tables: 20; kit problems: 0; internal starter fallbacks: [1-9]\d*")
        self.assertIn("FAIL: internal starter fallback detected (first at table 1, hand 1", lines)

    def test_kit_problem_fails_table_check_without_fallback(self):
        play = friday_check.play_match

        def inject_problem(*args, **kwargs):
            match = play(*args, **kwargs)
            first, *tables = match.tables
            hand, *hands = first.result.hands
            reported = Problem(0, hand.moves[0].seat, ADJUSTED, "fixture adjustment")
            hand = replace(hand, problems=(reported,))
            first = replace(first, result=replace(first.result, hands=(hand, *hands)))
            return replace(match, tables=[first, *tables])

        output = io.StringIO()
        with (
            patch.object(friday_check, "play_match", side_effect=inject_problem),
            contextlib.redirect_stdout(output),
        ):
            with self.assertRaisesRegex(ValueError, r"kit adjusted at table 1"):
                friday_check.check_tables(ENTRY / "bot.py")
        self.assertRegex(output.getvalue(), r"Tables: 20; kit problems: [1-9]\d*; internal starter fallbacks: 0")
