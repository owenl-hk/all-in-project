"""Run paired, seeded benchmarks with the unmodified official All In simulator."""

import argparse
from collections import Counter
from dataclasses import asdict, replace
from datetime import UTC, datetime
from hashlib import sha256
from itertools import groupby
import json
import math
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
from time import perf_counter_ns

import allin
from allin.cli import DEFAULT_OPPONENTS
from allin.hand import ADJUSTED, DIED, ERROR, INVALID, TIMEOUT
from allin.loading import BotLoadError
from allin.local import parse_lineup, play_match
from allin.runner import EVENT_LIMITS, RunnerError
from allin.scoring import POINTS, table_points
from allin.table import EVENT_STRUCTURE

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "vendor" / "all-in-kit"
PROBLEMS = (DIED, ERROR, TIMEOUT, INVALID, ADJUSTED)
REPLAY_LIMITS = replace(
    EVENT_LIMITS,
    decision_us=5_000_000,
    backstop_us=5_000_000,
    stuck_wall_us=5_000_000,
)
BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 0


def git(directory, *args):
    return subprocess.check_output(("git", "-C", str(directory), *args), text=True).strip()


def timestamp():
    return datetime.now(UTC).isoformat()


def file_identity(path):
    path = Path(path).resolve(strict=True)
    return {
        "path": str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
        "sha256": sha256(path.read_bytes()).hexdigest(),
    }


def bot_identity(path):
    path = Path(path).resolve(strict=True)
    files = {}
    for directory, dirs, names in os.walk(path.parent, onerror=_raise_walk_error):
        parent = Path(directory)
        dirs[:] = [name for name in dirs if name not in (".git", "__pycache__")]
        for name in dirs:
            item = parent / name
            if item.is_symlink():
                raise ValueError(f"bot bundle contains a symlink: {item}")
        for name in names:
            if name == ".git":
                continue
            item = parent / name
            if item.is_symlink():
                raise ValueError(f"bot bundle contains a symlink: {item}")
            if not item.is_file():
                raise ValueError(f"bot bundle contains a non-regular file: {item}")
            files[item.relative_to(path.parent).as_posix()] = sha256(item.read_bytes()).hexdigest()
    content = {"entry_point": path.name, "files": dict(sorted(files.items()))}
    return {
        "path": str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
        "bundle_sha256": sha256(json.dumps(content, separators=(",", ":")).encode()).hexdigest(),
        **content,
    }


def _raise_walk_error(error):
    raise error


def provenance():
    if Path(allin.__file__).resolve() != KIT / "src" / "allin" / "__init__.py":
        raise ValueError("allin must come from vendor/all-in-kit; run uv sync --locked")
    if git(KIT, "status", "--porcelain"):
        raise ValueError("vendor/all-in-kit is dirty")
    kit_sha = git(KIT, "rev-parse", "HEAD")
    if kit_sha != git(ROOT, "rev-parse", "HEAD:vendor/all-in-kit"):
        raise ValueError("vendor/all-in-kit does not match the project commit's pin")
    return {
        "kit_git_sha": kit_sha,
        "project_git_sha": git(ROOT, "rev-parse", "HEAD"),
        "project_dirty": bool(git(ROOT, "status", "--porcelain")),
        "benchmark": file_identity(__file__),
        "python": {"implementation": platform.python_implementation(), "version": platform.python_version()},
        "platform": platform.platform(),
    }


def finishing_positions(result):
    """Return inclusive place ranges; ICM does not award survivors unique places."""
    survivors = [seat for seat, hand in enumerate(result.out_on) if hand is None]
    positions = [None] * len(result.out_on)
    for seat in survivors:
        positions[seat] = (1, len(survivors))

    def elimination_key(seat):
        hand = result.out_on[seat]
        return hand, result.hands[hand - 1].starting_stacks[seat]

    knocked_out = [seat for seat, hand in enumerate(result.out_on) if hand is not None]
    place = len(survivors) + 1
    for _, group in groupby(sorted(knocked_out, key=elimination_key, reverse=True), elimination_key):
        tied = list(group)
        for seat in tied:
            positions[seat] = (place, place + len(tied) - 1)
        place += len(tied)
    return positions


