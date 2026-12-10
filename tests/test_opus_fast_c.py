import importlib.util
from pathlib import Path
import random
import unittest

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
        candidate = load_variant("claude-opus-fast-c")
        rng = random.Random(20261601)
        for street in (3, 4, 5):
            for width in (8, 16, 24):
                for _ in range(48):
                    cards = rng.sample(range(52), street + 2)
                    hole, board = cards[:2], cards[2:]
                    for left, right in zip(control.study(hole, board, width),
                                           candidate.study(hole, board, width)):
                        np.testing.assert_array_equal(left, right)
