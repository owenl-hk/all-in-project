"""Build the Opus Fast archive from the original pinned bot."""

from hashlib import sha256
import importlib.util
from pathlib import Path
import sys

import numpy as np


ROOT = Path(__file__).resolve().parent
ORIGINAL = ROOT.parent / "claude-opus" / "bot.py"
ORIGINAL_SHA256 = "a85543e269f6053b909b19314217e1a4e95cfe78987fc311d823b8a5b0b9a68f"


def load_source(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def original():
    if sha256(ORIGINAL.read_bytes()).hexdigest() != ORIGINAL_SHA256:
        raise ValueError("Original Opus bot SHA-256 does not match the pinned source")
    return load_source(ORIGINAL, "original_opus")


def build(target):
    bot = original()
    indices = np.flatnonzero(bot.T).astype(np.int32)
    with target.open("xb") as output:
        np.savez_compressed(output, KEY=bot.KEY, T_indices=indices,
                            T_values=bot.T[indices], F=bot.F, equities=bot._eq)
    print(f"{sha256(target.read_bytes()).hexdigest()}  {target}  ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT / "tables.npz")
