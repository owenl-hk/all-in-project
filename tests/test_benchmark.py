from contextlib import redirect_stderr
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from allin.cli import DEFAULT_OPPONENTS
from allin.bot import Action, Move
from allin.hand import TIMEOUT, Problem, Timing
from allin.house import HOUSE_BOTS
from allin.local import Entrant, parse_lineup
from allin.runner import EVENT_LIMITS

from experiments.benchmark import KIT, REPLAY_LIMITS, comparison, finishing_positions, main, run_match, table_record


class BenchmarkTests(unittest.TestCase):
    def test_cli_rejects_negative_and_duplicate_seeds(self):
        args = ["--baseline", "baseline.py", "--candidate", "candidate.py", "--output", "output"]
        for seed, message in (("-19", "non-negative"), ("19", "distinct")):
            with self.subTest(seed=seed), redirect_stderr(StringIO()) as stderr:
                with self.assertRaises(SystemExit) as error:
                    main([*args, "--seed", "19", "--seed", seed])
                self.assertEqual(error.exception.code, 2)
                self.assertIn(f"match seeds must be {message}", stderr.getvalue())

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
