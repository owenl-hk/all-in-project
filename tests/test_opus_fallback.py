from contextlib import redirect_stderr
from dataclasses import replace
from io import StringIO
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

from allin.bot import Action
from allin.harness import warm_up_states
from allin.loading import load_bot_class


ROOT = Path(__file__).resolve().parents[1]


class OpusFallbackTests(TestCase):
    def test_injected_failures_use_the_starter_and_log_once_per_table(self):
        with patch.object(sys, "path", sys.path.copy()):
            fallback = load_bot_class(ROOT / "rivals/claude-opus-fallback/bot.py")
            starter = load_bot_class(ROOT / "vendor/all-in-kit/examples/starter_bot.py")()
        preflop, flop, river = warm_up_states()
        cases = (
            replace(preflop, hole_cards=("As", "Ad")),
            replace(preflop, hand_number=2, hole_cards=("As", "Ad"), min_raise_to=None, max_raise_to=None),
            replace(preflop, hand_number=3, hole_cards=("7d", "2c")),
            replace(flop, hand_number=4, pot=300),
            replace(river, hand_number=5, hole_cards=("3c", "8h")),
        )
        expected = [Action.raise_to(40), Action.call(), Action.fold(), Action.call(), Action.check()]
        self.assertEqual([starter.act(state) for state in cases], expected)

        for table in range(2):
            with self.subTest(table=table + 1):
                bot = fallback()
                stderr = StringIO()
                with redirect_stderr(stderr):
                    with patch.object(bot, "decide", side_effect=RuntimeError("injected")):
                        self.assertEqual([bot.act(state) for state in cases], expected)
                    with patch.object(bot, "decide", return_value=0):
                        self.assertEqual(bot.act(cases[0]), Action.fold())
                self.assertEqual(stderr.getvalue().splitlines(),
                                 ["Opus Fast: decide failed; using starter fallback"])
