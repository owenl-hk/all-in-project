"""Pair the frozen table records and compare both strategies on identical states."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.local import Entrant, play_match
from allin.protocol import state_to_json

from challenger.validation.profile import PRESSURE, audit, quantiles
from experiments.benchmark import candidate_seat, comparison, table_record, write_json


def pair_tables(run):
    by_arm = {"baseline": [], "candidate": []}
    for record in map(json.loads, (run / "tables.jsonl").read_text().splitlines()):
        by_arm[record["arm"]].append(record)
    comparison(**by_arm)
    pairs = []
    for left, right in zip(*by_arm.values(), strict=True):
        control, candidate = (candidate_seat(record)["points"] for record in (left, right))
        pairs.append({
            "match_seed": left["match_seed"], "table": left["table"], "table_seed": left["table_seed"],
            "control": control, "candidate": candidate, "delta": candidate - control,
        })
    timings = {}
    for arm, records in by_arm.items():
        seats = list(map(candidate_seat, records))
        timings[arm] = {
            key: quantiles([sample for seat in seats for sample in (seat[key] or []) if sample is not None])
            for key in ("decision_wall_us", "decision_cpu_us")
            if any(seat[key] for seat in seats)
        }
    return by_arm, {"pairs": pairs, "runner_timing": timings}


def audit_actions(run, records, paths, raw):
    manifest = json.loads((run / "manifest.json").read_text())
    opponent_names = ("pressure", "pressure", "tag", "caller", "random")
    pressure = load_bot_class(PRESSURE)
    house = {**HOUSE_BOTS, "pressure": lambda _: pressure()}
    classes = {arm: load_bot_class(path) for arm, path in paths.items()}
    counts = {}
    faults = {}
    for arm, cls in classes.items():
        for seed in manifest["seeds"]:
            states = []

            class Recorder:
                def __init__(self, _seed):
                    self.bot = cls()

                def act(self, state):
                    states.append((str(seed), arm, state))
                    return self.bot.act(state)

            lineup = [Entrant(arm, Recorder, house=True), *(
                Entrant(name, house[name], house=True) for name in opponent_names
            )]
            match = play_match(lineup, manifest["tables_per_seed_per_arm"], seed)
            expected = [record for record in records[arm] if record["match_seed"] == seed]
            checked = []
            tables = []
            for number, (table, reference) in enumerate(zip(match.tables, expected, strict=True), 1):
                actual = table_record(table, lineup, arm, seed, number, 0)
                keys = ("table_seed", "actions_sha256", "hand_seeds")
                if any(actual[key] != reference[key] for key in keys) or candidate_seat(actual)["problems"]:
                    raise ValueError(f"replay mismatch: {arm}/{seed}/{number}")
                checked.append(actual["actions_sha256"])
                tables.extend([number] * candidate_seat(actual)["decision_total"])

            actions = []
            for label, strategy in classes.items():
                result, health = audit(strategy(), states)
                faults[f"{label}_on_{arm}/{seed}"] = health[f"{seed}/{arm}"]
                actions.append(result)
            total = Counter()
            differing = Counter()
            for table, (_, _, state), before, after in zip(tables, states, *actions, strict=True):
                total[state.street] += 1
                if before != after:
                    differing[state.street] += 1
                    raw.write(json.dumps({
                        "source_arm": arm, "match_seed": seed, "table": table,
                        "state": state_to_json(state), "baseline": asdict(before), "candidate": asdict(after),
                    }, separators=(",", ":")) + "\n")
            counts[f"{arm}/{seed}"] = {
                "states": dict(total), "disagreements": {street: differing[street] for street in total},
                "verified_table_fingerprints": checked,
            }
    return {"by_source": counts, "internal_health": faults}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("official-local", "seeded-replay", "baseline", "candidate", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=False)
    _, official = pair_tables(args.official_local)
    records, replay = pair_tables(args.seeded_replay)
    write_json(args.output / "pairs.json", {"official-local": official, "seeded-replay": replay})
    with (args.output / "disagreements.jsonl").open("x", encoding="utf-8") as raw:
        report = audit_actions(args.seeded_replay, records,
                               {"baseline": args.baseline, "candidate": args.candidate}, raw)
    write_json(args.output / "audit.json", report)


if __name__ == "__main__":
    main()
