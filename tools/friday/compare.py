"""Is the new version better than the current one? Each takes the same seat, against the same opponents and deals.

    PYTHONPATH="$E/kit/src" .venv/bin/python -B tools/friday/compare.py current.zip new.zip [field ...]

Files may be ZIPs or bot.py paths. TABLES sets tables per field (default 1000). Deals are new every run; set SEED to
repeat one. Failures include ones the bot hides.
"""

import multiprocessing as mp
import os
import sys
import time
from collections import Counter
from pathlib import Path
from statistics import fmean
from tempfile import mkdtemp
from zipfile import ZipFile

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import allin

HQ = Path(__file__).resolve().parents[2]
KIT = Path(allin.__file__).resolve().parents[2]
TABLES, SEED = int(os.environ.get("TABLES", 1000)), int(os.environ.get("SEED", time.time() % 1_000_000))
FIELDS = {
    "careful": ["tag"] * 5,
    "callers": ["caller"] * 5,
    "starters": ["starter"] * 5,
    "random": ["random"] * 5,
    "easy mix": ["starter", "starter", "tag", "caller", "random"],
    "strong": ["opus", "astra", "devin2", "astra", "devin2"],
    "likely": ["starter", "tag", "tag", "devin2", "astra"],
}


def entry(path):
    path = Path(path).resolve()
    if path.suffix != ".zip":
        return path
    home = Path(mkdtemp(prefix="entry-"))
    with ZipFile(path) as z:
        z.extractall(home)
    return next(home.rglob("bot.py"))


def main():
    current, new, *chosen = sys.argv[1:]
    bots = {"current": entry(current), "new": entry(new), "starter": KIT / "examples/starter_bot.py",
            "opus": HQ / "rivals/claude-opus-fallback/bot.py", "astra": HQ / "rivals/chatgpt-astra/bot.py",
            "devin2": HQ / "rivals/devin-2/bot.py"}
    sys.argv = ["arena.py", "", "", *(f"{n}={p}" for n, p in bots.items())]
    sys.path.insert(0, str(HQ / "rivals"))
    import arena

    chosen = chosen or list(FIELDS)
    jobs = [((field, arm), [arm, *FIELDS[field]], 10_000 * SEED + 1000 * i + k, 20)
            for i, field in enumerate(FIELDS) if field in chosen for k in range(TABLES // 20) for arm in ("current", "new")]
    began = time.time()
    with mp.get_context("fork").Pool(max((os.cpu_count() or 4) - 2, 2)) as pool:
        results = pool.map(arena.job, jobs, chunksize=1)
    points, trouble = {}, Counter()
    for (label, *_), rows in zip(jobs, results):
        points.setdefault(label, []).extend(r["points"][0] for r in rows)
        for r in rows:
            for who, what, count in r["problems"]:
                if who in ("current", "new"):
                    trouble[who, what] += count
    print(f"Kit {KIT}\n{TABLES} tables a field, SEED={SEED}, {time.time() - began:.0f} s\n")
    print(f"{'opponents':10} {'current':>8} {'new':>6} {'change':>7}   95% interval")
    for field in chosen:
        a, b = points[field, "current"], points[field, "new"]
        gap = [y - x for x, y in zip(a, b)]
        low, high = arena.ci(gap)
        print(f"{field:10} {fmean(a):8.1f} {fmean(b):6.1f} {fmean(gap):+7.1f}   {low:+.1f} to {high:+.1f}")
    print("\nFailures:", {f"{who}, {what}": n for (who, what), n in trouble.items()} or "none")


if __name__ == "__main__":
    main()
