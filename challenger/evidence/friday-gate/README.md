# Friday qualification: Job 1

Candidate: the unchanged `e9200ba` challenger. Comparator: the pinned kit's
unchanged starter. Each item below ran once under the
[frozen protocol](../../validation/friday-gate-protocol.md). These are local
results, not a server measurement or approval for competition entry.

| Item | Result | Measured evidence |
| --- | --- | --- |
| Strength — A, house | Pass | 400 pairs; starter 20.965, candidate 30.071; paired delta +9.106 points (95% CI +7.943 to +10.259). |
| Strength — B, starters | Pass | 400 pairs; starter 16.800, candidate 27.543; paired delta +10.743 (95% CI +9.364 to +12.097). |
| Strength — C, mixed | Pass | 400 pairs; starter 13.652, candidate 23.240; paired delta +9.588 (95% CI +8.280 to +10.867). |
| Clean play | Pass | Zero candidate errors, invalid actions, adjustments, timeouts, deaths or internal starter fallbacks across the three strength runs. All 1,200 candidate table digests matched in-process replay; 243,562 candidate decisions audited. |
| Linux harness CPU | Pass | 28,507 states × 3 passes per bot. Pooled p99: challenger 188.401 µs, starter 184.423 µs. No state exceeded 1 ms in two or more passes for either bot. Single-pass exceedance counts: challenger 22 / 8 / 2, starter 3 / 6 / 7. |
| Official-local stuck/death check | Pass | 400 pairs; candidate 0 deaths and 507 wall timeouts; starter 1 stuck death and 762 wall timeouts. Wall timeouts are not a gate; no candidate death triggered a timing hold. |

The starter death occurred at seed 20261302, table 35, hand 142, with
requests 206–215 pending. Their wall ages ranged from 1,076 to 15,258 µs.
The child process had used 88,090,573 ns of CPU at the death snapshot.
Per-request CPU deltas include any work done by the same process after
the send, not CPU attributable to just that individual request.

## Raw artifacts

- [Field A](strength-A/), [Field B](strength-B/), [Field C](strength-C/):
  each directory has the benchmark manifest and summary, original table
  records in `tables.jsonl.gz`, and per-table digest matches, kit problems
  and internal fallback states in `clean-audit.jsonl.gz`.
- [CPU](cpu/): corpus and bot hashes, pooled and per-pass timing summaries,
  and one raw record per request, with the state ID keyed to the 1-indexed
  corpus row, child CPU nanoseconds and harness reply.
- [Official local](official-local/): raw tables, manifest, summary, host
  load/affinity, and [the starter death trace](official-local/deaths.jsonl).
  This run had no concurrent qualification jobs on the host.

All planned runs and audits completed. The official-local scores are not
strength evidence because both bots timed out and the starter died.
