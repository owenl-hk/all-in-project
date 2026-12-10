# Practice twist 2 — Opus Fast best-pair variant

This is the quick Step 2 adaptation, not the full three-card model and
not approved for entry. Preflop it takes the strongest of the three
possible pairs by the original Opus ordering. Postflop it takes the
maximum of the existing rank lookup across those pairs; the existing
flush evaluator and known-card blockers see all three cards. Opponent
holdings and equities are still modeled as two-card. The rank lookup
cannot see non-flush hands that require all three hole cards.

The exact tested ZIP contains only `bot.py` and `tables.npz`:
**134,875 bytes**, SHA-256
`b06f7f6b9bcee4e305126778e512c89231e2e09870f5e4234c64f625ff1aabcc`.
The archive data is unchanged from Opus Fast. The practice harness
replied `ready` on all six launches, with **127.587 / 144.491 /
133.367 / 129.360 / 132.446 / 138.229 ms** startup child CPU.
The exact ZIP passed static and startup checks and shut down cleanly.

The bot extracted from that ZIP played 12 tables on the practice kit:
six six-way self-play tables and six Field A tables. An external wrapper
counted **0 exceptions in 3,047 calls to `decide`**, with no engine
faults. Changing the third card to make a preflop pair or a river straight
flush changed fold to raise in both saved Step 1 witness states.

## Reproduce

Make a disposable kit checkout at `5b2b58f`. Apply exactly
`e0d86c2:rivals/results/three-card-kit.patch`; the patch SHA-256 is
`0bf5d519b3934f02a3749f4dab5f2c4791a375030fd6d7db429eefa675f995f8`.
Do not patch the vendored kit. With the Python 3.11 project's
dependencies installed, run from the project root:

```sh
pair=rivals/claude-opus-three-card-pair
PYTHONPATH="$kit/src:$PWD" .venv/bin/python -B "$pair/verify_practice.py" \
  "$output/opus-three-card-pair.zip" --kit "$kit" --python "$(command -v python3.11)" \
  --witnesses "$pair/evidence/step1.jsonl"
```

The verifier runs the unmodified `check_submission` entry point
with its kit-source path rebound to the disposable clone. The checker
still labels the ready reply “pinned harness”; the source path in the run
log identifies the actual practice harness.

Step 1 raw results, witness states, and the external tracing script are
in `evidence/`. To rerun that script, export Devin 2's unmodified bot
from `e0d86c2:rivals/devin-2/bot.py` to `$output/devin2.py` and copy
`experiments/_submission_runtime.py` to `$output/runtime.py`.
Then run `evidence/step1.py` with positional arguments project root, kit
root, output directory, and target Python, using the same `PYTHONPATH`.
