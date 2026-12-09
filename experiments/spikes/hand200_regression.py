"""Hand-200 regression for the equity-to-utility contract (ARCHITECTURE.md §6.5, RESEARCH.md).

Three players start hand 200 with 4,000 chips each; places 4-6 are already taken. The button
shoves, the small blind folds after posting 200, and we are the big blind with 400 posted,
facing a call of 3,600. Each outcome is played through the official hand engine
(allin.hand.play_hand, scripted actions, seeded decks) and scored by the official scorer
(allin.scoring.place_points).

Two showdown distributions both have 50% chip equity (win + tie/2):
  A: win 50%, tie 0%, lose 50%   -> must FOLD (expected points below folding)
  B: win 0%,  tie 100%, lose 0%  -> must CALL (a guaranteed split beats folding)
A contract that collapses showdown odds to one equity number cannot tell them apart.

Dev-only: needs PokerKit through the kit's simulator. Exits nonzero on any mismatch.
Usage: python -I experiments/spikes/hand200_regression.py KIT_SRC_DIR
"""

from __future__ import annotations

import sys
from pathlib import Path

US, BUTTON, SMALL_BLIND = 0, 1, 2
OUT_EARLIER = {3: 60, 4: 120, 5: 180}  # seat -> hand it was knocked out on (places 4, 5, 6)
EXPECTED = {"fold": 25.755109, "win": 35.25, "lose": 15.0, "tie": 26.898207}  # RESEARCH.md table


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -I hand200_regression.py KIT_SRC_DIR", file=sys.stderr)
        return 2
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from allin.bot import Action, Bot
    from allin.hand import play_hand
    from allin.scoring import place_points

    class Scripted(Bot):
        def __init__(self, seat_calls: bool):
            self.seat_calls = seat_calls

        def act(self, state):
            if state.seat == BUTTON:
                return Action.raise_to(state.max_raise_to)
            if state.seat == SMALL_BLIND:
                return Action.fold()
            return Action.call() if self.seat_calls else Action.fold()

    def play(calls: bool, seed: int):
        bots = [Scripted(calls)] * 6
        record = play_hand(bots, [4000, 4000, 4000, 0, 0, 0], BUTTON, (200, 400), seed, hand_number=200, blind_level=8)
        if record.problems:
            raise AssertionError(f"engine adjusted a scripted action: {record.problems}")
        final = list(record.final_stacks)
        out_on = [OUT_EARLIER.get(seat) for seat in range(6)]
        when_out = [2000 if seat in OUT_EARLIER else None for seat in range(6)]
        for seat in (US, BUTTON, SMALL_BLIND):
            if final[seat] == 0:
                out_on[seat], when_out[seat] = 200, record.starting_stacks[seat]
        return final, place_points(out_on, when_out, final)

    outcomes: dict[str, tuple[int, tuple[int, ...], float]] = {}
    final, points = play(False, 0)
    outcomes["fold"] = (0, tuple(final[:3]), points[US])
    for seed in range(500):
        final, points = play(True, seed)
        kind = {8200: "win", 0: "lose", 4100: "tie"}.get(final[US])
        if kind and kind not in outcomes:
            outcomes[kind] = (seed, tuple(final[:3]), points[US])
        if len(outcomes) == 4:
            break

    failures = []
    print("Outcome  seed  final stacks (us/button/SB)  our official points  expected")
    for kind in ("fold", "win", "lose", "tie"):
        if kind not in outcomes:
            failures.append(f"no seed in 0-499 produced a {kind}")
            continue
        seed, stacks, value = outcomes[kind]
        ok = abs(value - EXPECTED[kind]) < 1e-6
        failures += [] if ok else [f"{kind}: {value:.6f} != {EXPECTED[kind]}"]
        print(f"{kind:<8} {seed:>4}  {'/'.join(map(str, stacks)):<27}  {value:>19.6f}  {EXPECTED[kind]:>9.6f}")
    if failures:
        for failure in failures:
            print(f"FAILED {failure}", file=sys.stderr)
        return 1

    fold, win, lose, tie = (outcomes[k][2] for k in ("fold", "win", "lose", "tie"))
    print(f"\nchip threshold (no ties) 3600/8200 = {3600 / 8200:.4%}; "
          f"point threshold (F-L)/(W-L) = {(fold - lose) / (win - lose):.4%}")
    print("\nDistribution  P(win) P(tie) P(lose)  chip eq  E[points|call]  fold  W/T/L decision  equity-only decision")
    expectations = {"A": (0.5, 0.0, 0.5, "fold"), "B": (0.0, 1.0, 0.0, "call")}
    for name, (p_win, p_tie, p_lose, required) in expectations.items():
        equity = p_win + p_tie / 2
        call_value = p_win * win + p_tie * tie + p_lose * lose
        wtl = "call" if call_value > fold else "fold"
        collapsed = "call" if equity * win + (1 - equity) * lose > fold else "fold"  # two outcomes from one number
        print(f"{name:<12}  {p_win:>6.2f} {p_tie:>6.2f} {p_lose:>7.2f}  {equity:>7.2f}  {call_value:>14.6f}  "
              f"{fold:.3f}  {wtl:>14}  {collapsed:>20}")
        if wtl != required:
            failures.append(f"distribution {name}: W/T/L contract chose {wtl}, required {required}")
    if failures:
        for failure in failures:
            print(f"FAILED {failure}", file=sys.stderr)
        return 1
    print("\nPASS: W/T/L contract folds A and calls B; the equity-only contract folds both, so it fails B.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
