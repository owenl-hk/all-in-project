from types import SimpleNamespace
import unittest

from allin.cli import DEFAULT_OPPONENTS
from allin.house import HOUSE_BOTS
from allin.local import Entrant

from experiments.benchmark import comparison, finishing_positions, run_match


class BenchmarkTests(unittest.TestCase):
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
