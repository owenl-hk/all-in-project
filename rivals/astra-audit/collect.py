"""Collect ordered decision states from seeded, in-process Astra games."""

import argparse
from collections import Counter
import gzip
import json

from allin.bot import Bot
from allin.house import HOUSE_BOTS
from allin.loading import load_bot_class
from allin.protocol import state_to_json
from allin.table import play_table

from timing import CANDIDATE


def collect(path, candidate=CANDIDATE, first_seed=20261501, tables=24):
    bot_class = load_bot_class(candidate)
    counts = Counter()

    class Recorder(Bot):
        def __init__(self, seed, family):
            self.bot = bot_class()
            self.seed = seed
            self.family = family

        def act(self, state):
            action = self.bot.act(state)
            raw.write(json.dumps([self.family, self.seed, state_to_json(state)],
                                 separators=(",", ":")) + "\n")
            counts[self.family] += 1
            counts[state.street] += 1
            return action

    with gzip.open(path, "xt", encoding="utf-8") as raw:
        for index in range(tables):
            seed = first_seed + index
            if index % 2 == 0:
                bots = [Recorder(seed, "self-play") for _ in range(6)]
            else:
                bots = [Recorder(seed, "field-a"), *(
                    HOUSE_BOTS[name](seed + seat)
                    for seat, name in enumerate(("tag", "tag", "caller", "caller", "random"), 1)
                )]
            table = play_table(bots, seed)
            if any(hand.problems for hand in table.hands):
                raise ValueError(f"collection table {seed} reported a kit problem")
    if counts.total() // 2 < 10_000:
        raise ValueError(f"too few collected decisions: {counts}")
    print(json.dumps(counts, sort_keys=True))
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("--candidate", type=type(CANDIDATE), default=CANDIDATE)
    parser.add_argument("--first-seed", type=int, default=20261501)
    parser.add_argument("--tables", type=int, default=24)
    args = parser.parse_args()
    collect(args.output, args.candidate, args.first_seed, args.tables)
