"""Development-only E1 reference fixtures on the official kit engine and scorer.

Reuses:
- PR #7 (`experiments/late_call_study.py` and `results/LATE_CALL_STUDY.md`) for the
  balanced and short-third-player hand-200 river fixtures.
- Claude's hand-200 scorer regression (`hand200_regression.py` in PR #6) for the
  equal-chip-equity opposite point-choice fixture.

Adds negative E1 eligibility controls (`not_cap` at hand 199, `no_odds` on flop/turn,
`not_closing` when another player can still act, plus `multiway` and `not_allin_call`)
and saves deterministic fixture outputs, seeds, command, and starter/kit SHAs.

Development-only: imports PokerKit through `allin.hand` and `allin.scoring`.
Not part of any production or competition bot.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from allin.bot import CALL, CHECK, FOLD, RAISE, Action, Bot, GameState
from allin.hand import HandRecord, play_hand
from allin.loading import load_bot_class
from allin.scoring import place_points

ROOT = Path(__file__).resolve().parents[1]
KIT_DIR = ROOT / "vendor" / "all-in-kit"
STARTER_BOT_PATH = KIT_DIR / "examples" / "starter_bot.py"
DEFAULT_OUTPUT_DIR = ROOT / "results" / "e1-reference-fixtures"
COMMAND = "uv run python experiments/e1_reference_fixtures.py --output-dir results/e1-reference-fixtures"
E1_ALLOWED_STREETS = ("preflop", "river")
TOLERANCE = 1e-9


@dataclass(frozen=True)
class OddsSpec:
    name: str
    p_win: float
    p_tie: float
    p_lose: float
    expected_point_action: str  # "call" | "fold" | "either"
    expected_chip_action: str   # "call" | "fold" | "either"
    notes: str = ""


def _starter_sha256() -> str:
    return hashlib.sha256(STARTER_BOT_PATH.read_bytes()).hexdigest()


def _kit_commit_sha() -> str:
    result = subprocess.run(
        ["git", "-C", str(KIT_DIR), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def evaluate_e1_eligibility(
    state: GameState,
    *,
    hand_cap: int = 200,
    exact_pots: bool = True,
) -> tuple[bool, str | None]:
    """Check the six ordered E1 eligibility conditions on a captured GameState.

    Order matches ARCHITECTURE.md §12 and HQ rulings on PR #6:
      1. All-in call (`not_allin_call` if not)
      2. Closes the action (`not_closing`)
      3. Exact pots (`inexact`)
      4. Two-player settlement (`multiway`)
      5. Validated E1 odds source: preflop or river only (`no_odds`)
      6. Cap hand: hand_number == hand_cap (`not_cap`)
    """
    hero = state.seat
    if state.to_call <= 0:
        return False, "not_allin_call"

    max_bet = max(state.bets)
    facing_all_in = any(
        seat != hero
        and state.in_hand[seat]
        and state.bets[seat] == max_bet
        and state.stacks[seat] == 0
        for seat in range(len(state.in_hand))
    )
    hero_all_in = state.to_call >= state.stacks[hero]
    if not (facing_all_in or hero_all_in):
        return False, "not_allin_call"

    num_seats = len(state.in_hand)
    clockwise_after_hero = [(hero + offset) % num_seats for offset in range(1, num_seats)]
    street_moves = [move for move in state.history if move.street == state.street]
    last_raise_index = -1
    for idx, move in enumerate(street_moves):
        if move.action.kind == RAISE:
            last_raise_index = idx
    # Include the last raiser's own completed action when deriving who still acts on this street.
    acted_on_current_bet = (
        {move.seat for move in street_moves[last_raise_index:]}
        if last_raise_index >= 0
        else {move.seat for move in street_moves}
    )

    hero_after_call = max(0, state.stacks[hero] - state.to_call)
    other_with_chips = [
        seat for seat in clockwise_after_hero if state.in_hand[seat] and state.stacks[seat] > 0
    ]
    seats_with_chips_after = (1 if hero_after_call > 0 else 0) + len(other_with_chips)

    # Any seat with chips behind facing an unmatched price must still act on this street.
    unmatched_seats = [seat for seat in other_with_chips if state.bets[seat] < max_bet]
    if unmatched_seats:
        return False, "not_closing"

    # A seat that already matched max_bet without a voluntary action (e.g., covering BB option)
    # only gets a decision if at least one other active seat still has chips behind after hero calls.
    if seats_with_chips_after > 1:
        unacted_options = [seat for seat in other_with_chips if seat not in acted_on_current_bet]
        if unacted_options or state.street != "river":
            return False, "not_closing"

    if not exact_pots:
        return False, "inexact"

    active_opponents = [
        seat for seat in range(len(state.in_hand)) if seat != hero and state.in_hand[seat]
    ]
    if len(active_opponents) != 1:
        return False, "multiway"

    if state.street not in E1_ALLOWED_STREETS:
        return False, "no_odds"

    if state.hand_number != hand_cap:
        return False, "not_cap"

    return True, None


def _summarize_state(state: GameState) -> dict[str, Any]:
    return {
        "hand_number": state.hand_number,
        "blind_level": state.blind_level,
        "seat": state.seat,
        "street": state.street,
        "button": state.button,
        "small_blind": state.small_blind,
        "big_blind": state.big_blind,
        "pot": state.pot,
        "stacks": list(state.stacks),
        "bets": list(state.bets),
        "in_hand": list(state.in_hand),
        "to_call": state.to_call,
        "min_raise_to": state.min_raise_to,
        "max_raise_to": state.max_raise_to,
        "hole_cards": list(state.hole_cards),
        "board": list(state.board),
    }


def _score_hand(
    record: HandRecord,
    earlier_out: dict[int, tuple[int, int]],
) -> tuple[float, ...]:
    seats = len(record.starting_stacks)
    out_on: list[int | None] = [None] * seats
    stacks_when_out: list[int | None] = [None] * seats
    for seat, (hand_out, start_stack) in earlier_out.items():
        out_on[seat] = hand_out
        stacks_when_out[seat] = start_stack
    for seat, (before, after) in enumerate(zip(record.starting_stacks, record.final_stacks)):
        if before > 0 and after == 0:
            out_on[seat] = record.hand_number
            stacks_when_out[seat] = before
    return place_points(out_on, stacks_when_out, record.final_stacks)


def _decide(call_value: float, fold_value: float, tol: float = TOLERANCE) -> str:
    diff = call_value - fold_value
    if abs(diff) <= tol:
        return "either"
    return "call" if diff > 0 else "fold"


def _evaluate_distributions(
    branches: dict[str, dict[str, Any]],
    hero: int,
    distributions: list[OddsSpec],
) -> list[dict[str, Any]]:
    fold_pts = branches["fold"]["hero_points"]
    win_pts = branches["win"]["hero_points"]
    tie_pts = branches["tie"]["hero_points"]
    lose_pts = branches["lose"]["hero_points"]

    fold_chips = branches["fold"]["final_stacks"][hero]
    win_chips = branches["win"]["final_stacks"][hero]
    tie_chips = branches["tie"]["final_stacks"][hero]
    lose_chips = branches["lose"]["final_stacks"][hero]

    evaluated: list[dict[str, Any]] = []
    for spec in distributions:
        if abs((spec.p_win + spec.p_tie + spec.p_lose) - 1.0) > 1e-9:
            raise ValueError(f"probabilities must sum to 1 for {spec.name}")
        chip_equity = spec.p_win + 0.5 * spec.p_tie
        call_pts = spec.p_win * win_pts + spec.p_tie * tie_pts + spec.p_lose * lose_pts
        call_chips = spec.p_win * win_chips + spec.p_tie * tie_chips + spec.p_lose * lose_chips
        collapsed_pts = chip_equity * win_pts + (1.0 - chip_equity) * lose_pts

        point_action = _decide(call_pts, fold_pts)
        chip_action = _decide(call_chips, fold_chips)
        equity_only_action = _decide(collapsed_pts, fold_pts)

        if point_action != spec.expected_point_action:
            raise AssertionError(
                f"{spec.name}: point action {point_action} != expected {spec.expected_point_action}"
            )
        if chip_action != spec.expected_chip_action:
            raise AssertionError(
                f"{spec.name}: chip action {chip_action} != expected {spec.expected_chip_action}"
            )

        evaluated.append(
            {
                "name": spec.name,
                "p_win": spec.p_win,
                "p_tie": spec.p_tie,
                "p_lose": spec.p_lose,
                "chip_equity": chip_equity,
                "call_points": call_pts,
                "fold_points": fold_pts,
                "point_edge": call_pts - fold_pts,
                "call_chips": call_chips,
                "fold_chips": fold_chips,
                "chip_edge": call_chips - fold_chips,
                "point_action_L": point_action,
                "chip_action_C": chip_action,
                "equity_only_points": collapsed_pts,
                "equity_only_action": equity_only_action,
                "notes": spec.notes,
            }
        )
    return evaluated


def _run_preflop_shove_fixture(
    *,
    name: str,
    source: str = "Claude hand200_regression.py (PR #6)",
    stacks: tuple[int, ...],
    button: int,
    blinds: tuple[int, int],
    hand_number: int,
    hero: int,
    shover: int,
    folder: int,
    earlier_out: dict[int, tuple[int, int]],
    distributions: list[OddsSpec],
    raise_to: int | None = None,
    max_seed_search: int = 500,
) -> dict[str, Any]:
    """Run a preflop closing all-in call fixture through `play_hand`."""
    captured_states: list[GameState] = []

    def run_once(
        hero_calls: bool, seed: int, capture: bool = False
    ) -> tuple[HandRecord, tuple[float, ...], list[int]]:
        request_trace: list[int] = []

        class Scripted(Bot):
            def act(self, state: GameState) -> Action:
                request_trace.append(state.seat)
                if state.seat == shover:
                    amount = state.max_raise_to if raise_to is None else raise_to
                    return Action.raise_to(amount)
                if state.seat == folder:
                    return Action.fold()
                if state.seat == hero:
                    if capture:
                        captured_states.append(state)
                    return Action.call() if hero_calls else Action.fold()
                raise AssertionError(f"unexpected acting seat {state.seat}")

        bots = [Scripted()] * 6
        record = play_hand(bots, stacks, button, blinds, seed, hand_number=hand_number, blind_level=8)
        if record.problems:
            raise AssertionError(f"{name}: engine adjusted scripted action: {record.problems}")
        return record, _score_hand(record, earlier_out), request_trace

    fold_record, fold_points, fold_trace = run_once(False, 0, capture=True)
    decision_state = captured_states[0]
    eligible, reason = evaluate_e1_eligibility(decision_state)

    Starter = load_bot_class(STARTER_BOT_PATH)
    starter_action = Starter().act(decision_state)

    branches: dict[str, dict[str, Any]] = {
        "fold": {
            "seed": 0,
            "request_trace": fold_trace,
            "final_stacks": list(fold_record.final_stacks),
            "points": list(fold_points),
            "hero_points": fold_points[hero],
        }
    }

    effective_commit = min(stacks[hero], stacks[shover])
    if raise_to is not None:
        effective_commit = min(effective_commit, raise_to)
    pot_total = 2 * effective_commit + blinds[0]
    for seed in range(max_seed_search):
        rec, pts, trace = run_once(True, seed)
        hero_final = rec.final_stacks[hero]
        if hero_final == pot_total:
            kind = "win"
        elif hero_final == 0:
            kind = "lose"
        elif hero_final in (pot_total // 2, (pot_total + 1) // 2):
            kind = "tie"
        else:
            raise AssertionError(f"{name}: unexpected hero stack {hero_final} on seed {seed}")
        if kind not in branches:
            branches[kind] = {
                "seed": seed,
                "request_trace": trace,
                "final_stacks": list(rec.final_stacks),
                "points": list(pts),
                "hero_points": pts[hero],
            }
        if len(branches) == 4:
            break

    missing = {"fold", "win", "lose", "tie"} - set(branches)
    if missing:
        raise AssertionError(f"{name}: failed to find seeds for {sorted(missing)}")

    return {
        "name": name,
        "source": source,
        "starting_stacks": list(stacks),
        "button": button,
        "blinds": list(blinds),
        "hand_number": hand_number,
        "hero": hero,
        "raise_to": raise_to,
        "decision_state": _summarize_state(decision_state),
        "starter_action_on_seed_0": {"kind": starter_action.kind, "amount": starter_action.amount},
        "eligible": eligible,
        "exclusion_reason": reason,
        "branches": {
            k: {
                "seed": branches[k]["seed"],
                "request_trace": branches[k]["request_trace"],
                "final_stacks": branches[k]["final_stacks"],
                "hero_points": branches[k]["hero_points"],
                "all_points": branches[k]["points"],
            }
            for k in ("fold", "win", "tie", "lose")
        },
        "distributions": _evaluate_distributions(branches, hero, distributions),
    }


def _run_blind_only_heads_up_fixture(
    *,
    name: str,
    source: str,
    stacks: tuple[int, ...],
    button: int,
    blinds: tuple[int, int],
    hand_number: int,
    hero: int,
    earlier_out: dict[int, tuple[int, int]],
    distributions: list[OddsSpec],
    max_seed_search: int = 500,
) -> dict[str, Any]:
    """Run a heads-up blind-only cap-hand all-in call fixture through `play_hand`."""
    captured_states: list[GameState] = []

    def run_once(
        hero_calls: bool, seed: int, capture: bool = False
    ) -> tuple[HandRecord, tuple[float, ...], list[int]]:
        request_trace: list[int] = []

        class CallOrCheck(Bot):
            def act(self, state: GameState) -> Action:
                request_trace.append(state.seat)
                if state.seat == hero and capture and not captured_states:
                    captured_states.append(state)
                if state.to_call > 0:
                    return Action.call() if hero_calls else Action.fold()
                return Action.check()

        record = play_hand([CallOrCheck()] * 6, stacks, button, blinds, seed, hand_number=hand_number, blind_level=8)
        if record.problems:
            raise AssertionError(f"{name}: engine adjusted scripted action: {record.problems}")
        return record, _score_hand(record, earlier_out), request_trace

    fold_record, fold_points, fold_trace = run_once(False, 0, capture=True)
    decision_state = captured_states[0]
    eligible, reason = evaluate_e1_eligibility(decision_state)

    Starter = load_bot_class(STARTER_BOT_PATH)
    starter_action = Starter().act(decision_state)

    branches: dict[str, dict[str, Any]] = {
        "fold": {
            "seed": 0,
            "request_trace": fold_trace,
            "final_stacks": list(fold_record.final_stacks),
            "points": list(fold_points),
            "hero_points": fold_points[hero],
        }
    }

    pot_total = 2 * stacks[hero]
    for seed in range(max_seed_search):
        rec, pts, trace = run_once(True, seed)
        hero_final = rec.final_stacks[hero]
        if hero_final == pot_total:
            kind = "win"
        elif hero_final == 0:
            kind = "lose"
        elif hero_final == stacks[hero]:
            kind = "tie"
        else:
            raise AssertionError(f"{name}: unexpected hero stack {hero_final} on seed {seed}")
        if kind not in branches:
            branches[kind] = {
                "seed": seed,
                "request_trace": trace,
                "final_stacks": list(rec.final_stacks),
                "points": list(pts),
                "hero_points": pts[hero],
            }
        if len(branches) == 4:
            break

    missing = {"fold", "win", "lose", "tie"} - set(branches)
    if missing:
        raise AssertionError(f"{name}: failed to find seeds for {sorted(missing)}")

    return {
        "name": name,
        "source": source,
        "starting_stacks": list(stacks),
        "button": button,
        "blinds": list(blinds),
        "hand_number": hand_number,
        "hero": hero,
        "decision_state": _summarize_state(decision_state),
        "starter_action_on_seed_0": {"kind": starter_action.kind, "amount": starter_action.amount},
        "eligible": eligible,
        "exclusion_reason": reason,
        "branches": {
            k: {
                "seed": branches[k]["seed"],
                "request_trace": branches[k]["request_trace"],
                "final_stacks": branches[k]["final_stacks"],
                "hero_points": branches[k]["hero_points"],
                "all_points": branches[k]["points"],
            }
            for k in ("fold", "win", "tie", "lose")
        },
        "distributions": _evaluate_distributions(branches, hero, distributions),
    }


def _run_pr7_river_fixture(
    *,
    name: str,
    hero_stack: int,
    button: int,
    hand_number: int,
    branch_seeds: dict[str, int],
    distributions: list[OddsSpec],
) -> dict[str, Any]:
    """Run PR #7's river all-in fixture through `play_hand` and verify branch stacks & scores."""
    third_stack = 12000 - 2 * hero_stack
    stacks = (hero_stack, hero_stack, third_stack, 0, 0, 0)
    blinds = (200, 400)
    earlier_out = {3: (100, 400), 4: (99, 400), 5: (98, 400)}
    hero, shover, third = 0, 1, 2
    captured_states: list[GameState] = []

    class RiverShoveScript(Bot):
        def __init__(self, hero_calls: bool, capture: bool = False):
            self.hero_calls = hero_calls
            self.capture = capture

        def act(self, state: GameState) -> Action:
            if state.street == "preflop":
                return Action.check() if state.to_call == 0 else Action.call()
            if state.street in ("flop", "turn"):
                return Action.check()
            # River: check until seat 1 shoves, seat 2 folds, seat 0 decides.
            if state.seat == shover:
                return Action.raise_to(state.max_raise_to)
            if state.seat == third:
                return Action.check() if state.to_call == 0 else Action.fold()
            if state.seat == hero:
                if state.to_call == 0:
                    return Action.check()
                if self.capture:
                    captured_states.append(state)
                return Action.call() if self.hero_calls else Action.fold()
            raise AssertionError(f"unexpected seat {state.seat}")

    def run_once(hero_calls: bool, seed: int, capture: bool = False) -> tuple[HandRecord, tuple[float, ...]]:
        bots = [RiverShoveScript(hero_calls, capture=capture)] * 6
        record = play_hand(bots, stacks, button, blinds, seed, hand_number=hand_number, blind_level=8)
        if record.problems:
            raise AssertionError(f"{name}: engine adjusted scripted action: {record.problems}")
        return record, _score_hand(record, earlier_out)

    expected_stacks = {
        "fold": [hero_stack - 400, hero_stack + 800, third_stack - 400, 0, 0, 0],
        "win": [2 * hero_stack + 400, 0, third_stack - 400, 0, 0, 0],
        "tie": [hero_stack + 200, hero_stack + 200, third_stack - 400, 0, 0, 0],
        "lose": [0, 2 * hero_stack + 400, third_stack - 400, 0, 0, 0],
    }

    branches: dict[str, dict[str, Any]] = {}
    for kind in ("fold", "win", "tie", "lose"):
        seed = branch_seeds[kind]
        rec, pts = run_once(kind != "fold", seed, capture=(kind == "fold"))
        if list(rec.final_stacks) != expected_stacks[kind]:
            raise AssertionError(
                f"{name} ({kind}, seed={seed}): final stacks {list(rec.final_stacks)} != {expected_stacks[kind]}"
            )
        branches[kind] = {
            "seed": seed,
            "final_stacks": list(rec.final_stacks),
            "points": list(pts),
            "hero_points": pts[hero],
        }

    decision_state = captured_states[0]
    eligible, reason = evaluate_e1_eligibility(decision_state)
    Starter = load_bot_class(STARTER_BOT_PATH)
    starter_action = Starter().act(decision_state)

    return {
        "name": name,
        "source": "PR #7 (experiments/late_call_study.py & results/LATE_CALL_STUDY.md)",
        "starting_stacks": list(stacks),
        "button": button,
        "blinds": list(blinds),
        "hand_number": hand_number,
        "hero": hero,
        "decision_state": _summarize_state(decision_state),
        "starter_action_on_seed_0": {"kind": starter_action.kind, "amount": starter_action.amount},
        "eligible": eligible,
        "exclusion_reason": reason,
        "branches": {
            k: {
                "seed": branches[k]["seed"],
                "final_stacks": branches[k]["final_stacks"],
                "hero_points": branches[k]["hero_points"],
                "all_points": branches[k]["points"],
            }
            for k in ("fold", "win", "tie", "lose")
        },
        "distributions": _evaluate_distributions(branches, hero, distributions),
    }


