"""Unit tests for development-only E1 reference fixtures."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from experiments import e1_reference_fixtures as e1
from experiments import late_call_study


class E1ReferenceFixturesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = e1.build_all_fixtures()
        cls.positives = {f["name"]: f for f in cls.payload["positive_fixtures"]}
        cls.negatives = {c["name"]: c for c in cls.payload["negative_controls"]}

    def test_claude_equal_chip_equity_opposite_point_choices(self):
        fixture = self.positives["claude_hand200_equal_chip_equity_regression"]
        self.assertTrue(fixture["eligible"])
        self.assertIsNone(fixture["exclusion_reason"])

        branches = fixture["branches"]
        self.assertAlmostEqual(branches["fold"]["hero_points"], 25.755109, places=6)
        self.assertAlmostEqual(branches["win"]["hero_points"], 35.250000, places=6)
        self.assertAlmostEqual(branches["tie"]["hero_points"], 26.898207, places=6)
        self.assertAlmostEqual(branches["lose"]["hero_points"], 15.000000, places=6)

        dists = {d["name"]: d for d in fixture["distributions"]}
        self.assertEqual(dists["A_50_0_50"]["chip_equity"], 0.5)
        self.assertEqual(dists["B_0_100_0"]["chip_equity"], 0.5)
        self.assertEqual(dists["A_50_0_50"]["point_action_L"], "fold")
        self.assertEqual(dists["B_0_100_0"]["point_action_L"], "call")
        self.assertEqual(dists["A_50_0_50"]["chip_action_C"], "call")
        self.assertEqual(dists["B_0_100_0"]["chip_action_C"], "call")
        # Scalar equity-only contract collapses both and wrongly folds B
        self.assertEqual(dists["B_0_100_0"]["equity_only_action"], "fold")

    def test_odd_chip_tie_split_and_opposite_point_choices(self):
        fixture = self.positives["odd_chip_tie_hand200_preflop"]
        self.assertTrue(fixture["eligible"])
        self.assertEqual(fixture["branches"]["tie"]["final_stacks"][:3], [4013, 4012, 3975])

        dists = {d["name"]: d for d in fixture["distributions"]}
        self.assertEqual(dists["odd_pot_50_0_50"]["point_action_L"], "fold")
        self.assertEqual(dists["odd_pot_0_100_0"]["point_action_L"], "call")
        self.assertEqual(dists["odd_pot_0_100_0"]["equity_only_action"], "fold")

    def test_pr7_balanced_and_short_third_match_late_call_study_horizon_zero(self):
        dummy_decks = [0] * 20
        for name, hero_stack in (
            ("pr7_hand200_balanced_river", 4000),
            ("pr7_hand200_short_third_river", 5600),
        ):
            fixture = self.positives[name]
            self.assertTrue(fixture["eligible"])
            for branch in ("fold", "win", "tie"):
                study_h0 = late_call_study.branch_scores(
                    hero_stack, 0, late_call_study.Starter, dummy_decks, branch
                )[0]
                self.assertAlmostEqual(
                    fixture["branches"][branch]["hero_points"],
                    study_h0,
                    places=6,
                    msg=f"{name} {branch} mismatch with late_call_study",
                )

        balanced_dists = {d["name"]: d for d in self.positives["pr7_hand200_balanced_river"]["distributions"]}
        self.assertAlmostEqual(balanced_dists["pr7_primary_48_2_50"]["point_edge"], -0.703022, places=6)
        self.assertEqual(balanced_dists["pr7_primary_48_2_50"]["chip_edge"], 516.0)
        self.assertAlmostEqual(balanced_dists["pr7_sensitivity_51_2_47"]["point_edge"], -0.088022, places=6)
        self.assertAlmostEqual(balanced_dists["hq_boundary_52_2_46"]["point_edge"], 0.116978, places=6)
        self.assertEqual(balanced_dists["hq_exact_tie_indifference"]["point_action_L"], "either")

        short_dists = {d["name"]: d for d in self.positives["pr7_hand200_short_third_river"]["distributions"]}
        self.assertAlmostEqual(short_dists["pr7_short_third_48_2_50"]["point_edge"], -3.839709, places=6)
        self.assertEqual(short_dists["pr7_short_third_48_2_50"]["chip_edge"], 484.0)
        self.assertEqual(short_dists["short_third_equal_eq_50_0_50"]["point_action_L"], "fold")
        self.assertEqual(short_dists["short_third_equal_eq_0_100_0"]["point_action_L"], "call")

    def test_covering_bettor_closing_allin_calls_and_uncalled_excess(self):
        exact = self.positives["hq_covering_raise_2000_hand200_preflop"]
        excess = self.positives["hq_covering_raise_2400_uncalled_excess_hand200_preflop"]
        for fixture in (exact, excess):
            self.assertTrue(fixture["eligible"])
            self.assertIsNone(fixture["exclusion_reason"])
            self.assertEqual(fixture["branches"]["win"]["seed"], 0)
            self.assertEqual(fixture["branches"]["win"]["request_trace"], [1, 2, 0])
            self.assertEqual(fixture["branches"]["fold"]["request_trace"], [1, 2, 0])
            self.assertEqual(fixture["branches"]["win"]["final_stacks"], [4200, 4000, 3800, 0, 0, 0])
            self.assertEqual(fixture["branches"]["fold"]["final_stacks"], [1600, 6600, 3800, 0, 0, 0])

        # Raising to 2,400 returns the 400 uncalled excess to seat 1 in every branch
        for branch in ("fold", "win", "tie", "lose"):
            self.assertEqual(
                exact["branches"][branch]["final_stacks"],
                excess["branches"][branch]["final_stacks"],
            )
            self.assertAlmostEqual(
                exact["branches"][branch]["hero_points"],
                excess["branches"][branch]["hero_points"],
                places=12,
            )

    def test_blind_only_heads_up_closing_allin_calls(self):
        for name, to_call, win_stacks, fold_stacks in (
            (
                "hq_blind_only_hu_350_hand200_preflop",
                150,
                [700, 11300, 0, 0, 0, 0],
                [150, 11850, 0, 0, 0, 0],
            ),
            (
                "hq_blind_only_hu_400_hand200_preflop",
                200,
                [800, 11200, 0, 0, 0, 0],
                [200, 11800, 0, 0, 0, 0],
            ),
        ):
            with self.subTest(fixture=name):
                fixture = self.positives[name]
                self.assertTrue(fixture["eligible"])
                self.assertIsNone(fixture["exclusion_reason"])
                self.assertEqual(fixture["decision_state"]["to_call"], to_call)
                self.assertEqual(fixture["branches"]["lose"]["seed"], 0)
                for branch in ("fold", "win", "tie", "lose"):
                    self.assertEqual(fixture["branches"][branch]["request_trace"], [0])
                self.assertEqual(fixture["branches"]["win"]["final_stacks"], win_stacks)
                self.assertEqual(fixture["branches"]["fold"]["final_stacks"], fold_stacks)

    def test_negative_controls_for_hand199_no_odds_and_non_closing(self):
        expected_reasons = {
            "negative_hand199_preflop_not_cap": "not_cap",
            "negative_hand199_river_not_cap": "not_cap",
            "negative_hand200_flop_no_odds": "no_odds",
            "negative_hand200_turn_no_odds": "no_odds",
            "negative_hand200_preflop_non_closing_behind": "not_closing",
            "negative_hand200_preflop_non_closing_side_pot_future_streets": "not_closing",
            "negative_hand200_preflop_covering_bettor_third_live_responder": "not_closing",
            "negative_hand200_preflop_blind_only_three_live_seats": "not_closing",
            "negative_hand200_river_multiway": "multiway",
            "negative_hand200_river_non_allin": "not_allin_call",
        }
        for name, expected_reason in expected_reasons.items():
            with self.subTest(control=name):
                ctrl = self.negatives[name]
                self.assertFalse(ctrl["eligible"])
                self.assertEqual(ctrl["exclusion_reason"], expected_reason)

        third_live = self.negatives["negative_hand200_preflop_covering_bettor_third_live_responder"]
        self.assertEqual(third_live["request_trace"], [1, 2, 0])
        blind_three = self.negatives["negative_hand200_preflop_blind_only_three_live_seats"]
        self.assertEqual(blind_three["request_trace"][:3], [0, 1, 2])

    def test_saved_fixtures_json_is_up_to_date_and_records_provenance(self):
        json_path = e1.DEFAULT_OUTPUT_DIR / "fixtures.json"
        self.assertTrue(json_path.is_file(), f"missing {json_path}")
        saved = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["kit_commit_sha"], e1._kit_commit_sha())
        self.assertEqual(saved["starter_bot_sha256"], e1._starter_sha256())
        self.assertEqual(saved["command"], e1.COMMAND)

        self.assertTrue(e1.payloads_match(saved, self.payload))

    def test_payloads_match_checks_dependency_versions_and_runtime_provenance(self):
        base = json.loads((e1.DEFAULT_OUTPUT_DIR / "fixtures.json").read_text(encoding="utf-8"))
        # Different Python version is allowed
        diff_py = {**base, "runtime": {**base["runtime"], "python": "3.11.18"}}
        self.assertTrue(e1.payloads_match(diff_py, self.payload))

        # Missing runtime or missing python string is rejected
        no_runtime = {k: v for k, v in base.items() if k != "runtime"}
        self.assertFalse(e1.payloads_match(no_runtime, self.payload))
        no_py = {**base, "runtime": {k: v for k, v in base["runtime"].items() if k != "python"}}
        self.assertFalse(e1.payloads_match(no_py, self.payload))

        # Mismatched allin or pokerkit versions are rejected
        bad_allin = {**base, "runtime": {**base["runtime"], "allin": "0.0.0"}}
        self.assertFalse(e1.payloads_match(bad_allin, self.payload))
        bad_pokerkit = {**base, "runtime": {**base["runtime"], "pokerkit": "0.0.0"}}
        self.assertFalse(e1.payloads_match(bad_pokerkit, self.payload))

    def test_saved_json_recomputes_exact_indifference_within_tolerance(self):
        saved = json.loads((e1.DEFAULT_OUTPUT_DIR / "fixtures.json").read_text(encoding="utf-8"))
        balanced = next(
            f for f in saved["positive_fixtures"] if f["name"] == "pr7_hand200_balanced_river"
        )
        branches = balanced["branches"]
        indiff = next(
            d for d in balanced["distributions"] if d["name"] == "hq_exact_tie_indifference"
        )
        recomputed_call = (
            indiff["p_win"] * branches["win"]["hero_points"]
            + indiff["p_tie"] * branches["tie"]["hero_points"]
            + indiff["p_lose"] * branches["lose"]["hero_points"]
        )
        self.assertEqual(
            e1._decide(recomputed_call, branches["fold"]["hero_points"]),
            indiff["point_action_L"],
        )
        self.assertEqual(indiff["point_action_L"], "either")


if __name__ == "__main__":
    unittest.main()
