# Starter same-seed repeat check

Both modes ran twice in separate, serial CLI invocations with the
[same starter, opponents and seed configuration](../experiments/README.md#measured-starter-self-check).

For comparison, parse `tables.jsonl` as a list, drop only `elapsed_wall_ns`,
per-seat `decision_wall_us` / `decision_cpu_us`, and each problem's `wall_us`,
then hash UTF-8 `json.dumps(rows, sort_keys=True, separators=(",", ":"))`:

| Mode | First SHA-256 | Repeat SHA-256 |
| --- | --- | --- |
| Official local | [`30df9e92ebb0836d4505ee73afb306f941b7c0165c6ca4e8b730f5dd6ab47f5e`](starter-official-rerun/tables.jsonl) | [`3184ddaf048e1c1d20f3178cdd2ec720b66d6082bb918a93c4600bc5f504246a`](starter-official-repeat/tables.jsonl) |
| Seeded replay | [`06cf88f3c78f601add8a607b215e94ca5d001e824d0b00b59617cf593dca0ec8`](starter-seeded-replay/tables.jsonl) | [`06cf88f3c78f601add8a607b215e94ca5d001e824d0b00b59617cf593dca0ec8`](starter-seeded-replay-repeat/tables.jsonl) |

The same official-limit adopted actions and scores can coincide despite
different timeout diagnostics. All timeouts below were with seed 20261211.
`Move` is the zero-based index within the hand:

| Invocation | Arm | Table | Hand | Move | Street | Fallback | Wall µs |
| --- | --- | ---: | ---: | ---: | --- | --- | ---: |
| First | baseline | 1 | 89 | 0 | preflop | fold | 1318 |
| Repeat | candidate | 2 | 85 | 2 | flop | check | 3851 |
| Repeat | candidate | 2 | 86 | 3 | flop | check | 1075 |

No run in this repeat check recorded deaths or exceptions. All official-local
tables took 0.315–0.917 seconds; these are local elapsed times, not server CPU times.
