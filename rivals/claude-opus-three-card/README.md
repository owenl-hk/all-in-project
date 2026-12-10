# Opus Fast — full three-card practice variant (version 3)

This bundle requires the three-card practice rules. It does not replace Opus Fast
or the version 2 best-pair fallback, and the practice result is not entry approval.

- **Preflop ordering:** 22,100 actual triples are grouped into 1,755 classes
  under suit relabeling. Each class is ranked by 4,096 seeded heads-up showdowns
  against a random three-card hand. Percentiles weight the classes by their
  number of actual holdings.
- **Equities:** nine opponent range widths, 1,024 seeded showdowns per hero
  class and width. Opponent triples come from the top of the same rebuilt
  ordering, excluding blocked cards. Runouts are drawn without replacement.
- **Opponent model:** postflop, consider 36 deterministic sampled triples per
  hand, preserve per-holding weights across streets, mask blockers and weight
  preflop percentile bands and postflop action likelihoods. Use two sampled
  future boards on flop and turn, skip future cards that collide with each
  holding, and use the actual board on the river. This is a reduced heads-up
  equity model, not exhaustive multiway or joint range equity.
  Postflop uses a fixed ICM risk premium rather than recalculating it per range.
- **Evaluator:** rank lookup uses the best rank value among the eight possible
  seven-card subsets, and suit masks retain the best flush/straight flush.
  Either path can use all three hole cards in the best five. The qualification
  script compares outcomes against PokerKit's five-card combination evaluator.
  Opus Fast's old rank-key sum collides on eight cards; it is used only for the
  seven-card subsets during the build, never to index eight-card ranks.
  The runtime board table indexes those same exact values by board and hole
  rank multisets to avoid sorting all eight cards on each decision.

## Reproduction

Use the disposable kit at `5b2b58f` with the exact HQ patch documented in
[`../claude-opus-three-card-pair/README.md`](../claude-opus-three-card-pair/README.md).
From the project root, with the suite's Python 3.11 environment:

```sh
v3=rivals/claude-opus-three-card
v2=rivals/claude-opus-three-card-pair
kit="$HOME/repos/three-card-practice-kit"
out="$HOME/repos/three-card-practice-runs"
export PYTHONPATH="$kit/src:$PWD" OPENBLAS_NUM_THREADS=1
.venv/bin/python -B "$v3/build_tables.py" "$out/rebuilt-three-card.npz"
cmp "$out/rebuilt-three-card.npz" "$v3/three-card.npz"
.venv/bin/python -B "$v3/build_tables.py" --board-ranks "$out/rebuilt-three-card.npz" "$out/rebuilt-board-ranks.npz"
cmp "$out/rebuilt-board-ranks.npz" "$v3/board-ranks.npz"
.venv/bin/python -Bu "$v3/verify_practice.py" "$out/qualify-new" --bundle "$out/full-new"
```

Qualification measures six fresh startup replies and times three passes of
game states, with version 3 and the starter interleaved per state. The CPU
clock is the Linux child process CPU clock, and decision latencies include
the child harness overhead. Each engine seat and table gets a fresh replay
child so its previous-hand reads and current hand history do not mix with
another seat's. An outer wrapper records any exception inside
`decide` that would otherwise be caught by the bot.

Use distinct output directories for each paired run. Field A is
`tag,tag,caller,caller,random`; Field B is five copies of the exact practice
starter. Substitute the extracted version 2 ZIP or unchanged Devin 2 at
`e0d86c2:rivals/devin-2/bot.py` for the candidate to reproduce their controls.

```sh
.venv/bin/python -B "$v2/practice_benchmark.py" \
    --candidate "$out/full-new/bot.py" --baseline "$kit/examples/starter_bot.py" \
    --against tag,tag,caller,caller,random --seed 20261701 --seed 20261702 \
    --tables 100 --mode seeded-replay --output "$out/full-field-a-new"
.venv/bin/python -B "$v2/practice_benchmark.py" mixed "$out/mixed-new" \
    "$out/pair-bundle/bot.py" "$out/full-new/bot.py" "$out/devin2-bundle/bot.py"
```
