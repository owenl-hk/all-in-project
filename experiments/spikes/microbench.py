"""Microbenchmarks to ground the architecture budgets. Not part of the bot.

Measures (CPU time via time.process_time_ns where it matters):
1. Harness-side per-decision overhead: decode a JSON request + state_from_json + encode reply.
2. Fixed cost of small numpy calls (dispatch overhead) vs array size.
3. Pure-Python loop costs for a dict/tuple lookup heavy inner loop.
4. gc.collect() cost after numpy import.
"""

import gc
import json
import statistics
import sys
import time

import numpy as np

sys.path.insert(0, sys.argv[1])  # kit src
from allin.bot import Action, GameState, Move  # noqa: E402
from allin.protocol import decode, encode, state_from_json, state_to_json  # noqa: E402


def timeit(fn, n=2000, repeat=5):
    best = []
    for _ in range(repeat):
        t0 = time.perf_counter_ns()
        for _ in range(n):
            fn()
        best.append((time.perf_counter_ns() - t0) / n / 1000)
    return min(best), statistics.median(best)


def make_state(moves):
    hist = []
    streets = ["preflop"] * 8 + ["flop"] * 6 + ["turn"] * 6 + ["river"] * 6
    for i in range(moves):
        hist.append(Move(streets[i % len(streets)], i % 6, Action.raise_to(100 + i) if i % 3 == 0 else Action.call()))
    return GameState(
        hand_number=120, blind_level=5, seat=3, hole_cards=("As", "Kd"), board=("Kh", "7c", "2d", "9s"),
        street="turn", button=0, small_blind=75, big_blind=150, pot=1234,
        stacks=(2000, 1990, 1860, 1940, 0, 2000), bets=(0, 0, 80, 0, 0, 0),
        in_hand=(False, False, True, True, False, False), to_call=80, min_raise_to=160, max_raise_to=1940,
        history=tuple(hist),
    )


print(f"python {sys.version.split()[0]}  numpy {np.__version__}")

print("\n[1] harness overhead per decision (decode request + state_from_json + encode reply)")
for moves in (0, 10, 25, 40):
    st = make_state(moves)
    line = encode({"type": "act", "id": 7, "state": state_to_json(st)})

    def harness_side():
        req = decode(line, 1 << 20)
        s = state_from_json(req["state"])
        encode({"id": req["id"], "kind": "call", "amount": 0})
        return s

    b, m = timeit(harness_side)
    print(f"  history={moves:>2} moves, {len(line):>5} bytes: best {b:6.1f} us, median {m:6.1f} us")

print("\n[2] numpy small-call overhead")
a = np.arange(1000, dtype=np.int32)
tbl = np.random.default_rng(0).integers(0, 7462, size=60000, dtype=np.int32)
idx = np.random.default_rng(1).integers(0, 60000, size=1000)
for label, fn in [
    ("np.add scalar on 1000", lambda: a + 3),
    ("fancy index 1000 into 60k table", lambda: tbl[idx]),
    ("np.sum 1000", lambda: a.sum()),
    ("np.maximum.reduce (10,1000) axis0", lambda: np.maximum.reduce(np.broadcast_to(a, (10, 1000)), axis=0)),
]:
    b, m = timeit(fn, n=5000)
    print(f"  {label:<40} best {b:6.2f} us, median {m:6.2f} us")
for n in (10, 100, 1000, 10000):
    x = np.arange(n, dtype=np.int32)
    b, _ = timeit(lambda: x + 1, n=3000)
    print(f"  x+1 with n={n:<6} best {b:6.2f} us")

rng = np.random.default_rng(2)
for n in (200, 1000, 5000):
    b, _ = timeit(lambda: rng.random((n, 7)).argsort(axis=1), n=200)
    print(f"  rng.random((n,7)).argsort  n={n:<5}  best {b:7.1f} us")
    b, _ = timeit(lambda: rng.integers(0, 52, size=(n, 7)), n=500)
    print(f"  rng.integers((n,7))        n={n:<5}  best {b:7.1f} us")

print("\n[3] pure-Python inner loop costs")
d = {i: i * 3 for i in range(60000)}
keys = list(range(0, 60000, 60))[:1000]


def py_dict_loop():
    s = 0
    for k in keys:
        s += d[k]
    return s


b, _ = timeit(py_dict_loop, n=500)
print(f"  1000 dict lookups + adds: best {b:6.1f} us  ({b:.3f} ns*1000 per op)")

print("\n[4] gc.collect() cost with numpy loaded")
b, m = timeit(gc.collect, n=20)
print(f"  gc.collect(): best {b:7.1f} us, median {m:7.1f} us; tracked objects {len(gc.get_objects())}")
gc.freeze()
b, m = timeit(gc.collect, n=20)
print(f"  after gc.freeze(): best {b:7.1f} us, median {m:7.1f} us")
