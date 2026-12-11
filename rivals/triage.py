"""Which bots still work under the organisers' new rules? Run it on the released kit in about a minute:

    PYTHONPATH=/path/to/new/kit/src .venv/bin/python -B rivals/triage.py

For each bot it plays 60 tables and reports:
  points    average against two starters, tag, caller and random. A bot that gives up every hand can still score.
  broken    turns where the bot's own code failed, including failures it hides from the kit
  kit       errors and illegal moves that the kit reports
  cards     how often the bot changes its first move when one hole card is swapped, card by card.
            About 0% means it ignores that card.
"RUNS" only means nothing failed. A bot built for the old rule can run perfectly and still play the wrong way
round, so any bot that doesn't outscore the new kit's starter is marked "RUNS, WEAK". Speed is not checked here.
"""

import multiprocessing as mp
import os
import random
import statistics
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import allin
from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.local import Entrant, play_match

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(allin.__file__).resolve().parents[2]
BOTS = {
    "starter": KIT / "examples/starter_bot.py",
    "our-best": ROOT / "rivals/claude-exploit-v2/bot.py",
    "claude-opus": ROOT / "rivals/claude-opus-fallback/bot.py",
    "chatgpt-astra": ROOT / "rivals/chatgpt-astra/bot.py",
    "devin-2": ROOT / "rivals/devin-2/bot.py",
}
TABLES = 60


def play(job):
    label, path, seed = job
    sys.stderr = open(os.devnull, "w")  # bots report their own failures here; they are counted below
    try:
        bot, starter = load_bot_class(path), load_bot_class(BOTS["starter"])
    except Exception as error:
        return label, [], Counter({"won't load: " + repr(error)[:80]: 1}), Counter(), []
    failures, turns, first = Counter(), Counter(), []
    for method in ("decide", "_decide", "_observe"):
        if hasattr(bot, method):
            def watched(self, *args, real=getattr(bot, method)):
                try:
                    return real(self, *args)
                except Exception as error:
                    failures[f"{type(error).__name__}: {error}"[:80]] += 1
                    raise
            setattr(bot, method, watched)
    real_act = bot.act

    def act(self, state):
        turns["all"] += 1
        if state.street == "preflop" and len(first) < 60 and not any(m.seat == state.seat for m in state.history):
            first.append(state)
        return real_act(self, state)

    bot.act = act
    line = [Entrant(label, lambda _: bot(), house=True)]
    line += [Entrant(f"starter{i}", lambda _: starter(), house=True) for i in range(2)]
    line += [Entrant(n, HOUSE_BOTS[n], house=True) for n in ("tag", "caller", "random")]
    points, kit = [], Counter()
    for table in play_match(line, TABLES // 4, seed).tables:
        points.append(table.points[0])
        for hand in table.result.hands:
            for problem in hand.problems:
                if table.entrants[problem.seat] == 0:
                    kit[problem.kind] += 1
    broken = Counter(failures, turns=turns["all"])  # the card test below makes extra moves, which don't count

    # swap one hole card at a time for an unseen card, and see whether a fresh bot moves differently
    rng, deck, changed = random.Random(seed), {c for s in first for c in s.hole_cards}, []

    def move(state):
        try:
            random.seed(0)
            fresh = bot()
            if hasattr(fresh, "rng"):
                fresh.rng = random.Random(0)
            return real_act(fresh, state)
        except Exception:
            return "failed"

    for state in first:
        row, base = [], move(state)
        for i in range(len(state.hole_cards)):
            others = sorted(deck - set(state.hole_cards))
            tries = [tuple([*state.hole_cards[:i], c, *state.hole_cards[i + 1 :]]) for c in rng.sample(others, 8)]
            row.append(sum(move(replace(state, hole_cards=cards)) != base for cards in tries) / 8)
        changed.append(row)
    return label, points, broken, kit, changed


def main():
    chosen = {Path(p).parent.name: Path(p).resolve() for p in sys.argv[1:]} or BOTS
    print("Kit:", KIT)
    with mp.Pool(min(6, os.cpu_count() or 2)) as pool:
        rows = pool.map(play, [(n, p, 900 + k) for n, p in chosen.items() for k in range(4)], chunksize=1)
    average = {}
    for label in chosen:
        mine = [r for r in rows if r[0] == label]
        points = [p for r in mine for p in r[1]]
        broken, kit = sum((r[2] for r in mine), Counter()), sum((r[3] for r in mine), Counter())
        turns = broken.pop("turns", 0)
        changed = [c for r in mine for c in r[4]]
        score = f"{statistics.fmean(points):5.1f}" if points else "    -"
        cards = " ".join(f"{100 * statistics.fmean(c):3.0f}%" for c in zip(*changed)) or "-"
        failures = sum(broken.values())
        ignores = [str(i + 1) for i, c in enumerate(zip(*changed)) if statistics.fmean(c) < 0.01]
        average[label] = statistics.fmean(points) if points else 0
        weak = label != "starter" and "starter" in average and average[label] <= average["starter"]
        verdict = "BROKEN" if failures or kit or not points else f"IGNORES CARD {','.join(ignores)}" if ignores else \
            "RUNS, WEAK" if weak else "RUNS"
        print(f"{label:24} {verdict:16} points {score}  broken {failures}/{turns}  kit {sum(kit.values())}  cards {cards}")
        for what, count in broken.most_common(2):
            print(f"{'':27}{count} x {what}")
        if kit:
            print(f"{'':27}kit: {dict(kit)}")


if __name__ == "__main__":
    main()
