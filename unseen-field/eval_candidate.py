"""Evaluate a trusted HQ ZIP on the pinned standard kit. Never uploads.

From the worktree: uv run --python 3.11 python unseen-field/eval_candidate.py
CANDIDATE.zip --sha256 PUBLISHED_SHA256 (add --dry-run for a smoke check).
Keep the shared uf-runs seed ledger to prevent reuse across candidate evaluations.
"""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack, closing
import ctypes
from dataclasses import asdict
from functools import wraps
import gzip
from hashlib import sha256
import json
import math
import multiprocessing
import os
from pathlib import Path
import random
import secrets
import sqlite3
import subprocess
import sys
from time import clock_gettime_ns
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from allin.bot import Bot
from allin.hand import ADJUSTED
from allin.harness import warm_up_states
from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.local import parse_lineup
from allin.protocol import state_to_json
from allin.runner import BotProcess, EVENT_LIMITS
from allin.scoring import POINTS
from allin.table import EVENT_STRUCTURE, play_table
from experiments import benchmark, check_submission

BASE = ROOT / "rivals/claude-opus-fallback/bot.py"
STARTER = ROOT / "vendor/all-in-kit/examples/starter_bot.py"
CONTROL = "0c2cee84adff09305bdc8febcea786cbdae8f42b"
KIT_SHA = "5b2b58fe4558e87c3bc6c4835041a9321900a8db"
EVIDENCE = ROOT.parent / "uf-runs"
PINS = {"opus": ("b9e6bed", "rivals/claude-opus/bot.py"),
        "astra": ("d26614f", "rivals/chatgpt-astra/bot.py"),
        "devin2": ("e0d86c2", "rivals/devin-2/bot.py")}
METHODS = ("decide", "_decide")
STARTUP_LIMIT_MS = EVENT_LIMITS.startup_us / 1000


