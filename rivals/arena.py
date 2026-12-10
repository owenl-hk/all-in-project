"""Round-robin checks between trusted bots, in process, on the pinned kit.

usage: arena.py PLAN OUT NAME=path ...   PLAN lines: label|lineup,of,six|seed|tables
Speed isn't enforced. SLOW=0..4 loses moves at the rates in results/late-rates.json, for a server
1, 1.25, 1.5, 2 or 3 times slower than Devin's. HARSH=1 loses twice as many, all facing a bet."""
import json, sys, random, statistics, multiprocessing as mp
from collections import Counter
from pathlib import Path
from allin.loading import load_bot_class
from allin.local import Entrant, play_match
from allin.house import HOUSE_BOTS
import os
from allin.scoring import table_points
PTS = (lambda t: table_points(t.result, tuple(map(float, os.environ["PTS"].split(","))))) if os.environ.get("PTS") else (lambda t: t.points)
BOTS = dict(a.split("=", 1) for a in sys.argv[3:])
def job(a):
    label, names, seed, tables = a
    cls = {n: load_bot_class(Path(BOTS[n])) for n in names if n in BOTS}
    hidden = Counter()  # exceptions a bot catches itself, which the kit never sees
    for n, c in cls.items():
        for method in ("decide", "_decide", "_observe"):
            if hasattr(c, method):
                def wrapped(self, st, real=getattr(c, method), n=n):
                    try: return real(self, st)
                    except Exception as e: hidden[n, "hidden " + type(e).__name__ + ": " + str(e)[:60]] += 1; raise
                setattr(c, method, wrapped)
    # SLOW=index into the measured share of decisions over 1 ms at that server speed
    if "SLOW" in os.environ:
        from allin.bot import Action
        rates = json.load(open(Path(__file__).with_name("results") / "late-rates.json")); slow = int(os.environ["SLOW"]); coin = random.Random(seed)
        src = {"opus": "part-a", "work": "work", "astra": "astra"}
        for n, c in cls.items():
            p = {k: v[slow] for k, v in rates[src.get(n, "starter")].items()}
            def late(self, st, real=c.act, p=p, n=n):
                a = real(self, st); hidden[n, "turns"] += 1
                rate = p["preflop" if st.street == "preflop" else "postflop"]
                if os.environ.get("HARSH"): rate = 0 if st.to_call == 0 else min(1, 2 * rate)
                if coin.random() < rate:
                    hidden[n, "late"] += 1
                    return Action.check() if st.to_call == 0 else Action.fold()
                return a
            c.act = late
    line = [Entrant(n, (lambda _, c=cls[n]: c()) if n in BOTS else HOUSE_BOTS[n], house=True) for n in names]
    out = []
    for t in play_match(line, tables, seed).tables:
        pr = Counter((names[t.entrants[p.seat]], p.kind) for h in t.result.hands for p in h.problems)
        out.append({"label": label, "seed": seed, "names": names, "points": [PTS(t)[t.entrants.index(e)] for e in range(len(names))],
                    "hands": len(t.result.hands), "problems": [[*k, v] for k, v in pr.items()]})
    if out: out[0]["problems"] += [[*k, v] for k, v in hidden.items()]
    return out
def ci(v, n=4000):
    r = random.Random(0); m = sorted(statistics.fmean(r.choices(v, k=len(v))) for _ in range(n)); return m[int(.025*n)], m[int(.975*n)]
if __name__ == "__main__":
    jobs = []
    for l in Path(sys.argv[1]).read_text().split("\n"):
        if not l.strip(): continue
        label, names, seed, tables = l.split("|")
        jobs += [(label, names.split(","), int(seed) * 1000 + k, 25) for k in range(int(tables) // 25)]
    with mp.Pool(5) as pool, open(sys.argv[2], "w") as f:
        rows = [r for rs in pool.imap(job, jobs) for r in rs]
        for r in rows: f.write(json.dumps(r) + "\n")
    for label in dict.fromkeys(r["label"] for r in rows):
        rs = [r for r in rows if r["label"] == label]; names = rs[0]["names"]; u = list(dict.fromkeys(names))
        per = {n: [statistics.fmean(p for p, m in zip(r["points"], names) if m == n) for r in rs] for n in u}
        print(f"\n{label}: {len(rs)} tables, {','.join(names)}")
        for n in sorted(u, key=lambda n: -statistics.fmean(per[n])):
            lo, hi = ci(per[n]); print(f"  {n:10} {statistics.fmean(per[n]):6.2f}  [{lo:.2f}, {hi:.2f}]")
        from itertools import combinations
        for x, y in combinations([n for n in u if n in BOTS and n not in ("starter", "pressure")], 2):
            d = [a - o for a, o in zip(per[x], per[y])]; lo, hi = ci(d); print(f"  {x} - {y} {statistics.fmean(d):+.2f}  [{lo:+.2f}, {hi:+.2f}]")
        pr = Counter()
        for r in rs:
            for n, k, v in r["problems"]: pr[n, k] += v
        print("  problems:", dict(pr) or "none")
