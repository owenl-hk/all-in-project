# All In Liverpool — Session 1 engineering report

Audit: 9 December 2026, before the event-day twist. The local environment is working: the unmodified official starter completed 100 six-seat tables. This verifies the public kit, not the private event runner. The most consequential open question is scoring: the kit implements finishing-place points and ICM, while the organiser's public homepage says “Most chips wins.”

## Repository and environment

- Private project baseline: `04d4354ca345ac41b63a9771ff57cdbde3c719e3`. This is a coordination scaffold: `bot.py` raises `NotImplementedError`, research and architecture logs are empty, and `experiments/`, `results/` and `submissions/` each have a README. The only existing suite, `tests/test_repository_structure.py`, checks the scaffold, submodule, dependency path and placeholder. No active Git hooks, custom hooks path, pre-commit configuration or tracked CI workflow were present.
- `vendor/all-in-kit` is an editable dependency of the private project, pinned to [`5b2b58fe4558e87c3bc6c4835041a9321900a8db`][kit]. The submodule was initially uninitialised. The independently provisioned official checkout was already at that same SHA, which matched upstream HEAD during the audit. Both were left with no tracked changes; neither pin nor official code changed.
- Measured on Ubuntu 22.04.5 LTS, Linux 6.8.0-1060-aws, x86-64 (4 visible Intel Xeon logical CPUs), glibc 2.35; CPython 3.12.16, Git 2.56.1 and uv 0.12.12. uv was absent from the provisioned environment and was installed with `python3 -m pip install --user 'uv==0.12.12'`. The locked project sync installed `allin==2026.12.4`, `numpy==2.4.6` and `pokerkit==0.7.7`; all three package metadata entries declare Python >=3.11.

## Reproduce the baseline

Use sibling checkouts. If the official clone already exists, verify its origin and SHA rather than cloning again. Run the installed official CLI against the starter in the separate checkout; this keeps the environment, lockfile and logs out of the official clone and does not duplicate the project's version lock.

```sh
git clone --recurse-submodules https://github.com/owenl-hk/all-in-project.git
git clone https://github.com/KernlDigital/all-in-kit.git
git -C all-in-kit switch --detach 5b2b58fe4558e87c3bc6c4835041a9321900a8db

cd all-in-project
git submodule update --init --recursive
git submodule status
uv sync --locked --python 3.12.16
uv run --locked python -m unittest discover -s tests -v
cd ../all-in-kit
/usr/bin/time -p ../all-in-project/.venv/bin/allin play examples/starter_bot.py \
  --tables 100 --seed 1 --show 1 > ../all-in-project/session1-starter.log 2>&1
git status --porcelain=v1 --untracked-files=all
```

