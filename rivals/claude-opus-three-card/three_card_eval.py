"""Vectorized best-five-of-eight rank and suit evaluator."""

from math import comb

import numpy as np


POSITIONS = np.arange(8)
COLEX = np.array([[comb(rank + i, i + 1) for rank in range(13)] for i in POSITIONS])
CARD_MASK = np.left_shift(np.uint64(1), (np.arange(52) % 4 * 13 + np.arange(52) // 4).astype(np.uint64))


def masks(cards):
    return np.bitwise_or.reduce(CARD_MASK[cards], axis=-1)


def value(cards, ranks, flushes):
    sorted_ranks = np.sort(cards >> 2, axis=-1)
    index = COLEX[POSITIONS, sorted_ranks].sum(axis=-1)
    suits = masks(cards)
    made = ranks[index]
    for shift in (0, 13, 26, 39):
        made = np.maximum(made, flushes[(suits >> shift) & 8191])
    return made