def table_record(table, lineup, arm, seed, number, elapsed_ns):
    result = table.result
    positions = finishing_positions(result)
    seats = []
    for seat, entrant in enumerate(table.entrants):
        decisions = [
            timing for hand in result.hands
            for move, timing in zip(hand.moves, hand.timings, strict=True)
            if move.seat == seat
        ]
        problems = [
            {
                "hand": hand.hand_number,
                **asdict(problem),
                "street": hand.moves[problem.move].street,
                "action": asdict(hand.moves[problem.move].action),
                "wall_us": hand.timings[problem.move].wall_us,
            }
            for hand in result.hands for problem in hand.problems if problem.seat == seat
        ]
        counts = Counter(problem["kind"] for problem in problems)
        seats.append({
            "seat": seat,
            "entrant": entrant,
            "bot": lineup[entrant].name,
            "points": table.points[seat],
            "places": positions[seat],
            "icm": result.out_on[seat] is None and positions[seat][1] > 1,
            "final_stack": result.final_stacks[seat],
            "eliminated_on": result.out_on[seat],
            "problem_counts": {kind: counts[kind] for kind in PROBLEMS},
            "decision_total": len(decisions),
            "problems": problems,
            "decision_wall_us": [timing.wall_us for timing in decisions],
            "decision_cpu_us": (
                [timing.cpu_us for timing in decisions]
                if any(timing.cpu_us is not None for timing in decisions) else None
            ),
        })
    return {
        "arm": arm,
        "match_seed": seed,
        "table": number,
        "table_seed": result.seed,
        "hands": len(result.hands),
        "hand_seeds": [hand.seed for hand in result.hands],
        "actions_sha256": sha256(json.dumps([
            [[move.street, move.seat, move.action.kind, move.action.amount] for move in hand.moves]
            for hand in result.hands
        ], separators=(",", ":")).encode()).hexdigest(),
        "elapsed_wall_ns": elapsed_ns,
        "seats": seats,
    }


def run_match(lineup, arm, seed, tables, *, limits=EVENT_LIMITS, structure=EVENT_STRUCTURE, points=None):
    durations = []
    previous = perf_counter_ns()

    def progress(done, total):
        nonlocal previous
        now = perf_counter_ns()
        durations.append(now - previous)
        previous = now

    match = play_match(lineup, tables, seed, structure=structure, progress=progress, limits=limits)
    return [
        table_record(
            table if points is None else replace(table, points=table_points(table.result, points)),
            lineup, arm, seed, number, elapsed,
        )
        for number, (table, elapsed) in enumerate(zip(match.tables, durations, strict=True), 1)
    ]


def stats(values):
    count = len(values)
    mean = statistics.fmean(values)
    if count == 1:
        return {"n": count, "mean": mean, "sample_stddev": None, "ci95": None}
    rng = random.Random(BOOTSTRAP_SEED)
    means = sorted(statistics.fmean(rng.choices(values, k=count)) for _ in range(BOOTSTRAP_SAMPLES))
    percentiles = statistics.quantiles(means, n=200, method="inclusive")
    return {
        "n": count,
        "mean": mean,
        "sample_stddev": statistics.stdev(values),
        "ci95": [percentiles[4], percentiles[194]],
    }


def candidate_seat(record):
    return next(seat for seat in record["seats"] if seat["entrant"] == 0)


def comparison(baseline, candidate):
    def pair_keys(records):
        return [
            (r["match_seed"], r["table"], r["table_seed"], tuple(s["entrant"] for s in r["seats"]))
            for r in records
        ]

    if pair_keys(baseline) != pair_keys(candidate):
        raise ValueError("baseline and candidate tables do not share the same seeded schedule")
    left = [candidate_seat(record)["points"] for record in baseline]
    right = [candidate_seat(record)["points"] for record in candidate]
    return {
        "baseline": stats(left),
        "candidate": stats(right),
        "candidate_minus_baseline": stats([b - a for a, b in zip(left, right, strict=True)]),
    }


def decision_health(runs):
    diagnostics = {}
    issues = []
    for arm, records in runs.items():
        seats = [candidate_seat(record) for record in records]
        counts = {kind: sum(seat["problem_counts"][kind] for seat in seats) for kind in PROBLEMS}
        diagnostics[arm] = {"decision_total": sum(seat["decision_total"] for seat in seats), **counts}
        issues.extend(
            {"arm": arm, "kind": kind, "count": counts[kind]} for kind in (ERROR, INVALID, DIED) if counts[kind]
        )
    timeouts = {arm: counts[TIMEOUT] for arm, counts in diagnostics.items()}
    return diagnostics, {
        "suitable": not issues,
        "issues": issues,
        "timing_affected": any(timeouts.values()),
        "timeouts_by_arm": timeouts,
    }


