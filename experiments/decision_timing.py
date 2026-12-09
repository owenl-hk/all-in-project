"""Measure warmed, in-process bot decisions on the pinned kit's fixed states."""

import argparse
from contextlib import redirect_stdout
import gc
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics
import sys
from time import get_clock_info, perf_counter_ns

from allin.harness import warm_up_states
from allin.loading import load_bot_class

STARTER = Path("vendor/all-in-kit/examples/starter_bot.py")


def summarize(samples):
    ordered = sorted(samples)
    return {
        "count": len(ordered),
        "p50_us": statistics.median(ordered) / 1000,
        "p95_us": ordered[math.ceil(len(ordered) * 0.95) - 1] / 1000,
        "max_us": ordered[-1] / 1000,
        "over_1ms": sum(value > 1_000_000 for value in ordered),
    }


def machine_spec():
    cpu = platform.processor() or platform.machine()
    if platform.system() == "Linux":
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    return {
        "platform": platform.platform(),
        "cpu": cpu,
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "clock": get_clock_info("perf_counter").implementation,
    }


def measure(path, iterations, seed):
    states = warm_up_states()
    random.seed(seed)
    cls = load_bot_class(path)
    spare = cls()
    for state in states:
        spare.act(state)
    del spare
    gc.collect()
    random.seed(seed)
    bot = cls()

    by_street = {state.street: [] for state in states}
    for _ in range(iterations):
        for state in states:
            before = perf_counter_ns()
            bot.act(state)
            elapsed = perf_counter_ns() - before
            by_street[state.street].append(elapsed)
    return {
        "bot": str(path),
        "seed": seed,
        "machine": machine_spec(),
        "overall": summarize([sample for values in by_street.values() for sample in values]),
        "by_street": {street: summarize(values) for street, values in by_street.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bot", nargs="?", type=Path, default=STARTER)
    parser.add_argument("--iterations", type=int, default=10_000, help="samples per warm-up state")
    parser.add_argument("--seed", type=int, default=1, help="seed for Python's random module")
    args = parser.parse_args()
    if args.iterations < 1:
        parser.error("--iterations must be at least 1")
    with redirect_stdout(sys.stderr):
        report = measure(args.bot, args.iterations, args.seed)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
