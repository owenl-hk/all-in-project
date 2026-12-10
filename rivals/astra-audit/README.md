# Astra audit (10 December 2026)

Target: `rivals/chatgpt-astra/bot.py` at
`d26614f2a5c7adbcf0ceea7ca09e618c6b36c7e3`, SHA-256
`782da0d66a8ec7f8585afb28d78dbd3d97be23a98571dd410533178378e87540`.
Pinned kit: `5b2b58fe4558e87c3bc6c4835041a9321900a8db`. The unmodified kit
starter was the control. This is local qualification evidence, not a server
measurement or approval for entry.

## Linux child CPU

Three passes per bot per corpus through the official harness, with a fresh
child at the start of each pass. The Job 1 method samples process CPU before
sending and after receiving the reply, including harness work. The frozen gate
uses **pooled Astra p99 ≤500 µs** and **no state over 1 ms in two or more
passes**. Street splits are descriptive, not separate gates. The count
`>1 ms` is over all three passes; repeated states are counted once each.

| Corpus | Bot | Street | p50 (µs) | p99 (µs) | Max (µs) | >1 ms | States >1 ms in ≥2 passes |
|---|---|---|---:|---:|---:|---:|---:|
| Job 1 (28,507) | Astra | Preflop | 110.171 | 325.973 | 12665.060 | 117 | 0 |
| Job 1 (28,507) | Starter | Preflop | 100.995 | 456.752 | 13218.472 | 195 | 0 |
| Job 1 (28,507) | Astra | Postflop | 200.710 | 531.646 | 13404.545 | 103 | 0 |
| Job 1 (28,507) | Starter | Postflop | 144.307 | 586.702 | 12932.632 | 148 | 0 |
| Astra games (12,894) | Astra | Preflop | 121.979 | 461.352 | 22248.184 | 82 | 0 |
| Astra games (12,894) | Starter | Preflop | 93.052 | 171.057 | 7719.718 | 3 | 0 |
| Astra games (12,894) | Astra | Postflop | 226.664 | 999.669 | 18777.242 | 142 | 0 |
| Astra games (12,894) | Starter | Postflop | 129.488 | 244.111 | 20462.827 | 2 | 0 |

- **Job 1 corpus: pass.** Pooled Astra p99 434.002 µs; starter 510.675 µs.
- **Astra games: fail.** Pooled Astra p99 710.463 µs; starter 230.418 µs.
  No state crossed 1 ms in two passes.

These are the observed readings; isolated spikes also occurred on the
starter. No cause for the tail samples is assigned. The Astra corpus includes
11,405 Astra decisions at six-Astra tables and 1,489 Astra decisions at Field A
tables, alternating by seed from 20261501 through 20261524 (8,132 preflop,
4,762 postflop). The states are replayed in collection order into one child
per pass as in Job 1; the seeded collection itself used fresh bots per table.

## Edge cases

Both edge runs recorded zero errors, invalid actions or adjustments. The
pinned run covers actual two-, three-, four-, and five-seat tables, stacks
under the big blind (including a 7-chip acting stack vs. BB 20), three live
all-ins with bets 5, 13 and 27, call-only and check-only engine states, and a
hand numbered 200 at 200/400. Astra called the 7-chip remainder in the
side-pot fixture and the final stacks were `[1973, 0, 44, 28]`. Direct
constructed no-raise probes returned call and check, respectively.

A new OS process started on a captured hand-2 flop with earlier actions in
history: its first reply was `{"id":1,"kind":"check","amount":0}`, matching
the fresh direct and continuously seated instances on that state. This
checks safe restart, not persistence of previous hands' opponent statistics.
The separate disposable ante-kit run used a 10-chip ante and starting stacks
7, 5 and 3; the short stacks posted all their chips, and Astra completed its
remaining decisions without faults.

Astra keeps per-seat tallies across hands and resets its history cursor at a
new hand. The engine view carries cumulative current-hand moves and uses
stable table seat IDs. The probes exercise legal engine inputs; they do not
assert support for oversized tables, invalid card encodings, or zero big
blinds. Full witness states, actions and engine outcomes are in
`evidence/edge-pinned.json` and `evidence/edge-ante.json`.

## Official-local Field A

Ran once after the timed CPU passes, on an otherwise idle host at launch
(one-minute load 0.78, eight CPUs in affinity). Seeds 20261301–20261304,
100 pairs per seed, 800 total tables. The death gate **passed for Astra**:

| Bot | Decisions | Wall timeouts | Deaths | Errors / invalid / adjusted |
|---|---:|---:|---:|---:|
| Astra | 52,768 | 387 | 0 | 0 / 0 / 0 |
| Starter | 90,711 | 327 | 1 | 0 / 0 / 0 |

The starter died `stuck` at seed 20261302, table 54. The trace shows ten
pending requests, sufficient to trip the pinned runner's stuck threshold;
the oldest wall age was 27,579 µs and the process CPU clock read 93,947,163
ns. The JSONL trace preserves all ten request IDs, ages and child CPU
readings. It does not establish why the local runner fell behind. No
candidate death required a hold under the Job 1 death rule; the own-game CPU
gate nonetheless failed. Scores include timing fallback actions and are not
clean strategy evidence.

The manifests record a dirty project tree because the audit harness was
uncommitted at execution. The pinned kit and both measured bot files were
unchanged; the manifests record their hashes.

## Reproduce

From the repository root, with the pinned submodule and project environment
installed (`uv sync --locked`), use a new output directory. The original
corpus is the Job 1 blob at `9d5f0be`; it is not duplicated here.

```sh
export PYTHONPATH="$PWD"
audit=rivals/astra-audit
out="$HOME/astra-audit-repro"
mkdir "$out"
git show 9d5f0be:challenger/evidence/follow-up/challenger-decision-states.jsonl.gz > "$out/original.jsonl.gz"
.venv/bin/python -B "$audit/timing.py" cpu "$out/original-cpu" --corpus "$out/original.jsonl.gz"
.venv/bin/python -B "$audit/collect.py" "$out/astra.jsonl.gz"
.venv/bin/python -B "$audit/timing.py" cpu "$out/astra-cpu" --corpus "$out/astra.jsonl.gz" --count 12894
.venv/bin/python -B "$audit/edge_cases.py" > "$out/edge-pinned.json"
PYTHONPATH="$HOME/practice-kit/src:$PWD" .venv/bin/python -B "$audit/edge_cases.py" --ante 10 > "$out/edge-ante.json"
# Run once on an otherwise idle host, after CPU and edge cases finish.
.venv/bin/python -B "$audit/timing.py" official-local "$out/official-local"
```

The ante command assumes the disposable Job 3 practice kit
`3b021c4a88986470890e7964ec89ee2bcf453f32`, not a changed vendor checkout.
Timing manifests identify both measured bot bundles and exact corpus bytes.