def git_bytes(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def write_jsonl(file, row):
    print(json.dumps(row, separators=(",", ":"), allow_nan=False), file=file)


def fresh_seeds(run_id, labels):
    seeds = {}
    EVIDENCE.mkdir(exist_ok=True)
    with closing(sqlite3.connect(EVIDENCE / "candidate-seeds.sqlite3", timeout=60)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS seeds (seed INTEGER PRIMARY KEY, run TEXT, use TEXT)")
        for label in labels:
            seed = secrets.randbits(62) | (1 << 61)
            while not db.execute("INSERT OR IGNORE INTO seeds VALUES (?, ?, ?)", (seed, run_id, label)).rowcount:
                seed = secrets.randbits(62) | (1 << 61)
            seeds[label] = seed
    return seeds


def fields(out):
    strong = {}
    paths = []
    for label, (ref, spec) in PINS.items():
        commit = benchmark.git(ROOT, "rev-parse", ref)
        path = out / "strong-sources" / label / "bot.py"
        path.parent.mkdir(parents=True)
        path.write_bytes(git_bytes("show", f"{commit}:{spec}"))
        strong[label] = {"commit": commit, **benchmark.bot_identity(path)}
        paths.append(str(path))

    def unseen(indices):
        return [str(ROOT / "unseen-field" / "bots" / f"u{i}.py") for i in indices]

    return {"TAG": ["tag"] * 5, "caller": ["caller"] * 5,
            "UA": unseen((1, 2, 3, 4, 5)), "UB": unseen((6, 5, 3, 2, 1)),
            "strong": [*paths, "tag", "tag"]}, strong


def corpus(seeds, output, reference=BASE):
    cls = load_bot_class(reference)
    starter_cls = load_bot_class(STARTER)
    streams = {}

    class Recorder(Bot):
        def __init__(self, stream):
            self.bot = cls()
            self.stream = stream

        def act(self, state):
            self.stream.append(state_to_json(state))
            return self.bot.act(state)

    for i, seed in enumerate(seeds):
        rng = random.Random(seed)
        seat = rng.randrange(6)
        random.seed(seed)
        stream = streams[f"{seed}/{seat}"] = []
        if i % 3 == 0:
            bots = [HOUSE_BOTS["tag"](rng.getrandbits(64)) for _ in range(6)]
        elif i % 3 == 1:
            bots = [HOUSE_BOTS["caller"](rng.getrandbits(64)) for _ in range(6)]
        else:
            bots = [starter_cls() for _ in range(6)]
        bots[seat] = Recorder(stream)
        result = play_table(bots, seed)
        if any(hand.problems for hand in result.hands):
            raise ValueError(f"Timing corpus has an engine fault, table seed {seed}")
    with gzip.open(output, "wt") as file:
        for key, states in streams.items():
            for state in states:
                write_jsonl(file, [key, state])
    return streams


def ready(runtime, path, seed, children):
    command = check_submission.target_command(
        runtime["executable"], "startup", str(check_submission.KIT_SOURCE), runtime["numpy_parent"], str(path))
    popen = subprocess.Popen(command, cwd=path.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    child = BotProcess(popen, benchmark.REPLAY_LIMITS)
    children.callback(child.kill)
    clock = ctypes.c_int()
    result = ctypes.CDLL(None).clock_getcpuclockid(popen.pid, ctypes.byref(clock))
    if result:
        raise OSError(result, os.strerror(result))
    child.send({"type": "start", "seed": seed})
    reply = child.receive(5_000_000)
    startup_ns = clock_gettime_ns(clock.value)
    if reply != {"type": "ready"}:
        raise ValueError(f"{path.name} harness not ready: {reply!r}; {child.output()}")
    return child, clock.value, startup_ns


def timing(runtime, paths, streams, output, repeats, startup_seeds):
    startup = {name: [] for name in paths}
    names = tuple(paths)
    for i, seed in enumerate(startup_seeds):
        offset = i % len(names)
        for name in names[offset:] + names[:offset]:
            with ExitStack() as children:
                _, _, elapsed = ready(runtime, paths[name], seed, children)
                startup[name].append(elapsed / 1_000_000)
    benchmark.write_json(output / "startup-cpu-ms.json", startup)
    pooled = {name: [] for name in names}
    post = {name: [] for name in names}
    with gzip.open(output / "timing.jsonl.gz", "wt") as file:
        for repeat in range(repeats):
            for key, states in streams.items():
                seed = int(key.split("/")[0])
                with ExitStack() as children:
                    launched = {name: ready(runtime, paths[name], seed, children) for name in paths}
                    for i, state in enumerate(states, 1):
                        offset = (repeat + i) % len(names)
                        for name in names[offset:] + names[:offset]:
                            child, clock, _ = launched[name]
                            before = clock_gettime_ns(clock)
                            child.send({"type": "act", "id": i, "state": state})
                            reply = child.receive(5_000_000)
                            elapsed = clock_gettime_ns(clock) - before
                            write_jsonl(file, [repeat, key, i, name, state["street"], elapsed,
                                               reply if isinstance(reply, dict) else repr(reply)])
                            if (not isinstance(reply, dict) or reply.get("id") != i
                                    or reply.get("kind") not in ("fold", "check", "call", "raise")):
                                raise ValueError(f"Bad harness response from {name} at {key}/{i}: {reply!r}")
                            pooled[name].append(elapsed)
                            if state["street"] != "preflop":
                                post[name].append(elapsed)
            print(f"Timing pass {repeat + 1}/{repeats}: {len(pooled[names[0]])} decisions/bot cumulative", flush=True)

    def p99(samples):
        return sorted(samples)[math.ceil(.99 * len(samples)) - 1] / 1000 if samples else None

    report = {}
    for name in names:
        over = sum(ns > 1_000_000 for ns in post[name])
        count = len(post[name])
        report[name] = {"decisions": len(pooled[name]), "postflop": count, "over_1ms": over,
                        "postflop_share": over / count if count else None, "pooled_p99_us": p99(pooled[name]),
                        "postflop_p99_us": p99(post[name]), "startup_cpu_ms": startup[name]}
    return report


def hidden_probe(path, seeds, output):
    cls = load_bot_class(path)
    original = {name: getattr(cls, name) for name in METHODS if callable(getattr(cls, name, None))}
    methods, issues = Counter(), Counter()
    engine_issues = Counter()
    context = ["warmup", 0, 0]
    with gzip.open(output, "wt") as raw:
        def wrap(name, method):
            @wraps(method)
            def call(self, *args, **kwargs):
                methods[context[0], name] += 1
                try:
                    return method(self, *args, **kwargs)
                except Exception as error:
                    issues[context[0], name, type(error).__name__] += 1
                    write_jsonl(raw, [*context, name, type(error).__name__, str(error)[:250]])
                    raise
            return call

        for name, method in original.items():
            setattr(cls, name, wrap(name, method))
        try:
            warmup = cls()
            for st in warm_up_states():
                try:
                    warmup.act(st)
                except Exception:
                    engine_issues["warmup act"] += 1
            for i, seed in enumerate(seeds):
                rng = random.Random(seed)
                seat = rng.randrange(6)
                context[:] = ["engine", seed, seat]
                random.seed(seed)
                lineup = (["tag"] * 5, ["caller"] * 5, ["tag", "tag", "caller", "caller", "random"])[i % 3]
                opponents = [HOUSE_BOTS[name](rng.getrandbits(64)) for name in lineup]
                opponents.insert(seat, cls())
                result = play_table(opponents, seed)
                engine_issues.update(p.kind for hand in result.hands for p in hand.problems if p.seat == seat)
        finally:
            for name, method in original.items():
                setattr(cls, name, method)
    return {"methods": list(original), "calls": {"/".join(k): v for k, v in methods.items()},
            "exceptions": {"/".join(k): v for k, v in issues.items()}, "engine_issues": dict(engine_issues),
            "engine_tables": len(seeds)}


def match_job(job):
    field, count, seed, opponents, reference, candidate, output = job
    lineups = {"baseline": reference, "candidate": candidate}
    order = tuple(lineups) if seed % 2 == 0 else tuple(reversed(lineups))
    rows = {}
    raw_path = output / f"{field}-{seed}.jsonl.gz"
    with gzip.open(raw_path, "wt", compresslevel=1) as file:
        for arm in order:
            lineup = parse_lineup(lineups[arm], ",".join(opponents))
            rows[arm] = benchmark.run_match(lineup, arm, seed, count, limits=benchmark.REPLAY_LIMITS)
            for row in rows[arm]:
                write_jsonl(file, row)

    def key(row):
        return (row["table"], row["table_seed"], tuple(seat["entrant"] for seat in row["seats"]))
    a, b = rows["baseline"], rows["candidate"]
    if len(a) != count or len(b) != count or list(map(key, a)) != list(map(key, b)):
        raise ValueError(f"Unpaired schedule: {field} seed {seed}")
    if any(any(x != y for x, y in zip(ra["hand_seeds"], rb["hand_seeds"])) for ra, rb in zip(a, b, strict=True)):
        raise ValueError(f"Unpaired hand seeds: {field} seed {seed}")
    problems = Counter()
    for arm, records in rows.items():
        for row in records:
            for seat in row["seats"]:
                for kind, n in seat["problem_counts"].items():
                    if n:
                        problems[f"{arm}/{'hero' if seat['entrant'] == 0 else 'opponent'}/{kind}"] += n
    return field, seed, [(benchmark.candidate_seat(x)["points"], benchmark.candidate_seat(y)["points"])
                         for x, y in zip(a, b, strict=True)], dict(problems)


def strength(jobs, workers):
    results = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        futures = [pool.submit(match_job, job) for job in jobs]
        for future in as_completed(futures):
            row = future.result()
            results.append(row)
            print(f"Strength {row[0]}: {len(row[2])} paired tables (seed {row[1]}); {len(results)}/{len(futures)} batches",
                  flush=True)
    report = {}
    for field in ("TAG", "caller", "UA", "UB", "unseen", "strong"):
        pairs, problems = [], Counter()
        for name, seed, rows, issues in sorted(results):
            if name == field or field == "unseen" and name in ("UA", "UB"):
                pairs.extend(rows)
                problems.update(issues)
        if not pairs:
            continue
        score = benchmark.stats([b - a for a, b in pairs])
        report[field] = {"baseline": sum(a for a, _ in pairs) / len(pairs),
                         "candidate": sum(b for _, b in pairs) / len(pairs),
                         **score, "problems": dict(problems),
                         "valid": not any(k.rsplit("/", 1)[-1] != ADJUSTED for k in problems)}
    return report


def report_summary(scores, cpu, hidden, smoke):
    statuses = {}
    reference_name = "reference" if "reference" in cpu else "current"
    print(f"\nMetric             N {reference_name:>9}  candidate       delta [paired 95% CI]   rule / result")
    for field, row in scores.items():
        minimum = 1000 if field in ("TAG", "caller") else 200 if field == "unseen" else 1
        limit = row["ci95"]
        if field in ("TAG", "caller"):
            passed, rule = row["mean"] >= 3 and limit and limit[0] > 0, ">=+3 and CI >0"
        elif field == "strong":
            passed, rule = row["mean"] >= -.5, ">=-0.5"
        else:
            passed, rule = row["mean"] > 0, ">0"
        status = ("DRY RUN" if smoke else "DIAGNOSTIC" if field in ("UA", "UB") else
                  "INCONCLUSIVE" if not row["valid"] or row["n"] < minimum else "PASS" if passed else "FAIL")
        statuses[field] = status
        interval = f"[{limit[0]:+.3f}, {limit[1]:+.3f}]" if limit else "[not estimated]"
        print(f"{field:14} {row['n']:5} {row['baseline']:9.3f} {row['candidate']:10.3f} "
              f"{row['mean']:+10.3f} {interval:20}  {rule}: {status}")
    candidate = cpu["candidate"]
    share = candidate["postflop_share"]
    statuses["cpu"] = "INCONCLUSIVE" if share is None else "PASS" if share < .05 else "FAIL"
    current = cpu[reference_name]["postflop_share"]
    print(f"{'Postflop >1ms':14} {candidate['postflop']:5} "
          f"{(f'{current:.2%}' if current is not None else 'n/a'):>9} "
          f"{(f'{share:.2%}' if share is not None else 'n/a'):>10} {'':31}  <5%: {statuses['cpu']}")
    print("\nTiming              postflop    >1ms  pooled p99 (µs)  postflop p99 (µs)  startup CPU (ms; 6 launches)")
    for name, row in cpu.items():
        pct = f"{row['postflop_share']:.2%}" if row["postflop_share"] is not None else "n/a"
        print(f"{name:16} {row['postflop']:11} {pct:>7}  {str(row['pooled_p99_us']):>15}  "
              f"{str(row['postflop_p99_us']):>17}  " + " / ".join(f"{ms:.3f}" for ms in row["startup_cpu_ms"]))
    print(f"Hidden decide probe: {hidden['calls']} calls, {hidden['exceptions'] or '0 exceptions'}; "
          f"{hidden['engine_tables']} engine tables; engine issues {hidden['engine_issues'] or 'none'}")
    statuses["startup_cpu"] = "PASS" if max(candidate["startup_cpu_ms"]) <= STARTUP_LIMIT_MS else "FAIL"
    statuses["hidden"] = ("FAIL" if hidden["exceptions"] or hidden["engine_issues"] else
                          "PASS" if any(k.startswith("engine/") for k in hidden["calls"]) else "INCONCLUSIVE")
    need = [statuses[k] for k in ("unseen", "strong", "cpu")]
    either = (statuses["TAG"], statuses["caller"])
    overall = ("DRY RUN" if smoke else "FAIL" if "FAIL" in need or either == ("FAIL", "FAIL") else
               "PASS" if all(s == "PASS" for s in need) and "PASS" in either else "INCONCLUSIVE")
    print(f"Pass rule: {overall}. Diagnostics: startup ≤{STARTUP_LIMIT_MS:g} ms: {statuses['startup_cpu']}; "
          f"hidden probe: {statuses['hidden']}. Local evidence only, not approval to enter.")
    return {"overall": overall, **statuses}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip", type=Path)
    p.add_argument("--sha256", required=True, help="expected complete SHA-256, independently published by HQ")
    p.add_argument("--reference", type=Path, help="use this ZIP instead of the pinned current bot")
    p.add_argument("--reference-sha256", help="expected complete SHA-256 of the reference ZIP")
    p.add_argument("--output", type=Path, help="new evidence directory (default: sibling uf-runs/)")
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--only", choices=("unseen", "timing", "hidden", "strong"),
                   help="run one stage and report its results without a qualification verdict")
    p.add_argument("--unseen-tables", type=int, choices=(100, 200, 400), default=100, help="pairs per unseen lineup")
    p.add_argument("--strong-tables", type=int, choices=(200, 800), default=200, help="pairs in the strong field")
    p.add_argument("--dry-run", action="store_true", help="run every stage at small scale; never prints a qualification pass")
    args = p.parse_args()
    if not sys.platform.startswith("linux") or sys.version_info[:2] != (3, 11):
        p.error("run on Linux under the worktree's Python 3.11 environment")
    if args.workers <= 0 or args.workers > 8:
        p.error("--workers must be between 1 and 8")
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[variable] = "1"
    if len(args.sha256) != 64 or any(c not in "0123456789abcdefABCDEF" for c in args.sha256):
        p.error("--sha256 must be a complete hexadecimal SHA-256")
    args.zip = args.zip.resolve(strict=True)
    if args.zip.suffix != ".zip":
        p.error("expected a .zip file")
    if args.zip.stat().st_size > check_submission.MAX_ZIP_BYTES:
        p.error("candidate must be at most 4 MB")
    zip_data = args.zip.read_bytes()
    digest = sha256(zip_data).hexdigest()
    print(f"Candidate SHA-256: {digest}; {len(zip_data):,} bytes", flush=True)
    if digest != args.sha256.lower():
        p.error("candidate SHA-256 does not match")
    if bool(args.reference) != bool(args.reference_sha256):
        p.error("--reference and --reference-sha256 must be used together")
    reference = BASE
    reference_info = None
    if args.reference:
        args.reference = args.reference.resolve(strict=True)
        if args.reference.suffix != ".zip" or args.reference.stat().st_size > check_submission.MAX_ZIP_BYTES:
            p.error("reference must be a .zip file of at most 4 MB")
        reference_data = args.reference.read_bytes()
        reference_digest = sha256(reference_data).hexdigest()
        if reference_digest != args.reference_sha256.lower():
            p.error("reference SHA-256 does not match")
        print(f"Reference SHA-256: {reference_digest}; {len(reference_data):,} bytes", flush=True)
        reference_info = {"input": str(args.reference), "sha256": reference_digest, "size": len(reference_data)}
    provenance = benchmark.provenance()
    if provenance["kit_git_sha"] != KIT_SHA:
        p.error("not using the pinned standard kit")
    if not args.reference:
        for rel in ("bot.py", "tables.npz"):
            if BASE.with_name(rel).read_bytes() != git_bytes("show", f"{CONTROL}:rivals/claude-opus-fallback/{rel}"):
                p.error(f"current bot {rel} does not match {CONTROL}")
    out = (args.output or EVIDENCE / f"candidate-{digest[:12]}-{uuid4().hex[:10]}").resolve()
    out.mkdir(parents=True, exist_ok=False)
    zip_path = out / "candidate.zip"
    zip_path.write_bytes(zip_data)
    print(f"Evidence: {out}", flush=True)
    sizes = {"TAG": (40, 25), "caller": (40, 25), "UA": (args.unseen_tables // 20, 20),
             "UB": (args.unseen_tables // 20, 20), "strong": (args.strong_tables // 20, 20)}
    selected = {"unseen": ("UA", "UB"), "timing": (), "hidden": (), "strong": ("strong",)}
    if args.only:
        sizes = {field: sizes[field] for field in selected[args.only]}
    if args.dry_run:
        sizes = dict.fromkeys(sizes, (2, 2))
    do_timing = args.only in (None, "timing")
    timing_n = (3 if args.dry_run else 18) if do_timing else 0
    hidden_n = (3 if args.dry_run else 24) if args.only in (None, "hidden") else 0
    repeats = 1 if args.dry_run else 3
    all_fields, strong = fields(out)
    labels = [f"{field}/{i}" for field, (batches, _) in sizes.items() for i in range(batches)]
    startup_labels = [f"startup/{i}" for i in range(6)] if do_timing else []
    seeds = fresh_seeds(out.as_posix(), [*labels, *(f"timing/{i}" for i in range(timing_n)),
                                        *(f"hidden/{i}" for i in range(hidden_n)), *startup_labels])
    with (out / "check_submission.log").open("w") as log:
        static = subprocess.run([sys.executable, "-B", "-m", "experiments.check_submission", str(zip_path),
                                 *(["--startup"] if do_timing else [])],
                                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=False)
    print((out / "check_submission.log").read_text().strip(), flush=True)
    if static.returncode:
        raise SystemExit(static.returncode)
    bundle = out / "candidate"
    bundle.mkdir()
    candidate = check_submission.stage_submission(zip_path, bundle)
    if reference_info:
        reference_zip = out / "reference.zip"
        reference_zip.write_bytes(reference_data)
        reference_bundle = out / "reference"
        reference_bundle.mkdir()
        reference = check_submission.stage_submission(reference_zip, reference_bundle)
    manifest = {**provenance, "status": "incomplete", "started_at_utc": benchmark.timestamp(), "dry_run": args.dry_run,
                "only": args.only,
                "evaluator": benchmark.file_identity(__file__), "baseline_commit": None if reference_info else CONTROL,
                "reference_zip": reference_info, "baseline": benchmark.bot_identity(reference),
                "starter": benchmark.file_identity(STARTER),
                "candidate": {"input": str(args.zip), "sha256": digest, "expected_sha256": args.sha256,
                              "size": len(zip_data), "bundle": benchmark.bot_identity(candidate)},
                "opponents": {name: [benchmark.file_identity(Path(x)) if x not in HOUSE_BOTS else x for x in lineup]
                              for name, lineup in all_fields.items() if name in sizes},
                "strong_pins": strong, "seeds": seeds, "batches_and_tables_per_batch": sizes, "workers": args.workers,
                "structure": asdict(EVENT_STRUCTURE), "points": POINTS, "limits": asdict(benchmark.REPLAY_LIMITS),
                "timing_affinity": sorted(os.sched_getaffinity(0)), "timing_passes": repeats,
                "bootstrap": {"samples": benchmark.BOOTSTRAP_SAMPLES, "seed": benchmark.BOOTSTRAP_SEED,
                              "unit": "table pair"}}
    benchmark.write_json(out / "manifest.json", manifest)
    timing_result = {}
    if do_timing:
        runtime = check_submission.probe_runtime(sys.executable)
        if runtime is None or not runtime["numpy_parent"]:
            p.error("cannot locate the Python 3.11 + NumPy harness runtime")
        streams = corpus([seeds[f"timing/{i}"] for i in range(timing_n)], out / "states.jsonl.gz", reference)
        reference_name = "reference" if reference_info else "current"
        timing_result = timing(runtime, {reference_name: reference, "candidate": candidate, "starter": STARTER}, streams, out,
                               repeats, [seeds[label] for label in startup_labels])
        benchmark.write_json(out / "timing-summary.json", timing_result)
        manifest["corpus"] = benchmark.file_identity(out / "states.jsonl.gz")
    jobs = [(field, count, seeds[f"{field}/{i}"], all_fields[field], reference, candidate, out)
            for field, (batches, count) in sizes.items() for i in range(batches)]
    scores = strength(jobs, args.workers) if jobs else {}
    hidden = hidden_probe(candidate, [seeds[f"hidden/{i}"] for i in range(hidden_n)], out / "hidden.jsonl.gz") if hidden_n else {}
    summary = {"strength": scores, "timing": timing_result, "hidden": hidden}
    if args.only:
        print(json.dumps({"only": args.only, "dry_run": args.dry_run, **{k: v for k, v in summary.items() if v}}, indent=2))
    else:
        summary["gate"] = report_summary(scores, timing_result, hidden, args.dry_run)
    benchmark.write_json(out / "summary.json", summary)
    manifest.update(status="complete", finished_at_utc=benchmark.timestamp())
    benchmark.write_json(out / "manifest.json", manifest)


if __name__ == "__main__":
    main()
