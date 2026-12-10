"""Profile what a bot actually faces: stack depth in big blinds by blind level, players left,
history length at decision time, decisions per table, and how tables end.

In-process (no sandbox, no timing), starter bot in one seat vs the default house lineup.
Field-dependent: house bots are not the event field.
"""

import collections
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from allin.house import HOUSE_BOTS  # noqa: E402
from allin.loading import load_bot_class  # noqa: E402
from allin.scoring import table_points  # noqa: E402
from allin.table import play_table  # noqa: E402

Starter = load_bot_class(Path(sys.argv[2]))
TABLES = int(sys.argv[3]) if len(sys.argv) > 3 else 300

records = []  # (blind_level, own_bb, eff_bb, players_left, history_len, street)


class Recorder(Starter):
    def act(self, state):
        own = state.stacks[state.seat] + state.bets[state.seat]
        others = [state.stacks[s] + state.bets[s] for s in range(len(state.stacks)) if s != state.seat and state.in_hand[s]]
        eff = min(own, max(others)) if others else own
        left = sum(1 for s in range(len(state.stacks)) if state.stacks[s] > 0 or state.in_hand[s])
        records.append((state.blind_level, own / state.big_blind, eff / state.big_blind, left, len(state.history), state.street))
        return super().act(state)


rng = random.Random(7)
ends, hands, decisions_per_table, survivors_at_cap = [], [], [], []
for t in range(TABLES):
    lineup = ["tag", "tag", "caller", "caller", "random"]
    bots = [Recorder()] + [HOUSE_BOTS[name](rng.getrandbits(32)) for name in lineup]
    order = list(range(6))
    rng.shuffle(order)
    seated = [bots[i] for i in order]
    before = len(records)
    result = play_table(seated, rng.getrandbits(64))
    decisions_per_table.append(len(records) - before)
    hands.append(len(result.hands))
    alive = sum(out is None for out in result.out_on)
    ends.append("cap" if alive > 1 else "winner")
    if alive > 1:
        survivors_at_cap.append(alive)

print(f"{TABLES} tables, starter + tag,tag,caller,caller,random (in-process)")
print(f"ended at hand cap: {ends.count('cap')}/{TABLES}; survivors at cap: {collections.Counter(survivors_at_cap)}")
print(f"hands per table: median {statistics.median(hands)}, min {min(hands)}")
print(f"starter decisions per table: median {statistics.median(decisions_per_table)}, max {max(decisions_per_table)}")

print("\nstarter's own stack (BB) and effective stack (BB) at its decisions, by blind level:")
by_level = collections.defaultdict(list)
for lvl, own, eff, left, hist, street in records:
    by_level[lvl].append((own, eff, left))
for lvl in sorted(by_level):
    rows = by_level[lvl]
    effs = sorted(r[1] for r in rows)
    q = lambda p: effs[int(p * (len(effs) - 1))]  # noqa: E731
    share_le15 = sum(e <= 15 for e in effs) / len(effs)
    lefts = statistics.mean(r[2] for r in rows)
    print(f"  level {lvl}: n={len(rows):>6}  eff BB p10 {q(.1):6.1f} p50 {q(.5):6.1f} p90 {q(.9):6.1f}  "
          f"share eff<=15BB {share_le15:5.1%}  mean players left {lefts:.2f}")

all_eff = [r[2] for r in records]
print(f"\nall decisions: n={len(records)}; share with effective stack <=15BB: {sum(e <= 15 for e in all_eff)/len(all_eff):.1%}; <=25BB: {sum(e <= 25 for e in all_eff)/len(all_eff):.1%}")
hist = sorted(r[4] for r in records)
print(f"history length at decision: p50 {hist[len(hist)//2]}, p99 {hist[int(.99*(len(hist)-1))]}, max {hist[-1]}")
print("street mix:", dict(collections.Counter(r[5] for r in records)))
