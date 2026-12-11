"""Should this ZIP replace what we've uploaded? Read its code first, then:

    .venv/bin/python -B tools/friday/gate.py EVIDENCE_FOLDER name=path/to/entry.zip [name2=...]

For each ZIP it runs the upload check on the new kit, plays 3 tables through the kit's own runner, counts failures
(including ones the bot hides), and compares it with the new kit's own starter. Then it plays all the ZIPs against each other. Speed on the server is Devin's
check, on Linux.

Name the current best first. Another ZIP may replace it only after winning on 1,000 or more tables (TABLES=1000).
Every run uses new deals; set SEED to repeat one.
"""

import multiprocessing as mp
import os
import sys
import time
from collections import Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile

HQ = Path(__file__).resolve().parents[2]
TABLES = int(os.environ.get("TABLES", 400))
SEED = int(os.environ.get("SEED", time.time() % 1_000_000))


def main():
    folder = Path(sys.argv[1]).resolve()
    kit = folder / "kit"
    os.environ["PYTHONPATH"] = f"{kit / 'src'}"
    if str(kit / "src") not in sys.path[:2]:  # start again so that every process uses the new kit
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
        sys.path.insert(0, str(kit / "src"))
    zips = dict(a.split("=", 1) for a in sys.argv[2:])
    bots = {"starter": str(kit / "examples/starter_bot.py")}
    from drop import real_tables, run

    passed = {}
    for label, path in zips.items():
        path = Path(path).resolve()
        digest = sha256(path.read_bytes()).hexdigest()
        home = folder / "entries" / f"{label}-{digest[:8]}"
        if not home.exists():
            with ZipFile(path) as z:
                z.extractall(home)
        bots[label] = str(next(home.rglob("bot.py")))
        code, said = run(HQ / ".venv/bin/python", "-B", "-m", "experiments.check_submission", path, "--startup",
                         cwd=folder / "check")
        clean, table = real_tables(folder, bots[label], 3)
        passed[label] = code == 0 and clean
        print(f"{label}: upload check {'passed' if code == 0 else 'FAILED'}, real tables {'clean' if clean else 'FAILED'}, "
              f"{path.stat().st_size:,} bytes, SHA-256 {digest}")
        if not clean:
            print("   " + table.replace("\n", "\n   "))
        if code:
            print("   " + said.replace("\n", "\n   "))

    sys.argv = ["arena.py", "", "", *(f"{n}={p}" for n, p in bots.items())]  # arena reads the bots from here
    sys.path.insert(0, str(HQ / "rivals"))
    import allin
    import arena
    assert Path(allin.__file__).resolve().is_relative_to(kit.resolve()), allin.__file__

    fields = {f"{n} among starters": [n, "starter", "starter", "starter", "tag", "caller"] for n in zips}
    if len(zips) > 1:
        names = (list(zips) * 6)[: 6 - 6 % len(zips) if len(zips) < 4 else len(zips)]
        fields["all together"] = (names + ["starter"] * 6)[:6]
    print(f"Deals: SEED={SEED}")
    jobs = [(f, names, 10_000 * SEED + 1000 * i + k, 20) for i, (f, names) in enumerate(fields.items()) for k in range(TABLES // 20)]
    began = time.time()
    with mp.get_context("fork").Pool(max((os.cpu_count() or 4) - 2, 2)) as pool:
        rows = [r for rs in pool.imap_unordered(arena.job, jobs) for r in rs]
    trouble = Counter()
    for r in rows:
        for who, what, count in r["problems"]:
            trouble[who, what] += count
    best, better = next(iter(zips)), {}
    for field, names in fields.items():
        tables = [r["points"] for r in rows if r["label"] == field]
        mean = {n: [fmean(p for p, m in zip(t, names) if m == n) for t in tables] for n in dict.fromkeys(names)}
        print(f"\n{field} ({len(tables)} tables): " + ", ".join(f"{n} {fmean(v):.1f}" for n, v in mean.items()))
        pairs = list(combinations(zips, 2)) if field == "all together" else [(names[0], "starter")]
        for a, b in pairs:
            gap = [x - y for x, y in zip(mean[a], mean[b])]
            low, high = arena.ci(gap)
            print(f"   {a} minus {b}: {fmean(gap):+.1f} points a table, 95% interval {low:+.1f} to {high:+.1f}")
            if b == "starter":
                passed[a] &= low > 0
            elif a == best:
                better[b] = (high < 0, len(gap))
    print()
    failed = {who for who, _ in trouble}
    for label in zips:
        bad = {what: n for (who, what), n in trouble.items() if who == label}
        print(f"{label}: {'PASSES' if passed[label] and not bad else 'DOES NOT PASS'}. Failures: {bad or 'none'}")
    for label, (wins, played) in better.items():
        answer = "NO, it doesn't pass" if not passed[label] or label in failed else "NO" if not wins else \
            f"NOT YET: {played} tables played, so run it again with TABLES=1000" if played < 1000 else "YES"
        print(f"May {label} replace {best}? {answer}")
    print(f"({time.time() - began:.0f} s of play. Still to check: Linux speed, and Owen's yes.)")


if __name__ == "__main__":
    main()
