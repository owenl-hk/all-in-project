# Behavioral follow-up: frozen comparison

- Control: the complete unmodified `challenger/entry/` bundle from
  `72d70a15618289d1d6bcc85080b2ff07f22d187a` in a detached worktree.
- Candidate: the three fixture-backed behavior fixes, with no tuning on this run.
- Fresh seeds: **20261217**, **20261218**, **20261219**, **20261220**;
  **12 tables per seed per arm (48 pairs)** in each mode. The previously
  exposed 20261211–20261214 schedules are development only.
- Opponents: two copies of the unchanged pressure bot, one house TAG, one
  calling station and one random bot. Pair by match seed, table seed and seat
  assignment. Use the same schedule for official-local and seeded-replay;
  these are not two independent strength samples.
- Primary strength metric: candidate minus control mean table points, paired
  table bootstrap 95% interval from `experiments.benchmark`. Call it a measured
  improvement against this lineup only if the seeded-replay lower bound is
  strictly above zero and both arms have zero errors, invalid/adjusted actions,
  timeouts and deaths. Upper bound strictly below zero with clean arms means
  measured regression; otherwise inconclusive. Report official-local separately
  as a timing/fault diagnostic; don't treat faulted scores as clean strength.
  Fixture correctness does not depend on the strength outcome.
- Save raw per-pair points/deltas, table runner fault and timing records and
  same-state action disagreement counts, split by source arm and street.
  For disagreements audit both bots on every challenger decision state from
  both arms of a separate in-process replay of the same seeded schedule and
  verify its action fingerprints against the sandboxed seeded replay. Do not
  align decisions after trajectories diverge. Record internal fallbacks
  separately from runner faults.
- No replacement seeds, extra pairs, or promotion. If a run is incomplete,
  keep the partial evidence and disclose the failure.

Run from the repository root after `uv sync --locked`:

```sh
git worktree add --detach ../all-in-challenger-control-72d70a1 72d70a1
control=../all-in-challenger-control-72d70a1/challenger/entry/bot.py
pressure=challenger/validation/pressure/pressure_bot.py
for mode in official-local seeded-replay; do
  uv run --no-sync python -B -m experiments.benchmark \
    --baseline "$control" --candidate challenger/entry/bot.py \
    --against "$pressure,$pressure,tag,caller,random" \
    --seed 20261217 --seed 20261218 --seed 20261219 --seed 20261220 \
    --tables 12 --mode "$mode" --output "$HOME/challenger-behavior-$mode"
done
```
