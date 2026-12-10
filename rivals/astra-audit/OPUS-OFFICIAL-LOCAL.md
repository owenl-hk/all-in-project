# Original Opus — Step 2: official-local three-way

One seat each of original Opus (`b9e6bed`), Astra (`d26614f`) and the
pinned kit starter, on each of 400 tables. This uses the pinned kit's
official-local limits, standard event structure, and three-seat scores
40/25/15. Master seed: `358421716`.

| Bot | Total points | Points/table | Timeouts | Deaths |
|---|---:|---:|---:|---:|
| Original Opus | 12,390 | 30.975 | 246 | 0 |
| Astra | 10,930 | 27.325 | 150 | 0 |
| Starter | 8,680 | 21.700 | 135 | 0 |

All seats had zero errors, invalid actions and adjustments. The death
trace is empty because there were no deaths. Points include actions taken
under the runner's timeout policy. This is not a startup CPU clearance or
clean strength evidence.

From an audit checkout with the pinned kit and Python dependencies installed:

```sh
source_dir="$(mktemp -d)"
git show b9e6bed:rivals/claude-opus/bot.py > "$source_dir/bot.py"
PYTHONPATH="$PWD" .venv/bin/python -B rivals/astra-audit/opus_local.py \
  "$source_dir/results" --opus "$source_dir/bot.py"
```

Raw tables, summary, provenance and the death trace are in
`evidence/opus-step2-original/`. The manifest records the dirty audit
checkout used during collection; the three bot hashes identify the
unchanged input bots.
