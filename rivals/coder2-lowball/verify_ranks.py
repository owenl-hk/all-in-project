"""Compare sampled runout rankings from an extracted ZIP with PokerKit."""

from collections import Counter
import inspect
import json
from pathlib import Path
import random
import sys

from allin.loading import load_bot_class
from pokerkit import StandardLowHand


def main(bot):
    cls = load_bot_class(bot)
    m = cls.decide.__globals__
    study = m["study"]
    lines, start = inspect.getsourcelines(study)
    boundary = start + next(i for i, line in enumerate(lines) if line.strip() == "live = COPIES.copy()")
    rng = random.Random(2026121103)
    display = [rank + suit for rank in "23456789TJQKA" for suit in "cdhs"]
    hands = m["PAIRS"].tolist()
    totals = Counter()
    examples = {}

    def sampled(hole, board):
        captured = {}
        def trace(frame, event, arg):
            if frame.f_code == study.__code__:
                if event == "line" and frame.f_lineno == boundary:
                    captured.update({k: frame.f_locals[k].copy() for k in ("r", "mine", "X")})
                    sys.settrace(None)
                return trace
            return None
        sys.settrace(trace)
        try:
            study(hole, board, 8)
        finally:
            sys.settrace(None)
        return captured["r"], captured["mine"], captured["X"]

    def exact_in_coder2(cards):
        key, off = m["KEY"], m["OFF"]
        for s, n in Counter(c % 4 for c in cards).items():
            if n >= 5:
                mask = sum(1 << (c // 4) for c in cards if c % 4 == s)
                rest = sum(off[c // 4] for c in cards if c % 4 != s)
                return m["L"][mask * 255 + rest]
        return m["T"][sum(key[c // 4] for c in cards)]

    def sign(x, y):
        return int(x > y) - int(x < y)

    def show(cards):
        return "".join(display[c] for c in cards)

    verify = "--verify" in sys.argv
    for street, n in (("flop", 3), ("turn", 4), ("river", 5)):
        if street == "river" and not verify:
            continue
        for _ in range(768):
            cards = rng.sample(range(52), n + 2)
            hero, board = cards[:2], cards[2:]
            runouts, mine, theirs = sampled(hero, board)
            for j, runout in enumerate(runouts.tolist()):
                dead = set(hero + runout)
                while True:
                    i = rng.randrange(len(hands))
                    other = hands[i]
                    if not dead.intersection(other):
                        break
                observed = sign(mine[j], theirs[i, j])
                exact = sign(StandardLowHand.from_game(show(hero), show(runout)),
                             StandardLowHand.from_game(show(other), show(runout)))
                corrected = sign(exact_in_coder2(hero + runout), exact_in_coder2(other + runout))
                totals[street, "compared"] += 1
                totals[street, "mismatches"] += observed != exact
                totals[street, "fixed_by_full_flush_lookup"] += observed != exact and corrected == exact
                totals[street, "full_lookup_mismatches"] += corrected != exact
                if observed != exact:
                    examples.setdefault(street, dict(hero=show(hero), villain=show(other),
                                                    street_board=show(board), runout=show(runout),
                                                    observed=observed, exact=exact))
    for street in (("flop", "turn", "river") if verify else ("flop", "turn")):
        print(street, {k: v for (s, k), v in totals.items() if s == street})
    print("witnesses:", json.dumps(examples))
    if verify:
        to_num = display.index
        hero = [to_num(c) for c in ("7d", "8h")]
        villain = [to_num(c) for c in ("5d", "2d")]
        flop = [to_num(c) for c in ("Ah", "Kd", "3d")]
        runout = flop + [to_num(c) for c in ("Td", "Qd")]
        j_rng = m["SHUFFLES"]
        old = j_rng[(sum(hero) + sum(flop)) & 15]
        idx = (sum(hero) + sum(flop)) & 15
        j_rng[idx] = m["np"].array(runout[3:] + [c for c in range(52) if c not in runout[3:]])
        try:
            boards, mine, theirs = sampled(hero, flop)
        finally:
            j_rng[idx] = old
        assert boards[0].tolist() == runout
        observed = sign(mine[0], theirs[hands.index(sorted(villain, reverse=True)), 0])
        exact = sign(StandardLowHand.from_game(show(hero), show(runout)),
                     StandardLowHand.from_game(show(villain), show(runout)))
        print("runner-runner witness:", show(hero), show(villain), show(runout), "actual", observed, "PokerKit", exact)
        assert observed == exact == 1
        assert not examples


if __name__ == "__main__":
    main(Path(sys.argv[1]))