def _run_negative_controls() -> list[dict[str, Any]]:
    """Capture real GameStates via `play_hand` for negative E1 eligibility controls."""
    controls: list[dict[str, Any]] = []

    def capture_control(
        *,
        name: str,
        description: str,
        stacks: tuple[int, ...],
        button: int,
        blinds: tuple[int, int],
        hand_number: int,
        seed: int,
        hero: int,
        expected_reason: str,
        script_fn,
    ) -> None:
        captured: list[GameState] = []
        request_trace: list[int] = []

        class ControlBot(Bot):
            def act(self, state: GameState) -> Action:
                request_trace.append(state.seat)
                action, should_capture = script_fn(state)
                if should_capture and state.seat == hero and not captured:
                    captured.append(state)
                return action

        record = play_hand([ControlBot()] * 6, stacks, button, blinds, seed, hand_number=hand_number, blind_level=8)
        if record.problems:
            raise AssertionError(f"{name}: engine adjusted scripted action: {record.problems}")
        if not captured:
            raise AssertionError(f"{name}: failed to capture hero decision state")

        state = captured[0]
        eligible, reason = evaluate_e1_eligibility(state)
        if eligible or reason != expected_reason:
            raise AssertionError(
                f"{name}: got (eligible={eligible}, reason={reason}), expected (False, {expected_reason})"
            )
        controls.append(
            {
                "name": name,
                "description": description,
                "seed": seed,
                "starting_stacks": list(stacks),
                "button": button,
                "blinds": list(blinds),
                "hand_number": hand_number,
                "hero": hero,
                "request_trace": request_trace,
                "decision_state": _summarize_state(state),
                "eligible": eligible,
                "exclusion_reason": reason,
            }
        )

    # 1. Hand-199 preflop closing all-in call -> not_cap
    def hand199_preflop(state: GameState) -> tuple[Action, bool]:
        if state.seat == 1:
            return Action.raise_to(state.max_raise_to), False
        if state.seat == 2:
            return Action.fold(), False
        return Action.fold(), True

    capture_control(
        name="negative_hand199_preflop_not_cap",
        description="Closing preflop all-in call on hand 199 (one hand before cap 200).",
        stacks=(4000, 4000, 4000, 0, 0, 0),
        button=1,
        blinds=(200, 400),
        hand_number=199,
        seed=0,
        hero=0,
        expected_reason="not_cap",
        script_fn=hand199_preflop,
    )

    # 2. Hand-199 river closing all-in call (PR #7 spot at hand 199) -> not_cap
    def street_shove(target_street: str):
        def _script(state: GameState) -> tuple[Action, bool]:
            if state.street == "preflop":
                return (Action.check() if state.to_call == 0 else Action.call()), False
            if state.street != target_street:
                return Action.check(), False
            if state.seat == 1:
                return Action.raise_to(state.max_raise_to), False
            if state.seat == 2:
                return (Action.check() if state.to_call == 0 else Action.fold()), False
            if state.to_call == 0:
                return Action.check(), False
            return Action.fold(), True
        return _script

    capture_control(
        name="negative_hand199_river_not_cap",
        description="PR #7 balanced river closing all-in call on hand 199 (position-sensitive before cap).",
        stacks=(4000, 4000, 4000, 0, 0, 0),
        button=0,
        blinds=(200, 400),
        hand_number=199,
        seed=0,
        hero=0,
        expected_reason="not_cap",
        script_fn=street_shove("river"),
    )

    # 3. Hand-200 flop closing all-in call -> no_odds
    capture_control(
        name="negative_hand200_flop_no_odds",
        description="Closing flop all-in call on hand 200; E1 restricts odds sources to preflop and river.",
        stacks=(4000, 4000, 4000, 0, 0, 0),
        button=0,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=0,
        expected_reason="no_odds",
        script_fn=street_shove("flop"),
    )

    # 4. Hand-200 turn closing all-in call -> no_odds
    capture_control(
        name="negative_hand200_turn_no_odds",
        description="Closing turn all-in call on hand 200; E1 restricts odds sources to preflop and river.",
        stacks=(4000, 4000, 4000, 0, 0, 0),
        button=0,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=0,
        expected_reason="no_odds",
        script_fn=street_shove("turn"),
    )

    # 5. Hand-200 non-closing preflop all-in call (BB still behind to act) -> not_closing
    def non_closing_sb(state: GameState) -> tuple[Action, bool]:
        if state.seat == 1:
            return Action.raise_to(state.max_raise_to), False
        if state.seat == 2:
            return Action.fold(), True
        return Action.fold(), False

    capture_control(
        name="negative_hand200_preflop_non_closing_behind",
        description="SB faces button shove on hand 200 with BB still behind holding chips to act.",
        stacks=(4000, 4000, 4000, 0, 0, 0),
        button=1,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=2,
        expected_reason="not_closing",
        script_fn=non_closing_sb,
    )

    # 6. Hand-200 non-closing preflop call of a short shove (two players still have chips for postflop) -> not_closing
    def non_closing_short_shove(state: GameState) -> tuple[Action, bool]:
        if state.street == "preflop":
            if state.seat == 1:
                return Action.raise_to(state.max_raise_to), False
            if state.seat == 2:
                return Action.call(), False
            if state.seat == 0:
                return Action.call(), True
        return Action.check(), False

    capture_control(
        name="negative_hand200_preflop_non_closing_side_pot_future_streets",
        description="BB calls short button shove (1,000) after SB called; both BB and SB keep chips behind for postflop streets.",
        stacks=(5500, 1000, 5500, 0, 0, 0),
        button=1,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=0,
        expected_reason="not_closing",
        script_fn=non_closing_short_shove,
    )

    # 7. Hand-200 river multiway closing all-in call -> multiway
    def multiway_river_shove(state: GameState) -> tuple[Action, bool]:
        if state.street == "preflop":
            return (Action.check() if state.to_call == 0 else Action.call()), False
        if state.street in ("flop", "turn"):
            return Action.check(), False
        if state.seat == 1:
            return Action.raise_to(state.max_raise_to), False
        if state.seat == 2:
            return (Action.check() if state.to_call == 0 else Action.call()), False
        if state.to_call == 0:
            return Action.check(), False
        return Action.fold(), True

    capture_control(
        name="negative_hand200_river_multiway",
        description="River closing all-in call on hand 200 where short seat 2 already called all-in (3-way settlement).",
        stacks=(5600, 5600, 800, 0, 0, 0),
        button=0,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=0,
        expected_reason="multiway",
        script_fn=multiway_river_shove,
    )

    # 8. Hand-200 non-all-in call -> not_allin_call
    def non_allin_river_bet(state: GameState) -> tuple[Action, bool]:
        if state.street == "preflop":
            return (Action.check() if state.to_call == 0 else Action.call()), False
        if state.street in ("flop", "turn"):
            return Action.check(), False
        if state.seat == 1:
            return Action.raise_to(state.min_raise_to), False
        if state.seat == 2:
            return (Action.check() if state.to_call == 0 else Action.fold()), False
        if state.to_call == 0:
            return Action.check(), False
        return Action.fold(), True

    capture_control(
        name="negative_hand200_river_non_allin",
        description="Non-all-in min-bet on river hand 200; excluded before census as not an all-in call.",
        stacks=(4000, 4000, 4000, 0, 0, 0),
        button=0,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=0,
        expected_reason="not_allin_call",
        script_fn=non_allin_river_bet,
    )

    # 9. Hand-200 covering bettor with a third live responder still to act -> not_closing
    def covering_bettor_third_responder(state: GameState) -> tuple[Action, bool]:
        if state.seat == 1:
            return Action.raise_to(2000), False
        if state.seat == 2:
            return Action.call(), True
        return Action.fold(), False

    capture_control(
        name="negative_hand200_preflop_covering_bettor_third_live_responder",
        description="Covering button (6,000) raises to 2,000; SB (2,000) faces all-in call while BB (4,000) is still live to respond.",
        stacks=(4000, 6000, 2000, 0, 0, 0),
        button=1,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=2,
        expected_reason="not_closing",
        script_fn=covering_bettor_third_responder,
    )

    # 10. Hand-200 blind-only 3-live-seat control where BB genuinely acts after SB all-in call -> not_closing
    def blind_only_three_live_seats(state: GameState) -> tuple[Action, bool]:
        action = Action.call() if state.to_call > 0 else Action.check()
        return action, state.street == "preflop" and state.seat == 1

    capture_control(
        name="negative_hand200_preflop_blind_only_three_live_seats",
        description="BTN (4,000) limps 400, SB (400) calls all-in for 200, and covering BB (7,600) still gets a live preflop decision.",
        stacks=(4000, 400, 7600, 0, 0, 0),
        button=0,
        blinds=(200, 400),
        hand_number=200,
        seed=0,
        hero=1,
        expected_reason="not_closing",
        script_fn=blind_only_three_live_seats,
    )

    return controls


