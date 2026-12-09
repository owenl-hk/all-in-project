# Behavioral follow-up results

Control: exact entry bundle at `72d70a15618289d1d6bcc85080b2ff07f22d187a`.
Candidate: entry bundle at `50979b907315693e3fdd2d98e977d9542b1ae435`.
See [the frozen protocol](../../validation/behavior-protocol.md); both modes
use the same 48 table pairs, not 96 independent pairs.

## Fixture correctness

All seven new tests in the challenger suite passed against the pinned kit.
The heads-up caller can win 1,200 chips for a 200-chip call, not 2,600;
the corrected 16.67% price crosses the 16% cutoff and folds. The multiway
showdown pays the challenger 2,250, including a dead blind and both
previously collected layers, and pays 1,600 to a deeper player from the
new side pot. The calculation uses committed chips, not hypothetical
future calls. An inconsistent covered-call view folds without substituting
the raw pot. The collected-pot invariant is specific to a live actor in
the pinned, no-ante game.

On `9c Th Js Qd Kc`, `As 2d` calls. A hand that plays the same board
folds, as do the two improved-but-beatable straight fixtures (a higher
straight or a flush can win). With the challenger and limper at 9 BB,
the big blind raises to 800, not 3,600; both hero-limited and
opponent-limited 8-BB cases raise to 3,200.

## Measured table strength and runner health

| Mode | Control points | Candidate points | Paired delta (95% interval) | Runner timeouts, control / candidate |
| --- | ---: | ---: | ---: | ---: |
| [Seeded replay](seeded-replay/summary.json) | 25.8332 | 25.8726 | +0.0395 (−0.0117, +0.1301) | 0 / 0 |
| [Official local](official-local/summary.json) | 25.1345 | 26.0470 | +0.9124 (−0.1973, +2.3502) | 26 / 35 |

**Inconclusive by the frozen rule.** Seeded replay had no runner faults in
either challenger, but its confidence interval includes zero. Official-local
scores include timeout fallbacks and are not clean strength evidence.
There were no other challenger runner errors, adjustments, invalid actions,
or deaths in either mode.

The same-state audit matched all 96 seeded-replay action fingerprints. There
were 29 disagreements on 8,188 control states and 29 on 8,225 candidate
states, all preflop. These are counts on each source arm, not 58 unique
states. There were no internal strategy faults or starter fallbacks in the
audit. The two postflop fixes are evidenced by fixtures, not by action
changes on this sample.

Official-local runner wall p95/p99/max (µs): control 318/540/5,031,
candidate 303/528/18,399. Seeded-replay wall p95/p99/max (µs): control
347/4,175/21,543, candidate 331/681/29,457. These are runner wall
measurements, not bot-only CPU time.

## Raw evidence and replay

- Each mode's `manifest.json` records the kit pin, source SHA, bundle hashes
  and budget. Its `tables.jsonl.gz` keeps the original per-table runner fault
  and timing records.
- [pairs.json](pairs.json) contains every paired score and signed delta, plus
  runner timing summaries. [audit.json](audit.json) contains the same-state
  counts, internal health, and fingerprints. `disagreements.jsonl.gz`
  records the full state and both actions for every differing audit row.
- After running the protocol commands, derive the raw pairs and audit with:

```sh
uv run --no-sync python -B -m challenger.validation.behavior_audit \
  --official-local "$HOME/challenger-behavior-official-local" \
  --seeded-replay "$HOME/challenger-behavior-seeded-replay" \
  --baseline ../all-in-challenger-control-72d70a1/challenger/entry/bot.py \
  --candidate challenger/entry/bot.py --output "$HOME/challenger-behavior-audit"
```