def print_summary(summary):
    suitability = summary["comparison_suitability"]
    print(f"Run: {summary['status']} ({summary['mode']})", file=sys.stderr)
    for arm, counts in summary["decisions"].items():
        print(
            f"{arm}: {summary[arm]['mean']:.6g} mean points; {counts['decision_total']} decisions; "
            f"{counts[ERROR]} errors, {counts[INVALID]} invalid actions, {counts[ADJUSTED]} adjustments, "
            f"{counts[TIMEOUT]} timeouts, {counts[DIED]} deaths",
            file=sys.stderr,
        )
    if suitability["suitable"]:
        print("Comparison suitability: suitable (no exceptions, invalid actions or deaths in either compared bot)", file=sys.stderr)
    else:
        issues = ", ".join(f"{issue['arm']} {issue['kind']}={issue['count']}" for issue in suitability["issues"])
        print(f"Comparison suitability: COMPROMISED ({issues}); scores include fallback actions", file=sys.stderr)
    if suitability["timing_affected"]:
        counts = ", ".join(f"{arm}={count}" for arm, count in suitability["timeouts_by_arm"].items())
        print(f"Comparison timing: TIMING-AFFECTED ({counts} timeouts); not clean strategy evidence", file=sys.stderr)
    else:
        print("Comparison timing: no timeouts in either compared bot", file=sys.stderr)
    print(json.dumps(summary, indent=2))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def benchmark(args):
    provenance_fields = provenance()
    limits = REPLAY_LIMITS if args.mode == "seeded-replay" else EVENT_LIMITS
    structure = EVENT_STRUCTURE if args.max_hands is None else replace(EVENT_STRUCTURE, max_hands=args.max_hands)
    points = POINTS if args.points is None else args.points
    rule_source = {
        "max_hands": "kit" if args.max_hands is None else "command line",
        "points": "kit" if args.points is None else "command line",
    }
    rules = {
        "event_structure": asdict(structure),
        "points": list(points),
        "rule_source": rule_source,
    }
    opponents = args.against.split(",")
    lineups = {
        "baseline": parse_lineup(args.baseline, args.against),
        "candidate": parse_lineup(args.candidate, args.against),
    }
    manifest = {
        "schema_version": 4,
        **provenance_fields,
        "mode": args.mode,
        "started_at_utc": timestamp(),
        "status": "incomplete",
        "bots": {arm: bot_identity(lineup[0].path) for arm, lineup in lineups.items()},
        "opponents": [
            bot_identity(entrant.path) if entrant.path else spec.strip()
            for spec, entrant in zip(opponents, lineups["baseline"][1:], strict=True)
        ],
        "seeds": args.seed,
        "tables_per_seed_per_arm": args.tables,
        **rules,
        "runner_limits": asdict(limits),
        "bootstrap": {"samples": BOOTSTRAP_SAMPLES, "seed": BOOTSTRAP_SEED, "unit": "table pair"},
    }
    args.output.mkdir(parents=True, exist_ok=False)
    write_json(args.output / "manifest.json", manifest)
    runs = {arm: [] for arm in lineups}
    with (args.output / "tables.jsonl").open("w", encoding="utf-8") as raw:
        for i, seed in enumerate(args.seed):
            order = list(lineups) if i % 2 == 0 else list(reversed(lineups))
            for arm in order:
                records = run_match(
                    lineups[arm], arm, seed, args.tables, limits=limits, structure=structure,
                    points=points if rule_source["points"] == "command line" else None,
                )
                for record in records:
                    raw.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
                raw.flush()
                if args.mode == "seeded-replay" and any(
                    seat["problem_counts"][TIMEOUT] or seat["problem_counts"][DIED]
                    for record in records for seat in record["seats"]
                ):
                    raise ValueError("seeded replay saw a timeout or process death; see incomplete run artifacts")
                runs[arm].extend(records)
    decisions, suitability = decision_health(runs)
    summary = {
        "mode": args.mode,
        "status": "complete",
        **rules,
        "comparison_suitability": suitability,
        "decisions": decisions,
        **comparison(runs["baseline"], runs["candidate"]),
    }
    write_json(args.output / "summary.json", summary)
    manifest.update(status="complete", comparison_suitability=suitability, finished_at_utc=timestamp())
    write_json(args.output / "manifest.json", manifest)
    print(f"Event structure (max_hands from {rule_source['max_hands']}): {structure}", file=sys.stderr)
    print(f"Points ({rule_source['points']}): {', '.join(map(str, points))}", file=sys.stderr)
    print_summary(summary)


def parse_points(value):
    try:
        points = tuple(float(item) for item in value.split(","))
    except ValueError:
        points = ()
    if len(points) != 6 or not all(map(math.isfinite, points)):
        raise argparse.ArgumentTypeError("expected exactly six comma-separated finite numbers")
    return points


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path, help="baseline bot .py file")
    parser.add_argument("--candidate", required=True, type=Path, help="candidate bot .py file")
    parser.add_argument("--against", default=DEFAULT_OPPONENTS, help="five comma-separated opponents")
    parser.add_argument("--seed", required=True, type=int, action="append", help="non-negative match seed (repeatable)")
    parser.add_argument("--tables", type=int, default=20, help="tables per seed per arm (default: 20)")
    parser.add_argument("--max-hands", type=int, help="override the kit's hand cap for both arms")
    parser.add_argument("--points", type=parse_points, help="override the kit's six comma-separated place payouts")
    parser.add_argument(
        "--mode", choices=("official-local", "seeded-replay"), default="official-local",
        help="official limits (default), or relaxed wall-clock limits for replay, not performance",
    )
    parser.add_argument("--output", required=True, type=Path, help="new directory for run artifacts")
    args = parser.parse_args(argv)
    if args.tables < 1:
        parser.error("--tables must be at least 1")
    if args.max_hands is not None and args.max_hands < 1:
        parser.error("--max-hands must be at least 1")
    if any(seed < 0 for seed in args.seed):
        parser.error("match seeds must be non-negative")
    if len(set(args.seed)) != len(args.seed):
        parser.error("match seeds must be distinct")
    opponents = args.against.split(",")
    if len(opponents) != 5 or not all(spec.strip() for spec in opponents):
        parser.error("--against must contain exactly five opponents")
    try:
        benchmark(args)
    except (BotLoadError, RunnerError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"benchmark: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
