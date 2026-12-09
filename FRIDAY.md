# Liverpool reveal card · Friday 11 December

**Owen's job at 16:15 GMT:** paste the organiser's words or a screenshot into the existing HQ chat. Include an announced kit ref or a clarification if supplied. Keep your upload link on your laptop. The rest of the team can start from this one message.

> Friday reveal — [exact words or screenshot]. Organiser kit ref, if given: [ref]. Please compare with the pin, tell Devin and Claude what changed, and return the first upload recommendation with filename and SHA-256.

| Liverpool time | Owner and decision |
| --- | --- |
| Before doors | Devin prepares the separate rehearsal checkout below and records each approved candidate's source, exact file and hash. Owen has the private uploader available on his laptop. HQ records whether a candidate has been promoted. The official starter is available even if none has. |
| 16:15 reveal | Devin retrieves the release and runs the smoke test. In parallel Claude reads the announcement and full diff, identifies which scoring, state, legality or timing assumptions changed, and names one decisive test. Research joins only if an unresolved maths question affects the decision. |
| 16:30 uploads open | HQ names the first compatible, tested file and hash. Owen uploads, checks for a passing receipt and records the time, source, kit and hash. If a challenger is still being investigated, use the updated starter once verified. A leaderboard score alone cannot verify the uploaded file. |
| Through 17:30 board freeze | Devin tests one change at a time against the passing baseline. HQ reviews the paired scores, faults and timing. Owen can upload a verified improvement. Include the receipt on each change. |
| 17:45 team target / 18:00 lock | Keep the newest confirmed passing entry unless a tested replacement is ready. After a rejected upload, verify which file the portal lists as current. Keep the previous passing file available for rollback. |

## Prepare once, before Friday

Devin or Claude can run these blocks on the venue laptop. Each block is a subshell and stops on error. Set ALLIN_DESK to use a different private directory. The setup uses a separate checkout of team main. Keep competition credentials and the private upload URL out of that checkout.

```sh
(
  set -eu
  desk=${ALLIN_DESK:-"$HOME/all-in-friday-2026"}
  mkdir -p "$desk/evidence"
  git clone --branch main --recurse-submodules https://github.com/owenl-hk/all-in-project.git "$desk/team"
  cd "$desk/team"
  uv sync --locked --python 3.11
  .venv/bin/python -B -m experiments.check_submission vendor/all-in-kit/examples/starter_bot.py --startup
)
```

## At the reveal

Devin runs this in the separate checkout. Default fetch target is the official remote's HEAD. Set ALLIN_RELEASE_REF if the organisers name a tag, branch or commit. If a fetch fails, request the organisers' kit copy and identify its revision before testing. If the diff is empty but the announcement changes a rule, ask which release or written rule applies. Save the wording alongside the diff privately.

```sh
(
  set -eu
  desk=${ALLIN_DESK:-"$HOME/all-in-friday-2026"}
  cd "$desk/team"
  kit=vendor/all-in-kit
  old=$(git rev-parse HEAD:"$kit")
  run=$(mktemp -d "$desk/evidence/reveal.XXXXXX")
  echo "Evidence directory: $run"
  git -C "$kit" fetch origin "${ALLIN_RELEASE_REF:-HEAD}"
  new=$(git -C "$kit" rev-parse --verify 'FETCH_HEAD^{commit}')
  git rev-parse HEAD > "$run/team-sha"
  echo "$old -> $new" | tee "$run/kit-revisions"
  git -C "$kit" diff --name-status "$old" "$new" > "$run/changed-files"
  git -C "$kit" diff --binary "$old" "$new" > "$run/kit.diff"
  cat "$run/changed-files"
)
```

Read the full diff and release instructions first. In particular, inspect the official scorer, structure, card and action APIs, runner, starter, dependencies, and upload restrictions. An unchanged scorer plus a written scoring change still needs clarification. Follow revised organiser commands if any of the interfaces below changed. Take the **exact evidence directory printed above** as ALLIN_RUN for the smoke test.

```sh
(
  set -eu
  desk=${ALLIN_DESK:-"$HOME/all-in-friday-2026"}
  run=${ALLIN_RUN:?Set ALLIN_RUN to the printed evidence directory}
  cd "$desk/team"
  kit=vendor/all-in-kit
  read -r old arrow new < "$run/kit-revisions"
  test "$old" = "$(git rev-parse HEAD:"$kit")"
  git -C "$kit" checkout --detach "$new"
  uv sync --python 3.11 --reinstall-package allin
  .venv/bin/python -c 'import allin; from pathlib import Path; assert Path(allin.__file__).resolve().is_relative_to(Path("vendor/all-in-kit/src").resolve())'
  starter="$kit/examples/starter_bot.py"
  .venv/bin/python -B -m experiments.check_submission "$starter" --startup > "$run/preflight.log" 2>&1
  .venv/bin/allin play "$starter" --tables 1 --seed 1211 > "$run/table.log" 2>&1
  shasum -a 256 "$starter" > "$run/starter.sha256"
  cat "$run/preflight.log" "$run/table.log" "$run/starter.sha256"
)
```

A finished table can include fallback actions. Read the diagnostics for errors, invalid actions, deaths and timeouts. If a command fails, inspect its saved log and resolve the failure before recommending that file. For a challenger, preflight the **exact upload ZIP**, run the extracted entry with its assets, and check internal fallback counts on the new rules. The single starter table checks compatibility. It cannot measure strength or establish server timing.

For paired benchmarks the runner verifies the project's committed kit pin. Use a separate review branch with the new gitlink and matching dependencies. Keep that check enabled. A temporary release checkout can run the official smoke test immediately while the team reviews the pin. Owen controls uploads and approves changes to the shared repository.

[Project rules and schedule](RULES.md) · [Official event rules](https://poker.kernldigital.com/rules) · [Official kit](https://github.com/KernlDigital/all-in-kit)
