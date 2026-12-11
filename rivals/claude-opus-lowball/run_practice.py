"""Qualify an exact submission on the disposable lowball kit."""

from collections import Counter
from functools import partial
import json
from pathlib import Path
import random
import resource
import subprocess
import sys
from time import process_time_ns
from zipfile import ZipFile

import numpy as np
from pokerkit import StandardLowHand

import allin
from allin import local, runner
from allin.harness import warm_up_states
from allin.loading import load_bot_class
from allin.table import play_table
from experiments import benchmark, check_submission


KIT = Path(allin.__file__).resolve().parents[2]
RELEASE = "9715278b3450ad1258edc23d8bb32fbbb4a7103c"
STARTER = KIT / "examples/starter_bot.py"


class PracticeLauncher(runner.LocalLauncher):
    def launch(self, bot, limits):
        command = [sys.executable, "-I", "-B", "-c",
                   "import sys; sys.path.insert(0, sys.argv[1]); "
                   "from allin.harness import main; raise SystemExit(main(sys.argv[2:]))",
                   str(KIT / "src"), str(bot)]
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        return runner.BotProcess(process, limits)


def provenance():
    git = benchmark.git
    if KIT == benchmark.KIT.resolve() or git(KIT, "rev-parse", "HEAD") != RELEASE:
        raise ValueError("Expected the exact practice release in a disposable kit")
    if git(KIT, "status", "--porcelain"):
        raise ValueError("The practice kit must be clean")
    return {"kit_git_sha": RELEASE, "kit_path": str(KIT),
            "project_git_sha": git(benchmark.ROOT, "rev-parse", "HEAD"),
            "project_dirty": bool(git(benchmark.ROOT, "status", "--porcelain")),
            "benchmark": benchmark.file_identity(benchmark.__file__), "python": sys.version}


def strength(bot, out):
    benchmark.provenance = provenance
    launcher = PracticeLauncher()
    local.check_bot = partial(runner.check_bot, launcher=launcher)
    benchmark.play_match = partial(local.play_match, launcher=launcher)
    return benchmark.main(["--baseline", str(STARTER), "--candidate", str(bot), "--mode", "seeded-replay",
                           "--seed", "2026121101", "--seed", "2026121102", "--tables", "100",
                           "--output", str(out)])


def verify_ranks(cls):
    low_values = cls.decide.__globals__["low_values"]
    rng = random.Random(20261211)
    deals = np.array([rng.sample(range(52), 9) for _ in range(8192)])
    cards = [rank + suit for rank in "23456789TJQKA" for suit in "cdhs"]
    def reference(holding, board):
        return StandardLowHand.from_game("".join(cards[c] for c in holding), "".join(cards[c] for c in board))
    boards, a, b = deals[:, :5], deals[:, 5:7], deals[:, 7:]
    results = []
    for offset in range(0, len(deals), 64):
        block = slice(offset, offset + 64)
        k = np.arange(len(boards[block]))
        va = low_values(a[block], boards[block])[k, k]
        vb = low_values(b[block], boards[block])[k, k]
        results.extend(np.sign(va - vb).tolist())
    want = []
    for aa, bb, board in zip(a, b, boards, strict=True):
        x, y = reference(aa, board), reference(bb, board)
        want.append(int(x > y) - int(x < y))
    mismatches = sum(actual != expected for actual, expected in zip(results, want, strict=True))
    print(f"PokerKit: {mismatches} mismatches / {len(deals)} random river showdowns", flush=True)
    assert not mismatches


def observe(cls, raw):
    original_decide, original_act = cls.decide, cls.act
    errors, faults, counts = Counter(), Counter(), Counter()
    with raw.open("w") as output:
        def decide(self, state):
            counts["decisions"] += 1
            try:
                return original_decide(self, state)
            except Exception as error:
                errors[type(error).__name__] += 1
                raise

        def act(self, state):
            start = process_time_ns()
            action = original_act(self, state)
            cpu = process_time_ns() - start
            output.write(json.dumps({"street": state.street, "cpu_ns": cpu,
                                     "hand": state.hand_number, "seat": state.seat}) + "\n")
            if state.street != "preflop":
                counts["postflop"] += 1
                counts["over_1ms"] += cpu > 1_000_000
            return action

        cls.decide, cls.act = decide, act
        spare = cls()
        for state in warm_up_states():
            spare.act(state)
        print(f"Harness warm-up: {counts['decisions']} decisions, failures: {dict(errors)}", flush=True)
        counts.clear()
        starter = local.load_bot(STARTER)
        for i in range(36):
            if i % 3 == 0:
                bots = [cls()] + [starter(i) for _ in range(5)]
            elif i % 3 == 1:
                bots = [cls() for _ in range(6)]
            else:
                bots = [cls()] + [local.HOUSE_BOTS[s](i) for s in ("tag", "tag", "caller", "caller", "random")]
            result = play_table(bots, 2026121200 + i)
            for hand in result.hands:
                faults.update(p.kind for p in hand.problems)
    print(f"36 tables: {dict(counts)}, decide failures: {dict(errors)}, engine faults: {dict(faults)}", flush=True)
    assert not errors


def startup(zip_path, bot):
    check_submission.KIT_SOURCE = KIT / "src"
    sys.argv = ["check_submission", str(zip_path), "--startup"]
    try:
        check_submission.main()
    except SystemExit as stop:
        if stop.code:
            raise
    runtime = check_submission.target_command(sys.executable, "probe")
    numpy_parent = json.loads(subprocess.check_output(runtime))["numpy_parent"]
    command = check_submission.target_command(sys.executable, "startup", str(KIT / "src"), numpy_parent, str(bot))
    for i in range(6):
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert process.stdin is not None and process.stdout is not None
        process.stdin.write(b'{"type":"start","seed":1}\n')
        process.stdin.flush()
        reply = json.loads(process.stdout.readline())
        process.stdin.close()
        assert process.wait(timeout=5) == 0 and reply["type"] == "ready"
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        ms = 1000 * (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime)
        print(f"launch {i + 1}: {ms:.3f} ms child CPU, ready")


if __name__ == "__main__":
    provenance()
    mode, archive, out = sys.argv[1:]
    bundle = Path(out).resolve() / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as zipped:
        zipped.extractall(bundle)
    bot = bundle / "bot.py"
    if mode == "strength":
        raise SystemExit(strength(bot, bundle.parent / "strength"))
    if mode == "startup":
        startup(Path(archive), bot)
    elif mode in ("verify", "observe"):
        cls = load_bot_class(bot)
        if mode == "verify":
            verify_ranks(cls)
        observe(cls, bundle.parent / "cpu.jsonl")
