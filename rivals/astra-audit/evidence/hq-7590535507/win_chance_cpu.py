from itertools import product
import csv
import json
import os
from pathlib import Path
import platform
import random
import sys
from time import process_time_ns

import numpy as np

from lookup import Odds


def main(root):
    variants = ("three", "omaha")
    numbers = dict(zip(variants, (3, 4)))
    configurations = list(product(variants, (1, 3), (0.3, 1.0)))
    odds = {name: Odds(root / f"{name}.npz",
                       sha256=json.loads((root / f"{name}.json").read_text())["sha256"])
            for name in variants}
    rng = random.Random(1462026)
    deck = [r + s for r in "23456789TJQKA" for s in "cdhs"]
    states = [rng.sample(deck, 9) for _ in range(6000)]
    for cfg in configurations:
        variant, opponents, width = cfg
        hole_size = numbers[variant]
        for i, cards in enumerate(states[:120]):
            odds[variant].win_chance(cards[:hole_size], cards[hole_size:hole_size + 3 + i % 3],
                                    opponents, width)
    print(json.dumps({"platform": platform.platform(), "python": platform.python_version(),
                      "numpy": np.__version__, "affinity": sorted(os.sched_getaffinity(0)),
                      "load": os.getloadavg(), "rng_seed": 1462026, "requests_per_cell": len(states),
                      "samples": 64, "clock": "process_time_ns"}))
    samples = {cfg: [] for cfg in configurations}
    with (root / "win-chance-cpu.csv").open("w") as raw:
        writer = csv.writer(raw)
        writer.writerow(("variant", "opponents", "width", "street", "request", "cpu_ns", "equity"))
        for i, cards in enumerate(states):
            for shift in range(len(configurations)):
                cfg = configurations[(i + shift) % len(configurations)]
                variant, opponents, width = cfg
                hole_size = numbers[variant]
                street = 3 + i % 3
                hole, board = cards[:hole_size], cards[hole_size:hole_size + street]
                lookup = odds[variant].win_chance
                before = process_time_ns()
                equity = lookup(hole, board, opponents, width)
                elapsed = process_time_ns() - before
                assert 0 <= equity <= 1, (cfg, hole, board, equity)
                samples[cfg].append(elapsed)
                writer.writerow((*cfg, street, i, elapsed, equity))
    for cfg, times in samples.items():
        for street, values in (("pooled", times), ("flop", times[::3]),
                               ("turn", times[1::3]), ("river", times[2::3])):
            print(*cfg, street, "n", len(values), "p50_us", np.median(values) / 1000,
                  "p99_us", sorted(values)[(99 * len(values) + 99) // 100 - 1] / 1000)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
