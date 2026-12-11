"""Build the rank-only board lookup from the pinned HQ five-card table."""

from itertools import combinations, combinations_with_replacement
from math import comb
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parent
CHOOSE = np.array([[comb(rank + i, i + 1) for rank in range(13)] for i in range(5)])
PICKS = tuple(combinations(range(7), 5))
FIVE_BASE = 14 ** 5


def flush_table(five, pairs):
    """For 5–7 cards of one suit, index by suited rank mask and the off-suit ranks."""
    table = np.empty((8192, 105), np.int16)
    table.fill(-1)
    off_ranks = (pairs, np.arange(13, dtype=np.int32)[:, None], np.empty((1, 0), np.int32))
    for suited, off in zip((5, 6, 7), off_ranks, strict=True):
        same = np.array(list(combinations(range(13), suited)), np.int32)
        masks = (1 << same).sum(1)
        offset = {5: 0, 6: 91, 7: 104}[suited]
        for first in range(0, len(same), 128):
            chunk = same[first:first + 128]
            ranks = np.concatenate((
                np.broadcast_to(chunk[:, None, :], (len(chunk), len(off), suited)),
                np.broadcast_to(off, (len(chunk), len(off), 7 - suited)),
            ), axis=-1)
            best = np.full(ranks.shape[:2], -1, np.int16)
            for pick in PICKS:
                addr = ranks[..., pick[0]]
                for i in pick[1:]:
                    addr = addr * 14 + ranks[..., i]
                if pick[-1] < suited:
                    addr = addr + FIVE_BASE
                np.maximum(best, five[addr], out=best)
            table[masks[first:first + len(chunk)], offset:offset + len(off)] = best
    return table


def build():
    with np.load(ROOT / "tables.npz", allow_pickle=False) as archive:
        five = archive["table"]
    boards = np.array(list(combinations_with_replacement(range(13), 5)), np.int32)
    pairs = np.array([(a, b) for a in range(13) for b in range(a + 1)], np.int32)
    indexes = CHOOSE[np.arange(5), boards].sum(1)
    table = np.empty((len(boards), len(pairs)), np.int16)
    for first in range(0, len(boards), 128):
        chunk = boards[first:first + 128]
        ranks = np.concatenate((np.broadcast_to(pairs, (len(chunk), len(pairs), 2)),
                                np.broadcast_to(chunk[:, None, :], (len(chunk), len(pairs), 5))), axis=-1)
        best = np.full(ranks.shape[:2], -1, np.int16)
        for pick in PICKS:
            addr = ranks[..., pick[0]]
            for i in pick[1:]:
                addr = addr * 14 + ranks[..., i]
            np.maximum(best, five[addr], out=best)
        table[indexes[first:first + len(chunk)]] = best
    np.savez_compressed(ROOT / "ranks.npz", values=table, flush=flush_table(five, pairs))


if __name__ == "__main__":
    build()
