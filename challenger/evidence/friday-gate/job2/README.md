# Job 2 — Friday readiness proof

All three runs used the unchanged challenger entry. Only the disposable
kit clone and the in-memory fault injection differed from the passing run.

## Pinned kit: exit 0

From the project root, with dependencies synced and NumPy available to a
Python 3.11 interpreter:

```sh
py311=/home/ubuntu/.pyenv/versions/3.11.18/bin/python3.11
base="$HOME/friday-check-job2"
mkdir -p "$base"
.venv/bin/python -B -m challenger.validation.friday_check challenger/entry \
  --python "$py311" --output "$base/pin.zip"
```

[Output](pin.log): Python 3.11.18 static and startup checks passed, and all
20 tables completed with zero kit problems and zero starter fallbacks.
Only `bot.py` and `event.toml` were in the ZIP, at the root.

## Disposable mock kit: exit 1

```sh
git clone --no-hardlinks vendor/all-in-kit ../all-in-friday-mock-kit
git -C ../all-in-friday-mock-kit switch --detach 5b2b58fe4558e87c3bc6c4835041a9321900a8db
```

In **only** the cloned `src/allin/table.py`, change the first blind
level of `Structure` from `(10, 20)` to `(11, 22)`, then run:

```sh
PYTHONPATH=../all-in-friday-mock-kit/src .venv/bin/python -B \
  -m challenger.validation.friday_check challenger/entry \
  --python "$py311" --output "$base/mock.zip"
```

[Output](mock.log): the command identified `blind_levels` and printed both
values. It exited before producing a ZIP.

## Externally forced silent fallback: exit 1

```sh
.venv/bin/python -B - "$base/fallback.zip" "$py311" <<'PY'
import sys
from unittest.mock import patch
from challenger.validation import friday_check

load = friday_check.load_bot_class

def inject_failure(entry):
    cls = load(entry)

    def unsupported(self, state):
        raise ValueError("unsupported game state")

    cls._decide = unsupported
    return cls

with patch.object(friday_check, "load_bot_class", side_effect=inject_failure):
    sys.exit(friday_check.main([
        "challenger/entry", "--output", sys.argv[1], "--python", sys.argv[2],
    ]))
PY
```

[Output](fallback.log): the ZIP had the identical SHA-256 as the passing ZIP,
startup passed, and the kit recorded zero problems. The check nevertheless
failed on 4,455 internal starter calls and printed the first occurrence.
No entry files were changed, and nothing was uploaded.
