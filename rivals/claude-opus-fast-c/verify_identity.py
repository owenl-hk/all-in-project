"""Compare Part A and a Part C variant on the same 200 frozen-clock tables."""

import argparse
from hashlib import sha256
import importlib.util
import json
from pathlib import Path

from allin.house import HOUSE_BOTS
from allin.table import play_table


ROOT = Path(__file__).resolve().parent
PART_A = ROOT.parent / "claude-opus-fast" / "bot.py"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.process_time_ns = lambda: 0
    return module


def trace(module, seed, self_play):
    bots = [module.RangeBot() for _ in range(6 if self_play else 1)]
    failures = []
    for bot in bots:
        decide = bot.decide

        def checked(state, decide=decide):
            try:
                return decide(state)
            except Exception as error:
                failures.append((state.hand_number, state.street, repr(error)))
                raise

        bot.decide = checked
    entrants = bots if self_play else [
        *bots, *(HOUSE_BOTS[name](seed + seat)
                 for seat, name in enumerate(("tag", "tag", "caller", "caller", "random"), 1)),
    ]
    table = play_table(entrants, seed)
    assert not failures, (seed, failures)
    assert all(bot.width == 24 for bot in bots), seed
    assert not any(hand.problems for hand in table.hands), seed
    return [[(move.street, move.seat, move.action.kind, move.action.amount)
             for move in hand.moves] for hand in table.hands]


def compare(candidate):
    baseline = load(PART_A, "part_a")
    variant = load(candidate, "part_c")
    total = 0
    for index in range(200):
        seed = 64123001 + index
        self_play = index % 2 == 0
        left = trace(baseline, seed, self_play)
        assert left == trace(variant, seed, self_play), seed
        count = sum(map(len, left))
        total += count
        print(json.dumps({"seed": seed, "actions": count,
                          "actions_sha256": sha256(json.dumps(left).encode()).hexdigest()}))
    print(json.dumps({"identical_tables": 200, "identical_actions": total,
                      "clock_ns": 0, "decide_exceptions": 0}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", nargs="?", type=Path, default=ROOT / "bot.py")
    compare(parser.parse_args().candidate)
