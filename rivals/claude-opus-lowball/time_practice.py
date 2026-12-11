"""Interleave exact ZIPs and the released starter on fixed seating streams."""

from collections import Counter, defaultdict
from contextlib import ExitStack
import ctypes
import gzip
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import sys
from time import clock_gettime_ns
from zipfile import ZipFile

from allin.bot import Bot
from allin.loading import load_bot_class
from allin.local import HOUSE_BOTS, load_bot
from allin.protocol import state_to_json
from allin.runner import EVENT_LIMITS
from allin.table import play_table
from experiments import benchmark

from run_practice import PracticeLauncher, STARTER, provenance


def collect(bot, output):
    streams = defaultdict(list)
    cls = load_bot_class(bot)
    starter = load_bot(STARTER)

    class Probe(Bot):
        def __init__(self, seed):
            self.seed = seed
            self.bot = cls()

        def act(self, state):
            key = f"{self.seed}/{state.seat}"
            streams[key].append(state_to_json(state))
            return self.bot.act(state)

    for i in range(36):
        seed = 2026121200 + i
        if i % 3 == 0:
            bots = [Probe(seed), *[starter(seed) for _ in range(5)]]
        elif i % 3 == 1:
            bots = [Probe(seed) for _ in range(6)]
        else:
            bots = [Probe(seed), *[HOUSE_BOTS[s](i) for s in ("tag", "tag", "caller", "caller", "random")]]
        result = play_table(bots, seed)
        assert not any(h.problems for h in result.hands), seed
    with gzip.open(output / "states.jsonl.gz", "wt") as file:
        for key, states in streams.items():
            for state in states:
                print(json.dumps([key, state], separators=(",", ":")), file=file)
    return streams


def launch(launcher, path, children):
    process = launcher.launch(path, EVENT_LIMITS)
    children.callback(process.kill)
    clock = ctypes.c_int()
    result = ctypes.CDLL(None).clock_getcpuclockid(process._popen.pid, ctypes.byref(clock))
    if result:
        raise OSError(result, os.strerror(result))
    process.send({"type": "start", "seed": 1})
    assert process.receive(5_000_000) == {"type": "ready"}, path
    return process, clock.value


def measure(output, archives, corpus=None):
    output.mkdir(parents=True)
    paths = {"starter": STARTER}
    for name, archive in archives.items():
        folder = output / name
        folder.mkdir()
        with ZipFile(archive) as zipped:
            zipped.extractall(folder)
        paths[name] = folder / "bot.py"
    if corpus is None:
        streams = collect(paths[next(iter(archives))], output)
        corpus = output / "states.jsonl.gz"
    else:
        streams = defaultdict(list)
        with gzip.open(corpus, "rt") as file:
            for key, state in map(json.loads, file):
                streams[key].append(state)
    count = sum(map(len, streams.values()))
    manifest = {**provenance(), "passes": 3, "views_per_pass": count,
                "affinity": sorted(os.sched_getaffinity(0)), "corpus": benchmark.file_identity(corpus),
                "archives": {n: sha256(a.read_bytes()).hexdigest() for n, a in archives.items()}}
    benchmark.write_json(output / "manifest.json", manifest)
    totals = {name: Counter() for name in paths}
    pooled = {name: [] for name in paths}
    postflop = {name: [] for name in paths}
    differences = Counter()
    names = tuple(paths)
    launcher = PracticeLauncher()
    with gzip.open(output / "cpu.jsonl.gz", "wt") as file:
        for repeat in range(3):
            for key, states in streams.items():
                with ExitStack() as children:
                    processes = {name: launch(launcher, path, children) for name, path in paths.items()}
                    for i, state in enumerate(states, 1):
                        offset = (repeat + i) % len(names)
                        actions = {}
                        for name in names[offset:] + names[:offset]:
                            process, clock = processes[name]
                            before = clock_gettime_ns(clock)
                            process.send({"type": "act", "id": i, "state": state})
                            reply = process.receive(5_000_000)
                            ns = clock_gettime_ns(clock) - before
                            assert isinstance(reply, dict) and reply.get("id") == i, reply
                            assert reply.get("kind") in ("fold", "check", "call", "raise"), reply
                            actions[name] = reply["kind"], reply["amount"]
                            totals[name]["decisions"] += 1
                            pooled[name].append(ns)
                            if state["street"] != "preflop":
                                postflop[name].append(ns)
                                totals[name]["postflop"] += 1
                                totals[name]["over_1ms"] += ns > 1_000_000
                            print(json.dumps([repeat, key, i, state["street"], name, ns, reply],
                                             separators=(",", ":")), file=file)
                        first = next(iter(archives))
                        for name in archives:
                            differences[name] += actions[name] != actions[first]
            print(f"Pass {repeat + 1}: {count} requests per bot", flush=True)
    def p99(values):
        return sorted(values)[math.ceil(len(values) * 0.99) - 1] / 1000
    summary = {name: dict(c, share=c["over_1ms"] / c["postflop"], pooled_p99_us=p99(pooled[name]),
                          postflop_p99_us=p99(postflop[name])) for name, c in totals.items()}
    report = {"cpu": summary, "different_actions_from_first_archive": dict(differences)}
    benchmark.write_json(output / "summary.json", report)
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    out, corpus, *args = sys.argv[1:]
    archives = {name: Path(path) for name, path in (arg.split("=", 1) for arg in args)}
    measure(Path(out), archives, None if corpus == "-" else Path(corpus))
