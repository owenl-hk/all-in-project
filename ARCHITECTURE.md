# Architecture

Owner: Claude, as defined in `AGENTS.md`.

**Status: v1 proposal, 2026-12-09.** Nothing here is approved until Owen accepts it and the decisions in [§14](#14-proposed-decisions) are recorded in `DECISIONS.md`. Implementation has not started (AGENTS.md rule 1). This document specifies *what* Devin builds and *how it is proven*. It deliberately contains no strategy code.

Kit pin: `5b2b58fe4558e87c3bc6c4835041a9321900a8db`. Every `file:line` reference is to `vendor/all-in-kit` at that pin unless it says otherwise. Measurement scripts are in [`experiments/spikes/`](experiments/spikes/README.md).

| § | Contents |
| --- | --- |
| [0](#0-summary) | Summary and recommendation |
| [1](#1-verified-rules-and-constraints) | Verified rules and constraints |
| [2](#2-measurements-behind-the-design) | Measurements behind the design |
| [3](#3-design-principles) | Design principles |
| [4](#4-architecture-decisions) | Architecture decisions: alternatives, trade-offs, justification |
| [5](#5-module-architecture) | Module architecture and repository layout |
| [6](#6-interface-contracts) | Interface contracts |
| [7](#7-data-structures) | Data structures |
| [8](#8-computation-and-memory-budgets) | Computation and memory budgets |
| [9](#9-algorithmic-assumptions-needing-mathematical-validation) | Algorithmic assumptions needing mathematical validation |
| [10](#10-testing-and-benchmarking-requirements) | Testing and benchmarking requirements |
| [11](#11-failure-modes-and-fallback-behaviour) | Failure modes and fallback behaviour |
| [12](#12-implementation-milestones-and-twist-runbook) | Implementation milestones and twist runbook |
| [13](#13-unresolved-questions) | Unresolved questions (ChatGPT, Owen and organisers, Devin) |
| [14](#14-proposed-decisions) | Proposed decisions |

---

## 0. Summary

**Recommendation: a table-driven hybrid with bounded refinement.** Every decision runs in three steps:

1. **Baseline.** First produce a cheap, legal baseline action from precomputed tables: preflop charts, push/fold priors and hand-strength rules.
2. **Refinement.** Refine that action only while a CPU-time deadline allows. The refinements are:
   - exact ICM on tournament points;
   - exact river equity;
   - small, budgeted Monte Carlo on the flop and turn;
   - adjustments from per-seat opponent frequencies.
3. **Fallback.** A guard falls back to a pure-Python rule policy if anything fails.

There is no real-time search, no offline CFR blueprint and no learned model ([AD-1](#ad-1-decision-architecture)).

Why this shape, in one line each:

- **The clock is tighter than it looks.**
  - The 1 ms server budget is CPU time for the whole bot process. That includes the harness's own JSON decoding, which costs 13–93 µs on our fastest machine and grows with the hand history.
  - A single full garbage collection costs 0.85–1.6 ms ([§2](#2-measurements-behind-the-design)).
- **Overrunning is worse than folding.**
  - Late work carries into the next decision.
  - 10 ms of CPU on one request kills the process.
  - Three deaths retire the bot for the table (`runner.py:9–11,57–64,523–545`).
- **The objective is placement points, not chips.**
  - Exact ICM costs 22 µs with the subset dynamic programme we measured.
  - The kit's own recursive ICM costs 1.4 ms, and it can't be imported at runtime anyway.
- **Most decisions are shallow.**
  - Against the house bots, 36% of decisions are at ≤15 BB effective, and the median is 16 BB by blind level 4.
  - 61% of tables reach the hand cap, mostly with two survivors, where points are linear in chips.
  - So push/fold play and ICM correctness carry more weight than deep postflop play.
- **Information is thin.**
  - Bots never see showdowns, only the current hand's history and seat numbers.
  - Each table starts a fresh process, so all opponent modelling is per table and built from small samples.
- **Time is short.** About 48 hours remain until lock-in, plus a 105-minute twist window. The design must be simple and parameterised, and every milestone must be submittable.

**Top risks, highest first:**

1. Timeouts or process deaths on a slower server.
2. The twist invalidates assumptions.
3. Optimising the wrong objective: the homepage says "Most chips wins", the kit scores placements.
4. The upload format is not accepted.
5. Misjudged all-in decisions under ICM.
6. Over-fitting to house bots.

---

## 1. Verified rules and constraints

### 1.1 Sources and precedence

1. **Organiser rules page** (<https://poker.kernldigital.com/rules>, "Official rules", last updated 4 Dec 2026, read 2026-12-09).
   - §3.2–3.3 say the information pack carries the bot interface, the starter and the game rules.
   - §4.2: "The game rules decide places."
2. **The kit** at the pin (README and source). This is the game rules as distributed. The source is the operational truth for the local simulator. The server launcher and upload checker are not public (`cli.py:9–12`).
3. **The organiser homepage and event page.** They say "10,000 games. Most chips wins." This conflicts with the kit's placement points. It is unresolved (Q-O1) and handled by making the utility switchable ([AD-3](#ad-3-utility-objective)).
4. **`RULES.md`, `ENGINEERING_REPORT.md` and `RESEARCH.md`.** These are Devin's audit (merged in #4) and the phase-one research (merged in #5). The research cites the organiser's 4 December participant pack for the event-night schedule. `DECISIONS.md` records kit average points per table as the pre-twist endpoint.

This section restates what the architecture depends on, plus the facts from source that those files did not yet hold. The latter are appended to `RULES.md` per AGENTS.md rule 3.

### 1.2 Bot interface

| Topic | Verified fact | Source |
| --- | --- | --- |
| Entry class | The file must define **exactly one** subclass of `allin.bot.Bot`; only classes whose `__module__` is the bot file count. The harness constructs it with no arguments. | `loading.py:34–43`, `harness.py:168–175` |
| Sibling modules | The bot's folder is inserted at `sys.path[0]`, so sibling modules import. A sibling named like a standard module (`random.py`, `types.py`, `numbers.py`) would shadow it for every later import, including numpy's. | `loading.py:27–28` |
| Interpreter | Locally the bot runs as `python -I -B -m allin.harness BOT_FILE`: isolated mode (no `PYTHON*` variables, no user site) and no `.pyc` writes, so our modules are compiled from source at every process start. | `runner.py:285–292` |
| Imports | Allowed: standard library, `allin`, `numpy` (`README.md:49`). The sandbox has no PokerKit (`harness.py:1–5`). | see right |
| Usable kit modules | Safe: `allin.bot`, `allin.cards`. Also pokerkit-free, but unneeded: `allin.protocol`, `allin.loading`, `allin.house`. **Not importable** at runtime: `allin.hand`, `allin.table`, `allin.scoring`, `allin.local`, `allin.runner`, `allin.cli`, which import PokerKit directly or transitively. The kit's ICM (`allin.scoring.icm`) is therefore unavailable to the bot. | `hand.py:19`, `table.py:10`, `scoring.py:14` |
| State | `GameState` fields are as listed in `bot.py:58–79`. Tuples are indexed by seat. Knocked out: stack 0 and `in_hand` False. All-in: stack 0 and `in_hand` True. | `bot.py:58–79` |
| History | Covers **this hand only**, excluding blinds. It records the *legalised* action: a free call appears as a check, a clamped raise appears as its legal amount, and timeouts and deaths appear as ordinary folds or checks. Calls, checks and folds carry amount 0. | `bot.py:79`, `hand.py:165–176` |
| Showdowns | **Never visible.** `GameState` has no field for other players' cards or results, and a bot receives a state only on its own turn. After its last action in a hand, the bot's only evidence is the stack changes it sees in the next hand. | `bot.py:58–79`, `hand.py:136–159` |
| Actions | `fold`, `check`, `call`, `raise_to(total for the street)`. | `bot.py:24–46` |
| Legalisation | Call when free becomes a check (no note). Fold when free becomes a check (`ADJUSTED`). **Check facing a bet becomes a fold** (`INVALID`). A raise outside the range is floored and clamped (`ADJUSTED`). A raise when raising isn't allowed becomes a call or check (`ADJUSTED`). A non-`Action` reply becomes a fold or check (`INVALID`). | `hand.py:215–252` |
| Positions | The button moves to the next seat with chips. The small blind is the first seat with chips after the button. **Heads-up, the button posts the small blind.** No antes. | `table.py:75–82`, `hand.py:105–120` |
| Wire limits | Replies ≤1,024 bytes, requests ≤1 MiB. Prints go to stderr, and 64 KB is kept per process. | `protocol.py:26`, `harness.py:23`, `runner.py:66` |

### 1.3 Runtime lifecycle

On `start`, inside one fresh process (`harness.py:165–184`):

1. `random.seed(start_seed)`.
2. Import the bot file. **Module-level code runs once per process.**
3. Construct a **spare** instance and call `act` on three synthetic states, with exceptions ignored (`harness.py:78–150`). All three are seat 3, `As Kd`, hand 1:
   - preflop, facing the big blind;
   - flop, facing a bet;
   - river, with checking free.
4. `gc.collect()`.
5. `random.seed(start_seed)` again.
6. Construct the **real** instance and reply `ready`.

The startup allowance is 1 s of CPU on the server and 5 s of wall time (`runner.py:62–63`). Locally only the wall limit applies.

- **Per table.** Each table gets fresh processes (`local.py:153`), and the local runner reseats every table (`local.py:148–149`). There is **no memory across tables**, and seat numbers mean something only within one table.
- **Restart.** After a death, a new process starts at the bot's first decision in a later hand, seeded `seed + deaths`. It pays full startup again and its memory is gone (`runner.py:331–335`).

### 1.4 Decision timing contract

- **What is charged.** CPU of the bot process from just before it is resumed until it is paused after replying (`runner.py:344–362`). This covers:
  - reading the request;
  - JSON decoding and `state_from_json`;
  - `act`;
  - encoding the reply (`harness.py:159–194`).
  - Whether the server counts the CPU of every thread is not public (Q-O3), so we assume it does.
- **Limits.** 1,000 µs of CPU (`runner.py:57`) and a 20 ms wall backstop (`runner.py:58`).
- **Overrun.** The move is given up: a fold, or a check if checking is free. The process is paused, and its unfinished work resumes at the next decision and **counts toward it** (`runner.py:9–11,366–371`).
- **Stuck means death.** The bot dies if its oldest unanswered request has used ≥10 ms of CPU on the server (≥250 ms of wall time locally), or if 10 requests are unanswered (`runner.py:59–61,523–533`).
- **Exceptions are not deaths.** The harness replies with an error and the engine folds or checks (`harness.py:185–192`, `runner.py:372–373`).
- **After a death.** The bot gives up the rest of the hand and restarts next hand. After 3 deaths it is retired and checks or folds for the rest of the table (`runner.py:329–330,535–545`).
- **Local timing is not compliance evidence.**
  - `allin play` charges wall time, including engine-side encoding, pipes and scheduling (`runner.py:100–105,167–168`).
  - The starter bot (about 14 µs of `act` work) recorded 16 timeouts in 30 tables on machine A and 9 in 100 tables on Devin's machine.
  - Local timeout counts are therefore noise, not evidence of compliance.

### 1.5 Game and scoring

- Six seats, 2,000 chips each, the published blind schedule, 25 hands per level, and a cap of 200 hands (`table.py:13–32`).
- Points are 40/25/15/10/6/4 (`scoring.py:16`).
  - Knocked-out bots are placed by elimination hand.
  - Simultaneous knockouts are ordered by start-of-hand stack, with equal stacks splitting the points.
  - Survivors at the cap share the open places by Malmuth–Harville ICM on their final stacks (`scoring.py:19–66`).
- Facts derived from these rules, which the design relies on:
  - There are 12,000 chips in play. At level 8 (200/400) the whole table holds 30 BB.
  - **With two survivors, ICM pays 25 + 15 × (own chips ÷ total chips).** That is linear, so heads-up decisions are exactly chip-EV under the terminal rule. ICM pressure (concavity) exists only with three or more survivors.
  - The average is 16.67 points per seat.

### 1.6 Submission and conduct

- **Format.** A `.py` file, or a zip of up to 4 MB with `bot.py` at the top. Each upload is checked. The newest passing upload plays practice tables until 18:00, when it is locked (`README.md:54–56`).
- **Timing.** The twist is revealed at 16:15 and uploads open at 16:30. That leaves **105 minutes from twist to lock-in** (`README.md:56–60`). The participant pack, as cited in `RESEARCH.md` and `RULES.md`, adds that **the public board freezes at 17:30**. Practice standings are therefore observable only until then.
- **Prebuilt tables are encouraged.** `README.md:48` says to "build big tables beforehand and ship them as files next to your bot."
- **Conduct.** Rules page §5.1 disqualifies teams for interfering with tournament systems or seeking an unfair advantage, and §4.3 says winners' code is reviewed. The design therefore uses **no filesystem persistence across tables, no network and no probing of the sandbox**, even if they turn out to be possible.

### 1.7 Not verifiable from public sources

The following are listed with owners in [§13.2](#132-for-owen-and-the-organisers):

- Server CPU, OS, Python and numpy versions.
- The memory limit.
- Whether process CPU counts threads.
- Whether zip subfolders and data files are extracted.
- What the upload check runs.
- Whether practice results or logs are visible to teams.
- How many final tables there are and how seats are drawn.
- Whether house bots fill seats.
- The "most chips" scoring wording.

---

## 2. Measurements behind the design

**Machine A** is an Apple A18 Pro (6 cores) running macOS, with CPython 3.11.18 and 3.15.2 and numpy 2.4.6.

- These numbers come from one fast core. The server may be slower, and Devin must re-run them on the Linux x86 machine ([§13.3](#133-for-devin-engineering-measurements)).
- Every cost quoted elsewhere in this document is either a measurement from this section or explicitly labelled an **estimate**.

**M1. Harness overhead per decision** (decode, `state_from_json`, reply encode; µs best / median):

| Moves in history | 0 | 10 | 25 | 40 |
| --- | ---: | ---: | ---: | ---: |
| CPython 3.11 | 12.7 / 13.7 | 25.7 / 30.1 | 41.9 / 42.2 | 65.9 / 92.8 |
| CPython 3.15 | 20.9 / 21.1 | 34.7 / 35.9 | 56.9 / 59.4 | 78.2 / 78.4 |

History length at a bot's decisions in M8: p50 3, p99 16, max 29 moves. Model used below: H(h) ≈ 13 µs + 1.3 µs × h on machine A with 3.11.

**M2. Garbage collection.** A full `gc.collect()` with numpy imported took 853 µs on 3.11 (19,342 tracked objects) and 1,628 µs on 3.15 (22,301 objects). After `gc.freeze()` it took about 0.1 µs.

**M3. Startup.** Interpreter, harness imports and `import numpy` together cost about 50 ms of CPU on 3.11 and about 80 ms on 3.15 (user + sys, 10 ms resolution).

**M4. numpy dispatch.** About 0.3–1 µs per call on arrays below roughly 10,000 elements. A fancy index of 1,000 entries into a 60,000-entry table costs 0.8 µs. Below roughly 10,000 elements, **cost scales with the number of numpy calls, not array size.**

**M5. Monte Carlo showdown spike.** This measured cost only: the lookup tables were random. The pipeline was:

1. pooled dealing;
2. rank-key sum;
3. `searchsorted`;
4. the flush path.

CPU µs, median / p99, on 3.11, flop:

| Opponents | n = 250 | n = 500 | n = 1000 |
| --- | ---: | ---: | ---: |
| 1 | 109 / 130 | 180 / 204 | 324 / 364 |
| 2 | 160 / 209 | 267 / 333 | 471 / 635 |
| 5 | 310 / 902 | 523 / 972 | 944 / 1,090 |

Preflop and river costs were similar, and 3.15 was 5–35% slower. The standard error of a Monte Carlo equity is at most 0.5/√n, which is ±6.2 percentage points at 95% for n = 250 and ±3.1 for n = 1,000.

**M6. ICM.**

| Implementation | Cost |
| --- | --- |
| Kit recursive `allin.scoring.icm`, 6 players | 1,449 µs median (3.15) |
| Vectorised over all 720 finishing orders | 78 µs per stack vector |
| **Subset dynamic programme** (2ⁿ subsets) | 22 µs for 1 vector, 30 µs for 4, 39 µs for 12, 46 µs for 32 (6 players, 3.11); ≤18 µs for ≤4 players |

The subset programme matches the kit to within 4e-14 on 300 random tables of 2–6 players.

**M7. Clock reads.** `time.process_time_ns()` costs about 300 ns and `time.thread_time_ns()` about 190 ns.

**M8. Field profile.** 300 in-process tables, with the starter in one seat against `tag,tag,caller,caller,random` (seed 7):

- **Hand cap.** 182 of 300 tables (61%) reached the cap: 150 with two survivors and 32 with three. Other runs agree: Devin's run had 65 of 100, and the CLI run here had 21 of 30.
- **Decisions.** The bot made a median of 232 decisions per table, with a maximum of 567.
- **Street mix.** Preflop 54%, flop 17%, turn 15%, river 14%.
- **Effective stack at the bot's decisions, by blind level:**

  | Level (hands) | 1 (1–25) | 2 | 3 | 4 (76–100) | 5 | 6 | 7 | 8 (176–200) |
  | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
  | Median effective BB | 97 | 60 | 34 | 16 | 11 | 10 | 7 | 6 |
  | Share ≤15 BB | 4% | 7% | 12% | 45% | 69% | 80% | 93% | 100% |

  Overall, 36% of decisions are at ≤15 BB and 49% at ≤25 BB.

Caveat: two calling stations and a random bot bust quickly, and the event field will differ. M8 is used only to prioritise work.

---

## 3. Design principles

- **P1. Robustness first.** Points per table have a standard deviation of about 7.7–8.7 (from the CLI's 95% margins), so a 1-point strategic edge needs hundreds of tables even to measure. By contrast, one timeout facing an all-in with a strong hand, or one retirement, can cost whole places. Priority order:
  1. Never kill the process.
  2. Never time out.
  3. Never misjudge an all-in under ICM.
  4. Everything else.
- **P2. Answer first, think second.**
  - A legal baseline action exists within the mandatory path (≤150 µs on machine A, [§8](#8-computation-and-memory-budgets)).
  - All other work is optional, admitted by deadline, and can be skipped without changing legality.
- **P3. Exact or precomputed beats sampled**, wherever the budget allows.
- **P4. Optimise expected tournament points**, through a utility function that a configuration switch can change.
- **P5. Stateless core.**
  - A decision is correct from `GameState` alone, and memory only adjusts it.
  - So the spare instance, restarts and lost memory are all harmless by construction.
- **P6. One home for each changeable rule.** Every rule the twist could change lives in exactly one place: configuration, the adapter, the action builder or the utility function.
- **P7. Every milestone ships.** A better bot only ever replaces a working one.
- **P8. No adoption without independent checks.**
  - Nothing from research is adopted without an independent check and a paired benchmark. That covers this document's assumptions as well as ChatGPT's results.
  - [§9](#9-algorithmic-assumptions-needing-mathematical-validation) lists the checks.

---

## 4. Architecture decisions

Each decision lists the alternatives considered, the trade-offs, the choice made, and what would reopen it.

### AD-1. Decision architecture

| Criterion | A. Rule heuristics | B. Offline CFR blueprint with abstraction | C. Runtime search or large Monte Carlo per decision | **D. Table-driven hybrid with bounded refinement** | E. Learned policy (neural net or RL) |
| --- | --- | --- | --- | --- | --- |
| Mathematical feasibility | Trivial, with no notion of optimality | 6-max NLHE blueprints need thousands of core-hours (Pluribus: reported 8 days on a 64-core server). Standard solvers don't model ICM, a 200-hand cap and rising blinds. | Equity is easy, but multi-street EV still needs opponent models | Push/fold, ICM and equity tables are well understood. Postflop uses explicit approximations ([§9](#9-algorithmic-assumptions-needing-mathematical-validation)). | Feasible in principle, but no training data or simulator time |
| Cost per decision | About 10–30 µs | Bucket mapping (suit isomorphism, abstraction lookup) in Python, estimated 50–200 µs. Storage is capped at 4 MB. | 300 µs to >1 ms (M5) | 60–330 µs, bounded by admission control | Small MLP, estimated 10–50 µs |
| Time predictability | Excellent | Good | **Poor:** M5's p99 tails reach 2–4× the median | Good | Good |
| Correctness and testability | Easy | Hard to verify in 48 hours | Medium | High: every table and module has an oracle ([§10](#10-testing-and-benchmarking-requirements)) | Low (opaque) |
| Buildable by lock-in | Yes | No | Partly | Yes, in submittable stages | No |
| Twist adaptability | High | Very low (needs a re-solve) | High | High: rules come from configuration and the state, and the runtime EV path covers stale tables | Very low (needs retraining) |
| Plausible strength | Low against competent bots | High in principle | Medium | Medium–high against a student field (assumption A13) | Unknown |

**Decision: D.** A becomes Tier 0, the fallback inside D. A bounded slice of C (small Monte Carlo) is one of D's refinements.

**Reopen if** the twist removes the time limit, or if practice results show the field is strong enough that postflop depth dominates.

### AD-2. Time control

| Option | Trade-off |
| --- | --- |
| (a) Fixed work per decision, tuned offline | Deterministic and simple, but blind to a slower server and to history-dependent harness cost |
| **(b) Anytime: a CPU-time deadline, stage admission control and a startup speed calibration** | Adapts to the machine. Needs careful stage sizing, because a numpy call can't be interrupted. |
| (c) Adaptive sample counts from rolling averages | Reacts only after a timeout has already happened |

**Decision: (b) in competition mode, (a) in benchmark mode.** Benchmark mode uses fixed sample counts and no deadline, so seeded runs replay exactly.

- **Deadline.** At the start of `act`, the controller reads `process_time_ns()` and sets:

  ```
  deadline = t0 + charged_target − H_est(len(history))
  ```

  `charged_target` is 500 µs, half the limit. The harness estimate H is fitted from M1 and refined online.

- **Stage admission.** The mandatory path must fit even at r = 3 (for example, 150 µs on machine A becomes ≤450 µs at r = 3). Each optional stage runs only if `now + predicted_cost × r ≤ deadline`. Here r is the speed ratio measured at import:
  - time a fixed reference workload five times and take the minimum;
  - divide by the machine-A figure stored in the data manifest;
  - clamp to [0.5, 5];
  - if r > 3, enter slow mode and run the mandatory path only.
- **Stage size.** Every optional stage is a bounded batch, for example Monte Carlo in chunks of 64 samples, with a worst case of at most 120 µs on machine A, so no single call can overrun.
- **Online harness estimate.** The process is paused or blocked between decisions. So `process_time` at the start of this `act`, minus `process_time` at the end of the last one, measures pure harness and GC overhead. The controller uses that to refine H_est.

**Reopen if** Devin's Linux measurements show that r does not predict stage costs within ±30% (A15).

### AD-3. Utility (objective)

| Option | Trade-off |
| --- | --- |
| Chip EV | Exact heads-up (see [§1.5](#15-game-and-scoring)); wrong with three or more players, where busting costs placement |
| **Exact Malmuth–Harville ICM on points (subset dynamic programme)** | Exact at the cap. Ignores blind pressure, hands remaining and skill before the cap. Costs 22 µs (M6). |
| ICM with a horizon adjustment or Future Game Simulation | Better before the cap. Simulation is too costly at runtime; a cheap horizon correction would need validation. |
| Blend of chip EV and ICM | Ad hoc unless it is fitted |

**Decision: exact ICM is the utility U(stacks).**

- It is computed over the survivors only, with payouts `POINTS[:survivors]`. Places for busted seats are fixed, and simultaneous busts are ordered by start-of-hand stack, as in `scoring.py:37–66`.
- U is used directly for all-ins and large pots. For small pots the bot uses chip EV, because U is locally linear there.
- Heads-up, U reduces to chip EV exactly.
- Configuration selects `utility ∈ {icm, chips}` and the payout vector. That covers the "most chips" reading and any scoring twist.
- Future Game Simulation is kept as an **offline** tool for validating charts (Q1).

**Reopen if** Q1 shows plain ICM misranks push/fold decisions in more than 5% of spots.

### AD-4. Hand evaluation

| Option | Trade-off |
| --- | --- |
| `allin.cards.category` | Returns the category only, with no kickers, so it can't compare showdowns. Pure Python. Useful only for Tier 0. |
| PokerKit | Forbidden at runtime. It is the **test oracle**, because the engine's showdowns use it. |
| **Shipped lookup tables with two entry points: scalar pure Python and vectorised numpy** | Tables of about 320 KB need a build step and exhaustive tests |
| Perfect-hash 7-card table (Two Plus Two style, about 130 MB) | Too big for a 4 MB package and too slow to build at startup |

**Decision: one evaluator design with two entry points.**

- **Card ids.** A card is `4·rank + suit`.
- **Non-flush hands.** Use a rank-key sum, where the keys make 7-card rank multisets unique. Look it up in the 49,205-entry rank-multiset table, with `searchsorted` for batches and a dict for scalars.
- **Flushes.** A suit-key sum detects them, and a 13-bit mask indexes an 8,192-entry table.
- **Output.** Values are comparable integers, with 7,462 distinct classes.

### AD-5. Equity estimation

| Street | Decision | Rejected alternative and why |
| --- | --- | --- |
| Preflop | Precomputed tables: equity against k random hands (169 × 5) and the heads-up class-against-class matrix (169 × 169). Equity against a weighted range is one weighted average with class-level card-removal counts (A8). | 1,326 × 1,326 combo matrix: 3.5 MB as uint16, too big for the package |
| Flop and turn | Budgeted Monte Carlo against sampled ranges: about 256 samples heads-up, in chunks of 64, admitted by deadline. A feature estimate (made hand plus outs) is used when the budget is short. | Suit-isomorphic flop tables: 1.3M+ entries and complex canonicalisation. Reconsider only if Q5 shows Monte Carlo noise is costly. |
| River | Exact enumeration against a weighted range of ≤1,081 combos. Use the precomputed board rank and suit keys, plus a per-combo key table, then one vectorised lookup. **Estimate: 30–60 µs**, to be measured. | Monte Carlo: unnecessary on the river |
| Multiway (three or more active) | Combine heads-up equities by an approximation that Q4 validates, or run small-n Monte Carlo when admitted | Exact multiway enumeration: unaffordable |

### AD-6. Preflop and short-stack policy

Regimes are chosen by effective stack in big blinds. The boundaries are configuration values, to be validated as A3.

| Regime | Policy |
| --- | --- |
| **Deep** (≥25 BB) | Chart lookup by scenario (unopened, facing limps, facing an open, facing a 3-bet, facing a 4-bet or all-in), position and depth bucket, then opponent adjustments |
| **Shallow** (12–25 BB) | The same charts, plus open-shove and 3-bet-shove options |
| **Push/fold** (≤12 BB) | Shove-or-fold and call-or-fold decisions computed at runtime (details below the table) |

In the push/fold regime the bot computes a **best response** to assumed opponent calling ranges:

- Expected utility is computed from one ICM batch of at most 12 stack vectors, about 40 µs (M6).
- The calling ranges start as priors from offline Nash/ICM charts (Q2), adjusted by the opponent model.
- **Why not a pure chart:** stacks across six seats are continuous, so no chart can index every configuration. The EV check is exact given the equities and the calling assumptions. The charts remain the prior and the fallback.

### AD-7. Postflop policy

| Option | Trade-off |
| --- | --- |
| Rule tiers by made-hand category | Cheap, but blind to the opponent's range and to pot odds |
| **Equity thresholds with one-street EV sizing** | Explicit, testable approximations (A10) |
| Full multi-street EV tree | Unaffordable, and needs a model of opponents' future actions |

**Decision: equity thresholds with one-street EV sizing.**

- **Inputs:**
  - equity against the estimated range or ranges (AD-5);
  - draw features;
  - stack-to-pot ratio;
  - pot odds;
  - position;
  - who has the initiative;
  - the number of active opponents;
  - the opponents' fold-to-bet frequencies.
- **Actions.** The bot chooses from a small discrete set: {check or call, fold, ⅓ pot, ⅔ pot, pot, all-in}.
  - Each bet size b is scored by one-street EV: `f(b)·pot + (1 − f(b))·(eq_called(b)·(pot + 2b) − b)`.
  - `f` is the fold probability from the opponent model.
  - `eq_called` is the equity against the range that continues.
- **Commitment.** A stack-to-pot ratio rule decides when to commit.
- **Large pots.** All-ins and calls of large bets are scored with U (AD-3).
- **Determinism.** Decisions are deterministic given their inputs. Optional mixing uses a per-table seeded RNG.

### AD-8. Opponent modelling

| Option | Trade-off |
| --- | --- |
| None | Leaves value against callers and nits on the table |
| Population priors only | Robust, but adapts to nobody |
| **Per-seat frequency counts with Beta shrinkage, mapped to range width, fold equity and archetype flags** | Cheap (≤20 µs per decision, estimated), and degrades to the priors |
| Bayesian range updating over 1,326 combos per action | Costly. Badly misspecified against non-rational bots (`random` is not monotone in hand strength). No showdown feedback to correct it. |

**Decision: per-seat counts with shrinkage.**

- **Observations:** only the actions the bot witnesses before its own decisions, plus each seat's stack change from the previous hand, derived at the next hand ([§7.5](#75-opponent-model)).
- **Empty model:** the bot must play correctly with zero observations.

### AD-9. Packaging and repository layout

| Option | Trade-off |
| --- | --- |
| Single `bot.py` | Safest format, but no data files |
| **Zip, flat, with `aip_`-prefixed modules and a `.npz` data file** | Needs data files to be extracted beside `bot.py` (Q-O4). The prefix prevents shadowing standard modules. |
| Zip with a package subfolder | Subfolder extraction is unverified |
| Data embedded as base64 in a `.py` file | Works without data files, but under `-B` it is parsed and compiled at every start (to be measured) |

**Decision: flat zip, prefix `aip_`, data loaded with `np.load(…, allow_pickle=False)` and checked against a manifest.**

- The Tier 0 policy is also built as a single-file `.py` for emergencies.
- base64 embedding is plan B if the organisers reject data files.

### AD-10. Missing or corrupt data at startup

| Option | Trade-off |
| --- | --- |
| Raise at import | Only safe if the upload check runs in exactly the play environment, so that a broken upload is rejected and the previous one keeps playing. Otherwise the bot fails to start at every table: three deaths per table and bottom places everywhere. |
| **Degrade: start in Tier 1 or Tier 0** | Costs strength, not places |

**Decision: degrade at runtime.** Our pre-upload check (T5) **treats degraded mode as a failure**, so a broken package never leaves our hands. In degraded mode the bot writes one line to stderr, once per process.

### AD-11. Memory and garbage collection

**Decision:**

- **Load once.** Load and derive everything at import. Module-level code runs once per process, which counts against the 1 s startup allowance and not against any decision. Nothing loads lazily inside `act`.
- **Freeze the heap.** Call `gc.freeze()` at the end of `__init__`.
  - The real instance is constructed after the harness's `gc.collect()`.
  - So its freeze moves every object from import time out of the collector's scans (M2).
- **Allocate little per decision.**
  - Opponent counters are Python lists, because scalar increments on numpy are slower.
  - numpy is used only for batch maths.
- **No reference cycles in instance state.**
  - The spare instance's `__init__` also freezes the heap, which moves the spare into the permanent generation.
  - Reference counting still frees it when the harness drops it, but only if it holds no cycle.
  - With a cycle, the spare would leak for the life of the process. A T2 test asserts it is freed.
- **Single-threaded maths.**
  - The top of `bot.py` sets `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` to `"1"` before anything imports numpy. Idle BLAS threads would otherwise bill CPU to our process.
  - The hot path avoids BLAS-backed calls (`@`, `dot`, `einsum`) in favour of elementwise multiplication and sums. The ICM matmuls are rewritten or proven single-threaded.

**Rejected:** `gc.disable()` with manual collections. A leak would grow memory unchecked, and each manual collection costs time inside a decision. **Reconsider** if T3 shows gen-0 or gen-1 pauses above 50 µs.

### AD-12. Configuration and twist adaptability

**Decision:**

- **Read from the state, never from configuration:** seat count, blinds, stacks and the legal raise range.
- **Everything else changeable lives in `aip_config.py`:**
  - payouts;
  - the utility mode;
  - the hand cap and blind schedule;
  - the starting stack;
  - time budgets;
  - regime boundaries;
  - strategy thresholds.
- **Adapter tolerance.**
  - Unknown `GameState` attributes are ignored but recorded, which is how the twist is detected.
  - Missing or out-of-range fields return `Unsupported`, which routes the decision to Tier 0.
- **Tier 0's foundation.** Tier 0 uses only `GameState` and `allin.cards`. If the twist changes card rules and the organisers update `allin.cards`, Tier 0 inherits the change automatically.

---

## 5. Module architecture

### 5.1 Decision pipeline

```text
GameState ──► bot.TeamBot.act ── guard: try/except, per-module circuit breakers ─────────────────┐
                 │                                                                                │
                 ├─ aip_clock      t0, deadline = t0 + target − H_est(history), speed ratio r     │
                 ├─ aip_adapter    View ← cards, positions, betting replay, invariant checks      │
                 │                   └─ Unsupported ────────────────────────────► aip_tier0 ──────┤
                 ├─ aip_opponents  observe(View): per-seat counts (instance state only)           │
                 ├─ aip_engine     regime ∈ {deep, shallow, pushfold}, plus a terminal modifier    │
                 │     baseline:   aip_preflop | aip_pushfold | aip_postflop  (tables only)       │
                 │     refine:     aip_icm (utility), aip_equity (exact / MC), opponent tweaks     │
                 │                 each stage admitted only if it fits the deadline               │
                 └─ aip_actions    Intent ──► legal integer Action (never INVALID / ADJUSTED) ◄───┘
```

The terminal modifier covers the last N hands before the cap, where the hand cap's exact ICM changes decisions (Q11).

### 5.2 Modules

All modules are shipped flat in the zip ([AD-9](#ad-9-packaging-and-repository-layout)).

| Module | Responsibility | Imports | numpy | Mandatory-path budget (machine A, 3.11) |
| --- | --- | --- | --- | --- |
| `bot.py` | The one `Bot` subclass. Sets the thread environment variables, constructs the engine, guards `act`, freezes the GC heap. | `allin.bot`, `aip_engine`, `aip_tier0` | — | ≤5 µs |
| `aip_config.py` | Event, time and strategy parameters; the mode (competition, benchmark or debug) | stdlib | no | — |
| `aip_clock.py` | Deadline, admission and speed calibration | stdlib | no | ≤3 µs |
| `aip_cards.py` | Card ids, the 169 classes, combo indexing, parsing | stdlib, numpy | at import | ≤5 µs |
| `aip_adapter.py` | `GameState` to `View`, positions, betting replay, invariants, twist detection | `aip_cards`, `aip_config` | no | ≤40 µs |
| `aip_tables.py` | Load and verify `aip_data.npz` against the manifest; expose read-only arrays | numpy | yes | — (import time) |
| `aip_eval.py` | 7-card evaluator, scalar and vectorised | `aip_tables` | yes | ≤10 µs scalar |
| `aip_equity.py` | Preflop tables, exact river, budgeted Monte Carlo, multiway approximation | `aip_eval`, `aip_tables` | yes | optional |
| `aip_icm.py` | Utility U: subset-DP ICM, chips mode, bust ordering | `aip_config` | yes | optional (≤60 µs per batch) |
| `aip_opponents.py` | Per-seat counts, estimates, archetypes, ranges | `aip_cards`, `aip_config` | batch only | ≤20 µs |
| `aip_preflop.py` | Chart lookups and opponent adjustments | `aip_tables` | no | ≤20 µs |
| `aip_pushfold.py` | Shove and call EV against assumed ranges | `aip_icm`, `aip_equity` | yes | ≤60 µs (one ICM batch) |
| `aip_postflop.py` | Strength tiers, one-street EV sizing, commitment | `aip_equity`, `aip_icm` | yes | ≤30 µs baseline |
| `aip_engine.py` | Orchestration: regimes, staged refinement, circuit breakers | all of the above | — | ≤10 µs |
| `aip_actions.py` | Intent to legal `Action` | `allin.bot` | no | ≤3 µs |
| `aip_tier0.py` | Pure-Python rule policy: no numpy, no data, no other `aip_` imports | `allin.bot`, `allin.cards` | no | ≤30 µs total |

Dependency rules, enforced by a static test:

- Only `bot.py`, `aip_actions.py` and `aip_tier0.py` import `allin`, and only `allin.bot` or `allin.cards`.
- Every other module works on `View` and plain integers, so it can be unit-tested without the kit.
- `aip_adapter` is the only module that reads `GameState`.
- No import cycles.
- No mutable module-level state except read-only tables and pure caches. The spare instance shares the module with the real one.

### 5.3 Repository layout

This is the proposal for Devin; `bot.py` and `tests/` are Devin's files.

```text
runtime/                 exact image of the upload zip (flat): bot.py, aip_*.py, aip_data.npz, aip_manifest.json
tools/                   offline only: build_tables.py, build_submission.py, calibrate.py (never shipped)
tests/                   unit, property, timing, lifecycle, packaging tests (§10)
experiments/             benchmarks (Devin's benchmark.py), opponent pool bots, spikes
submissions/             immutable dated upload backups with metadata (AGENTS.md rule 6)
```

- **Local runs.** `uv run allin play runtime/bot.py` works locally because the kit puts the bot's folder on the path, exactly as the server does.
- **The root `bot.py` placeholder.** It and its test (`test_bot_is_only_a_placeholder`) are retired or redirected when M0 starts. That is Devin's call, recorded in `DECISIONS.md`.

---

## 6. Interface contracts

Every contract below is a test target. Budgets are for machine A on 3.11 and scale by r on other machines.

### 6.1 Entry point (`runtime/bot.py`)

```python
import os
for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[_var] = "1"           # before anything imports numpy

class TeamBot(Bot):                  # the only Bot subclass in this file
    def __init__(self) -> None:
        """Cheap: binds module-level tables, builds instance state (opponent model, RNG seeded from
        random.getrandbits(64)), then gc.freeze(). Must not do I/O or heavy work: it runs twice."""

    def act(self, state: GameState) -> Action:
        """Never raises. Always returns a legal Action. Charged CPU target ≤ charged_target (§8).
        Order of fallbacks: engine → tier0 → check-or-fold literal."""
```

### 6.2 Adapter

```python
def adapt(state: object, cfg: EventConfig) -> View | Unsupported:
    """Pure function of the state. Reads GameState attributes by name (getattr), so extra
    attributes added by a twist are tolerated and listed in View.extras.

    Returns Unsupported (with a reason code) when: hole cards are not 2 known cards, the board is
    not 0/3/4/5 known cards, a street is unknown, tuple lengths disagree, or a value is out of range.

    Postconditions when it returns a View:
      sum(view.committed) == state.pot
      view.committed-derived street bets == state.bets
      all ids in range and distinct
    If the betting replay can't satisfy these, View.exact is False and downstream stages that need
    per-seat contributions (side-pot ICM) use the conservative approximation in §7.3."""
```

### 6.3 Intent and action builder

```python
@dataclass(frozen=True, slots=True)
class Intent:
    kind: str          # "fold" | "passive" (check or call) | "bet" (raise to `to`) | "allin"
    to: int = 0        # street total for "bet"
    reason: str = ""   # short code, e.g. "pf.shove.icm", "river.value.2/3"; tests and debug logs only
    tier: int = 2

def build_action(intent: Intent, view: View, cfg: StrategyConfig) -> Action:
    """Total over all (intent, view) pairs:
      fold with to_call == 0       -> check
      passive                      -> check if to_call == 0 else call
      bet / allin when raising is
        not allowed                -> passive
      bet                          -> raise_to(clamp(int(to), min_raise_to, max_raise_to)),
                                      promoted to max_raise_to when the chips left behind would be
                                      below cfg.min_behind_fraction of the pot (no crumbs)
      allin                        -> raise_to(max_raise_to)
    Postcondition (dev-only test): allin.hand.legalise(result, state) returns note None."""
```

### 6.4 Clock

```python
class Clock:
    def start(self, history_len: int) -> None            # reads process_time_ns, sets the deadline
    def admit(self, predicted_dev_us: float) -> bool     # now + predicted × r <= deadline
    def remaining_us(self) -> float
    def end(self) -> None                                # records act cost and the next harness gap
    ratio: float                                         # r, set once at import by calibrate()
```

In benchmark mode, `admit` always returns True and Monte Carlo uses fixed counts, so seeded runs replay exactly.

### 6.5 Evaluator, equity, utility

```python
def eval7(cards: Sequence[int]) -> int                          # higher is better; scalar; ≤10 µs (estimate)
def eval7_batch(cards: np.ndarray) -> np.ndarray                # (N, 7) int16 -> (N,) int32
def preflop_equity(hero_class: int, ranges: list[np.ndarray]) -> float
def river_equity(hole, board, range_1326: np.ndarray) -> float  # exact; win + tie/2
def mc_equity(hole, board, ranges, n_chunks, clock) -> tuple[float, int]   # (equity, samples used)
def utility(stacks_after: np.ndarray, start_stacks, fixed_places, cfg) -> np.ndarray   # (B, seats) points
```

Every function takes and returns plain integers or arrays, never `GameState`. Each has a dev-only oracle ([§10](#10-testing-and-benchmarking-requirements)).

### 6.6 Opponent model

```python
class OpponentModel:
    def observe(self, view: View) -> None
        """Consumes only moves not yet seen (keyed by hand_number and index into history).
        On a new hand_number it closes the previous hand: stack changes, knockouts.
        Bounded: O(new moves) per call."""
    def estimate(self, seat: int, stat: int) -> float          # shrunk toward the prior
    def calling_range(self, seat: int, situation) -> np.ndarray  # 169 weights
    def fold_probability(self, seat: int, bet_frac: float, street: int) -> float
    def archetype(self, seat: int) -> str                       # "unknown" until evidence threshold
```

Contract: with zero observations, every estimate equals its prior. The model is instance state, never module state.

### 6.7 Offline table builders (`tools/`)

- **Deterministic and seeded.** Each builder writes its arrays and their entries in `aip_manifest.json`: shape, dtype, sha256, seed, git SHA, assumptions such as seats, payouts and antes, and machine-A reference timings.
- **Self-checked.** Each builder ships a verification script that recomputes a random sample of entries independently, for example Monte Carlo against tabulated equity.

---

## 7. Data structures

### 7.1 Cards and hands

- **Card id.** `4 × rank + suit`, with rank 0–12 for 2 to A and suit 0–3 for c, d, h, s. Parsing goes through a dict from the 52 strings, which matches the engine's `f"{rank}{suit}"` format (`hand.py:284–285`).
- **Hand class.** 0–168, ordered pairs, then suited, then offsuit. A canonical table `COMBO_CLASS[1326]` defines it.
- **Combo index.** For card ids `a < b`: `b·(b − 1)/2 + a`, giving 0–1,325. Lookup tables are `COMBO_CARDS[1326, 2]` and `CARD_COMBOS[52]`, which are used to zero out blocked combos.

### 7.2 `View`

A frozen, slotted dataclass built once per decision.

**Fields copied from the state, after validation:**

- `hand_number`, `blind_level`, `seat`, `n_seats`
- `hole`, `board`: tuples of card ids
- `street`: 0 for preflop to 3 for river
- `button`, `sb`, `bb`, `pot`
- `stacks`, `bets`, `in_hand`
- `to_call`, `min_raise_to`, `max_raise_to`

**Derived fields:**

- `alive`: seats not knocked out
- `active`: seats in the hand
- `can_act`: seats active with chips behind
- `position`: a `Position` (below)
- `committed`: chips each seat has put in this hand
- `start_stacks`: `stacks + committed`
- `eff_stack`: hero's chips at risk this hand against the deepest active opponent, counting this street's bets
- `bb_depth`: `eff_stack / bb`
- `hands_left`: `cfg.hand_cap − hand_number`
- `betting`: a `Betting` summary
- `exact`: whether the replay invariants held
- `extras`: names of unknown state attributes

`Position` holds:

- `n_dealt`, `sb_seat`, `bb_seat`;
- the preflop and postflop action orders;
- `behind`: active players yet to act after hero this round;
- `in_position`;
- `label`: SB, BB, UTG, HJ, CO or BTN, by distance to the button.

The heads-up rule from [§1.2](#12-bot-interface) applies.

`Betting` holds:

- raises per street;
- the last aggressor;
- the preflop aggressor;
- preflop limpers;
- callers this street;
- `facing_bb`;
- `facing_pot_fraction`;
- `hero_was_aggressor`.

### 7.3 Betting replay

The history omits call amounts and blinds. The adapter rebuilds them as follows:

1. **Post the blinds.** Seats are taken from `Position`. A blind is short (`min(blind, start_stack)`) only when that seat is now all-in.
2. **Apply each move.**
   - A call matches the street's current maximum bet.
   - `raise_to` sets the bet.
   - On a street change, bets fold into `committed`.
3. **Check.** Verify `Σ committed == pot` and that the current street's bets equal `state.bets`.
   - If there is exactly one mismatching all-in seat, assign it the remainder.
   - Otherwise set `exact = False`.
   - Inexact views use main-pot-only ICM outcomes, which are conservative for calls.

### 7.4 Ranges

- **Default form.** A `float32[169]` of class weights. Combo counts are implicit (6 for pairs, 4 suited, 12 offsuit).
- **River form.** Expanded to `float32[1326]` with blocked combos zeroed.
- **Compact parameterisation.** For priors and the opponent model, a range is a percentile band `[lo, hi]` on a fixed strength ordering `PF_ORDER[169]` (which ordering is A7). A precomputed cumulative-combo table expands a band in one slice.

### 7.5 Opponent model

- **Storage.** One flat Python `list[int]` per seat, with named index constants for (hits, opportunities) pairs:
  - VPIP, PFR, limp, 3-bet;
  - fold to an open, fold to a 3-bet;
  - continuation bet, fold to a continuation bet;
  - postflop bet-or-raise and call;
  - short-stack shove and call-of-shove;
  - open size in BB (sum and count);
  - the last 10 per-hand stack changes in a ring buffer;
  - hands observed.
- **Estimate.** `(hits + α) / (opportunities + α + β)`, with (α, β) per statistic from configuration (Q6).
- **Censoring rule.** Count only opportunities the bot actually witnessed. Preflop actions before the bot's first decision are witnessed in every hand, which makes them the cleanest statistic.
- **Restart.** The model starts empty, which is valid by contract.

### 7.6 Shipped data (`aip_data.npz` and `aip_manifest.json`)

Sizes are estimates. The target is ≤2.5 MB, leaving headroom for twist-day additions.

| Array | Shape and dtype | Size |
| --- | --- | ---: |
| Evaluator rank keys (sorted), rank values | (49,205,) int32, (49,205,) uint16 | ≈300 KB |
| Flush table, suit-sum to flush-suit table | (8,192,) uint16, (≤3,585,) int8 | ≈20 KB |
| Preflop equity against k random hands | (169, 5) float32 | 3 KB |
| Heads-up class equity matrix, class combo-overlap counts | (169, 169) float32 ×2 | ≈230 KB |
| Preflop strength orderings (candidates for A7) | (k, 169) uint8 | <1 KB |
| Push/fold prior charts: survivors 2–6 × position × depth 1–25 BB | (5, 6, 25, 169) uint8 thresholds | ≈127 KB |
| Preflop deep and shallow charts: scenario × position × depth bucket | (6, 6, 3, 169) uint8 action codes | ≈18 KB |
| Calibration reference workload inputs | small | — |

**Monte Carlo deal pools are generated at import from a fixed seed and are not shipped.** The pool holds index patterns into the live deck, and the deck is permuted per decision, so the same pool yields fresh samples.

### 7.7 Configuration (`aip_config.py`)

These are frozen dataclasses. Only defaults that need validation are shown.

```python
EventConfig(payouts=(40, 25, 15, 10, 6, 4), utility="icm", hand_cap=200, starting_stack=2000,
            blind_levels=((10, 20), …, (200, 400)), hands_per_level=25)
TimeConfig(charged_target_us=500, mandatory_dev_us=150, stage_max_dev_us=120,
           harness_a_us=13.0, harness_b_us_per_move=1.3, slow_mode_ratio=3.0)
StrategyConfig(pushfold_max_bb=12.0, shallow_max_bb=25.0, terminal_hands=10, mc_chunk=64,
               mc_max_samples_hu=256, min_behind_fraction=0.25, prior_strength=12, …)
MODE = "competition"   # "benchmark": fixed sample counts, no deadline; "debug": asserts and stderr logs
```

---

## 8. Computation and memory budgets

### 8.1 Per decision (server charges CPU; limit 1,000 µs)

| Component | Measured or estimated on machine A, 3.11 | Budget, machine A |
| --- | --- | ---: |
| Harness decode and encode (not ours) | Measured 13–66 µs for 0–40 moves; p99 history of 16 moves ≈ 34 µs | — (subtracted) |
| Adapter, betting replay, invariants | Estimate 10–25 µs | ≤40 |
| Opponent model update | Estimate 5–15 µs | ≤20 |
| Baseline policy (table lookups) | Estimate 5–20 µs | ≤30 |
| Action build and guard | Estimate <5 µs | ≤10 |
| **Mandatory path total** | | **≤150** |
| ICM batch (≤32 vectors) | Measured 22–46 µs | ≤60 per batch |
| Equity refinement | Measured: Monte Carlo heads-up n = 250 ≈ 109 µs median (M5). Estimate: exact river 30–60 µs. | admitted by deadline, ≤120 per stage |
| **Total charged, including harness** | | **≤500 hard target; p50 ≤ 200** |

The safety factor is twofold:

- The hard target is half the limit.
- The mandatory path still fits at r = 3: 150 µs plus 50 µs of harness becomes about 600 µs.

Both factors are guesses until Devin's Linux numbers and, ideally, practice-table behaviour are in (Q-D1).

### 8.2 Startup (server allows 1,000,000 µs of CPU, every table and every restart)

| Step | Machine A, 3.11 | Budget |
| --- | --- | ---: |
| Interpreter, harness imports, numpy | Measured about 50 ms | — |
| Compiling our modules (`-B`: no `.pyc`) | Estimate <20 ms for under 3,000 lines | ≤30 ms |
| Load and verify `.npz` (shape, dtype, cheap checksum) | Estimate ≤20 ms | ≤30 ms |
| Derived tables, Monte Carlo pools, combo maps | Estimate | ≤60 ms |
| Speed calibration (best of 5) | | ≤10 ms |
| Self-test and warm-up of every code path (push/fold, turn, multiway, heads-up) | | ≤30 ms |
| Spare instance, 3 harness warm-up acts, `gc.collect`, real instance, `gc.freeze` | Measured about 1 ms for `gc.collect` | ≤10 ms |
| **Total** | | **≤250 ms (4× headroom)** |

### 8.3 Memory and package

- **Memory.** No limit is published (Q-O3). Target peak resident memory ≤150 MB, measured with `resource.getrusage` in T4. numpy alone is roughly tens of megabytes.
- **Package.** Zip ≤4,000,000 bytes (Devin's conservative reading of 4 MB), with a target of ≤2.5 MB.

---

## 9. Algorithmic assumptions needing mathematical validation

How validation works for every row:

- The owner delivers a method, a reproducible script or derivation, and numeric test vectors.
- A second party independently recomputes at least 20 random entries.
- The change is adopted only if a paired benchmark shows no loss ([§10.6](#106-strength-benchmarks-t6)).

"ChatGPT" means mathematical research. "Devin" means simulation or measurement.

| ID | Assumption | Used by | Risk if wrong | Validation and acceptance | Owner |
| --- | --- | --- | --- | --- | --- |
| A1 | Exact ICM on current stacks is an adequate proxy for expected final points before the cap. Horizon effects (hands left, rising blinds) are second order except in the last ~10 hands or below ~3 BB. | AD-3, all all-in decisions | Systematic misplays when blinds rise | Compare ICM with simulated expected points (Monte Carlo of the rest of the table under a fixed population strategy) on sampled configurations. Accept if push/fold decisions agree in ≥95% of spots; otherwise deliver a correction term. | ChatGPT, Devin |
| A2 | With two survivors, maximising chip EV per decision maximises expected points | AD-3, heads-up | Over-tight heads-up play | Proof sketch: terminal points are linear in chips, but a skill edge and the cap could make survival chip-nonlinear. State the conditions. | ChatGPT |
| A3 | Regime boundaries: push/fold at ≤12 BB, shallow at ≤25 BB effective, with no antes and these payouts | AD-6 | Leaks in the most common spots (M8) | EV of open-raise versus shove versus fold by depth and position against Nash-like responses. Accept the boundary where EV(raise) − EV(shove) changes sign, ±2 BB. | ChatGPT |
| A4 | Multiway equity ≈ a function of heads-up equities (for example, a product approximation with a tie correction), with error ≤3 percentage points on flop and turn for 2–3 opponents | AD-5 | Overcalling or overvaluing hands in multiway pots | Error distribution against exact or large-n Monte Carlo over random spots | ChatGPT |
| A5 | The single-caller approximation in shove EV (overcalls ignored) changes the decision in ≤5% of spots at these depths | AD-6 | Shoves into multiway calls | Compare with an exact multiway-call tree on sampled spots | ChatGPT |
| A6 | Opponents' calling and shoving ranges are percentile bands of one strength ordering (monotone strategies) | AD-6, AD-8 | Misreads random and maniac bots | Needs a "non-monotone" archetype that detection triggers. Check against house `random`. | ChatGPT |
| A7 | Which strength ordering to use: heads-up equity against random, against 3 random, or by Nash shove/call | §7.4 | Range bands of the wrong shape | Sensitivity of push/fold EV to the ordering | ChatGPT |
| A8 | Class-level card removal in the 169 × 169 approach is within 1 point of the exact 1,326-combo range equity | AD-5 | Small bias in preflop equities | Exhaustive comparison over chart ranges | Devin |
| A9 | Monte Carlo noise at n ≈ 256 heads-up costs negligible EV: decisions flip only within ±6 points of a threshold | AD-5 | Wasted budget, or noisy calls | Expected EV loss per decision as a function of n and street; minimal n with loss ≤0.1% of pot | ChatGPT |
| A10 | One-street EV sizing with f(size) from opponent statistics ranks {⅓, ⅔, pot, all-in} well enough | AD-7 | Poor bet sizing deep | Compare with a two-street toy model on sampled spots | ChatGPT |
| A11 | Witnessed-action frequencies: preflop statistics of players acting before us are unbiased; postflop statistics are biased by our own continuation selection | AD-8 | Wrong fold equity | Quantify the bias with house bots, where the truth is known | Devin, ChatGPT |
| A12 | Beta priors with about 12 pseudo-observations balance noise against adaptation within 200 hands | AD-8 | Over-reacting or under-reacting | Classification accuracy of house-bot archetypes against hands observed; target ≥90% by hand 60 | ChatGPT, Devin |
| A13 | The event field is mostly starter-derived or LLM-written rule bots with static, exploitable tendencies | AD-1, AD-8 | Exploitation backfires against adaptive bots | Synthetic opponent pool (§10.6), plus practice-table evidence if visible (Q-O5) | Owen, Devin |
| A14 | Clamping intended sizes to the legal range preserves the EV ranking of bet sizes | AD-7, §6.3 | Odd sizes when short | Property test over random states | Devin |
| A15 | The startup speed ratio r predicts stage costs on the server within ±30% | AD-2 | Timeouts or wasted budget | Measure r and stage costs on two machines (A and Linux x86) and two Python versions | Devin |
| A16 | Opponents' timeouts look like folds, which inflates their fold rates; treating these as real tendencies is benign | AD-8 | Bluffing into slow bots that do call | Accept as is. No test beyond A11. | — |

---

## 10. Testing and benchmarking requirements

Each tier gates a milestone ([§12](#12-implementation-milestones-and-twist-runbook)). Oracles that need PokerKit or the kit's simulator are **dev-only** and never imported by `runtime/`.

### 10.1 T0: static and contract

- **Imports.** An allowlist check over `runtime/`. Devin's `experiments/check_submission.py` covers the static part. Add: no `allin.*` imports except `allin.bot` and `allin.cards`; the `aip_` prefix on every module; no stdlib name collisions; exactly one `Bot` subclass in `bot.py`.
- **Syntax.** Everything compiles under Python 3.11.
- **Kit contract snapshot.** Record `GameState` and `Action` field names and types, the `legalise` rules and the `Limits` values in a test, so that a twist-day `git diff` that changes them fails loudly.

### 10.2 T1: unit tests with oracles

| Component | Oracle and acceptance |
| --- | --- |
| Evaluator | All 2,598,960 five-card hands: the ordering matches PokerKit and there are exactly 7,462 distinct values. Also 1,000,000 random 7-card hands, with zero disagreements. Scalar and batch paths must agree. |
| ICM | Matches `allin.scoring.icm` to 1e-9 on 10,000 random tables with 2–6 survivors, including ties and tiny stacks. Bust ordering matches `scoring.place_points`. |
| Action builder | For 100,000 random (state, intent) pairs drawn from real engine states, `allin.hand.legalise` returns no note |
| Adapter | Against `HandRecord`s from real `play_table` runs: positions, blinds, `committed` and `start_stacks` exact in ≥99.9% of states; `exact = False` only with multiple all-ins |
| Preflop tables | Symmetry (E[h, j] + E[j, h] = 1 with ties split); spot values (for example AA against one random hand) within Monte Carlo error; an independent 1M-sample recomputation of 50 random entries |
| River exact equity | Equals brute-force enumeration through `eval7` on 1,000 random spots |
| Monte Carlo equity | Converges to the exact value within 3σ for fixed n; fixed-seed benchmark mode is reproducible |
| Opponent model | Synthetic action streams with known frequencies: estimates converge; an empty model equals the priors |

### 10.3 T2: properties over real tables (in-process, our bot in every seat and against mixed opponents)

For every decision:

- `act` returns an `Action` and never raises.
- `legalise` returns no note: zero `INVALID` and zero `ADJUSTED`.
- Benchmark mode is deterministic.
- No state leaks from the spare instance: module-level mutable state is unchanged after the warm-up acts.
- The spare instance is freed after `gc.freeze()`: a weak reference to it is dead once the harness drops it.

### 10.4 T3: timing gates (CPU, not wall)

These replace Devin's `decision_timing.py`, which covers only the three warm-up states, as the compliance gate. The procedure:

- **Corpus.** Capture at least 100,000 `GameState`s from real tables against varied opponents, including long histories.
- **Measurement.** For each state, measure:
  - harness decode and encode, measured, not modelled;
  - `act` with `process_time_ns`;
  - per-stage time.
- **Machines.** Devin's Linux x86 machine on 3.11 and 3.12, and machine A on 3.11. Competition mode.

| Gate (Linux x86, 3.11) | Threshold |
| --- | --- |
| Charged CPU (harness + `act`), p99.9 | ≤450 µs |
| Charged CPU, maximum over 100,000 decisions | ≤700 µs |
| Mandatory path, maximum | ≤250 µs |
| GC pauses inside `act` (measured with `gc.callbacks`) | No gen-2 collections; each gen-0 or gen-1 collection ≤50 µs |
| Thread check | `process_time` and `thread_time` deltas agree within 5%, so no hidden threads are billing CPU |

Also run `allin play` smoke tests, reported but not gated: local wall timeouts are noise (§1.4).

### 10.5 T4 and T5: lifecycle, robustness and packaging

- **T4 lifecycle.**
  - **Restart.** Construct a new instance mid-table, at hand 120 with 3 survivors. It must play legally from an empty model.
  - **Fault injection.** Make every stage raise in turn. The guard must return the Tier 0 action and the circuit breaker must trip after k failures.
  - **Bad data.** Delete or corrupt the data file. The bot must start in degraded mode and stay legal.
  - **Memory.** Peak resident memory ≤150 MB.
  - **Startup cost.** Startup CPU ≤250 ms on 3.11 (machine A) and within the Linux budget, measured as a cold `python -I -B -m allin.harness` start with a `start` request.
- **T5 packaging.**
  1. `tools/build_submission.py` builds the zip and runs `check_submission`. The zip must be ≤4,000,000 bytes.
  2. It unpacks the zip into an empty temporary directory and starts it with the harness under 3.11, in an environment with **PokerKit not installed** (`allin` installed with `--no-deps`).
  3. It asserts that the bot is not in degraded mode and plays 20 tables with zero problems.
  4. It records the file hashes in `submissions/<date>/metadata`.

### 10.6 Strength benchmarks (T6)

- **Two runners for two questions.**
  - Strength uses **in-process** tables: our class instantiated directly, `allin.table.play_table` and `allin.scoring.table_points`, benchmark mode, parallel across cores, deterministic.
  - Compliance uses the subprocess runner (Devin's `benchmark.py`) in official-limit mode.
  - Measured on machine A: 300 in-process starter tables took 56 s on one core. Estimate: our bot costs about 0.3–0.4 s per table per core.
- **Opponent pools:**
  - **P0:** the house default (`tag,tag,caller,caller,random`).
  - **P1:** starter ×5.
  - **P2:** self-play, the previous version ×4 against the candidate ×2.
  - **P3:** a synthetic field Devin builds under `experiments/opponents/`. Archetypes:
    - an aggressive shover;
    - a nit;
    - a min-raiser;
    - a station that raises only the nuts;
    - an LLM-style tight-aggressive bot with odd sizes;
    - a starter variant;
    - a bot that times out a lot (folds).
  - Pool weights are pre-declared: P3 40%, P0 20%, P1 20%, P2 20%. **One P3 family is held out from all tuning** and used only for confirmation.
- **Promotion rule.** This adopts `RESEARCH.md`'s methodology.
  - Pre-declare the question, δ, the seeds and the sample size.
  - Promote a challenger only if all three hold:
    - the paired point estimate in the pool-weighted mean exceeds δ = 0.5 points per table;
    - its paired lower 95% bound exceeds zero;
    - it does not lose in any pool, including the held-out family.
  - An unresolved comparison keeps the simpler incumbent.
- **Sample sizes.**
  - Standard deviation per table is about 7.7 (Devin's 100 tables: margin 1.5 → σ = 1.5·√100/1.96).
  - Unpaired tables needed per arm at 80% power, two-sided 5%: n ≈ 15.7·σ²/Δ², which is about **920 for Δ = 1, 230 for Δ = 2 and 100 for Δ = 3**.
  - Pairing by seed reduces this by an unknown factor (1 − ρ). Measure ρ once, then size runs.
- **Diagnostics beyond points:**
  - points by regime;
  - frequency of ICM-critical decisions and their EV;
  - chips won and lost per regime;
  - VPIP and PFR sanity;
  - all-in call accuracy against the realised equity.

### 10.7 T7: twist rehearsal

Variants Devin can build today with the kit's own parameters:

- `Structure`: stacks, blind levels, hands per level, hand cap.
- `table_points(points=…)`: winner-take-all, flat payouts, or chips scoring.
- Lineups of 2–5 seats, or 9 seats if `play_table` accepts them.
- Duck-typed states with extra attributes.

Gate: on every variant, the bot is legal, never crashes, and makes sensible regime choices. Rehearse the [§12](#12-implementation-milestones-and-twist-runbook) runbook end to end and time it.

---

## 11. Failure modes and fallback behaviour

**Fallback ladder:**

| Tier | Contents |
| --- | --- |
| **Tier 2** | Full engine |
| **Tier 1** | Tables only: charts, push/fold EV, single-evaluation postflop rules. No Monte Carlo, no opponent model. |
| **Tier 0** | Pure Python: GameState and `allin.cards` only, ≤30 µs |
| Literal | Check if free, otherwise fold. Equals the harness default but is never charged as an error. |

| # | Failure | Cause | Detection | Response | Test |
| --- | --- | --- | --- | --- | --- |
| F1 | Exception in a stage | Bug, unexpected state | Guard `except Exception` | Tier 0 action. After 3 failures in a module, a circuit breaker disables it for the process. | T4 fault injection |
| F2 | Decision overrun | Stage slower than predicted, slow server | Clock admission, online harness estimate | Skip optional stages; slow mode if r > 3. A late reply costs one fold and taxes the next decision. | T3 |
| F3 | GC pause | Large tracked heap | `gc.callbacks` in T3 | `gc.freeze()` after init; few allocations | T3 |
| F4 | Process death (stuck ≥10 ms, killed) | Runaway loop, huge allocation | Not detectable from inside | Bounded loops everywhere, capped array sizes, no recursion on data. After a restart: empty model, correct play (P5). | T4 restart, T3 maximum |
| F5 | Data missing or corrupt | Upload extraction, truncated zip | Manifest shape, dtype and checksum at import | Degraded mode (Tier 1 or 0). T5 refuses to ship a package that degrades. | T4, T5 |
| F6 | Startup over 1 s | Heavy import work on a slow server | T4 startup CPU measurement | Startup budget ≤250 ms; no work at import that scales with data | T4 |
| F7 | Spare instance pollutes state | Module-level mutable state | T2 leak check | Instance-only state (§5.2 rules) | T2 |
| F8 | Illegal or adjusted action | Sizing bug | T2: `legalise` notes | Total action builder (§6.3) | T1, T2 |
| F9 | Unknown state shape (twist) | New fields or semantics | Adapter: `Unsupported`, `View.extras` | Tier 0 for that decision; runbook triage | T0 snapshot, T7 |
| F10 | Betting replay inconsistency | Multiple short all-ins | `View.exact = False` | Conservative main-pot ICM | T1 adapter |
| F11 | Server Python or numpy differs | Version drift | Calibration and import checks | 3.11-compatible code, no new numpy APIs, `allow_pickle=False` | T0, T5 on 3.11 |
| F12 | BLAS or other hidden threads bill CPU | numpy thread pools | T3 thread check | Thread environment variables set before numpy; no BLAS in the hot path | T3 |
| F13 | Opponent model misled | Non-monotone or adaptive opponents | Archetype detector | Shrinkage; the exploit size is bounded by configuration | T6 P3 |
| F14 | Wrong objective (chips, not points) | Scoring ambiguity | Owen confirms (Q-O1) | `utility = "chips"` switch, tested in T7 | T7 |

---

## 12. Implementation milestones and twist runbook

Today is Wednesday 9 December. Lock-in is Friday 11 December at 18:00. **Every milestone ends with a submittable artefact.**

| Milestone | Window | Scope | Exit gate |
| --- | --- | --- | --- |
| **M0: skeleton and safety** | Wed evening | `runtime/` layout, `bot.py` guard, adapter and betting replay, action builder, clock (no calibration yet), Tier 0 policy, GC and thread setup, `build_submission.py` | T0; T1 (adapter, action builder); T2; T4 (fault injection, restart); T5. Tier 0 single-file and zip builds pass. Tier 0 is no worse than the starter in P0 and P1, with 200 paired tables. |
| **M1: evaluator, ICM, push/fold** | Thu morning | Table builders, `aip_eval`, `aip_icm`, preflop equity tables, `aip_pushfold` with prior ranges (Q2 if delivered, otherwise our own EV best response against chart priors), calibration | T1 (evaluator exhaustive, ICM, tables); T3 on machine A and Linux. Tier 1 beats Tier 0 in P0, P1 and P3. |
| **M2: deep preflop and postflop** | Thu afternoon | Preflop charts, `aip_equity` (exact river, budgeted Monte Carlo), `aip_postflop`, ICM-aware calls | T1 (equity); T3; T6 gain against M1 in the pool-weighted mean, with no loss in any pool |
| **M3: opponents and exploitation** | Thu evening | `aip_opponents`, archetypes, adjustments, online harness estimate | T1 (opponent model); T6 against M2; A11 and A12 checks |
| **M4: freeze and rehearse** | Thu night to Fri 14:00 | Tuning through configuration only. T7 rehearsals. Build Tier 0, 1 and 2 artefacts into `submissions/`. Time a runbook dry run. | All gates green on 3.11 Linux; artefacts hashed; dry run ≤30 minutes |

**Twist runbook, Friday.**

The runbook rests on three preconditions:

- **Event-night fast path.** Normal process moves the kit pin only through a reviewed and merged pull request (README, AGENTS.md rule 2), and that cycle can't fit between 16:15 and 16:30. Owen approves a fast path in advance (Q-O6, [§14](#14-proposed-decisions) item 7):
  - work against a fresh clone of the new kit **outside** the repository, as the kit README suggests;
  - point the local environment at that clone for testing;
  - move the pin through a reviewed pull request only after lock-in.
- **Roles.**
  - Devin diffs and triages the kit change and runs the gates.
  - Claude reviews the classification and any change to configuration or modules.
  - Devin builds and hashes each zip.
  - **Owen uploads**, because the private link and the venue laptop are his.
- **Prebuilt artefacts.** By 16:00 the Tier 0 single-file `.py` and the Tier 1 and Tier 2 zips sit on Owen's laptop, with their `submissions/` metadata and hashes, alongside a working `uv` environment and the test suite.

Steps:

1. **16:15. Reveal.** Fetch the new kit through the fast path and diff it against the pinned commit. Classify the change against the table below. Run T0 contract tests against the new kit.
2. **16:15–16:30. Triage.** Run T2 and T7 quick suites (about 50 tables) under the new kit. Choose the safest tier that passes.
3. **16:30. First upload.** Upload that tier immediately, so a passing entry exists. Record it in `submissions/`.
4. **16:30–17:30. Adapt.** Change configuration and modules, rerun the gates, and upload improvements. Read the public board until it freezes at 17:30. Upload the main candidate by about 17:00, so it has practice tables on the board before the freeze. After 17:30 there is no field feedback.
5. **17:30–17:45. Final candidate.** Full T2, T3 and T5 on the new kit.
6. **By 17:45. Last upload.** **No untested upload after 17:45.**

| Twist class (examples) | Where it lands | Prepared by |
| --- | --- | --- |
| Structure (stacks, blinds, levels, cap, antes) | `aip_config`. The state supplies blinds and stacks. With antes, the chart priors go stale but the runtime EV path stays valid. | T7 Structure variants |
| Scoring (payout vector, winner-take-all, chips, knockout bounties) | `aip_config.payouts` and `utility`; a bounty term in `aip_icm` | T7 `points` variants, AD-3 switch |
| Table size (2–9 seats) | The adapter reads the seat count. The ICM programme is generic in n: 2ⁿ subsets, so 9 seats means 512 (cost to be measured). Charts map by players behind. | T7 lineups |
| Information (showdowns revealed, extra fields) | `View.extras` and a new `observe` input in `aip_opponents` | T7 duck-typed states |
| Cards or rules (short deck, Omaha, extra card, wildcards) | The evaluator and tables are invalid. The adapter returns `Unsupported`, and Tier 0 uses the updated `allin.cards`. | Tier 0 is built on `allin.cards` |
| Betting (limits, caps, forced actions) | The action builder reads the legal range from the state | T1 action builder |
| Time limit | `TimeConfig` and calibration | T3 with scaled budgets |
| Interface or protocol (new action kinds, `act` signature) | The thin `bot.py` | T0 contract snapshot |

---

## 13. Unresolved questions

### 13.1 For ChatGPT: mathematical investigation

Ranked by expected impact. Each needs a method, a reproducible artefact and test vectors, and is accepted only after an independent recomputation and a benchmark ([§9](#9-algorithmic-assumptions-needing-mathematical-validation)).

1. **Q2. ICM push/fold equilibria.** For the payouts 40/25/15/10/6/4, no antes, 2–6 survivors and 1–25 BB:
   - Deliver shove and call ranges by position and stack configuration, as charts indexed (survivors, position, effective BB, hand class).
   - Quantify how far they deviate from chip-EV Nash.
   - Quantify the error of our runtime best-response approximation (single caller, percentile bands).
   - *Acceptance:* our `aip_pushfold` reproduces ≥95% of chart decisions on 1,000 sampled spots.
2. **Q1. Utility before the cap.**
   - How well does ICM on current stacks approximate expected final points, given 200 − h hands left and the rising blind schedule?
   - Do we need a horizon correction, and in which spots?
   - Verify A2, the heads-up linearity.
   - *Acceptance:* the A1 criterion.
3. **Q3. Regime boundaries.** At what effective depth (no antes) should the bot switch from raise-or-fold to shove-or-fold, and where do 3-bet shoves start? *Acceptance:* A3.
4. **Q6. Opponent inference from censored, showdown-free observations.**
   - Which statistics are estimable without bias?
   - What Beta priors and strengths should we use?
   - How many observed hands separate the archetypes caller, tight-aggressive, random and starter-like, with ≥90% accuracy?
   - *Acceptance:* A11 and A12 on house-bot simulations.
5. **Q4 and Q5. Equity approximations.**
   - Q4: the error of multiway equity approximations by street and opponent count.
   - Q5: the EV lost to Monte Carlo noise at n = 128, 256 and 512 near pot-odds thresholds, and the minimal n per street.
   - *Acceptance:* A4 and A9.
6. **Q11. The hand-cap endgame.**
   - Strategy in the last N hands, given the terminal ICM: when should a big stack fold out, and how should a short stack gamble?
   - How large is N?
   - *Acceptance:* paired benchmark on tables that reach hand 175 or later.
7. **Q8. Minimal bet-size set and one-street EV sizing** (A10).
8. **Q7. Strength ordering for range bands** (A7).
9. **Q9. Safe exploitation bounds.** How far to deviate from the defaults as a function of evidence, against an unknown and possibly adaptive field.
10. **Q12. Simultaneous busts.** The tie-break is the start-of-hand stack. Does it create any strategic edge, for example when calling while another short stack is all-in?

### 13.2 For Owen and the organisers

- **Q-O1. Scoring.**
  - Please share the information pack email of 4 December. Rules §3.3 and §4.2 say it carries the game rules that decide places.
  - Does the final rank by average placement points, as in the kit, or by chips, as the homepage's "Most chips wins" says?
- **Q-O2. The final.** How many tables? How are seats drawn? Do house bots fill seats? Can two copies of one bot sit at a table?
- **Q-O3. The server.**
  - Python and numpy versions, CPU model, OS, memory limit.
  - Does the CPU budget count every thread of the process?
- **Q-O4. The upload.**
  - Are data files beside `bot.py` extracted? Are subfolders allowed?
  - What does the upload check run?
  - Is 4 MB counted as 4,000,000 bytes or 4,194,304?
- **Q-O5. Practice.** The pack says a public board runs until 17:30. Does it show per-table results, timeouts and errors? Can teams see their own bot's logs or stderr?
- **Q-O6. Event-night fast path.** Do you approve testing the twisted kit from a fresh clone outside the repository between 16:15 and 18:00, and moving the pin through a reviewed pull request only after lock-in? Will you be the one who uploads, from your own laptop ([§12](#12-implementation-milestones-and-twist-runbook))?
- **Owen.** Please confirm that implementation may start (AGENTS.md rule 1) and that Devin implements under `runtime/`.

### 13.3 For Devin: engineering measurements

- **Q-D1. Re-run the §2 measurements on the Linux x86 machine** (3.11 and 3.12). Use the scripts in `experiments/spikes/` (M1–M7) and report the speed ratio r against machine A.
- **Q-D2. Threads.** Confirm on Linux whether numpy's import starts BLAS threads, and whether they consume CPU while idle (compare `process_time` with `thread_time`).
- **Q-D3. Data load.** Measure `.npz` load time, compressed versus uncompressed, at 2.5 MB.
- **Q-D4. Pairing.** Measure the pairing correlation ρ for the paired benchmark, so §10.6 can size runs.

### 13.4 Answers to `RESEARCH.md`'s questions for Claude

**1. How does the state representation distinguish the cases, and what survives a restart?**

`View` ([§7.2](#72-view)) keeps the cases apart:

| Case | How it is represented |
| --- | --- |
| Chips behind | `stacks` |
| Street commitment | `bets` |
| Hand contribution | `committed`, from the betting replay ([§7.3](#73-betting-replay)) |
| All-in survivor | stack 0 and `in_hand` True |
| Bust | stack 0, not `in_hand`, and not in `alive` |

What the public interface leaves incomplete:

- **Call amounts and blinds.** Reconstructed by the replay and checked against `pot` and `bets`.
- **Side-pot eligibility with several short all-ins.** Only approximate: `exact = False`, and the bot falls back to conservative main-pot ICM.
- **Actions after our last decision.** Never observed.

After a mid-table restart, everything in `View` is rebuilt from the next `GameState`. Only the opponent model is lost, and it falls back to its priors. T1 adds the research's three fixtures as adapter tests:

- the final hand;
- a short all-in that cannot reopen the action;
- a multiway side pot.

**2. Can the utility be swapped without changing anything else?**

Yes, by construction. Utility is the single function `utility(stacks_after, start_stacks, fixed_places, cfg)`. Its mode is set in configuration: `icm`, `chips`, or a future `continuation` estimate. Ranges, candidate actions, sizing and the fallback ladder never read the mode.

For an ablation, run benchmark mode with fixed Monte Carlo counts and seeds. Both arms then see identical states and chance outcomes until their decisions diverge, so only the utility changes.

**3. Which calculations happen where, and are states absent from the warm-ups covered?**

| When | What |
| --- | --- |
| Build time | Evaluator tables, preflop equity, charts |
| Startup | Derived tables, Monte Carlo pools, speed calibration, and a self-test and warm-up on synthetic states covering every path (push/fold, turn, multiway, heads-up, side pots) |
| The 1 ms path | Lookups, one ICM batch, exact river equity, bounded Monte Carlo |

- [§8.1](#81-per-decision-server-charges-cpu-limit-1000-µs) and [§8.2](#82-startup-server-allows-1000000-µs-of-cpu-every-table-and-every-restart) give the budgets; T3 and T4 measure them.
- The self-test closes the gap left by the harness's three warm-up states.

**4. The independent audit questions.**

- **Leakage.** `runtime/` reads only `GameState`, plus tables built from deployment-visible inputs. T0 forbids imports of offline replay data. Folded hole cards, bot identity and future cards are not in `GameState` at all.
- **Ties and multiple busts.** These follow `scoring.place_points`, checked by T1.
- **House-specific thresholds.** The held-out family in §10.6 checks that gains don't depend on them.

---

## 14. Proposed decisions

These are drafted here rather than in `DECISIONS.md`, because two open Devin branches also add entries to the top of that file. Owen or Devin moves them across on acceptance.

1. **Architecture.** A table-driven hybrid with bounded refinement and a Tier 0/1/2 fallback ladder. No CFR blueprint, real-time search or learned policy. *Reopen if* the twist removes the time limit or the field proves strong postflop.
2. **Utility.** Exact Malmuth–Harville ICM on points through the subset dynamic programme, switchable to chips. *Reopen on* Q-O1 or Q1.
3. **Time control.** A CPU-time anytime deadline (charged target 500 µs), the mandatory path ≤150 µs on machine A, startup calibration, and fixed-count benchmark mode. *Reopen on* Linux measurements (Q-D1) or practice evidence.
4. **Packaging.** `runtime/` is the flat image of the upload zip: `aip_` modules and `.npz` data with a manifest. Degrade rather than crash on bad data. Tier 0 also ships as a single file. *Reopen on* Q-O4.
5. **Adoption rule.** Research results, including ChatGPT's and this document's, are adopted only after an independent recomputation and a non-losing paired benchmark.
6. **Benchmarks.** In-process runs for strength, the subprocess runner for compliance, and CPU-time gates rather than local wall-clock timeouts.
7. **Event-night fast path.** Between the twist reveal and lock-in, test against a fresh kit clone outside the repository. Owen uploads prebuilt, hashed artefacts. The submodule pin moves through a reviewed pull request only after lock-in. *Reopen if* Owen prefers a different event-night process.

---

## Design log

- **2026-12-09, v1.**
  - Read the whole pinned kit, the organiser rules page and Devin's merged audit.
  - Measured harness overhead, GC, startup, numpy dispatch, a Monte Carlo showdown pipeline, ICM implementations, clock costs and a field profile on machine A ([§2](#2-measurements-behind-the-design)).
  - Proposed the hybrid architecture and the decisions in [§14](#14-proposed-decisions).
  - Appended the newly relied-on constraints to `RULES.md`.
  - The spike scripts are in `experiments/spikes/`. They are timing evidence, not bot code.
- **2026-12-09, v1.1.**
  - Rebased on `RESEARCH.md` (#5), which independently confirms the subset ICM approach: 44/86 µs p50/p99 for six survivors in pure Python, against 978/1,617 µs for the kit.
  - Added the 17:30 public-board freeze from the participant pack to the runbook.
  - Adopted the research's promotion rule and held-out opponent family in §10.6.
  - Answered its questions for Claude in §13.4.
