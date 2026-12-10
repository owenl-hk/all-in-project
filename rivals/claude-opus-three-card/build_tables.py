"""Build deterministic three-card ranking, equities and lookup arrays."""

from hashlib import sha256
from itertools import combinations, combinations_with_replacement, permutations
from math import comb
from pathlib import Path
import sys

import numpy as np

from three_card_eval import COLEX, POSITIONS, board_table, value


WIDTHS = (0.04, 0.08, 0.13, 0.2, 0.3, 0.42, 0.56, 0.75, 1.0)
ROOT = Path(__file__).resolve().parent
SEED = 58201719


def evaluator():
    with np.load(ROOT.parent / "claude-opus-fast/tables.npz", allow_pickle=False) as arrays:
        key, flushes = arrays["KEY"], arrays["F"]
        seven = np.zeros(4 * key[-1] + 3 * key[-2] + 1, np.int16)
        seven[arrays["T_indices"]] = arrays["T_values"]
    hands = np.array(list(combinations_with_replacement(range(13), 8)))
    legal = np.all(hands[:, :-4] != hands[:, 4:], axis=1)
    hands = hands[legal]
    index = COLEX[POSITIONS, hands].sum(axis=1)
    keys = key[hands]
    ranks = np.zeros(comb(20, 8), np.int16)
    ranks[index] = seven[keys.sum(axis=1, keepdims=True) - keys].max(axis=1)
    return ranks, flushes


def hold_classes(triples):
    ranks = triples // 4 * 4
    suits = triples % 4
    variants = np.array(list(permutations(range(4))))
    interchangeable = np.sort(ranks + variants[:, suits], axis=-1)
    packed = (interchangeable * np.array([2704, 52, 1])).sum(axis=-1).min(axis=0)
    _, first, labels, sizes = np.unique(packed, return_index=True, return_inverse=True, return_counts=True)
    return triples[first], labels, sizes


def equity(hero, pool, trials, rng, ranks, flushes):
    opponents = pool[~np.isin(pool, hero).any(axis=1)]
    villain = opponents[rng.integers(len(opponents), size=trials)]
    noise = rng.random((trials, 52), dtype=np.float32)
    noise[:, hero] = 2
    np.put_along_axis(noise, villain, 2, axis=1)
    board = np.argpartition(noise, kth=4, axis=1)[:, :5]
    a = value(np.column_stack((np.broadcast_to(hero, villain.shape), board)), ranks, flushes)
    b = value(np.column_stack((villain, board)), ranks, flushes)
    return (np.count_nonzero(a > b) + 0.5 * np.count_nonzero(a == b)) / trials


def build(target):
    rng = np.random.default_rng(SEED)
    ranks, flushes = evaluator()
    triples = np.array(list(combinations(range(52), 3)), dtype=np.int16)
    heroes, labels, sizes = hold_classes(triples)
    assert len(heroes) == 1755 and len(triples) == 22100
    raw = np.array([equity(hero, triples, 4096, rng, ranks, flushes) for hero in heroes])
    order = np.argsort(-raw, kind="stable")
    heroes, sizes = heroes[order], sizes[order]
    label_rank = np.empty(len(order), dtype=np.int16)
    label_rank[order] = np.arange(len(order))
    labels = label_rank[labels]
    percentiles = (np.cumsum(sizes) - sizes / 2) / len(triples)
    sorted_triples = triples[np.argsort(labels, kind="stable")]
    equities = []
    for width in WIDTHS:
        pool = sorted_triples[:round(width * len(triples))]
        row = [equity(hero, pool, 1024, rng, ranks, flushes) for hero in heroes]
        equities.append(row)
        print(f"built {width:g} range: {len(pool)} actual holdings", flush=True)
    equities = np.array(equities, dtype=np.float32)
    lookup = np.zeros((52, 52, 52), np.int16)
    lookup[tuple(triples.T)] = labels
    order = rng.permutation(len(triples))
    with target.open("xb") as file:
        np.savez_compressed(file, ranks=ranks, flushes=flushes, triple_class=lookup,
                            equities=equities, percentiles=percentiles, sizes=sizes,
                            triples=triples[order], triple_pct=percentiles[labels[order]].astype(np.float32),
                            class_representatives=heroes, random_equity=raw[np.argsort(label_rank)])
    print(f"{sha256(target.read_bytes()).hexdigest()}  {target}  ({target.stat().st_size} bytes)")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--board-ranks":
        with np.load(sys.argv[2], allow_pickle=False) as source, Path(sys.argv[3]).open("xb") as target:
            np.savez_compressed(target, ranks=board_table(source["ranks"]))
    else:
        build(Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT / "three-card.npz")
