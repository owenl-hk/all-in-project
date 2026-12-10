"""Diagnose hidden failures on the ordered standard replay, outside the timing run."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import traceback

from allin.loading import load_bot_class
from allin.protocol import state_from_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("bot", type=Path)
    args = parser.parse_args()
    bot = load_bot_class(args.bot)()
    original = bot.decide
    counts = Counter()
    index = 0
    raw = {}

    def watched(state):
        try:
            return original(state)
        except Exception as error:
            key = (state.street, type(error).__name__, str(error))
            if not counts[key]:
                print(json.dumps({"request": index, "state": raw, "trace": traceback.format_exc()},
                                 separators=(",", ":")))
            counts[key] += 1
            raise

    bot.decide = watched
    with gzip.open(args.corpus, "rt") as source:
        for index, row in enumerate(map(json.loads, source), 1):
            raw = row[2]
            bot.act(state_from_json(raw))
    print(json.dumps({"states": index, "exceptions": [[*key, n] for key, n in counts.items()]}))


if __name__ == "__main__":
    main()
