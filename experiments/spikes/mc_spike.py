"""Timing spike only: cost of a vectorised Monte Carlo showdown pipeline in numpy.

Lookup tables are filled with random values of the right shapes and sizes, so this
measures cost, not correctness. Pipeline per call:
  1. deal N samples by fancy-indexing a pre-generated index pool into the live deck
  2. per player: rank-key sum -> searchsorted into a 49,205-entry sorted key table
  3. per player: suit-key sum -> flush lookup; flush rank-mask -> 8,192-entry table
  4. compare hero value with the best opponent value, average wins/ties
"""

import statistics
import sys
import time

import numpy as np

rng = np.random.default_rng(0)
RANK_KEY = rng.integers(0, 2_000_000, size=13).astype(np.int64)
SUIT_KEY = np.array([1, 8, 64, 512], dtype=np.int64)
SORTED_KEYS = np.sort(rng.choice(14_000_000, size=49_205, replace=False)).astype(np.int64)
RANK_VALUE = rng.integers(0, 7462, size=49_205).astype(np.int32)
FLUSH_SUIT = rng.integers(-1, 4, size=7 * 512 + 1).astype(np.int8)
FLUSH_VALUE = rng.integers(0, 7462, size=8192).astype(np.int32)
CARD_RANK = np.arange(52) // 4
CARD_SUIT = np.arange(52) % 4
CARD_RKEY = RANK_KEY[CARD_RANK]
CARD_SKEY = SUIT_KEY[CARD_SUIT]
CARD_BIT = (1 << CARD_RANK).astype(np.int64)


def value7(cards):
    """cards: (N, 7) int array of card ids -> (N,) int32 hand values."""
    rk = CARD_RKEY[cards].sum(axis=1)
    pos = np.searchsorted(SORTED_KEYS, rk)
    np.minimum(pos, len(SORTED_KEYS) - 1, out=pos)
    val = RANK_VALUE[pos]
    sk = CARD_SKEY[cards].sum(axis=1)
    fs = FLUSH_SUIT[sk]
    has = fs >= 0
    if has.any():
        sub = cards[has]
        bits = np.where(CARD_SUIT[sub] == fs[has][:, None], CARD_BIT[sub], 0).sum(axis=1)
        val[has] = FLUSH_VALUE[bits & 8191]
    return val


def make_pool(live, k, size):
    """Pre-generated sample pool: rows of k distinct positions in range(live)."""
    return np.argsort(rng.random((size, live)), axis=1)[:, :k].astype(np.int16)


def equity(hero, board, opponents, n, pool, offset):
    known = set(hero) | set(board)
    deck = np.array([c for c in range(52) if c not in known], dtype=np.int16)
    need_board = 5 - len(board)
    idx = pool[offset : offset + n]
    dealt = deck[idx]  # (n, 2*opponents + need_board)
    runout = dealt[:, :need_board]
    full_board = np.concatenate([np.broadcast_to(np.array(board, dtype=np.int16), (n, len(board))), runout], axis=1)
    hero_cards = np.concatenate([np.broadcast_to(np.array(hero, dtype=np.int16), (n, 2)), full_board], axis=1)
    hv = value7(hero_cards)
    best = np.zeros(n, dtype=np.int32)
    for o in range(opponents):
        hole = dealt[:, need_board + 2 * o : need_board + 2 * o + 2]
        ov = value7(np.concatenate([hole, full_board], axis=1))
        np.maximum(best, ov, out=best)
    return float(np.mean(hv > best) + 0.5 * np.mean(hv == best))


def bench(street_board, opponents, n, reps=300):
    live = 52 - 2 - len(street_board)
    k = 2 * opponents + (5 - len(street_board))
    pool = make_pool(live, k, 20_000)
    times = []
    for r in range(reps):
        off = (r * 997) % (20_000 - n)
        t0 = time.process_time_ns()
        equity((0, 5), street_board, opponents, n, pool, off)
        times.append((time.process_time_ns() - t0) / 1000)
    times.sort()
    return statistics.median(times), times[int(0.99 * len(times))]


print(f"python {sys.version.split()[0]}  numpy {np.__version__}  (CPU time per call, microseconds)")
for street, board in [("preflop", ()), ("flop", (10, 22, 40)), ("river", (10, 22, 40, 33, 47))]:
    for opponents in (1, 2, 5):
        row = []
        for n in (250, 500, 1000, 2000):
            med, p99 = bench(board, opponents, n)
            row.append(f"n={n:<5} med {med:6.0f} p99 {p99:6.0f}")
        print(f"{street:<8} opp={opponents}: " + " | ".join(row))
