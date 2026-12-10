"""Verify fallback action identity and package the standalone variant."""

import argparse
from contextlib import redirect_stderr
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from allin.house import HOUSE_BOTS
from allin.table import play_table
from experiments.check_submission import probe_runtime, stage_submission


ROOT = Path(__file__).resolve().parent
FAST = ROOT.parent / "claude-opus-fast"
sys.path.insert(0, str(FAST))
from build_tables import load_source
from verify import start


def compare():
    assert (FAST / "tables.npz").read_bytes() == (ROOT / "tables.npz").read_bytes()
    baseline = load_source(FAST / "bot.py", "part_a")
    fallback = load_source(ROOT / "bot.py", "fallback")
    baseline.process_time_ns = fallback.process_time_ns = lambda: 0
    total = 0
    for index in range(200):
        seed = 64123001 + index
        family = "self-play" if index % 2 == 0 else "field-a"
        replies = []
        for module in (baseline, fallback):
            failures = []
            bots = [module.RangeBot() for _ in range(6 if family == "self-play" else 1)]
            for bot in bots:
                decide = bot.decide

                def checked(state, decide=decide):
                    try:
                        return decide(state)
                    except Exception as error:
                        failures.append((seed, state.hand_number, state.street, repr(error)))
                        raise

                bot.decide = checked
            entrants = bots if family == "self-play" else [
                *bots, *(HOUSE_BOTS[name](seed + seat)
                         for seat, name in enumerate(("tag", "tag", "caller", "caller", "random"), 1)),
            ]
            stderr = StringIO()
            with redirect_stderr(stderr):
                result = play_table(entrants, seed)
            assert not failures and not stderr.getvalue(), (failures, stderr.getvalue())
            assert all(bot.width == 24 for bot in bots), (seed, family)
            assert not any(hand.problems for hand in result.hands), (seed, family)
            replies.append([[(move.street, move.seat, move.action.kind, move.action.amount)
                             for move in hand.moves] for hand in result.hands])
        assert replies[0] == replies[1], (seed, family)
        count = sum(map(len, replies[0]))
        total += count
        print(json.dumps({"seed": seed, "field": family, "hands": len(replies[0]), "actions": count,
                          "actions_sha256": sha256(json.dumps(replies[0]).encode()).hexdigest()}))
    print(json.dumps({"identical_tables": 200, "identical_actions": total, "clock_ns": 0,
                      "decide_exceptions": 0, "fallback_lines": 0}))


def startup(path, python):
    runtime = probe_runtime(python)
    assert runtime and runtime["numpy_parent"] and tuple(runtime["version"][:2]) == (3, 11)
    with ZipFile(path, "x") as archive:
        for name in ("bot.py", "tables.npz"):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED)
    print(json.dumps({"bytes": path.stat().st_size, "sha256": sha256(path.read_bytes()).hexdigest(),
                      "python": runtime["version"]}))
    values = []
    with TemporaryDirectory() as temporary:
        entry = stage_submission(path, Path(temporary))
        for launch in range(1, 7):
            reply, cpu, status = start(python, runtime, entry)
            print(json.dumps({"launch": launch, "cpu_ns": cpu, "reply": reply, "exit": status}))
            assert reply == {"type": "ready"} and status == 0
            values.append(cpu)
    assert max(values) <= 500_000_000, values


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    sub.add_parser("compare")
    child = sub.add_parser("startup")
    child.add_argument("zip", type=Path)
    child.add_argument("--python", required=True)
    args = parser.parse_args()
    if args.mode == "compare":
        compare()
    else:
        startup(args.zip, args.python)