On replays after an upstream update, check out the private project baseline noted above (or this report's commit) before initialising its pinned submodule. The original run redirected to `all-in-project/.venv/session1-starter.log`; the command above instead leaves the ignored log outside the virtual environment. The command uses the same entry point as the kit's `uv run allin play examples/starter_bot.py` (README:15–21). Starter SHA-256: `daf840f6bd06cdbbc0be1d8a385fb1a419c9fb98e24c218f443dbfe9c2e67bec`.

## Measured starter run

One run on the host above, exit status **0**. Match seed **1**, **100 tables**, opponents `tag,tag,caller,caller,random`. Official CLI summary:

```text
100 tables of 6. Points for 1st to last: 40, 25, 15, 10, 6, 4, so 16.7 is average.

bot               points   ±95%  wins  errors  invalid  adjusted  timeouts  deaths  ms/decision  max ms
tag                 25.7    1.6    28       0        0         0         0       0        0.021     3.2
starter_bot         21.5    1.5     0       0        0         0         9       0        0.237     9.5
random              10.6    1.8     5       0        0         0         0       0        0.006     0.1
caller               8.3    0.9     2       0        0         0         0       0        0.003     0.1

65 of 100 tables reached the hand cap and were split by ICM.

starter_bot: 9 timeout. The first, at table 28, hand 22:
over the 1ms limit (used 1050µs)
```

`time -p`: `real 58.91`, `user 57.53`, `sys 1.40` seconds for the whole command, including CLI startup, simulation and output. The CLI's decision times are wall-clock measurements including transport overhead for file bots; house bots are measured in-process and not subject to the deadline. The `±95%` column is the CLI's normal-approximation margin (`1.96 × sample SD / √n`, `local.py:99–129`); duplicate house-bot seats are pooled, not independent table replicates. Wins count only outright winners. This is a local smoke baseline, not a final-field forecast or a server latency benchmark.

Table 1 used seed `10499958131665514997`. It ended after hand 155; seats 0–5 scored `caller 4, caller 10, tag 15, random 6, tag 40, starter_bot 25`. The seed controls dealing, seating and bot seeds (`local.py:133–162`, `table.py:43–62`); wall-clock timeouts can still change actions and outcomes between replays. Repository suite: `Ran 4 tests in 0.001s`, `OK`.

## Rules verification

Source locations below refer to [the pinned kit][kit]; Python modules are under `src/allin/` unless otherwise noted. “Verified” means implemented in public code, not observed on the event server. Official sources also include the [Liverpool event page][liv] and the [organiser's homepage][home]; the emailed info pack and private upload portal were not available to audit.

| Published rule / claim | Source evidence and disposition |
| --- | --- |
| Fri 11 December 2026 at Central Tech, Liverpool; event and registration logistics | Kit `README.md:3` and the [Liverpool event page][liv] agree on date and venue. The event page lists 4–7pm, the 27 November registration deadline, the 4 December info pack and prizes. Age 16+, free entry, teams of 1–2, AI use and non-monetary chips are organiser policies ([homepage][home] and [event page][liv]), not rules enforced by simulator source. The event page's vault game is for registration priority, not poker scoring. |
| uv, Python 3.11+, and starter CLI | `README.md:5–21`; `pyproject.toml:7–18` declares Python floor, dependencies, entry point and build backend; `cli.py:19–33,45–65` executes the local match. Environment verified on 3.12.16, not every supported interpreter/OS. |
| One bot class, `act(state)`, hand-strength helpers | `README.md:23–25`; `loading.py:21–44` requires exactly one `Bot` subclass defined in the file (not merely any class with `act`), `harness.py:165–194` constructs it with no arguments and calls `act`; `bot.py:82–84`, `cards.py:14–46`. |
| State includes own cards, board, street, seat, stacks, bets, in-hand flags, pot, call/raise sizes, history, button, blinds, hand number and blind level; seat-indexed tuples | `examples/starter_bot.py:7–21`; `bot.py:58–79`, `hand.py:137–155,266–272` construct this view and `protocol.py:83–124` preserves it across the process boundary. Both raise bounds are `None` when raising is unavailable; in no-limit play the maximum is chips behind plus the acting seat's street bet (PokerKit 0.7.7, `pokerkit/state.py:4733–4766`). |
| Actions: fold/check/call/raise-to; raise amounts are street totals | `examples/starter_bot.py:23–27`; `bot.py:18–46`, `hand.py:215–252,275–281`. A free call becomes a check; a free fold is adjusted to a check; invalid replies fall back to check/fold; numeric raises are rounded down and clamped, or become check/call if raising is unavailable. |
| No-limit hold'em, six bots, 2,000 chips each | `README.md:39`; `hand.py:118–121` creates PokerKit NoLimitTexasHoldem with zero antes, `table.py:13–32,43–48` sets stacks, and `cli.py:16,24–30` defaults to five opponents. Six is the event format in the docs, not a local requirement: `local.py:38–55` accepts custom shorter lineups. |
| Blinds every 25 hands: 10/20, 15/30, 25/50, 50/100, 75/150, 100/200, 150/300, 200/400; end on one surviving stack or 200 hands | `README.md:40–41`; `table.py:13–32,52–70` implements this schedule and both stop conditions. |
| Points 40/25/15/10/6/4; cap survivors split remaining payouts by ICM | `README.md:42`, `examples/starter_bot.py:29–30`; `scoring.py:16–34,37–74` implements Malmuth–Harville ICM on final stacks for survivors. Knockouts are ranked by later elimination hand first, then larger starting stack on that hand; equal stacks split the covered payouts. |
| Standing: average points per table | `README.md:43`; `local.py:93–129,155–159` computes and sorts local means. The [organiser's homepage][home] instead advertises “10,000 games” and “Most chips wins.” Neither final table count nor production ranking is verifiable from the public kit (`cli.py:9–12,34–38`); use kit points as the local metric pending confirmation. |
| Default 100 tables; `--against tag,examples/starter_bot.py`; `--show 1`; house bots `tag`, `caller`, `random` | `README.md:27–35`; `cli.py:16,22–33,40–64`, `local.py:38–55,195–209`, `house.py:12–61,75–80`. The three house names are implemented; custom opponents may also be bot files. |
| 1ms server CPU per decision; local 1ms wall clock; timeout folds or checks if free, ordinary timeout keeps memory | `README.md:47,52`, `examples/starter_bot.py:34–35`; `runner.py:54–64,100–105,167–174,326–374,463–497` and `hand.py:156–172,228–232`. Shared logic allows CPU measurement plus a 20ms wall backstop; local uses wall time and does not pause the process. Late replies are discarded, so late work may interfere with the next request. No production launcher is shipped. |
| Startup has 1 second of CPU at each table; prebuild lookup files and ship them alongside the bot | `README.md:48`, `examples/starter_bot.py:39–40`; `runner.py:54–64,399–461,563–586` applies 1 second only to a CPU-measuring process and also provides a 5-second wall limit. Only the 5-second wall allowance applies locally. `loading.py:21–33` makes the bot directory importable; local startup does not prove accompanying data files will be accepted by the uploader. |
| Spare instance plays three synthetic turns; constructor runs twice | `examples/starter_bot.py:41–42`; `harness.py:78–140,143–175` uses preflop/flop/river states, discards the spare, then constructs the real bot. This recreates the instance, not the module. The local CLI also performs an extra readiness check before play (`local.py:58–60`, `runner.py:577–586`). |
| Crashes restart next hand with memory lost; three retire the bot | `README.md:50`, `examples/starter_bot.py:36–37`; `runner.py:326–342,523–545` replaces a dead process at its first decision on a later hand, and retirement still checks if free. Exit, failed startup and stuck-process conditions can count as deaths. An ordinary exception in `act` produces a per-decision error, not a process death (`harness.py:185–194`, `runner.py:370–374`). |
| Standard library, `allin` and `numpy` only | `README.md:49`, `examples/starter_bot.py:38`; the public launcher and loader (`runner.py:277–292`, `loading.py:21–44`) contain no event import allowlist. Treat it as an official documented submission constraint, not a passing local test. PokerKit is installed for the simulator (`pyproject.toml:8–11`, `hand.py:19`); don't import it from an entry. |
| Private email link, name the bot, uploads open 4:30pm, single `.py` or ≤4 MB zip with top-level `bot.py`, upload checked, newest passing entry practices until 6pm lock | `README.md:54–56` only. Public CLI has no server (`cli.py:9–12,19–38`) or zip validation. Exact byte limit, submission checks and practice/final behavior were not tested. |
| Game twist at 4:15pm; pull or re-clone official kit; Kernl Digital owns kit and authorises entry use | `README.md:58–64`; twist contents and release schedule are organiser-only. There is no separate tracked licence file at this pin. In the project, review the new upstream revision before intentionally updating the submodule pin. |

## Decisions, risks and next checks

- Keep this exact kit SHA and upstream starter as a known-working **local reference**, not an approved submission. No strategy, dependencies, upstream files or pin changes are part of this audit. Sessions 2 and 3 own evaluation and reliability tooling on separate branches.
- Use seeded average points as the local baseline, not chip count. Before optimising or submitting, check the emailed info pack or organiser for authoritative final scoring, field/table count, and any tie-break or seating policy. The public sources do not settle the discrepancy.
- Confirm accepted packaging and resources, allowlist enforcement, production Python/NumPy versions and timing on the official uploader/runner when available. Leave margin below the nominal 1ms; use local wall measurements as diagnostics, not proof of server compliance.
- At the 4:15pm reveal, review the official diff and re-audit the impacted rules, then rerun the pinned baseline against the new revision before changing assumptions. Preserve the old pin and measured reference for comparison. No blocker to local development; no production-parity claim.

[kit]: https://github.com/KernlDigital/all-in-kit/tree/5b2b58fe4558e87c3bc6c4835041a9321900a8db
[liv]: https://poker.kernldigital.com/liverpool
[home]: https://poker.kernldigital.com/
