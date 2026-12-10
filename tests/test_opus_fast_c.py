import importlib.util
from pathlib import Path
import random
import unittest
from unittest.mock import patch

from allin.harness import warm_up_states
import numpy as np


RIVALS = Path(__file__).resolve().parents[1] / "rivals"


def load_variant(name):
    spec = importlib.util.spec_from_file_location(name, RIVALS / name / "bot.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OpusFastCTest(unittest.TestCase):
    def test_postflop_lookup_matches_part_a(self):
        control = load_variant("claude-opus-fast")
        candidates = [load_variant(name) for name in
                      ("claude-opus-fast-c", "claude-opus-fast-c-work")]
        rng = random.Random(20261601)
        for street in (3, 4, 5):
            for width in (8, 16, 24):
                for _ in range(48):
                    cards = rng.sample(range(52), street + 2)
                    hole, board = cards[:2], cards[2:]
                    expected = control.study(hole, board, width)
                    for candidate in candidates:
                        for left, right in zip(expected, candidate.study(hole, board, width)):
                            np.testing.assert_array_equal(left, right)

    def test_eight_runout_variant_uses_cap_from_first_flop(self):
        variant = load_variant("claude-opus-fast-c-eight")
        bot = variant.RangeBot()
        with patch.object(variant, "study", wraps=variant.study) as study:
            for state in warm_up_states():
                bot.act(state)
        self.assertEqual([call.args[2] for call in study.call_args_list], [8, 8])

    def test_four_runout_variant_handles_all_postflop_streets(self):
        variant = load_variant("claude-opus-fast-c-four")
        bot = variant.RangeBot()
        self.assertEqual(bot.width, 4)
        for street in (3, 4, 5):
            equity, buckets, live = variant.study([0, 1], [2, 6, 10, 14, 18][:street], bot.width)
            self.assertEqual(equity.shape, buckets.shape)
            self.assertTrue(np.isfinite(equity[live > 0]).all())

    def test_fewer_bets_reduces_deep_flop_to_one_raise_candidate(self):
        preflop, flop, _ = warm_up_states()
        for name, candidates in (("claude-opus-fast-c-work", 3),
                                 ("claude-opus-fast-c-bet", 1)):
            variant = load_variant(name)
            bot = variant.RangeBot()
            bot.act(preflop)
            with patch.object(variant, "bisect_left", wraps=variant.bisect_left) as evaluate:
                bot.act(flop)
            self.assertEqual(evaluate.call_count, candidates)
