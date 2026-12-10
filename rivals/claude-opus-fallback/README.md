# Opus Fast — starter fallback

This standalone variant preserves the Part A decision path when `decide`
returns normally. If it raises, the current turn uses the pinned kit starter's
rule and the first failure prints one fixed line to stderr. The next turn
tries Opus again. The pinned runner creates a fresh bot for each table;
the harness's startup warm-up uses a separate spare instance.
The warning is once per playing instance: if the runner kills and restarts
a process, the replacement has no access to the earlier instance's flag.

From the repository root, using its pinned kit and the Python 3.11 environment:

```sh
variant=rivals/claude-opus-fallback
zip="$HOME/opus-fallback.zip"  # must not exist
PYTHONPATH="$PWD" .venv/bin/python -B "$variant/verify_fallback.py" compare
PYTHONPATH="$PWD" .venv/bin/python -B "$variant/verify_fallback.py" startup "$zip" --python "$PWD/.venv/bin/python"
.venv/bin/python -B -m experiments.check_submission "$zip" --startup --python "$PWD/.venv/bin/python"
.venv/bin/python -B -m unittest discover -s tests
```

The identity check uses the same 200 seeds and fields as Part A: 100 six-bot
self-play tables and 100 Field A tables. It freezes both bot clocks and checks
each action, including raise amounts. The repository test injects failures
on multiple hands in each of two fresh instances, checks starter parity, and
checks that successful decisions resume on the next turn.
