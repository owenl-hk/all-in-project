"""Summarize paired results and verify the archived replay evidence."""

from collections import Counter
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys

from allin.scoring import place_points

from experiments.benchmark import comparison, decision_health


def load_jsonl(path):
    with gzip.open(path, "rt", encoding="utf-8") as source:
        return list(map(json.loads, source))


def legacy_rows(rows):
    rival = deepcopy(rows)
    for row in rival:
        for seat in row["seats"]:
            seat["points"] = seat["legacy_points"]
    return rival


def verify_score(row, points, field):
    seats = row["seats"]
    # Competitive place ranges already encode all elimination tie-breaks.
    # A synthetic elimination key with those same groups reproduces scoring.
    calculated = place_points(
        [None if seat["eliminated_on"] is None else -seat["places"][0] for seat in seats],
        [0] * len(seats),
        [seat["final_stack"] for seat in seats],
        points,
    )
    for seat, score in zip(seats, calculated, strict=True):
        if abs(seat[field] - score) > 1e-9:
            raise ValueError(f"archived {field} does not match the specified schedule")


def summarize(directory, rows):
    manifest = json.loads((directory / "manifest.json").read_text())
    audit = load_jsonl(directory / "fallback-audit.jsonl.gz")
    runs = {arm: [row for row in rows if row["arm"] == arm] for arm in ("baseline", "candidate")}
    expected = len(manifest["seeds"]) * manifest["tables_per_seed_per_arm"]
    if manifest["status"] != "complete" or any(len(records) != expected for records in runs.values()):
        raise ValueError("incomplete paired evidence")
    for row in rows:
        verify_score(row, manifest["points"], "points")
        verify_score(row, manifest["legacy_points"], "legacy_points")
    for entry, row in zip(audit, runs["candidate"], strict=True):
        if (
            not entry["match"]
            or entry["sandboxed_digest"] != row["actions_sha256"]
            or any(entry[key] != row[key] for key in ("match_seed", "table", "table_seed"))
        ):
            raise ValueError("fallback audit does not match sandboxed candidate")
    decisions, suitability = decision_health(runs)
    field_problems = Counter()
    for row in rows:
        for seat in row["seats"]:
            field_problems.update(seat["problem_counts"])
    return {
        "announced": comparison(**runs),
        "legacy": comparison(**{arm: legacy_rows(records) for arm, records in runs.items()}),
        "decisions": decisions,
        "comparison_suitability": suitability,
        "field_problems": dict(field_problems),
        "fallback_audit": {
            "matched": len(audit),
            "candidate_decisions": sum(row["decisions"] for row in audit),
            "internal_starter_fallbacks": sum(len(row["starter_fallbacks"]) for row in audit),
        },
    }


def verify_shared_starter(runs):
    def starter_rows(rows):
        return [
            (row["table_seed"], row["actions_sha256"], row["hand_seeds"],
             [(s["entrant"], s["points"], s["legacy_points"]) for s in row["seats"]])
            for row in rows if row["arm"] == "baseline"
        ]

    if starter_rows(runs["control"]) != starter_rows(runs["adapted"]):
        raise ValueError("starter trajectories changed between the two comparisons")


def main():
    directory = Path(sys.argv[1])
    runs = {run: load_jsonl(directory / run / "tables.jsonl.gz") for run in ("control", "adapted")}
    verify_shared_starter(runs)
    results = {run: summarize(directory / run, rows) for run, rows in runs.items()}
    control, adapted = ([row for row in runs[run] if row["arm"] == "candidate"]
                        for run in ("control", "adapted"))
    results["adapted_minus_control"] = {
        "announced": comparison(control, adapted)["candidate_minus_baseline"],
        "legacy": comparison(legacy_rows(control), legacy_rows(adapted))["candidate_minus_baseline"],
    }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
