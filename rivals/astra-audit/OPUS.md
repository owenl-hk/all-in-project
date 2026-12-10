# Opus Linux timing audit (HQ step 1)

Opus is the unmodified `rivals/claude-opus/bot.py` from
`b9e6bed633c5c7ecf009fa46d9e0e24af03bd54f`, archived read-only outside
the checkout. Its SHA-256 is
`a85543e269f6053b909b19314217e1a4e95cfe78987fc311d823b8a5b0b9a68f`.
Controls are Astra and the pinned-kit starter. The kit pin is
`5b2b58fe4558e87c3bc6c4835041a9321900a8db`. This is not a server
measurement or approval to enter a bot.

## Method

- Three passes on each corpus, with three fresh children per pass. All
  three children receive the same state before advancing to the next
  state; the first child rotates both per state and per pass. Requests
  are synchronous, not concurrent.
- As in Job 1, decision CPU is the Linux process clock difference before
  send and after reply. Startup CPU is the process clock reading at its
  first reply, `ready`, including import, warmup and construction.
  Decision gate: pooled p99 ≤500 µs and no state above 1 ms in two or
  more passes. Startup gate: every startup at or below 1 s CPU.
- The original corpus is the same 28,507-state Job 1 blob. The own-game
  corpus spans seeds 20261601–20261632, alternating six Opus bots and one
  Opus against the five Field A house bots. Only Opus decisions were
  collected. Replay preserves corpus order in each child (as in the
  Astra audit); this is not a table-by-table restart or an exception audit.
  Opus can reduce its rollout width based on its own internal CPU reading.
- Raw observations, startup readings, corpus, and load snapshots are in
  `evidence/opus-step1/`. Requests above 1 ms are counted over all three
  passes; states above 1 ms in at least two passes are counted once each.

## Results

Initial load averages were 0.22 / 0.32 / 0.36 on an eight-CPU affinity;
the one-second `vmstat` sample showed 100% idle before the job. The
own-game run began at 0.86 / 0.51 / 0.42 after the first run and corpus
collection. The 13,948 own-game states include 12,162 from self-play and
1,786 from Field A (12,958 preflop and 990 postflop).

**Opus failed both decision gates and all six starts.** The starter and
Astra passed all six starts. The local harness waited for `ready` to
obtain these measurements; this was not a CPU-limit enforcement test.

| Corpus | Bot | Pooled p99 (µs) | >1 ms | Repeated states | Decision gate | Startup CPU by pass (ms) |
|---|---|---:|---:|---:|---|---|
| Job 1 | Opus | 716.988 | 308 | 4 | Fail | 1191.390 / 1201.151 / 1169.249 |
| Job 1 | Astra | 337.464 | 115 | 1 | Fail | 116.128 / 81.088 / 102.458 |
| Job 1 | Starter | 237.693 | 112 | 2 | Fail | 54.861 / 55.644 / 66.545 |
| Own games | Opus | 603.955 | 45 | 0 | Fail | 1183.985 / 1158.979 / 1156.586 |
| Own games | Astra | 274.079 | 24 | 0 | Pass | 65.894 / 68.492 / 65.922 |
| Own games | Starter | 188.492 | 22 | 0 | Pass | 51.520 / 52.684 / 51.751 |

| Corpus | Bot | Street | p50 (µs) | p99 (µs) | Max (µs) | >1 ms | Repeated states |
|---|---|---|---:|---:|---:|---:|---:|
| Job 1 | Opus | Preflop | 142.214 | 267.382 | 28841.020 | 88 | 0 |
| Job 1 | Opus | Postflop | 452.032 | 867.218 | 29902.175 | 220 | 4 |
| Job 1 | Astra | Preflop | 118.310 | 216.977 | 10817.836 | 46 | 0 |
| Job 1 | Astra | Postflop | 222.110 | 393.645 | 11207.612 | 69 | 1 |
| Job 1 | Starter | Preflop | 99.358 | 195.472 | 10912.742 | 59 | 1 |
| Job 1 | Starter | Postflop | 143.613 | 273.005 | 10514.401 | 53 | 1 |
| Own games | Opus | Preflop | 123.085 | 259.312 | 12758.768 | 31 | 0 |
| Own games | Opus | Postflop | 415.380 | 847.914 | 6909.400 | 14 | 0 |
| Own games | Astra | Preflop | 110.775 | 191.799 | 10271.084 | 22 | 0 |
| Own games | Astra | Postflop | 232.148 | 361.460 | 1592.437 | 2 | 0 |
| Own games | Starter | Preflop | 91.150 | 164.952 | 9281.957 | 22 | 0 |
| Own games | Starter | Postflop | 138.395 | 234.424 | 978.666 | 0 | 0 |

Both controls also had repeated slow states on Job 1 in this run. None
of those state IDs overlapped across the three bots. That does not
establish the cause of the slow observations; Opus failed on pooled p99
even without considering the repeated-state criterion. The manifests
record an uncommitted audit harness at run time, not modified bot or kit
files. Steps 2–4 were not started.

## Reproduce

From the repository root with the pinned submodule and existing project
environment (`uv sync --locked`), on an idle Linux host:

```sh
export PYTHONPATH="$PWD"
out="$HOME/repos/opus-timing-repro"
mkdir -p "$out/source"
git archive b9e6bed633c5c7ecf009fa46d9e0e24af03bd54f rivals/claude-opus/bot.py |
  tar -x -C "$out/source"
chmod a-w "$out/source/rivals/claude-opus/bot.py"
git show 9d5f0be:challenger/evidence/follow-up/challenger-decision-states.jsonl.gz > "$out/original.jsonl.gz"
{ date -u +%FT%TZ; uptime; vmstat 1 2; } > "$out/idle-host.txt"
.venv/bin/python -B rivals/astra-audit/opus_cpu.py "$out/step1" \
  --opus "$out/source/rivals/claude-opus/bot.py" --original "$out/original.jsonl.gz"
```
