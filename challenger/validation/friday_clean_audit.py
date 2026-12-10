"""Audit starter fallbacks on the frozen candidate trajectories."""

import argparse
import gzip
import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from allin.loading import load_bot_class
from allin.local import parse_lineup, play_match
from allin.protocol import state_to_json

from experiments.benchmark import ROOT, bot_identity, candidate_seat, table_record


def audit_field(run, output):
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest["mode"] != "seeded-replay":
        raise ValueError("clean audit requires seeded replay")
    candidate = ROOT / manifest["bots"]["candidate"]["path"]
    opponents = [spec if isinstance(spec, str) else spec["path"] for spec in manifest["opponents"]]
    if bot_identity(candidate) != manifest["bots"]["candidate"]:
        raise ValueError("candidate bundle differs from sandboxed run")
    for spec in manifest["opponents"]:
        if not isinstance(spec, str) and bot_identity(ROOT / spec["path"]) != spec:
            raise ValueError("opponent bundle differs from sandboxed run")
    lineup = parse_lineup(candidate, ",".join(opponents))
    classes = {entrant.path: load_bot_class(entrant.path) for entrant in lineup if entrant.path}
    lineup = [
        replace(entrant, house=True, path=None, make=lambda _, cls=classes[entrant.path]: cls())
        if entrant.path else entrant
        for entrant in lineup
    ]
    with (run / "tables.jsonl").open(encoding="utf-8") as source:
        candidate_rows = [row for row in map(json.loads, source) if row["arm"] == "candidate"]
    comparisons = {}
    cls = classes[candidate]
    namespace = cls.act.__globals__
    starter = namespace["_starter"]
    seen = []

    def fallback(state):
        seen.append(state_to_json(state))
        return starter(state)

    with gzip.open(output, "xt", encoding="utf-8") as raw, patch.dict(namespace, _starter=fallback):
        for seed in manifest["seeds"]:
            table_fallbacks = []

            def progress(_done, _total):
                table_fallbacks.append(seen.copy())
                seen.clear()

            match = play_match(lineup, manifest["tables_per_seed_per_arm"], seed, progress=progress)
            expected = [r for r in candidate_rows if r["match_seed"] == seed]
            for number, (table, reference, fallbacks) in enumerate(zip(
                match.tables, expected, table_fallbacks, strict=True
            ), 1):
                current = table_record(table, lineup, "candidate", seed, number, 0)
                seat = candidate_seat(current)
                record = {
                    "match_seed": seed, "table": number, "table_seed": current["table_seed"],
                    "sandboxed_digest": reference["actions_sha256"],
                    "in_process_digest": current["actions_sha256"],
                    "match": (
                        all(current[key] == reference[key] for key in ("table_seed", "actions_sha256", "hand_seeds"))
                        and [s["entrant"] for s in current["seats"]] == [s["entrant"] for s in reference["seats"]]
                    ),
                    "decisions": seat["decision_total"], "problems": seat["problem_counts"],
                    "starter_fallbacks": fallbacks,
                }
                comparisons[seed, number] = record["match"]
                raw.write(json.dumps(record, separators=(",", ":")) + "\n")
            raw.flush()
    return sum(comparisons.values()), len(comparisons)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    matching, total = audit_field(args.run, args.output)
    print(f"{matching}/{total} candidate table digests match")
    return int(matching != total)


if __name__ == "__main__":
    raise SystemExit(main())