def build_all_fixtures() -> dict[str, Any]:
    """Build and verify all development-only E1 reference fixtures."""
    # Exact break-even win probability at 2% ties for PR #7 balanced river fixture:
    # p_win * 35.5 + 0.02 * (350/13) + (0.98 - p_win) * 15 = 180.5/7 -> exact formula below.
    balanced_breakeven_p_win = (
        place_points([None, None, None, 100, 99, 98], [None, None, None, 400, 400, 400], [3600, 4800, 3600, 0, 0, 0])[0]
        - 0.02 * place_points([None, None, None, 100, 99, 98], [None, None, None, 400, 400, 400], [4200, 4200, 3600, 0, 0, 0])[0]
        - 0.98 * 15.0
    ) / (35.5 - 15.0)

    positive_fixtures = [
        _run_preflop_shove_fixture(
            name="claude_hand200_equal_chip_equity_regression",
            stacks=(4000, 4000, 4000, 0, 0, 0),
            button=1,
            blinds=(200, 400),
            hand_number=200,
            hero=0,
            shover=1,
            folder=2,
            earlier_out={3: (60, 2000), 4: (120, 2000), 5: (180, 2000)},
            distributions=[
                OddsSpec(
                    name="A_50_0_50",
                    p_win=0.50,
                    p_tie=0.00,
                    p_lose=0.50,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="50% chip equity, no ties: point utility folds while chip utility calls.",
                ),
                OddsSpec(
                    name="B_0_100_0",
                    p_win=0.00,
                    p_tie=1.00,
                    p_lose=0.00,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="Same 50% chip equity via guaranteed tie: point utility calls; scalar equity-only wrongly folds.",
                ),
            ],
        ),
        _run_preflop_shove_fixture(
            name="odd_chip_tie_hand200_preflop",
            stacks=(4000, 4000, 4000, 0, 0, 0),
            button=1,
            blinds=(25, 50),
            hand_number=200,
            hero=0,
            shover=1,
            folder=2,
            earlier_out={3: (60, 2000), 4: (120, 2000), 5: (180, 2000)},
            distributions=[
                OddsSpec(
                    name="odd_pot_50_0_50",
                    p_win=0.50,
                    p_tie=0.00,
                    p_lose=0.50,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="Odd pot (8,025 chips) split as 4,013/4,012 by official engine; 50/0/50 folds under points.",
                ),
                OddsSpec(
                    name="odd_pot_0_100_0",
                    p_win=0.00,
                    p_tie=1.00,
                    p_lose=0.00,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="Same 50% chip equity via guaranteed odd-chip split: point utility calls.",
                ),
            ],
        ),
        _run_preflop_shove_fixture(
            name="hq_covering_raise_2000_hand200_preflop",
            source="HQ PR #9 closure regression (covering bettor raises to 2,000)",
            stacks=(2000, 6000, 4000, 0, 0, 0),
            button=1,
            blinds=(200, 400),
            hand_number=200,
            hero=0,
            shover=1,
            folder=2,
            raise_to=2000,
            earlier_out={3: (60, 2000), 4: (120, 2000), 5: (180, 2000)},
            distributions=[
                OddsSpec(
                    name="covering_42_0_58",
                    p_win=0.42,
                    p_tie=0.00,
                    p_lose=0.58,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="42% chip equity (+164 chips): point utility folds (-0.490 pts) while chip utility calls.",
                ),
                OddsSpec(
                    name="covering_0_84_16",
                    p_win=0.00,
                    p_tie=0.84,
                    p_lose=0.16,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="Same 42% chip equity via 84% tie: point utility calls (+0.295 pts); equity-only wrongly folds.",
                ),
            ],
        ),
        _run_preflop_shove_fixture(
            name="hq_covering_raise_2400_uncalled_excess_hand200_preflop",
            source="HQ PR #9 closure regression (covering bettor raises to 2,400 with 400 uncalled excess)",
            stacks=(2000, 6000, 4000, 0, 0, 0),
            button=1,
            blinds=(200, 400),
            hand_number=200,
            hero=0,
            shover=1,
            folder=2,
            raise_to=2400,
            earlier_out={3: (60, 2000), 4: (120, 2000), 5: (180, 2000)},
            distributions=[
                OddsSpec(
                    name="covering_excess_42_0_58",
                    p_win=0.42,
                    p_tie=0.00,
                    p_lose=0.58,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="Uncalled 400 returned to seat 1; identical settlement and decisions to raise-to-2,000.",
                ),
                OddsSpec(
                    name="covering_excess_0_84_16",
                    p_win=0.00,
                    p_tie=0.84,
                    p_lose=0.16,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="Same 42% chip equity with 400 uncalled excess returned; point utility calls.",
                ),
            ],
        ),
        _run_blind_only_heads_up_fixture(
            name="hq_blind_only_hu_350_hand200_preflop",
            source="HQ PR #9 blind-only closure regression (350 vs 11,650, SB calls last 150)",
            stacks=(350, 11650, 0, 0, 0, 0),
            button=0,
            blinds=(200, 400),
            hand_number=200,
            hero=0,
            earlier_out={2: (180, 2000), 3: (120, 2000), 4: (60, 2000), 5: (30, 2000)},
            distributions=[
                OddsSpec(
                    name="hu_350_50_0_50",
                    p_win=0.50,
                    p_tie=0.00,
                    p_lose=0.50,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="2-survivor linear ICM: L and C agree on calling 150 to win 700 pot.",
                ),
                OddsSpec(
                    name="hu_350_20_0_80",
                    p_win=0.20,
                    p_tie=0.00,
                    p_lose=0.80,
                    expected_point_action="fold",
                    expected_chip_action="fold",
                    notes="2-survivor linear ICM: L and C agree on folding below 150/700 chip threshold.",
                ),
            ],
        ),
        _run_blind_only_heads_up_fixture(
            name="hq_blind_only_hu_400_hand200_preflop",
            source="HQ PR #9 blind-only closure regression (400 vs 11,600, SB calls last 200)",
            stacks=(400, 11600, 0, 0, 0, 0),
            button=0,
            blinds=(200, 400),
            hand_number=200,
            hero=0,
            earlier_out={2: (180, 2000), 3: (120, 2000), 4: (60, 2000), 5: (30, 2000)},
            distributions=[
                OddsSpec(
                    name="hu_400_50_0_50",
                    p_win=0.50,
                    p_tie=0.00,
                    p_lose=0.50,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="2-survivor linear ICM: L and C agree on calling 200 to win 800 pot.",
                ),
                OddsSpec(
                    name="hu_400_20_0_80",
                    p_win=0.20,
                    p_tie=0.00,
                    p_lose=0.80,
                    expected_point_action="fold",
                    expected_chip_action="fold",
                    notes="2-survivor linear ICM: L and C agree on folding below 200/800 chip threshold.",
                ),
            ],
        ),
        _run_pr7_river_fixture(
            name="pr7_hand200_balanced_river",
            hero_stack=4000,
            button=0,
            hand_number=200,
            branch_seeds={"fold": 0, "win": 0, "lose": 1, "tie": 115},
            distributions=[
                OddsSpec(
                    name="pr7_primary_48_2_50",
                    p_win=0.48,
                    p_tie=0.02,
                    p_lose=0.50,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="PR #7 primary balanced case: +516 chips, -0.703 points.",
                ),
                OddsSpec(
                    name="pr7_sensitivity_51_2_47",
                    p_win=0.51,
                    p_tie=0.02,
                    p_lose=0.47,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="PR #7 close balanced case (HQ check: -0.0880 points).",
                ),
                OddsSpec(
                    name="hq_boundary_52_2_46",
                    p_win=0.52,
                    p_tie=0.02,
                    p_lose=0.46,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="HQ boundary check above 51.4294% break-even (+0.1170 points).",
                ),
                OddsSpec(
                    name="hq_exact_tie_indifference",
                    p_win=balanced_breakeven_p_win,
                    p_tie=0.02,
                    p_lose=1.0 - balanced_breakeven_p_win - 0.02,
                    expected_point_action="either",
                    expected_chip_action="call",
                    notes="Exact point indifference at 2% ties (p_win = 51.4294%); either action has zero regret.",
                ),
            ],
        ),
        _run_pr7_river_fixture(
            name="pr7_hand200_short_third_river",
            hero_stack=5600,
            button=0,
            hand_number=200,
            branch_seeds={"fold": 0, "win": 0, "lose": 1, "tie": 115},
            distributions=[
                OddsSpec(
                    name="pr7_short_third_48_2_50",
                    p_win=0.48,
                    p_tie=0.02,
                    p_lose=0.50,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="PR #7 short-third-player case: +484 chips, -3.840 points.",
                ),
                OddsSpec(
                    name="short_third_equal_eq_50_0_50",
                    p_win=0.50,
                    p_tie=0.00,
                    p_lose=0.50,
                    expected_point_action="fold",
                    expected_chip_action="call",
                    notes="Short-third 50% chip equity without ties: strong fold (-3.685 points).",
                ),
                OddsSpec(
                    name="short_third_equal_eq_0_100_0",
                    p_win=0.00,
                    p_tie=1.00,
                    p_lose=0.00,
                    expected_point_action="call",
                    expected_chip_action="call",
                    notes="Short-third same 50% chip equity via guaranteed tie: calls (+0.836 points).",
                ),
            ],
        ),
    ]

    negative_controls = _run_negative_controls()

    return {
        "schema_version": 1,
        "scope": "development-only E1 reference fixtures (no production strategy)",
        "command": COMMAND,
        "kit_commit_sha": _kit_commit_sha(),
        "starter_bot_path": str(STARTER_BOT_PATH.relative_to(ROOT)),
        "starter_bot_sha256": _starter_sha256(),
        "runtime": {
            "python": sys.version.split()[0],
            "allin": importlib.metadata.version("allin"),
            "pokerkit": importlib.metadata.version("pokerkit"),
        },
        "positive_fixtures": positive_fixtures,
        "negative_controls": negative_controls,
    }


