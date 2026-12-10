# Liverpool reveal card · Friday 11 December

**Owen's job at 16:15 GMT:** paste the organiser's words or a screenshot into the existing HQ chat. Include an announced kit ref or a clarification if supplied. Keep your upload link on your laptop. The rest of the team can start from this one message.

> Friday reveal — [exact words or screenshot]. Organiser kit ref, if given: [ref]. Please compare with the pin, tell Devin and Claude what changed, and return the first upload recommendation with filename and SHA-256.

| Liverpool time | Owner and decision |
| --- | --- |
| Before doors | Devin prepares the separate rehearsal checkout below and records each approved candidate's source, exact file and hash. Owen has the private uploader available on his laptop. HQ records whether a candidate has been promoted. The official starter is available even if none has. |
| 16:15 reveal | Devin retrieves the release and runs the smoke test. In parallel Claude reads the announcement and full diff, identifies which scoring, state, legality or timing assumptions changed, and names one decisive test. Research joins only if an unresolved maths question affects the decision. |
| 16:30 uploads open | HQ names the first compatible, tested file and hash. Owen uploads, checks for a passing receipt and records the time, source, kit and hash. If a challenger is still being investigated, use the updated starter once verified. An open scoring question does not hold up the starter, which reads no scoring. A leaderboard score alone cannot verify the uploaded file. |
| 16:35 backup | **If HQ has not named a file, Owen uploads the starter without waiting.** Use the file whose full path the smoke test printed. If the smoke test failed or has not run, download [`examples/starter_bot.py`](https://github.com/KernlDigital/all-in-kit/blob/main/examples/starter_bot.py) from the organisers' page and upload that. If they named a version (a tag or branch), choose it in the menu on that page first. The uploader checks each file, so the receipt shows whether it works. Then carry on with HQ for the next upload. |
| Through 17:30 board freeze | Devin tests one change at a time against the passing baseline. HQ reviews the paired scores, faults and timing. Owen can upload a verified improvement. Include the receipt on each change. |
| 17:45 team target / 18:00 lock | Keep the newest confirmed passing entry unless a tested replacement is ready. After a rejected upload, verify which file the portal lists as current. Keep the previous passing file available for rollback. |

## Prepare once, before Friday

Devin or Claude can run these blocks on the venue laptop. Each block is a subshell and stops on error. Set ALLIN_DESK to use a different private directory. The setup uses a separate checkout of team main. Keep competition credentials and the private upload URL out of that checkout.

**Owen's Mac is already set up** at `~/all-in-friday-2026/team`. Running the block again is safe and checks the existing checkout instead of cloning. Only run it before the reveal, because it puts the kit back to the version pinned by the team.

```sh
(
  set -eu
  desk=${ALLIN_DESK:-"$HOME/all-in-friday-2026"}
  mkdir -p "$desk/evidence"
  desk=$(CDPATH= cd "$desk" && pwd -P)
  if [ ! -e "$desk/team" ]; then
    git clone --branch main --recurse-submodules https://github.com/owenl-hk/all-in-project.git "$desk/team"
  fi
  cd "$desk/team"
  test -z "$(git status --porcelain --ignore-submodules=all)" || { echo "STOP: $desk/team has local changes"; exit 1; }
  test "$(git branch --show-current)" = main || { echo "STOP: $desk/team is not on main"; exit 1; }
  git pull --ff-only
  git submodule update --init
  test -z "$(git -C vendor/all-in-kit status --porcelain)" || { echo "STOP: the kit has local changes"; exit 1; }
  uv sync --locked --python 3.11
  .venv/bin/python -B -m experiments.check_submission vendor/all-in-kit/examples/starter_bot.py --startup
  echo "READY: $desk/team at $(git rev-parse --short HEAD)"
)
```

## At the reveal

Devin runs this in the separate checkout. Default fetch target is the official remote's HEAD. Set ALLIN_RELEASE_REF if the organisers name a tag, branch or commit. If a fetch fails, request the organisers' kit copy and identify its revision before testing. If the diff is empty but the announcement changes a rule, ask which release or written rule applies. Save the exact wording or screenshot in the printed evidence directory as `announcement.txt` or `announcement.png`. The scoring check records its hash and won't run without it.

```sh
(
  set -eu
  desk=${ALLIN_DESK:-"$HOME/all-in-friday-2026"}
  desk=$(CDPATH= cd "$desk" && pwd -P)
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
  echo "Paste this line before the smoke test and the scoring check:"
  echo "export ALLIN_RUN='$run'"
)
```

Read the full diff and release instructions first. In particular, inspect the official scorer, structure, card and action APIs, runner, starter, dependencies, and upload restrictions. An unchanged scorer plus a written scoring change still needs clarification. Follow revised organiser commands if any of the interfaces below changed. **Paste the `export ALLIN_RUN=…` line printed above** into the same terminal. The smoke test and the scoring check both use it.

```sh
(
  set -eu
  desk=${ALLIN_DESK:-"$HOME/all-in-friday-2026"}
  desk=$(CDPATH= cd "$desk" && pwd -P)
  run=${ALLIN_RUN:?Set ALLIN_RUN to the printed evidence directory}
  cd "$desk/team"
  kit=vendor/all-in-kit
  read -r old arrow new < "$run/kit-revisions"
  test "$old" = "$(git rev-parse HEAD:"$kit")"
  git -C "$kit" checkout --detach "$new"
  test -z "$(git -C "$kit" status --porcelain)" || { echo "STOP: the kit has local changes, so its starter may not be the organisers'"; exit 1; }
  uv sync --python 3.11 --reinstall-package allin
  .venv/bin/python -c 'import allin; from pathlib import Path; assert Path(allin.__file__).resolve().is_relative_to(Path("vendor/all-in-kit/src").resolve())'
  starter="$desk/team/$kit/examples/starter_bot.py"
  .venv/bin/python -B -m experiments.check_submission "$starter" --startup > "$run/preflight.log" 2>&1
  .venv/bin/allin play "$starter" --tables 1 --seed 1211 > "$run/table.log" 2>&1
  shasum -a 256 "$starter" > "$run/starter.sha256"
  cat "$run/preflight.log" "$run/table.log"
  echo "STARTER FILE, SHA-256 then full path:"
  cat "$run/starter.sha256"
)
```

**Upload the file at that full path.** The normal project folder holds an older file with the same name. On the Mac, `open -R` followed by the path shows the right one in Finder.

A finished table can include fallback actions. Read the diagnostics for errors, invalid actions, deaths and timeouts. **A few local timeouts alone don't block the starter:** this laptop counts waiting time, while the server counts computing time. Errors, invalid actions or deaths do need checking first. If a command fails, inspect its saved log and resolve the failure before recommending that file. For a challenger, preflight the **exact upload ZIP**, run the extracted entry with its assets, and check internal fallback counts on the new rules. The single starter table checks compatibility. It cannot measure strength or establish server timing.

### Scoring check, before reading any benchmark points

Benchmark points come from the kit's scorer, so they follow the old rule if the organisers change scoring in writing and leave the kit alone. Work out `WRITTEN_CAP` and the five rows of `WRITTEN` by hand **from the current written rule**, not from the kit's code. The values below are for the pre-twist rule.

The check scores five finished tables through the same function the benchmark uses. It refuses to run if the loaded kit is not the release recorded in the evidence directory. Every run writes a new log with the kit version and the announcement's hash, so an earlier result is never overwritten.

**If a rule changed only in writing,** the kit still holds the old one. Run the benchmark with `--max-hands` or `--points`, then set `ALLIN_MANIFEST` to that run's `manifest.json` before this check. It then checks the cap and points that run really used. Without it, the check covers the kit's own rule. Clear it with `unset ALLIN_MANIFEST` before checking the kit again.

If it fails, treat those points as invalid and ask the organisers which rule applies. If it stops with a Python error, the scorer itself has changed, so HQ needs to read it. **This check never delays the starter upload.** It covers place points, the hand cap and the split at the cap. Confirm the leaderboard measure (average points or chips) from the announcement itself.

```sh
(
  set -eu
  desk=${ALLIN_DESK:-"$HOME/all-in-friday-2026"}
  desk=$(CDPATH= cd "$desk" && pwd -P)
  run=${ALLIN_RUN:?Set ALLIN_RUN to the printed evidence directory}
  run=$(CDPATH= cd "$run" && pwd -P)
  manifest=${ALLIN_MANIFEST:-}
  if [ -n "$manifest" ]; then
    test -f "$manifest" || { echo "STOP: no file at ALLIN_MANIFEST: $manifest"; exit 1; }
    manifest=$(CDPATH= cd "$(dirname "$manifest")" && pwd -P)/$(basename "$manifest")
  fi
  cd "$desk/team"
  kit=vendor/all-in-kit
  read -r old arrow new < "$run/kit-revisions"
  loaded=$(git -C "$kit" rev-parse HEAD)
  test "$loaded" = "$new" || { echo "STOP: kit is $loaded, but $run is for $new"; exit 1; }
  test -z "$(git -C "$kit" status --porcelain)" || { echo "STOP: the kit has local changes"; exit 1; }
  find "$run" -name 'announcement.*' | grep -q . || { echo "STOP: save the announcement in $run first"; exit 1; }
  log=$(mktemp "$run/scoring-check.XXXXXX")
  {
    date -u
    echo "kit $loaded"
    shasum -a 256 "$run"/announcement.*
    if [ -n "$manifest" ]; then shasum -a 256 "$manifest"; fi
  } > "$log"
  .venv/bin/python -B - "$loaded" "$manifest" >> "$log" 2>&1 <<'PY' || { cat "$log"; echo "SCORING CHECK FAILED: $log"; exit 1; }
import json
import sys
from pathlib import Path
from types import SimpleNamespace

from allin import local

assert Path(local.__file__).resolve().is_relative_to(Path("vendor/all-in-kit/src").resolve())

WRITTEN_CAP = 200
WRITTEN = {
    "five separate busts": (40, 25, 15, 10, 6, 4),
    "same-hand busts, larger stack first": (40, 25, 15, 10, 6, 4),
    "same-hand busts, equal stacks split": (40, 20, 20, 10, 6, 4),
    "cap, two left on 9000/3000": (36.25, 28.75, 15, 10, 6, 4),
    "cap, three left on 6000/4000/2000": (31, 82 / 3, 65 / 3, 10, 6, 4),
}
# Per table: the hand each seat went out on, its stack at the start of that hand, final stacks.
# The knock-outs are on hands 2-6 so they fit a much shorter hand cap.
assert WRITTEN_CAP >= 6, "these five tables need a cap of at least 6 hands"
N = None
FINISHES = (
    ((N, 6, 5, 4, 3, 2), (N, 2500, 2500, 2500, 2500, 2500), (12000, 0, 0, 0, 0, 0)),
    ((N, 6, 6, 4, 3, 2), (N, 3000, 2500, 2500, 2500, 2500), (12000, 0, 0, 0, 0, 0)),
    ((N, 6, 6, 4, 3, 2), (N, 2500, 2500, 2500, 2500, 2500), (12000, 0, 0, 0, 0, 0)),
    ((N, N, 5, 4, 3, 2), (N, N, 2500, 2500, 2500, 2500), (9000, 3000, 0, 0, 0, 0)),
    ((N, N, N, 4, 3, 2), (N, N, N, 2500, 2500, 2500), (6000, 4000, 2000, 0, 0, 0)),
)


def finished_table(out_on, stacks_when_out, final_stacks):
    """The parts of a result the scorer reads. Only the knock-out hand holds the stated
    stack, so reading any other hand gives the wrong split."""
    last = WRITTEN_CAP if out_on.count(None) > 1 else max(hand for hand in out_on if hand)
    hands = tuple(
        SimpleNamespace(hand_number=number, starting_stacks=tuple(
            stack if number == out else 2000 if out is None or number < out else 0
            for out, stack in zip(out_on, stacks_when_out)
        ))
        for number in range(1, last + 1)
    )
    return SimpleNamespace(seed=0, hands=hands, final_stacks=final_stacks, out_on=out_on)


loaded, manifest = sys.argv[1:]
print("kit structure", local.EVENT_STRUCTURE)
source, cap, points = "kit", local.EVENT_STRUCTURE.max_hands, ()
if manifest:
    used = json.loads(Path(manifest).read_text())
    assert used["status"] == "complete", "that benchmark run did not finish"
    assert used["kit_git_sha"] == loaded, "that benchmark run used a different kit"
    source, cap = "benchmark", used["event_structure"]["max_hands"]
    assert type(cap) is int and len(used["points"]) == 6, "that manifest's cap or points are malformed"
    kit = {"max_hands": local.EVENT_STRUCTURE.max_hands, "points": list(local.POINTS)}
    for rule, value in {"max_hands": cap, "points": used["points"]}.items():
        assert used["rule_source"][rule] == "command line" or (
            used["rule_source"][rule] == "kit" and value == kit[rule]
        ), f"that manifest contradicts itself about {rule}"
    if used["rule_source"]["points"] == "command line":
        points = (used["points"],)
bad = cap != WRITTEN_CAP
print("FAIL" if bad else "ok  ", "hand cap", "written", WRITTEN_CAP, source, cap)
for (name, want), finish in zip(WRITTEN.items(), FINISHES, strict=True):
    got = local.table_points(finished_table(*finish), *points)
    ok = len(got) == len(want) and all(abs(a - b) < 1e-9 for a, b in zip(got, want))
    bad += not ok
    print("ok  " if ok else "FAIL", name, "written", want, source, got)
raise SystemExit(bool(bad))
PY
  cat "$log"
  echo "SCORING CHECK PASSED: $log"
)
```

For paired benchmarks the runner verifies the project's committed kit pin. Use a separate review branch with the new gitlink and matching dependencies. Keep that check enabled. A temporary release checkout can run the official smoke test immediately while the team reviews the pin. Owen controls uploads and approves changes to the shared repository.

[Project rules and schedule](RULES.md) · [Official event rules](https://poker.kernldigital.com/rules) · [Official kit](https://github.com/KernlDigital/all-in-kit)
