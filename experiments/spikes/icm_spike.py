"""Timing + correctness spike: exact Malmuth-Harville ICM, vectorised over finishing orders,
batched over several stack vectors; compared with the kit's recursive allin.scoring.icm."""

import itertools
import statistics
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])
from allin.scoring import icm as kit_icm  # noqa: E402  (dev-only: imports pokerkit via allin.table)

PAYOUTS = np.array([40, 25, 15, 10, 6, 4], dtype=np.float64)
PERMS = {n: np.array(list(itertools.permutations(range(n))), dtype=np.int64) for n in range(1, 7)}


def icm_batch(stacks: np.ndarray, payouts: np.ndarray) -> np.ndarray:
    """stacks: (B, n) positive chips -> (B, n) expected payouts. Exact, enumerates n! orders."""
    b, n = stacks.shape
    perms = PERMS[n]  # (P, n): perms[p, k] = player finishing k-th
    s = stacks[:, perms]  # (B, P, n) stacks in finishing order
    remaining = np.cumsum(s[:, :, ::-1], axis=2)[:, :, ::-1]  # chips left before each pick
    prob = np.prod(s / remaining, axis=2)  # (B, P) probability of each order
    out = np.zeros((b, n))
    pay = payouts[:n]
    for k in range(n):  # place k
        np.add.at(out, (np.arange(b)[:, None], perms[None, :, k]), prob * pay[k])
    return out


def icm_batch_fast(stacks, payouts):
    """Same, using a precomputed one-hot (P, n, n) placement matrix instead of add.at."""
    b, n = stacks.shape
    perms = PERMS[n]
    s = stacks[:, perms]
    remaining = np.cumsum(s[:, :, ::-1], axis=2)[:, :, ::-1]
    prob = np.prod(s / remaining, axis=2)  # (B, P)
    onehot = ONEHOT[n]  # (P, n_players, n_places) 1 if player at place
    return np.einsum("bp,pik,k->bi", prob, onehot, payouts[:n])


ONEHOT = {}
for n, perms in PERMS.items():
    oh = np.zeros((len(perms), n, n))
    for p, order in enumerate(perms):
        for place, player in enumerate(order):
            oh[p, player, place] = 1.0
    ONEHOT[n] = oh


def bench(fn, *args, reps=400):
    t = []
    for _ in range(reps):
        t0 = time.process_time_ns()
        fn(*args)
        t.append((time.process_time_ns() - t0) / 1000)
    t.sort()
    return statistics.median(t), t[int(0.99 * len(t))]


rng = np.random.default_rng(0)
for n in (6, 5, 4, 3):
    st = rng.integers(200, 5000, size=(1, n)).astype(np.float64)
    ref = kit_icm([int(x) for x in st[0]], list(PAYOUTS[:n]))
    got = icm_batch_fast(st, PAYOUTS)[0]
    err = max(abs(a - b) for a, b in zip(ref, got))
    print(f"n={n}: max |vectorised - kit| = {err:.2e}")

print("\nCPU microseconds (median, p99)")
for n in (6, 4):
    for batch in (1, 4, 12):
        st = rng.integers(200, 5000, size=(batch, n)).astype(np.float64)
        m1, p1 = bench(icm_batch, st, PAYOUTS)
        m2, p2 = bench(icm_batch_fast, st, PAYOUTS)
        print(f"  n={n} batch={batch:<3} add.at: {m1:6.0f} / {p1:6.0f}   einsum: {m2:6.0f} / {p2:6.0f}")
    stl = [int(x) for x in rng.integers(200, 5000, size=n)]
    m3, p3 = bench(kit_icm, stl, list(PAYOUTS[:n]), reps=100)
    print(f"  n={n} kit recursive pure-Python, one vector: {m3:6.0f} / {p3:6.0f}")

m, p = bench(time.process_time_ns, reps=20000)
t0 = time.perf_counter_ns()
for _ in range(100000):
    time.process_time_ns()
per = (time.perf_counter_ns() - t0) / 100000
print(f"\ntime.process_time_ns() call cost ~{per:.0f} ns")
t0 = time.perf_counter_ns()
for _ in range(100000):
    time.thread_time_ns()
per = (time.perf_counter_ns() - t0) / 100000
print(f"time.thread_time_ns() call cost ~{per:.0f} ns")
