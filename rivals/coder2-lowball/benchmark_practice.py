"""Run seeded replays on the disposable practice release."""

from functools import partial
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "claude-opus-lowball"))
from run_practice import PracticeLauncher, benchmark, local, provenance, runner


if __name__ == "__main__":
    benchmark.provenance = provenance
    launcher = PracticeLauncher()
    local.check_bot = partial(runner.check_bot, launcher=launcher)
    benchmark.play_match = partial(local.play_match, launcher=launcher)
    raise SystemExit(benchmark.main(sys.argv[1:]))
