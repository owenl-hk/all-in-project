"""Exact Malmuth-Harville ICM by dynamic programming over subsets of players, batched in numpy.

g(S) = probability that the players in S take the top |S| places (any order).
EV_i = s_i * sum over S not containing i of g(S) * pay[|S|] / (T - sum(S)).
Checked against the kit's recursive allin.scoring.icm.
"""

import statistics
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])
from allin.scoring import icm as kit_icm  # noqa: E402

PAYOUTS = np.array([40, 25, 15, 10, 6, 4], dtype=np.float64)


def build_plan(n):
    full = 1 << n
    member = np.array([[(m >> i) & 1 for i in range(n)] for m in range(full)], dtype=np.float64)  # (2^n, n)
    size = member.sum(axis=1).astype(np.int64)
    levels = []
    for k in range(1, n + 1):
        masks = [m for m in range(full) if size[m] == k]
        # for each mask, its k predecessors (mask without player i) and the player i
        preds = np.array([[m & ~(1 << i) for i in range(n) if (m >> i) & 1] for m in masks], dtype=np.int64)
        players = np.array([[i for i in range(n) if (m >> i) & 1] for m in masks], dtype=np.int64)
        levels.append((np.array(masks), preds, players))
    return member, size, levels


PLANS = {n: build_plan(n) for n in range(2, 7)}


def icm_dp(stacks, payouts):
    """stacks: (B, n) float -> (B, n) expected payouts."""
    b, n = stacks.shape
    member, size, levels = PLANS[n]
    total = stacks.sum(axis=1, keepdims=True)  # (B, 1)
    used = stacks @ member.T  # (B, 2^n) chips in each subset
    left = total - used  # chips outside each subset
    g = np.zeros((b, 1 << n))
    g[:, 0] = 1.0
    for masks, preds, players in levels[:-1]:  # the full set is never a predecessor we need
        # g(S) = sum_i g(S - i) * s_i / left(S - i)
        g[:, masks] = (g[:, preds] * stacks[:, players] / left[:, preds]).sum(axis=2)
    pay = np.zeros(n + 1)
    pay[: min(n, len(payouts))] = payouts[:n]
    with np.errstate(divide="ignore", invalid="ignore"):
        w = np.where(left > 0, g * pay[size] / left, 0.0)  # (B, 2^n)
    return stacks * (w @ (1.0 - member))  # sum over S not containing i


def bench(fn, *args, reps=1000):
    t = []
    for _ in range(reps):
        t0 = time.process_time_ns()
        fn(*args)
        t.append((time.process_time_ns() - t0) / 1000)
    t.sort()
    return statistics.median(t), t[int(0.99 * len(t))]


rng = np.random.default_rng(1)
worst = 0.0
for _ in range(300):
    n = int(rng.integers(2, 7))
    st = rng.integers(1, 8000, size=(1, n)).astype(np.float64)
    ref = kit_icm([int(x) for x in st[0]], list(PAYOUTS[:n]))
    got = icm_dp(st, PAYOUTS)[0]
    worst = max(worst, max(abs(a - b) for a, b in zip(ref, got)))
print(f"300 random tables (2-6 players): max |dp - kit| = {worst:.2e}")

print("CPU microseconds (median / p99)")
for n in (6, 5, 4, 3):
    row = []
    for batch in (1, 4, 12, 32):
        st = rng.integers(200, 5000, size=(batch, n)).astype(np.float64)
        m, p = bench(icm_dp, st, PAYOUTS)
        row.append(f"batch={batch:<3} {m:5.0f} / {p:5.0f}")
    print(f"  n={n}: " + " | ".join(row))
