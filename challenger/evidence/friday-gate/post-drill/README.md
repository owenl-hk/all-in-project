# Friday check after the practice drill

The same unchanged challenger entry was used for both commands. The pinned
kit passed; the practice kit (`3b021c4a88986470890e7964ec89ee2bcf453f32`)
failed before creating a ZIP, reported the unexpected ante field, and listed
both modified source files. A source difference is reported for review even
when the structure still matches; the written scoring rule is not verified.

From the repository root, using a fresh output directory:

```sh
out="$HOME/friday-check-post-drill"
mkdir "$out"
.venv/bin/python -B -m challenger.validation.friday_check challenger/entry \
  --python /home/ubuntu/.pyenv/versions/3.11.18/bin/python3.11 --output "$out/pinned.zip"
PYTHONPATH="$HOME/practice-kit/src" .venv/bin/python -B \
  -m challenger.validation.friday_check challenger/entry \
  --python /home/ubuntu/.pyenv/versions/3.11.18/bin/python3.11 --output "$out/practice.zip"
```

Output and exit codes: [pinned](pinned.log), [practice](practice.log).