def render_summary_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Development-Only E1 Reference Fixtures",
        "",
        "Offline oracle fixtures for E1 (cap-hand closing all-in calls) executed through the official kit hand engine (`allin.hand.play_hand`) and scorer (`allin.scoring.place_points`).",
        "",
        "## Provenance",
        "",
        f"- **Command:** `{payload['command']}`",
        f"- **Pinned kit commit SHA:** `{payload['kit_commit_sha']}`",
        f"- **Starter bot SHA-256 (`{payload['starter_bot_path']}`):** `{payload['starter_bot_sha256']}`",
        f"- **Runtime:** Python `{payload['runtime']['python']}`, `allin` `{payload['runtime']['allin']}`, `pokerkit` `{payload['runtime']['pokerkit']}`",
        "",
        "## Eligible E1 Positive Fixtures (Hand 200)",
        "",
    ]

    for fixture in payload["positive_fixtures"]:
        lines.append(f"### `{fixture['name']}`")
        lines.append("")
        lines.append(
            f"- Source: {fixture['source']} | Street: `{fixture['decision_state']['street']}` | "
            f"Stacks: `{fixture['starting_stacks'][:3]}` | Blinds: `{fixture['blinds']}` | "
            f"Eligible: `{fixture['eligible']}`"
        )
        lines.append("")
        lines.append("| Branch | Seed | Final stacks (seats 0-2) | Hero official points |")
        lines.append("| --- | ---: | --- | ---: |")
        for branch_name in ("fold", "win", "tie", "lose"):
            b = fixture["branches"][branch_name]
            lines.append(
                f"| {branch_name} | {b['seed']} | `{b['final_stacks'][:3]}` | {b['hero_points']:.6f} |"
            )
        lines.append("")
        lines.append(
            "| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |"
        )
        lines.append("| --- | --- | ---: | ---: | ---: | --- | --- | --- |")
        for dist in fixture["distributions"]:
            lines.append(
                f"| `{dist['name']}` | {dist['p_win']:.4f} / {dist['p_tie']:.4f} / {dist['p_lose']:.4f} | "
                f"{dist['chip_equity']:.4f} | {dist['point_edge']:+.6f} | {dist['chip_edge']:+.1f} | "
                f"**{dist['point_action_L']}** | {dist['chip_action_C']} | {dist['equity_only_action']} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Negative E1 Eligibility Controls",
            "",
            "| Control | Hand | Street | Seed | Hero | Eligible | Exclusion reason | Description |",
            "| --- | ---: | --- | ---: | ---: | --- | --- | --- |",
        ]
    )
    for ctrl in payload["negative_controls"]:
        lines.append(
            f"| `{ctrl['name']}` | {ctrl['hand_number']} | `{ctrl['decision_state']['street']}` | "
            f"{ctrl['seed']} | {ctrl['hero']} | `{ctrl['eligible']}` | `{ctrl['exclusion_reason']}` | "
            f"{ctrl['description']} |"
        )
    lines.append("")
    return "\n".join(lines)


