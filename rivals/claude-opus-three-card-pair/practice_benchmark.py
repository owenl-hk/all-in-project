"""Run the repository benchmark with the exact disposable practice kit."""

from collections import Counter
from dataclasses import asdict, replace
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

import allin
from allin import local, runner
from allin.scoring import POINTS
from allin.table import EVENT_STRUCTURE
from experiments import benchmark


BASE = "5b2b58fe4558e87c3bc6c4835041a9321900a8db"
PATCH = "0bf5d519b3934f02a3749f4dab5f2c4791a375030fd6d7db429eefa675f995f8"
KIT = Path(allin.__file__).resolve().parents[2]


def provenance():
    git = benchmark.git
    if (git(KIT, "rev-parse", "HEAD") != BASE or
        sha256(subprocess.check_output(["git", "-C", str(KIT), "diff", "HEAD"])).hexdigest() != PATCH or
        git(KIT, "ls-files", "--others", "--exclude-standard")):
        raise ValueError("Expected the exact HQ patch on a disposable 5b2b58f kit clone")
    if KIT == benchmark.KIT.resolve():
        raise ValueError("The vendored kit must not be modified")
    return {"kit_git_sha": BASE, "practice_patch_sha256": PATCH, "kit_path": str(KIT),
            "project_git_sha": git(benchmark.ROOT, "rev-parse", "HEAD"),
            "project_dirty": bool(git(benchmark.ROOT, "status", "--porcelain")),
            "benchmark": benchmark.file_identity(benchmark.__file__),
            "python": sys.version, "affinity": sorted(os.sched_getaffinity(0))}


class PracticeLauncher(runner.LocalLauncher):
    def launch(self, bot, limits):
        command = [sys.executable, "-I", "-B", "-c",
                   "import sys; sys.path.insert(0, sys.argv[1]); "
                   "from allin.harness import main; raise SystemExit(main(sys.argv[2:]))",
                   str(KIT / "src"), str(bot)]
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        return runner.BotProcess(process, limits)


def mixed(output, pair, full, devin):
    starter = KIT / "examples/starter_bot.py"
    lineup = local.parse_lineup(pair, f"{full},{devin},{starter},{starter},{starter}")
    names = ("version-2", "version-3", "devin-2", "starter-1", "starter-2", "starter-3")
    lineup = [replace(entrant, name=name) for entrant, name in zip(lineup, names, strict=True)]
    manifest = {
        **provenance(), "mode": "official-local", "status": "incomplete", "tables": 400,
        "seed": 20261703, "started_at_utc": benchmark.timestamp(), "points": POINTS,
        "event_structure": asdict(EVENT_STRUCTURE), "limits": asdict(runner.EVENT_LIMITS),
        "bots": {entry.name: benchmark.bot_identity(entry.path) for entry in lineup},
    }
    output.mkdir()
    benchmark.write_json(output / "manifest.json", manifest)
    totals = Counter()
    problems = {name: Counter({fault: 0 for fault in benchmark.PROBLEMS}) for name in names}
    done = 0
    last = perf_counter_ns()
    durations = []

    def progress(n, total):
        nonlocal last
        now = perf_counter_ns()
        durations.append(now - last)
        last = now
        print(f"played {n}/{total}", flush=True)

    with (output / "tables.jsonl").open("x", encoding="utf-8") as raw:
        match = local.play_match(
            lineup, manifest["tables"], manifest["seed"],
            launcher=PracticeLauncher(), progress=progress,
        )
        for done, (table, elapsed) in enumerate(zip(match.tables, durations, strict=True), 1):
            row = benchmark.table_record(table, lineup, "mixed", manifest["seed"], done, elapsed)
            print(json.dumps(row, separators=(",", ":")), file=raw, flush=True)
            for seat in row["seats"]:
                totals[seat["bot"]] += seat["points"]
                problems[seat["bot"]].update(seat["problem_counts"])
    summary = {name: {"mean_points": totals[name] / done, "total_points": totals[name],
                      **problems[name]} for name in names}
    benchmark.write_json(output / "summary.json", summary)
    manifest.update(status="complete", finished_at_utc=benchmark.timestamp())
    benchmark.write_json(output / "manifest.json", manifest)
    print(json.dumps(summary))


if __name__ == "__main__":
    if sys.argv[1] == "mixed":
        mixed(*map(Path, sys.argv[2:]))
    else:
        benchmark.provenance = provenance
        local.LocalLauncher = PracticeLauncher
        raise SystemExit(benchmark.main())
