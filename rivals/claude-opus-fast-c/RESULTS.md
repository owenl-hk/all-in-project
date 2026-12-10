# Part C results

None of the five variants reached the **500 µs pooled p99** goal. Keep
Part A unchanged; the timings do not justify switching to any of these
variants. The profile covered 990 postflop decisions; `study` accounted
for 165 of 381 ms cumulative and `postflop` for 131 ms.

## Linux child CPU

The common replay interleaved every variant with Part A, Astra and the
starter in rotating order for three passes (41,844 decisions per bot).
These times include the child harness but not the benchmark parent. This
was an ordered replay of the earlier corpus, not live self-play. The
audit harness manifest's “triplet” label is inherited; the loop rotates
all eight entrants. The final run started after the strength jobs
finished, at 94% idle in the one-second `vmstat` sample.

| Entrant | Pooled p99 (µs) | Postflop p99 (µs) |
|---|---:|---:|
| Part A | 644.359 | 1073.345 |
| Compact rank lookup (`abb4eba`) | 673.010 | 1375.676 |
| Less work per run-out (`69aaf3e`) | 660.406 | 960.233 |
| Eight run-outs (`dc6d994`) | 651.224 | 993.920 |
| Fewer bet sizes (`b53d61d`) | 632.463 | 1285.541 |
| Four run-outs (`1d50fe7`) | 647.278 | 1190.639 |
| Astra | 351.276 | 528.480 |
| Starter | 285.505 | 442.049 |

The compact rank lookup and reduced-work variants each matched all
137,808 actions and all 200 saved Part A per-table action hashes with
the bot clock frozen; neither exposed a `decide` exception during that
check. The three strategy cuts are not action-preserving.

## Paired seeded replay, candidate minus Astra

200 pairs per field and variant; mean points/table and the benchmark
95% paired bootstrap interval. No timeouts, deaths, errors, invalid
actions or adjustments were recorded in the compared arms.

| Variant | Field A | Field B |
|---|---:|---:|
| Compact rank lookup | −3.576 [−5.825, −1.349] | +4.740 [+3.168, +6.428] |
| Less work per run-out | −3.691 [−5.888, −1.502] | +4.729 [+3.164, +6.406] |
| Eight run-outs | −3.723 [−5.906, −1.575] | +4.733 [+3.163, +6.420] |
| Fewer bet sizes | −5.537 [−7.775, −3.328] | +4.931 [+3.402, +6.602] |
| Four run-outs | −4.366 [−6.689, −2.006] | +4.933 [+3.402, +6.598] |

Relative to the less-work variant on the same Field A table schedule,
the fewer-bet-sizes variant lost 1.846 points/table [−3.569, −0.162].
Frozen-clock identity does not require equal strength results when
the live bot clock can change the calculation budget.

The compact-rank strength manifests record a dirty worktree because
the separate reduced-work variant was in preparation. The measured
candidate, Astra and candidate data hashes match the committed files
at the recorded revision. The other eight strength runs were clean.
The earlier Field C attempt is incomplete and excluded.

The profile, identity hashes, raw CPU requests, manifests, and
compressed arm-table records are in `evidence/`. The repository suite
reported `Ran 58 tests in 19.150s` and `OK`. This is local
qualification evidence, not entry approval.