def payloads_match(saved: dict[str, Any], live: dict[str, Any]) -> bool:
    """Compare saved and live fixture payloads, checking runtime provenance and dependency versions.

    Allows only the Python interpreter version string to vary across dev/target environments;
    `allin` and `pokerkit` versions and all non-runtime fields must match exactly.
    """
    saved_runtime = saved.get("runtime")
    live_runtime = live.get("runtime")
    if not isinstance(saved_runtime, dict) or not isinstance(live_runtime, dict):
        return False
    if not isinstance(saved_runtime.get("python"), str) or not saved_runtime["python"]:
        return False
    if (
        saved_runtime.get("allin") != live_runtime.get("allin")
        or saved_runtime.get("pokerkit") != live_runtime.get("pokerkit")
    ):
        return False
    saved_cmp = {k: v for k, v in saved.items() if k != "runtime"}
    live_cmp = {k: v for k, v in live.items() if k != "runtime"}
    return saved_cmp == live_cmp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory to write fixtures.json and SUMMARY.md",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify that saved fixtures.json matches live computation without writing.",
    )
    args = parser.parse_args(argv)

    payload = build_all_fixtures()
    rendered_json = json.dumps(payload, indent=2) + "\n"
    rendered_md = render_summary_markdown(payload)

    json_path = args.output_dir / "fixtures.json"
    md_path = args.output_dir / "SUMMARY.md"

    if args.check:
        if not json_path.is_file():
            print(f"MISSING: {json_path}", file=sys.stderr)
            return 1
        saved = json.loads(json_path.read_text(encoding="utf-8"))
        if not payloads_match(saved, payload):
            print(f"MISMATCH: {json_path} differs from live fixture computation", file=sys.stderr)
            return 1
        print(f"OK: {len(payload['positive_fixtures'])} positive fixtures and {len(payload['negative_controls'])} negative controls match {json_path}")
        return 0

    args.output_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(rendered_json, encoding="utf-8")
    md_path.write_text(rendered_md, encoding="utf-8")
    print(
        f"Wrote {len(payload['positive_fixtures'])} positive fixtures and "
        f"{len(payload['negative_controls'])} negative controls to {args.output_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
