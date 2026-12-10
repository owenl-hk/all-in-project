"""Time interleaved bot replies and report the strict postflop >1 ms share."""

import argparse
from collections import Counter
from contextlib import ExitStack
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import allin
from allin.bot import Action
from allin.protocol import parse_decision
from allin.runner import BotProcess, EVENT_LIMITS

from timing import benchmark, child_clock, child_cpu, request


KIT_SHA = "5b2b58fe4558e87c3bc6c4835041a9321900a8db"
PATCH_SHA = "0bf5d519b3934f02a3749f4dab5f2c4791a375030fd6d7db429eefa675f995f8"


def measure(args):
    kit = Path(allin.__file__).resolve().parents[2]
    diff = subprocess.check_output(["git", "-C", str(kit), "diff", "HEAD"])
    patch = sha256(diff).hexdigest() if diff else None
    assert benchmark.git(kit, "rev-parse", "HEAD") == KIT_SHA
    assert not benchmark.git(kit, "ls-files", "--others", "--exclude-standard")
    assert patch == (PATCH_SHA if args.practice else None)
    with gzip.open(args.corpus, "rt") as source:
        streams = {}
        for row in map(json.loads, source):
            key, state = row if args.practice else ("ordered", row[2])
            assert len(state["hole_cards"]) == (3 if args.practice else 2)
            streams.setdefault(key, []).append(state)
    count = sum(map(len, streams.values()))
    assert count >= 10_000
    bots = {name: Path(path).resolve(strict=True) for name, path in args.bot}
    assert len(bots) == len(args.bot)
    args.output.mkdir()
    benchmark.write_json(args.output / "manifest.json", {
        "kit_sha": KIT_SHA, "practice_patch_sha256": patch, "kit_path": str(kit),
        "harness": benchmark.file_identity(__file__), "corpus": benchmark.file_identity(args.corpus),
        "bots": {k: benchmark.bot_identity(v) for k, v in bots.items()},
        "passes": 3, "states_per_pass": count, "streams": len(streams), "python": sys.version,
        "start_load": os.getloadavg(), "started_at_utc": benchmark.timestamp(),
        "affinity": sorted(os.sched_getaffinity(0)), "openblas_threads": os.getenv("OPENBLAS_NUM_THREADS"),
    })
    names = list(bots)
    totals = {name: Counter() for name in names}
    with ExitStack() as files:
        logs = {name: files.enter_context(gzip.open(args.output / f"{name}.jsonl.gz", "wt"))
                for name in names}
        for repeat in range(3):
            for stream_id, views in streams.items():
                with ExitStack() as children:
                    processes = {}
                    for name in names[repeat:] + names[:repeat]:
                        cmd = [sys.executable, "-I", "-B", "-c",
                               "import sys; sys.path.insert(0, sys.argv[1]); "
                               "from allin.harness import main; raise SystemExit(main(sys.argv[2:]))",
                               str(kit / "src"), str(bots[name])]
                        proc = BotProcess(subprocess.Popen(cmd, stdin=subprocess.PIPE,
                                                           stdout=subprocess.PIPE), EVENT_LIMITS)
                        children.callback(proc.kill)
                        clock = child_clock(proc)
                        assert request(proc, {"type": "start", "seed": 0}) == {"type": "ready"}, name
                        processes[name] = proc, clock
                    for index, state in enumerate(views, 1):
                        offset = (repeat + index) % len(names)
                        for name in names[offset:] + names[:offset]:
                            proc, clock = processes[name]
                            before = child_cpu(clock)
                            reply = request(proc, {"type": "act", "id": index, "state": state})
                            after = child_cpu(clock)
                            assert before is not None and after is not None and after >= before
                            assert reply.get("id") == index and isinstance(parse_decision(reply), Action), reply
                            elapsed = after - before
                            print(json.dumps([repeat + 1, stream_id, index, state["street"], elapsed, reply],
                                             separators=(",", ":")), file=logs[name])
                            if state["street"] != "preflop":
                                totals[name]["postflop"] += 1
                                totals[name]["over_1ms"] += elapsed > 1_000_000
            print(f"Pass {repeat + 1}: {count} decisions per bot", flush=True)
    report = {name: dict(c, share_over_1ms=c["over_1ms"] / c["postflop"])
              for name, c in totals.items()}
    benchmark.write_json(args.output / "summary.json", report)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--practice", action="store_true")
    parser.add_argument("--bot", action="append", nargs=2, required=True)
    measure(parser.parse_args())
