"""Vectorized best-five-of-eight rank and suit evaluator."""

from itertools import combinations_with_replacement
from math import comb

import numpy as np


POSITIONS = np.arange(8)
COLEX = np.array([[comb(rank + i, i + 1) for rank in range(13)] for i in POSITIONS])
CARD_MASK = np.left_shift(np.uint64(1), (np.arange(52) % 4 * 13 + np.arange(52) // 4).astype(np.uint64))


def masks(cards):
    return np.bitwise_or.reduce(CARD_MASK[cards], axis=-1)


def rank_index(sorted_ranks):
    return COLEX[POSITIONS[:sorted_ranks.shape[-1]], sorted_ranks].sum(axis=-1)


def board_table(ranks):
    triples = np.array(list(combinations_with_replacement(range(13), 3)))
    boards = np.array(list(combinations_with_replacement(range(13), 5)))
    table = np.zeros((comb(17, 5), comb(15, 3)), dtype=np.int16)
    columns = rank_index(triples)
    for row, board in zip(rank_index(boards), boards, strict=True):
        together = np.sort(np.column_stack((triples, np.broadcast_to(board, (len(triples), 5)))), axis=-1)
        table[row, columns] = ranks[rank_index(together)]
    return table


def board_values(boards, hole_indexes, hole_masks, table, flushes):
    made = table[rank_index(np.sort(boards >> 2, axis=-1))[:, None], hole_indexes]
    board_masks = masks(boards)
    for i, board in enumerate(board_masks.tolist()):
        for shift in (0, 13, 26, 39):
            suit = (board >> shift) & 8191
            if suit.bit_count() >= 2:
                best_flush = flushes[suit | ((hole_masks >> shift) & 8191)]
                np.maximum(made[i], best_flush, out=made[i])
    return made


def value(cards, ranks, flushes, suits=None):
    index = rank_index(np.sort(cards >> 2, axis=-1))
    if suits is None:
        suits = masks(cards)
    made = ranks[index]
    for shift in (0, 13, 26, 39):
        np.maximum(made, flushes[(suits >> shift) & 8191], out=made)
    return made
