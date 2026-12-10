# Opus vs Astra: frozen paired strength protocol

Run once through `experiments.benchmark`, in seeded-replay mode. Treat it
as strength evidence, not timing evidence. Opus is the read-only source
from `b9e6bed633c5c7ecf009fa46d9e0e24af03bd54f`
(SHA-256 `a85543e269f6053b909b19314217e1a4e95cfe78987fc311d823b8a5b0b9a68f`).
Astra is the unmodified `rivals/chatgpt-astra/bot.py`
(SHA-256 `782da0d66a8ec7f8585afb28d78dbd3d97be23a98571dd410533178378e87540`).

Use the pinned kit `5b2b58fe4558e87c3bc6c4835041a9321900a8db`,
unmodified event structure (2,000 chips, 200-hand cap, pinned blinds
and blind schedule) and its default 40/25/15/10/6/4 points. No ante,
cap, points, or limits overrides.

Use fresh match seeds **43782041, 43782063, 43782079, 43782107** in each
field, 100 tables per seed per arm, 400 pairs per field. HQ's plan seeds
are 41–82 with their arena's per-job expansion `seed * 1000 + k`;
none of the four match seeds above is in that range.

| Field | Opponents |
|---|---|
| A | tag, tag, caller, caller, random |
| B | five copies of the pinned kit starter |
| C | two pinned kit starters, tag, pressure, pressure |

Report Opus minus Astra paired mean and 95% CI using the benchmark's
10,000-resample, table-pair bootstrap (seed 0), plus the benchmark's
fault counts and completeness. No additional seeds, tuning, or reruns
to change a result.

```sh
opus="$HOME/repos/opus-audit-runs/source/rivals/claude-opus/bot.py"
astra="$PWD/rivals/chatgpt-astra/bot.py"
starter="$PWD/vendor/all-in-kit/examples/starter_bot.py"
out="$HOME/repos/opus-audit-runs"
for field in A B C; do
  case "$field" in
    A) opponents="tag,tag,caller,caller,random" ;;
    B) opponents="$starter,$starter,$starter,$starter,$starter" ;;
    C) opponents="$starter,$starter,tag,pressure,pressure" ;;
  esac
  .venv/bin/python -B -m experiments.benchmark --candidate "$opus" --baseline "$astra" \
    --against "$opponents" --seed 43782041 --seed 43782063 --seed 43782079 --seed 43782107 \
    --tables 100 --mode seeded-replay --output "$out/strength-$field"
done
```
