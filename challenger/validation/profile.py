"""Capture paired kit decision states, then audit actions and profile whole act calls."""

import argparse
import cProfile
import gzip
import io
import json
import pstats
import statistics
from collections import Counter, defaultdict
from hashlib import sha256
from math import ceil
from pathlib import Path
from time import thread_time_ns
from unittest.mock import patch

from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.local import Entrant, play_match
from allin.protocol import state_from_json, state_to_json

from experiments.benchmark import table_record


ROOT = Path(__file__).resolve().parents[2]
STARTER = ROOT / "vendor/all-in-kit/examples/starter_bot.py"
PRESSURE = Path(__file__).with_name("pressure") / "pressure_bot.py"
SCHEDULES = {
    "development": ((20261211, 20261212), ("tag", "tag", "caller", "caller", "random")),
    "held_out": ((20261213, 20261214), ("pressure", "pressure", "tag", "caller", "random")),
}
TABLES = 20


def capture(incumbent, output):
    pressure = load_bot_class(PRESSURE)
    house = {**HOUSE_BOTS, "pressure": lambda seed: pressure()}
    fingerprints = {}
    with output.open("xb") as archive, gzip.GzipFile(fileobj=archive, mode="wb", mtime=0) as raw:
        for schedule, (seeds, opponents) in SCHEDULES.items():
            for arm, path in (("starter", STARTER), ("incumbent", incumbent)):
                cls = load_bot_class(path)

                class Recorder:
                    def __init__(self, seed):
                        self.bot = cls()

                    def act(self, state):
                        action = self.bot.act(state)
                        raw.write(json.dumps([schedule, arm, state_to_json(state)], separators=(",", ":")).encode())
                        raw.write(b"\n")
                        return action

                lineup = [Entrant(arm, Recorder, house=True), *(
                    Entrant(name, house[name], house=True) for name in opponents
                )]
                for seed in seeds:
                    match = play_match(lineup, TABLES, seed)
                    fingerprints[f"{schedule}/{arm}/{seed}"] = [
                        table_record(table, lineup, arm, seed, i, 0)["actions_sha256"]
                        for i, table in enumerate(match.tables, 1)
                    ]
    print(json.dumps(fingerprints, indent=2))


def quantiles(values):
    samples = sorted(values)
    return {
        "n": len(samples),
        "p50_us": statistics.median(samples),
        "p95_us": samples[ceil(0.95 * len(samples)) - 1],
        "p99_us": samples[ceil(0.99 * len(samples)) - 1],
        "max_us": samples[-1],
    }


def timings(bot, states):
    by_street = defaultdict(list)
    for _, _, state in states:
        started = thread_time_ns()
        bot.act(state)
        elapsed = (thread_time_ns() - started) / 1000
        by_street[state.street].append(elapsed)
    return {
        "all": quantiles([elapsed for samples in by_street.values() for elapsed in samples]),
        **{street: quantiles(samples) for street, samples in sorted(by_street.items())},
    }


def audit(bot, states):
    counts = defaultdict(Counter)
    results = []
    namespace = type(bot).act.__globals__
    starter = namespace["_starter"]
    legal = namespace["_legal"]
    decide = bot._decide
    group = None
    fallback = False

    def watch_decide(state):
        try:
            return decide(state)
        except Exception:
            counts[group]["strategy_exceptions"] += 1
            raise

    def watch_legal(action, state):
        try:
            valid = legal(action, state)
        except Exception:
            counts[group]["validation_exceptions"] += 1
            raise
        if not valid:
            counts[group]["invalid_starter_actions" if fallback else "invalid_strategy_actions"] += 1
        return valid

    def watch_starter(state):
        nonlocal fallback
        fallback = True
        counts[group]["starter_fallbacks"] += 1
        try:
            return starter(state)
        except Exception:
            counts[group]["starter_exceptions"] += 1
            raise

    with patch.object(bot, "_decide", watch_decide), patch.dict(
        namespace, _legal=watch_legal, _starter=watch_starter
    ):
        for schedule, arm, state in states:
            group = f"{schedule}/{arm}"
            fallback = False
            counts[group]["decisions"] += 1
            counts[group]["missing_profiles"] += bot._profile is None
            results.append(bot.act(state))
    keys = ("decisions", "missing_profiles", "strategy_exceptions", "validation_exceptions",
            "invalid_strategy_actions", "starter_fallbacks", "starter_exceptions",
            "invalid_starter_actions")
    return results, {group: {key: counter[key] for key in keys} for group, counter in counts.items()}


def profile(incumbent, candidate, corpus):
    with gzip.open(corpus, "rt") as raw:
        states = [(schedule, arm, state_from_json(state)) for schedule, arm, state in map(json.loads, raw)]
    before, after = (load_bot_class(path)() for path in (incumbent, candidate))
    for bot in (before, after):
        for _, _, state in states[:1000]:
            bot.act(state)
    # Reverse order on a second pass; keep per-pass tails instead of pooling CPU maxima.
    cpu = {
        "incumbent_then_candidate": [timings(before, states), timings(after, states)],
        "candidate_then_incumbent": [timings(after, states), timings(before, states)],
    }
    previous, before_faults = audit(before, states)
    current, after_faults = audit(after, states)
    diffs = sum(left != right for left, right in zip(previous, current, strict=True))
    stats = cProfile.Profile()
    stats.enable()
    for schedule, _, state in states:
        if schedule == "development":
            before.act(state)
    stats.disable()
    report = io.StringIO()
    pstats.Stats(stats, stream=report).sort_stats("cumulative").print_stats(17)
    print(json.dumps({
        "state_count": len(states),
        "corpus_sha256": sha256(corpus.read_bytes()).hexdigest(),
        "action_mismatches": diffs,
        "internal_before": before_faults,
        "internal_after": after_faults,
        "whole_decision_thread_cpu": cpu,
        "incumbent_development_cprofile": report.getvalue(),
    }, indent=2))
    return int(diffs != 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incumbent", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, help="omit to capture the corpus")
    args = parser.parse_args()
    if args.candidate:
        return profile(args.incumbent, args.candidate, args.corpus)
    capture(args.incumbent, args.corpus)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
