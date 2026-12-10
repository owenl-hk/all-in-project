# Claude Opus Fast — Part A startup qualification

This is the startup-only variant of original Opus at `b9e6bed`. It loads
the offline seven-card lookup arrays and preflop equities from
`tables.npz`, verifies the archive hash, and expands the sparse rank
table to the original dense array. It defaults OpenBLAS to one thread
before importing NumPy to avoid spending startup CPU on an unused
worker pool. No decision logic or constants changed.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `tables.npz` | 135,051 | `d6635949ecab6ab8108acc7ab6312ddcbf538872c3e7ebc1fe2761473300adc6` |
| Upload-format ZIP | 134,809 | `175839a45450db937b2304cdcb2547f855894886b233d1af4015f7ad0967e3b7` |

The ZIP contains only `bot.py` and `tables.npz` at its root. The pinned
kit is `5b2b58fe4558e87c3bc6c4835041a9321900a8db`. On Linux x86-64
with Python 3.11.18 and NumPy 2.4.6, six fresh pinned-harness launches
from the staged ZIP used **175.767 / 157.838 / 189.335 / 143.720 /
141.112 / 147.331 ms** of child CPU by the first reply. All six replied
`ready` below the 500 ms ceiling. With the data either removed or
corrupted, the harness replied `failed` and exited 1. The exact ZIP
passed `check_submission --startup`.

`verify.py compare` checks the dtype, shape and bytes of `KEY`,
reconstructed `T`, `F` and preflop equities against the original's
computed arrays. It then runs 200 paired seeded tables: 100 six-Opus
self-play and 100 against two tags, two callers and a random bot. The
clock inside each Opus version stays at zero and every Opus retains its
full run-outs. The comparison requires every action's street, seat, kind
and amount to match, with no engine faults. Raw measurements are in
`evidence/`.

From the repository root after initializing the kit and running
`uv sync --locked`, run these with CPython 3.11 and NumPy 2.4.6:

```sh
export PYTHONPATH="$PWD"
target="$(command -v python3.11)"
fast=rivals/claude-opus-fast
.venv/bin/python -B "$fast/build_tables.py" /path/to/rebuilt-tables.npz
cmp "$fast/tables.npz" /path/to/rebuilt-tables.npz
.venv/bin/python -B "$fast/verify.py" compare
.venv/bin/python -B "$fast/verify.py" zip /path/to/opus-fast.zip
.venv/bin/python -B "$fast/verify.py" startup /path/to/opus-fast.zip --python "$target"
.venv/bin/python -B -m experiments.check_submission /path/to/opus-fast.zip --startup --python "$target"
```

This is local qualification evidence only, not entry approval.

## B1: official-local three-way

One seat each of Opus Fast, Astra and the pinned kit starter, for 400
tables. Uses the same master seed and one-match-per-table schedule as the
original Opus run. Unpack the exact Part A ZIP into a dedicated directory:

```sh
unzip /path/to/opus-fast.zip -d /path/to/fast-bundle
PYTHONPATH="$PWD" .venv/bin/python -B rivals/claude-opus-fast/official_local.py \
  /path/to/output --opus /path/to/fast-bundle/bot.py
```

The runner uses the pinned official-local limits, whose timing behavior is
not equivalent to server timing. The trace captures the runner's death
reason, pending request ages, and the child CPU clock where available.

| Bot | Total points | Points/table | Timeouts | Deaths |
|---|---:|---:|---:|---:|
| Opus Fast | 12,370 | 30.925 | 443 | 0 |
| Astra | 10,940 | 27.350 | 294 | 0 |
| Starter | 8,690 | 21.725 | 247 | 0 |

No error, invalid action or adjustment was recorded. Points include
timeout fallbacks; the run is not clean strategy evidence. The death trace
in `evidence/official-local/` is empty because no seat died.

## B2: edge cases

The Astra state witnesses and fixtures were replayed directly and through
the engine, including 2–5 seats, short blinds, short stacks, all-ins and
side pots, call-only, check-only, and the cap hand. Additional probes
restarted the in-process bot at every turn in 2–6-seat tables and ran
heads-up with empty seats around the table. A real fresh harness also
played a captured mid-hand state. The internal clock was not frozen.

The wrapper counts exceptions from `decide` before `act` can suppress
them; an exception record includes the exact state and any prior states
of the same instance. The pinned run counted **0/236** exceptions; the
disposable ante-kit run counted **0/237**. No illegal actions or engine
faults were recorded. No reproducing failure state was found.

```sh
PYTHONPATH="$PWD" .venv/bin/python -B rivals/claude-opus-fast/edge_cases.py
PYTHONPATH="/path/to/practice-kit/src:$PWD" .venv/bin/python -B \
  rivals/claude-opus-fast/edge_cases.py --ante 10
```

The ante run used the separate practice-kit commit
`3b021c4a88986470890e7964ec89ee2bcf453f32`. The inputs and results are
recorded in `evidence/edge-*.json` and `evidence/opus-edges-*.json`.
