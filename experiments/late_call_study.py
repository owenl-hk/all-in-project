"""Offline fixed-outcome call/fold experiment. Run with the pinned kit installed."""
from __future__ import annotations

import argparse
import csv
import math
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from itertools import groupby
from pathlib import Path

from allin.hand import play_hand
from allin.house import TightAggressive
from allin.loading import load_bot_class
from allin.scoring import place_points
from allin.table import _next_seat_with_chips

KIT = Path(__file__).resolve().parents[1] / "vendor" / "all-in-kit"
Starter = load_bot_class(KIT / "examples" / "starter_bot.py")
# case, hero and shover's equal starting stack, current button, third seat policy
CASES = (("A", 4000, 0, Starter), ("B", 5600, 0, Starter),
         ("A-position", 4000, 1, Starter), ("A-policy", 4000, 0, TightAggressive))
HORIZONS = (0, 1, 5, 20)
N = 768
FIRST_SEED = 20261211000

def branch_scores(hero_stack, button, third_policy, decks, branch):
    # Each player put 400 in preflop. Villain shoves the river, third folds.
    third = 12000 - 2 * hero_stack - 400
    pot = 2 * hero_stack + 400
    post = {"fold": (hero_stack-400, hero_stack+800, third),
            "win": (pot, 0, third),
            "tie": (pot//2, pot//2, third)}
    stacks = (*post[branch], 0, 0, 0)
    out = [None, 180 if branch == "win" else None, None, 100, 99, 98]
    start_out = [None, hero_stack if branch == "win" else None, None, 400, 400, 400]
    bots = [TightAggressive(), TightAggressive(), third_policy(), None, None, None]
    result = []
    for k in range(21):
        if k in HORIZONS:
            result.append(place_points(out, start_out, stacks)[0])
        if k == 20:
            break
        if sum(s > 0 for s in stacks) == 1 or stacks[0] == 0:
            # Once our place is assigned, later hands cannot change it.
            value = place_points(out, start_out, stacks)[0]
            result.extend([value] * (len(HORIZONS) - len(result)))
            break
        button = _next_seat_with_chips(button, stacks)
        record = play_hand(bots, stacks, button, (200, 400), decks[k], 181+k, 8)
        assert not record.problems and sum(record.final_stacks) == 12000
        for seat, (before, after) in enumerate(zip(stacks, record.final_stacks)):
            if before > 0 and after == 0:
                out[seat], start_out[seat] = 181+k, before
        stacks = record.final_stacks
    return result

def run_seed(job):
    seed, close = job
    p_win = .51 if close else .48
    rng = random.Random(seed)
    decks = [rng.getrandbits(64) for _ in range(20)]
    rows = []
    for name, x, button, third in CASES:
        if close and name == "B":
            continue
        f, w, t = [branch_scores(x,button,third,decks,arm) for arm in ("fold","win","tie")]
        for k, fv, wv, tv in zip(HORIZONS, f, w, t):
            cv = p_win*wv + .02*tv + (1-p_win-.02)*15
            rows.append((name,k,seed,fv,wv,tv,cv,cv-fv))
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--csv",type=Path)
    parser.add_argument("--close", action="store_true", help="Fresh seeds and 51 percent win for the balanced-stack sensitivity test.")
    args = parser.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        start = FIRST_SEED + (10000 if args.close else 0)
        jobs = ((seed, args.close) for seed in range(start, start + N))
        rows = [r for batch in pool.map(run_seed, jobs, chunksize=4) for r in batch]
    if args.csv:
        with args.csv.open("w",newline="") as output:
            writer=csv.writer(output)
            writer.writerow(("case","h","seed","fold","win","tie","call","difference"))
            writer.writerows(rows)
    for key, group in groupby(sorted(rows), key=lambda r:r[:2]):
        ds=[r[-1] for r in group]
        mean=statistics.mean(ds)
        half=1.9631*statistics.stdev(ds)/math.sqrt(len(ds))
        print(*key, f"{mean:+.4f} [{mean-half:+.4f}, {mean+half:+.4f}]")

if __name__ == "__main__":
    main()
