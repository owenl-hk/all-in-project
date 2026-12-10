import json
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
from allin.bot import Action, Bot, Move
from allin.cards import category, chen
from allin.harness import warm_up_states
from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.protocol import state_to_json
from allin.table import play_table


root, kit, output, target = map(Path, sys.argv[1:])
preflop, _, river = warm_up_states()
river = replace(river, board=("8s", "9s", "Ts", "Js", "2h"), pot=330,
                stacks=(2000, 1990, 1820, 1860, 2000, 2000), bets=(0, 0, 40, 0, 0, 0),
                to_call=40, min_raise_to=80, max_raise_to=1860,
                history=(*river.history[:-1], Move("river", 2, Action.raise_to(40))))
witnesses = {
    "preflop_weak": replace(preflop, hole_cards=("7c", "2d", "3h")),
    "preflop_pair": replace(preflop, hole_cards=("7c", "2d", "7s")),
    "river_weak": replace(river, hole_cards=("4c", "6d", "3d")),
    "river_straight_flush": replace(river, hole_cards=("4c", "6d", "Qs")),
}


def wire(path):
    command = [str(target), "-I", "-S", "-B", str(output / "runtime.py"),
               "startup", str(kit / "src"), str(Path(np.__file__).parent.parent), str(path)]
    results = {}
    for name, state in witnesses.items():
        messages = [{"type": "start", "seed": 1},
                    {"type": "act", "id": 1, "state": state_to_json(state)}]
        proc = subprocess.run(command, input="".join(json.dumps(m) + "\n" for m in messages),
                              text=True, capture_output=True, timeout=15)
        results[name] = {"exit_code": proc.returncode,
                         "replies": [json.loads(line) for line in proc.stdout.splitlines()]}
    return results


def probe(path):
    cls = load_bot_class(path)
    watched = {getattr(cls, name).__code__: name for name in ("act", "decide", "_decide", "_observe", "_legal")
               if hasattr(cls, name)}
    errors = Counter()
    counts = Counter()
    seen = {}

    def trace(frame, event, value):
        method = watched.get(frame.f_code)
        if method is None:
            return None
        if event == "exception":
            name = f"{method}: {value[0].__name__}: {value[1]}"
            errors[name] += 1
            seen[name] = None
        return trace

    class Probe(Bot):
        def __init__(self):
            self.bot = cls()

        def act(self, state):
            assert len(state.hole_cards) == 3
            counts[state.street] += 1
            sys.settrace(trace)
            try:
                return self.bot.act(state)
            finally:
                sys.settrace(None)

    tables = []
    for seed in (20261711, 20261712, 20261713):
        opponents = [HOUSE_BOTS[style](seed + idx) for idx, style in
                     enumerate(("tag", "tag", "caller", "caller", "random"), 1)]
        result = play_table([Probe(), *opponents], seed)
        faults = Counter(p.kind for hand in result.hands for p in hand.problems if p.seat == 0)
        tables.append({"seed": seed, "hands": len(result.hands), "candidate_faults": faults})

    engine_errors = errors.copy()
    engine_counts = counts.copy()
    actions = {}
    for name, state in witnesses.items():
        seen.clear()
        try:
            action = asdict(Probe().act(state))
        except Exception as exc:
            action = {"raised": type(exc).__name__, "message": str(exc)}
        actions[name] = {"action": action, "exceptions": list(seen)}
    return {"engine_decisions": engine_counts, "engine_exceptions": engine_errors,
            "engine_tables": tables, "witnesses": actions}


for name, path in {
    "opus-fast": root / "rivals/claude-opus-fast/bot.py",
    "astra": root / "rivals/chatgpt-astra/bot.py",
    "devin-2": output / "devin2.py",
    "starter": kit / "examples/starter_bot.py",
}.items():
    print(json.dumps({"bot": name, "harness": wire(path), **probe(path)}), flush=True)
print(json.dumps({"witness_states": {k: state_to_json(v) for k, v in witnesses.items()},
                  "ground_truth": {k: (category(v.hole_cards + v.board) if v.board else chen(v.hole_cards))
                                   for k, v in witnesses.items()}}))
