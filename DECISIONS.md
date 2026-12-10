# Shared decisions

Newest entries first. Each entry records the decision, why it was made, and what would reopen it.

## 2026-12-09 — HQ rulings on the first strategy experiment (E1) and the bounded override

Source: HQ's re-review of PR #6 at `cd96aa9` ([comment 7561273551](https://github.com/owenl-hk/all-in-project/pull/6#issuecomment-7561273551)). Applied in `ARCHITECTURE.md` v1.4, §12. No strategy is implemented by this entry.

**Decisions:**

1. **Q-O7: a narrow decision-level override.**
   - **Scope.** On exact, action-closing cap-hand spots, a validated override may replace the starter's action. The unmodified starter stays the fallback. A sparse full-table result is still unresolved, and it can coexist with a validated override.
   - **The rule.** Freeze a plausible set of opponent ranges and odds uncertainty on development data, with independent held-out checks, card removal and ties. Against the starter's actual legal action, the other action's expected official points must be strictly higher throughout that set, allowing for numerical and estimation error.
   - **When the starter acts.** If the sign changes across the set, the odds lack support, the gain is tied, or settlement is ambiguous, the starter acts.
   - **Requirements before it is proposed:**
     - zero regret on exact oracle fixtures at the stipulated odds, where exact ties accept either action;
     - clean matched runs;
     - validated latency and startup;
     - identical behaviour outside the specified spots.
   - **Investigating first.** Material held-out regressions, or evidence that the odds model is wrong, are investigated before it is enabled.
   - **No verdicts from luck.** A lucky or unlucky realised outcome on the disagreement subset cannot certify or veto the action.
   - **Reporting.** Conditional fixture and model evidence is reported separately from full-table strength. L vs C and override vs starter are counted separately.
   - **Validation.** If the bounded override and raw L choose differently, the actual starter-plus-override artefact is validated as its own frozen arm before it is proposed for competition.
   - **Entry.** Owen retains the entry decision.
2. **K_min = 30, as a sparse-reporting threshold only.**
   - **The count.** Count distinct, independent paired tables with an actual disagreement, for each contrast reported. Fewer than 30 is "unresolved (sparse)".
   - **At 30 or more,** report the paired interval, and apply the predeclared full-table rule for any strength claim.
   - **The run budget** is fixed before seeing results. Never run until 30 events arrive, and never infer power from 30.
3. **E4's gate is accepted for a later experiment, with a deployable class definition.**
   - **The class.** Predeclare hands remaining, relative position and observable state. Stated opponent policies are used only for offline sensitivity tests.
   - **Hold-outs.** Hold out seeds and a plausible opponent family.
   - **Passing.** The paired lower bound of the candidate action's point advantage over the incumbent's must be positive in each prespecified variant used to justify the class. A reversal or an unresolved variant keeps the class exploratory.
   - **Scope.** E4 does not enter E1, and opening E4 does not promote it.
4. **E1 covers preflop and river only.**
   - **Conditions.** A validated win/tie/loss source for the street, a closed call, and settlement uniquely determined for every seat under fold, win, tie and loss.
   - **Flop and turn** count as `no_odds` and use the starter. No new equity engine is required to start the fixtures.
   - **Frozen seats.** The other five seats are frozen across paired runs, including any self-play pool.

**Why:** E1's eligible spots are rare, and each is a showdown gamble, so a full-table result will usually be sparse. Point values on these spots are exact given the odds. Near break-even, though, the right action depends on odds no single range estimate settles. PR #7's balanced fixture with 2% ties breaks even at 51.4294% wins: call minus fold is −0.0880 points at 51% and +0.1170 at 52%. The override therefore acts only where the answer holds across the whole frozen set, and is judged on conditional evidence rather than realised luck.

**Reopen when:**
- the twist changes scoring, the hand cap or settlement;
- Check S fails;
- held-out checks show the odds set does not cover real opponents;
- Owen changes the entry process.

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
