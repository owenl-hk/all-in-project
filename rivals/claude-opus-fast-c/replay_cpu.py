"""Replay the pinned Opus own-games corpus through the audit CPU harness."""

import argparse
from hashlib import sha256
import importlib
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
CORPUS_SHA = "12e0e829b763bf2ef975ce60e32d411f159cb56e65859864326d9d04d5626660"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit", type=Path, help="directory containing opus_cpu.py from 7b82663")
    parser.add_argument("candidate", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--also", action="append", nargs=2, metavar=("NAME", "BOT"), default=[])
    args = parser.parse_args()
    audit = args.audit.resolve()
    corpus = audit / "evidence/opus-step1/opus-states.jsonl.gz"
    if sha256(corpus.read_bytes()).hexdigest() != CORPUS_SHA:
        parser.error("unexpected Opus own-games corpus")
    sys.path.insert(0, str(audit))
    measure = importlib.import_module("opus_cpu").measure
    entrants = {
        "part-a": ROOT / "rivals/claude-opus-fast/bot.py",
        "candidate": args.candidate.resolve(),
        "astra": ROOT / "rivals/chatgpt-astra/bot.py",
        "starter": ROOT / "vendor/all-in-kit/examples/starter_bot.py",
    }
    for name, path in args.also:
        if name in entrants:
            parser.error(f"duplicate entrant name: {name}")
        entrants[name] = Path(path).resolve()
    measure(args.output, corpus, 13_948, entrants)


if __name__ == "__main__":
    main()
