"""Build and exercise the exact best-pair practice ZIP with the disposable kit."""

import argparse
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import traceback
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import allin
from allin.bot import Bot
from allin.hand import legalise
from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.protocol import state_from_json, state_to_json
from allin.table import play_table

from experiments import check_submission


ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "claude-opus-fast"))
import verify


def build_zip(path):
    with ZipFile(path, "x") as archive:
        for name in ("bot.py", "tables.npz"):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            archive.writestr(info, (ROOT / name).read_bytes(), compress_type=ZIP_DEFLATED)


def check_decisions(entry, witness_path):
    cls = load_bot_class(entry)
    exceptions = []
    counts = Counter()

    class Probe(Bot):
        def __init__(self):
            self.bot = cls()

        def act(self, state):
            assert len(state.hole_cards) == 3
            decide = self.bot.decide

            def observed(view):
                counts[view.street] += 1
                try:
                    return decide(view)
                except Exception:
                    exceptions.append({"state": state_to_json(view), "traceback": traceback.format_exc()})
                    raise

            self.bot.decide = observed
            try:
                return self.bot.act(state)
            finally:
                del self.bot.decide

    for index in range(12):
        seed = 20261731 + index
        if index % 2:
            bots = [Probe() for _ in range(6)]
        else:
            bots = [Probe(), *(HOUSE_BOTS[style](seed + seat) for seat, style in
                             enumerate(("tag", "tag", "caller", "caller", "random"), 1))]
        table = play_table(bots, seed)
        faults = [asdict(problem) for hand in table.hands for problem in hand.problems]
        print(json.dumps({"seed": seed, "field": "self-play" if index % 2 else "field-a",
                          "hands": len(table.hands), "engine_faults": faults}))
        assert not faults, faults

    print(json.dumps({"tables": 12, "decisions": sum(counts.values()), "by_street": counts,
                      "decide_exceptions": exceptions}))
    assert not exceptions, exceptions
    states = json.loads(witness_path.read_text().splitlines()[-1])["witness_states"]
    actions = {}
    for label, raw in states.items():
        state = state_from_json(raw)
        action = Probe().act(state)
        _, problem = legalise(action, state)
        assert problem is None, (label, problem)
        actions[label] = asdict(action)
    print(json.dumps({"witness_actions": actions, "decide_exceptions": exceptions}))
    assert not exceptions, exceptions
    assert actions["preflop_weak"]["kind"] == "fold"
    assert actions["preflop_pair"]["kind"] in ("call", "raise")
    assert actions["river_weak"]["kind"] == "fold"
    assert actions["river_straight_flush"]["kind"] in ("call", "raise")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--kit", type=Path, required=True)
    parser.add_argument("--python", required=True)
    parser.add_argument("--witnesses", type=Path, required=True)
    args = parser.parse_args()
    kit_source = (args.kit / "src").resolve(strict=True)
    assert Path(allin.__file__).resolve().is_relative_to(kit_source)
    check_submission.KIT_SOURCE = verify.KIT_SOURCE = kit_source
    runtime = check_submission.probe_runtime(args.python)
    args.zip = args.zip.resolve()
    build_zip(args.zip)
    print(json.dumps({"sha256": sha256(args.zip.read_bytes()).hexdigest(), "bytes": args.zip.stat().st_size,
                      "runtime": runtime["version"], "kit_source": str(kit_source)}))
    sys.argv = ["check_submission", str(args.zip), "--startup", "--python", args.python]
    exit_code = check_submission.main()
    print(f"check_submission exit: {exit_code}")
    assert exit_code == 0
    with TemporaryDirectory() as temporary:
        entry = check_submission.stage_submission(args.zip, Path(temporary))
        for launch in range(1, 7):
            reply, cpu_ns, status = verify.start(args.python, runtime, entry)
            print(json.dumps({"launch": launch, "reply": reply, "cpu_ns": cpu_ns, "exit": status}))
            assert reply == {"type": "ready"} and status == 0
        check_decisions(entry, args.witnesses)


if __name__ == "__main__":
    main()
