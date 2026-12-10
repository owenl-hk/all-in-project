from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from allin.cli import DEFAULT_OPPONENTS
from allin.bot import Action, Move
from allin.hand import TIMEOUT, Problem, Timing
from allin.house import HOUSE_BOTS
from allin.local import Entrant, parse_lineup
from allin.runner import EVENT_LIMITS
from allin.scoring import POINTS
from allin.table import EVENT_STRUCTURE

from experiments.benchmark import (
    KIT, REPLAY_LIMITS, bot_identity, comparison, decision_health, finishing_positions, main,
    print_summary, run_match, table_record,
)


class BenchmarkTests(unittest.TestCase):
    def test_cli_marks_broken_arm_but_preserves_official_points(self):
        starter = KIT / "examples" / "starter_bot.py"
        broken = Path(__file__).parent / "fixtures" / "benchmark-broken" / "bot.py"
        with TemporaryDirectory() as directory:
            for name, baseline, candidate, points, faulty_arm in (
                ("broken", starter, broken, (6, 25), "candidate"),
                ("reversed", broken, starter, (25, 6), "baseline"),
                ("clean", starter, starter, (6, 6), None),
            ):
                with self.subTest(name=name):
                    target = Path(directory) / name
                    command = subprocess.run([
                        sys.executable, "-m", "experiments.benchmark",
                        "--mode", "seeded-replay", "--seed", "19", "--tables", "1",
                        "--baseline", str(baseline), "--candidate", str(candidate), "--output", str(target),
                    ], capture_output=True, text=True, timeout=60)
                    self.assertEqual(command.returncode, 0, command.stderr)
                    summary = json.loads(command.stdout)
                    self.assertEqual(summary, json.loads((target / "summary.json").read_text()))
                    manifest = json.loads((target / "manifest.json").read_text())
                    self.assertEqual(summary["status"], "complete")
                    self.assertEqual(manifest["status"], "complete")
                    self.assertEqual(manifest["event_structure"]["max_hands"], EVENT_STRUCTURE.max_hands)
                    self.assertEqual(manifest["points"], list(POINTS))
                    self.assertEqual(manifest["rule_source"], {"max_hands": "kit", "points": "kit"})
                    self.assertEqual(manifest["comparison_suitability"], summary["comparison_suitability"])
                    rows = list(map(json.loads, (target / "tables.jsonl").read_text().splitlines()))
                    self.assertEqual(len(rows), 2)
                    for row, arm, score in zip(rows, ("baseline", "candidate"), points, strict=True):
                        self.assertEqual(summary[arm]["mean"], score)
                        seat = next(seat for seat in row["seats"] if seat["entrant"] == 0)
                        self.assertEqual(seat["points"], score)
                        self.assertEqual(summary["decisions"][arm], {
                            "decision_total": 140 if arm == faulty_arm else 6,
                            "error": 140 if arm == faulty_arm else 0,
                            "invalid": 0, "adjusted": 0, "timeout": 0, "died": 0,
                        })
                    self.assertEqual(summary["comparison_suitability"], {
                        "suitable": faulty_arm is None,
                        "issues": [] if faulty_arm is None else [{"arm": faulty_arm, "kind": "error", "count": 140}],
                        "timing_affected": False,
                        "timeouts_by_arm": {"baseline": 0, "candidate": 0},
                    })
                    self.assertIn("Run: complete", command.stderr)
                    self.assertIn("suitable" if faulty_arm is None else "COMPROMISED", command.stderr)

    def test_invalid_compared_action_compromises_but_opponent_errors_do_not(self):
        counts = dict.fromkeys(("died", "error", "timeout", "invalid", "adjusted"), 0)
        record = {"seats": [
            {"entrant": 0, "decision_total": 2, "problem_counts": {**counts, "invalid": 1}},
            {"entrant": 1, "decision_total": 2, "problem_counts": {**counts, "error": 1}},
        ]}
        _, suitability = decision_health({"baseline": [record]})
        self.assertEqual(suitability, {
            "suitable": False, "issues": [{"arm": "baseline", "kind": "invalid", "count": 1}],
            "timing_affected": False, "timeouts_by_arm": {"baseline": 0},
        })

    def test_official_local_marks_retirement_in_either_arm(self):
        starter = KIT / "examples" / "starter_bot.py"
        retiring = Path(__file__).parent / "fixtures" / "benchmark-retiring" / "bot.py"
        with TemporaryDirectory() as directory:
            for arm, baseline, candidate in (
                ("candidate", starter, retiring),
                ("baseline", retiring, starter),
            ):
                with self.subTest(arm=arm):
                    target = Path(directory) / arm
                    command = subprocess.run([
                        sys.executable, "-m", "experiments.benchmark", "--mode", "official-local",
                        "--seed", "19", "--tables", "1", "--baseline", str(baseline),
                        "--candidate", str(candidate), "--output", str(target),
                    ], capture_output=True, text=True, timeout=60)
                    self.assertEqual(command.returncode, 0, command.stderr)
                    summary = json.loads(command.stdout)
                    self.assertEqual(summary["status"], "complete")
                    self.assertEqual(summary["decisions"][arm]["died"], 3)
                    self.assertFalse(summary["comparison_suitability"]["suitable"])
                    self.assertIn({"arm": arm, "kind": "died", "count": 3}, summary["comparison_suitability"]["issues"])
                    self.assertIn(f"COMPROMISED ({arm} died=3)", command.stderr)
                    rows = list(map(json.loads, (target / "tables.jsonl").read_text().splitlines()))
                    for row in rows:
                        seat = next(seat for seat in row["seats"] if seat["entrant"] == 0)
                        self.assertEqual(summary[row["arm"]]["mean"], seat["points"])

    def test_one_timeout_in_either_arm_flags_timing_without_compromising(self):
        for arm in ("baseline", "candidate"):
            with self.subTest(arm=arm):
                counts = dict.fromkeys(("died", "error", "timeout", "invalid", "adjusted"), 0)
                rows = {
                    name: [{"seats": [{"entrant": 0, "decision_total": 1000,
                                      "problem_counts": {**counts, "timeout": int(name == arm)}}]}]
                    for name in ("baseline", "candidate")
                }
                decisions, verdict = decision_health(rows)
                self.assertEqual(verdict, {
                    "suitable": True, "issues": [], "timing_affected": True,
                    "timeouts_by_arm": {name: int(name == arm) for name in rows},
                })
                summary = {
                    "status": "complete", "mode": "official-local", "decisions": decisions,
                    "comparison_suitability": verdict, **{name: {"mean": 6} for name in rows},
                }
                with redirect_stderr(StringIO()) as stderr, redirect_stdout(StringIO()) as stdout:
                    print_summary(summary)
                self.assertIn("TIMING-AFFECTED", stderr.getvalue())
                self.assertIn(f"{arm}=1", stderr.getvalue())
                self.assertEqual(json.loads(stdout.getvalue())["comparison_suitability"], verdict)

    def test_bot_bundle_identity_hashes_helpers_and_lookup_files(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            a, b = root / "a", root / "b"
            for bundle in (a, b):
                (bundle / "data").mkdir(parents=True)
                (bundle / "bot.py").write_text("import helper\n")
                (bundle / "helper.py").write_text("VALUE = 1\n")
                (bundle / "data" / "lookup.bin").write_bytes(b"first")
            first = bot_identity(a / "bot.py")
            self.assertEqual(first["bundle_sha256"], bot_identity(b / "bot.py")["bundle_sha256"])
            self.assertEqual(set(first["files"]), {"bot.py", "helper.py", "data/lookup.bin"})
            for member in ("helper.py", "data/lookup.bin"):
                file = b / member
                original = file.read_bytes()
                file.write_bytes(original + b"new")
                self.assertNotEqual(first["bundle_sha256"], bot_identity(b / "bot.py")["bundle_sha256"])
                file.write_bytes(original)
                self.assertEqual(first["bundle_sha256"], bot_identity(b / "bot.py")["bundle_sha256"])

    def test_cli_rejects_negative_and_duplicate_seeds(self):
        args = ["--baseline", "baseline.py", "--candidate", "candidate.py", "--output", "output"]
        for seed, message in (("-19", "non-negative"), ("19", "distinct")):
            with self.subTest(seed=seed), redirect_stderr(StringIO()) as stderr:
                with self.assertRaises(SystemExit) as error:
                    main([*args, "--seed", "19", "--seed", seed])
                self.assertEqual(error.exception.code, 2)
                self.assertIn(f"match seeds must be {message}", stderr.getvalue())

    def test_cli_rejects_bad_rule_overrides(self):
        args = ["--baseline", "baseline.py", "--candidate", "candidate.py", "--output", "output", "--seed", "19"]
        for option, value, message in (
            ("--max-hands", "0", "must be at least 1"),
            ("--points", "1,2,3,4,5", "exactly six"),
            ("--points", "1,2,3,4,5,6,7", "exactly six"),
            ("--points", "1,2,3,4,5,nan", "finite numbers"),
            ("--points", "1,2,3,4,5,inf", "finite numbers"),
            ("--points", "1,2,3,4,5,six", "finite numbers"),
        ):
            with self.subTest(option=option, value=value), redirect_stderr(StringIO()) as stderr:
                with self.assertRaises(SystemExit) as error:
                    main([*args, option, value])
                self.assertEqual(error.exception.code, 2)
                self.assertIn(message, stderr.getvalue())

    def test_cli_plays_and_records_rule_overrides(self):
        starter = str(KIT / "examples" / "starter_bot.py")
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
            target = Path(directory) / "output"
            self.assertEqual(main([
                "--baseline", starter, "--candidate", starter,
                "--seed", "19", "--tables", "1", "--mode", "seeded-replay",
                "--max-hands", "1", "--points", "1.5,1.5,1.5,1.5,1.5,1.5",
                "--output", str(target),
            ]), 0, stderr.getvalue())
            manifest = json.loads((target / "manifest.json").read_text())
            summary = json.loads(stdout.getvalue())
            self.assertEqual(manifest["event_structure"]["max_hands"], 1)
            self.assertEqual(manifest["points"], [1.5] * 6)
            self.assertEqual(manifest["rule_source"], {"max_hands": "command line", "points": "command line"})
            for key in ("event_structure", "points", "rule_source"):
                self.assertEqual(summary[key], manifest[key])
            self.assertIn("max_hands from command line", stderr.getvalue())
            self.assertIn("Points (command line)", stderr.getvalue())
            rows = list(map(json.loads, (target / "tables.jsonl").read_text().splitlines()))
            self.assertEqual([row["hands"] for row in rows], [1, 1])
            for row in rows:
                for seat in row["seats"]:
                    self.assertAlmostEqual(seat["points"], 1.5)

    def test_same_seed_repeats_schedule_and_outcome_without_timing(self):
        lineup = [
            Entrant(name, HOUSE_BOTS[name], house=True)
            for name in ["random", *DEFAULT_OPPONENTS.split(",")]
        ]
        first = run_match(lineup, "baseline", seed=19, tables=2)
        second = run_match(lineup, "candidate", seed=19, tables=2)
        delta = comparison(first, second)["candidate_minus_baseline"]
        self.assertEqual(delta, {"n": 2, "mean": 0, "sample_stddev": 0, "ci95": [0, 0]})

        for records in (first, second):
            for table in records:
                self.assertGreater(table.pop("elapsed_wall_ns"), 0)
                table.pop("arm")
                self.assertAlmostEqual(sum(seat["points"] for seat in table["seats"]), 100)
                for seat in table["seats"]:
                    seat.pop("decision_wall_us")
                    self.assertIsNone(seat["decision_cpu_us"])
        self.assertEqual(first, second)

    def test_seeded_replay_repeats_starter_file_actions_and_results(self):
        lineup = parse_lineup(KIT / "examples" / "starter_bot.py", DEFAULT_OPPONENTS)
        baseline = run_match(lineup, "baseline", seed=19, tables=1, limits=REPLAY_LIMITS)
        candidate = run_match(lineup, "candidate", seed=19, tables=1, limits=REPLAY_LIMITS)
        for record in (baseline[0], candidate[0]):
            record.pop("arm")
            record.pop("elapsed_wall_ns")
            for seat in record["seats"]:
                seat.pop("decision_wall_us")
                self.assertEqual(seat["problem_counts"]["timeout"], 0)
                self.assertEqual(seat["problem_counts"]["died"], 0)
        self.assertEqual(baseline, candidate)

    def test_default_uses_official_limits(self):
        with patch("experiments.benchmark.play_match", return_value=SimpleNamespace(tables=[])) as play:
            self.assertEqual(run_match([], "baseline", 19, 1), [])
        self.assertIs(play.call_args.kwargs["limits"], EVENT_LIMITS)

    def test_timeout_records_the_matching_move_and_duration(self):
        hand = SimpleNamespace(
            hand_number=1, seed=3, moves=(Move("river", 1, Action.fold()),),
            timings=(Timing(1220),), problems=(Problem(0, 1, TIMEOUT, "over the limit"),),
            starting_stacks=(2000, 2000),
        )
        result = SimpleNamespace(seed=4, hands=[hand], out_on=(None, 1), final_stacks=(4000, 0))
        table = SimpleNamespace(entrants=(0, 1), result=result, points=(40, 25))
        lineup = [SimpleNamespace(name="baseline"), SimpleNamespace(name="opponent")]
        record = table_record(table, lineup, "baseline", 19, 1, 123)
        self.assertEqual(record["seats"][1]["problems"], [{
            "hand": 1, "move": 0, "seat": 1, "kind": TIMEOUT, "detail": "over the limit",
            "street": "river", "action": {"kind": "fold", "amount": 0}, "wall_us": 1220,
        }])

    def test_positions_share_ties_and_icm_places(self):
        result = SimpleNamespace(
            out_on=(None, 2, 1, None, 2, 2),
            hands=[
                SimpleNamespace(starting_stacks=(2000,) * 6),
                SimpleNamespace(starting_stacks=(2000, 500, 0, 8500, 500, 500)),
            ],
        )
        self.assertEqual(finishing_positions(result), [(1, 2), (3, 5), (6, 6), (1, 2), (3, 5), (3, 5)])

    def test_comparison_rejects_mismatched_schedule(self):
        record = {
            "match_seed": 7, "table": 1, "table_seed": 5,
            "seats": [{"entrant": 0, "points": 10}],
        }
        with self.assertRaisesRegex(ValueError, "seeded schedule"):
            comparison([record], [{**record, "table_seed": 6}])

    def test_one_pair_has_no_variance_estimate_or_interval(self):
        record = {
            "match_seed": 7, "table": 1, "table_seed": 5,
            "seats": [{"entrant": 0, "points": 10}],
        }
        candidate = {**record, "seats": [{"entrant": 0, "points": 14}]}
        self.assertEqual(
            comparison([record], [candidate])["candidate_minus_baseline"],
            {"n": 1, "mean": 4, "sample_stddev": None, "ci95": None},
        )
