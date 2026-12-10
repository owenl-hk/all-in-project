"""Run the frozen practice schedule with both published points schedules saved."""

from dataclasses import replace
from pathlib import Path
import subprocess

import allin
from allin import local, runner
from allin.scoring import POINTS, table_points
from experiments import benchmark


KIT = Path.home() / "practice-kit"
ANNOUNCED = (50, 25, 12, 7, 4, 2)
play_match = local.play_match
table_record = benchmark.table_record


class PracticeLauncher(runner.LocalLauncher):
    def launch(self, bot, limits):
        setup = "import sys; sys.path.insert(0, sys.argv.pop(1)); from allin.harness import main; sys.exit(main())"
        import sys
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", "-c", setup, str(KIT / "src"), str(bot)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        )
        return runner.BotProcess(process, limits)


def run_match(*args, **kwargs):
    return play_match(*args, **kwargs, launcher=PracticeLauncher())


def practice_record(table, *args):
    announced = table_points(table.result, ANNOUNCED)
    record = table_record(replace(table, points=announced), *args)
    for seat, legacy in zip(record["seats"], table.points, strict=True):
        seat["legacy_points"] = legacy
    return record


def practice_provenance():
    if Path(allin.__file__).resolve() != KIT / "src/allin/__init__.py":
        raise ValueError("not using the practice kit")
    if benchmark.git(KIT, "status", "--porcelain"):
        raise ValueError("practice kit is dirty")
    return {
        "kit_git_sha": benchmark.git(KIT, "rev-parse", "HEAD"),
        "project_git_sha": benchmark.git(benchmark.ROOT, "rev-parse", "HEAD"),
        "points": ANNOUNCED, "legacy_points": POINTS,
        "practice_runner": benchmark.file_identity(__file__),
        "benchmark": benchmark.file_identity(benchmark.__file__),
    }


benchmark.play_match = run_match
benchmark.table_record = practice_record
benchmark.provenance = practice_provenance
raise SystemExit(benchmark.main())
