# Practice twist — field A

Both comparisons use the disposable kit at
`3b021c4a88986470890e7964ec89ee2bcf453f32` (HQ’s ante patch on `5b2b58f`,
archived as `practice-kit.patch`; use `git apply --unidiff-zero` only in the
disposable clone).
The opponents, in order, are `tag,tag,caller,caller,random`. Each challenger
is paired against the unmodified starter on the same 100 tables per seed
(`20261401`, `20261402`), for 200 pairs per comparison.

- `control/`: the exact `e9200ba` entry.
- `adapted/`: the exact `a70dbb6` entry.
- `results.json`: paired deltas and 95% intervals under both point schedules,
  including adapted directly against control, whole-field problems, and
  candidate fallback audit totals.
- Each `tables.jsonl.gz` retains table and hand seeds, action digests,
  timings, problems, place ranges, final stacks, and both point values.
  `points` uses the announced 50/25/12/7/4/2 schedule; `legacy_points`
  uses 40/25/15/10/6/4. Both use the kit’s tie and hand-cap ICM rules.
- Each `fallback-audit.jsonl.gz` records an externally wrapped in-process
  replay of the challenger, compared table by table to the sandboxed run.
  The standalone starter directly implements its own rules and has no
  internal starter fallback.

The repository's seeded-replay mode uses generous deadlines for strength
measurement; this is not an official-local timing qualification. The 95%
intervals are percentile bootstraps of the paired table deltas (10,000
resamples; bootstrap seed 0).

## Reproduce

From the repo root, set the practice clone and entry paths as below. Start
with an empty `$EVIDENCE_WORK`. The copied runner is byte-identical to the
script run outside the repo for this drill.

```sh
export PYTHONPATH="$HOME/practice-kit/src:$PWD"
EVIDENCE_WORK="$HOME/practice-reproduction"
EVIDENCE_DIR="$PWD/challenger/evidence/practice-twist"
mkdir -p "$EVIDENCE_WORK/entries/"{control,adapted}
git archive e9200ba challenger/entry | tar -xf - -C "$EVIDENCE_WORK/entries/control"
git archive a70dbb6 challenger/entry | tar -xf - -C "$EVIDENCE_WORK/entries/adapted"
for run in control adapted; do
  out="$EVIDENCE_WORK/$run"
  .venv/bin/python -B "$EVIDENCE_DIR/practice_strength.py" \
    --baseline "$HOME/practice-kit/examples/starter_bot.py" \
    --candidate "$EVIDENCE_WORK/entries/$run/challenger/entry/bot.py" \
    --against tag,tag,caller,caller,random --seed 20261401 --seed 20261402 \
    --tables 100 --mode seeded-replay --output "$out"
  .venv/bin/python -B -m challenger.validation.friday_clean_audit \
    "$out" "$out/fallback-audit.jsonl.gz"
  gzip -n -k "$out/tables.jsonl"
done
.venv/bin/python -B "$EVIDENCE_DIR/summarize.py" "$EVIDENCE_WORK"
```
