# Opus Lowball — practice only

Adapted from `rivals/claude-opus-fallback` at `0c2cee8` for the disposable kit
release `9715278b3450ad1258edc23d8bb32fbbb4a7103c`. That kit implements
deuce-to-seven lowball: ace is high only, 7-5-4-3-2 without a flush is best,
and the strongest (lowest) five of the seven cards takes the showdown.

The quick bot uses the HQ preflop order and equity from `hq/friday-fixes`
at `22f3aef`: `python tools/odds/odds.py --lowest --ace-high --out tables.npz`.
It enumerates all 21 five-card choices on each completed board, samples
eight completions on flop and turn, and uses the released starter's action
if `decide` raises. The ZIP contains only `bot.py` and `tables.npz`.

With the project root and the disposable kit's `src` in `PYTHONPATH`, run
`python -B rivals/claude-opus-lowball/run_practice.py MODE ZIP OUTPUT` from
the project root. Modes: `startup` (static check and six isolated launches),
`verify` (PokerKit agreement, external exception count, and CPU samples),
and `strength` (200 seeded pairs in the kit's default mixed field).
