# Shared decisions

Newest entries first. Each entry records the decision, why it was made, and what would reopen it.

## 2026-12-11 — Port V2 to ace-to-five for the quick build

**Decision:** Regenerate the ranking and starting-hand equity data for the revealed rule, leaving V2's betting and opponent reads intact. Validate the ZIP against the final kit in a separate checkout without moving the pinned vendor submodule.

**Why:** The high-hand values and the practice lowball flush treatment do not apply to ace-to-five. Keeping the strategy fixed limits the changes that need validating under the quick-build deadline.

**Reopen when:** Fresh paired results or the runtime checks show a reason to change the strategy or evaluator.

## 2026-12-11 — HQ hands out every job from one message

**Decision:** Owen pastes the secret rule to HQ once. HQ then sends Devin its job on pull request #10, messages the Claude chat that wrote the bot, and puts ChatGPT's prompt into its chat. If Devin hasn't posted `START` by 16:20, Owen pastes the rule into Devin's own chat. HQ reads the code in any ZIP from a chat before running it. Uploads, and the choice of which bot to enter, stay with Owen. A new version replaces one that already passes only if it wins on at least 1,000 fresh tables with the 95% interval above zero.

**Why:** Owen asked for the jobs to go out as soon as the rule drops. In Friday morning's practice Devin started 15 seconds after the rule, and two separate builders each had a bot that beat the new starter within 6 minutes. Code from a chat runs with the account's own permissions, so it has to be read first. In the practice, one change looked 1.6 points better over 400 tables, then 0.9 over 1,000 and level in a separate run of 2,000.

**Reopen when:** A chat can't be reached from the venue laptop, or Owen wants to send the jobs.

## 2026-12-10 — Build Friday's bot from Claude Opus's, quick version first

**Decision:** Once the twist is known, adapt Claude Opus's bot with the starter fallback (`0c2cee8`). The second Devin's bot is the backup. Get a quick version playing before starting a full one. Replace the 500 µs speed target with a limit of 5% of moves after the flop over 1 ms on Linux. Owen still decides on the day whether any bot replaces the starter.

**Why:** It led every line-up that included the other rivals in HQ's four-way contest. It also stayed ahead of ChatGPT's bot in simulations of a server up to three times slower than Devin's. It loses to ChatGPT's bot against the easy house bots, by about 4 points a table on Devin's seeds. In the three-card practice a quick version took 4 minutes and scored far above the starter. The evidence is in `rivals/README.md` on `hq/friday`.

**Reopen when:** The bot check shows the released rules break it beyond a quick repair, or the server proves much slower than Devin's machine.

## 2026-12-10 — Friday's first upload is the official starter

**Decision:** Owen confirmed that the official starter goes in first as the safety upload. If HQ has not named a file by 16:35 on Friday, Owen uploads the starter without waiting. A tested better bot can replace it until the 18:00 lock. This does not approve entering the challenger, which Owen decides on Friday.

**Why:** A working entry is in place early, so an unfinished adaptation or an unavailable HQ cannot leave the team without one.

**Reopen when:** The organisers change the upload rules or schedule, or the updated starter fails its smoke test.

## 2026-12-09 — Pair benchmark arms through the pinned official simulator

**Decision:** Use the pinned kit's local match runner and scores for both benchmark arms. Replace only entrant 0 and pair results by seed and table. Keep official local limits as the default; use separately labelled `seeded-replay` with relaxed wall-clock limits only to check outcomes.

**Why:** This shares the opponents, seat draws and deal schedule without duplicating the official rules or scoring. Local timeouts depend on elapsed subprocess round-trip time, so identical seeds cannot guarantee identical actions under official limits. Replay does not establish competition performance.

**Reopen when:** The upstream kit changes its match interface or scoring, or representative server timings become available.

## 2026-12-09 — Phase-one research

Owen authorised the mathematical investigation and an experimental plan. The pre-twist research uses the pinned kit's average points per table as its primary endpoint. The organiser delegates scoring to the participant rules, and the executable scorer implements place awards and a hand-cap settlement. Reopen the endpoint and affected experiments when the twist arrives. Candidate selection and implementation are pending experimental evidence and team review.

## 2026-12-09 — Pin the pre-twist engineering baseline

**Decision:** Use the pinned official kit and unmodified starter as the known-working local reference. Use mean finishing-place points for local comparisons, without assuming the final event uses the same ranking.

**Why:** [The engineering audit](ENGINEERING_REPORT.md) reproduced the official run and identified a conflict between the simulator's points and the organiser homepage's chip-count wording.

**Reopen when:** The organiser confirms final scoring, the event-day twist changes any rule, or the kit pin changes.

## 2026-12-09 — Repository setup only

**Decision:** The repository starts as a coordination scaffold only. No poker strategy, bot architecture or implementation is included.

**Why:** Owen explicitly limited the initial task to repository setup.

**Reopen when:** Owen instructs the team to begin research, architecture or implementation.

## 2026-12-09 — Official kit tracked as a submodule

**Decision:** The official starter kit is pinned as an unmodified git submodule at `vendor/all-in-kit` rather than copied into this repository.

**Why:** This keeps upstream files separate and makes upstream updates explicit, reviewable pin moves.

**Reopen when:** The upstream repository changes its distribution method or the competition organisers instruct teams to use a different update process.

## 2026-12-09 — Branch-based multi-agent collaboration

**Decision:** ChatGPT, Claude and Devin contribute through separate branches and pull requests, with primary file ownership defined in `AGENTS.md`.

**Why:** This preserves a private shared workspace while avoiding conflicting concurrent edits.

**Reopen when:** Owen chooses a different access or review process.
