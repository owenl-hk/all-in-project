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
  - The 1 ms server budget is CPU time for the whole bot process. That includes the harness's own JSON decoding, which costs 10–59 µs of CPU on our fastest machine (0–40 moves of history, 3.11 and 3.15) and grows with the hand history.
  - A single full garbage collection costs 0.89–1.23 ms of CPU ([§2](#2-measurements-behind-the-design)).
- **Overrunning is worse than folding.**
  - Late work carries into the next decision.
  - 10 ms of CPU on one request kills the process.
  - Three deaths retire the bot for the table (`runner.py:9–11,57–64,523–545`).
- **The objective is placement points, not chips.**
  - Exact ICM costs 22 µs with the subset dynamic programme we measured.
  - The kit's own recursive ICM costs 1.4 ms, and it can't be imported at runtime anyway.
  - **Win, tie and loss must stay separate.** Two showdowns with the same 50% chip equity can need opposite decisions in points. That is the hand-200 regression in [§6.5](#65-evaluator-odds-outcomes-utility), checked against the official engine and scorer. So the equity stage hands the utility separate win, tie and loss probabilities and their stack vectors, never a single equity number.
- **Most decisions are shallow.**
  - Against the house bots, 36% of decisions are at ≤15 BB effective, and the median is 16 BB by blind level 4.
  - 61% of tables reach the hand cap, mostly with two survivors, where points are linear in chips.
  - So push/fold play and ICM correctness carry more weight than deep postflop play.
- **Information is thin.**
  - Bots never see showdowns, only the current hand's history and seat numbers.
  - Each table starts a fresh process, so all opponent modelling is per table and built from small samples.
- **Time is short.** About 48 hours remain until lock-in, plus a 105-minute twist window. The design must be simple and parameterised, and every milestone must be submittable.
- **Evidence decides the build order.** The official starter is the fallback entry and the reference arm.
  - The first strategy experiment, E1, compares chip and point utility on one kind of decision only: an all-in call that closes the action on the capped final hand (hand 200 at the pin), preflop or river, where settlement is exact. Everything else is held identical.
  - Such decisions are rare, so E1's full-table result is expected to be sparse. Fewer than 30 paired tables with an actual disagreement is reported as unresolved (sparse) (HQ ruling, `DECISIONS.md`).
  - **Bounded override.** HQ's Q-O7 ruling also lets a decision-level override change the starter's action on these exact spots. It does so only where the other action earns strictly more expected official points across a frozen set of opponent ranges. Anywhere else the starter acts.
    - **Evidence.** The override is judged on conditional evidence (exact fixtures, validated odds, clean matched runs), not on the realised luck of rare showdowns.
    - **Arm.** It runs as its own frozen arm, O.
    - **Entry.** Owen decides whether it enters.
  - Each later milestone starts only when its stated evidence is in ([§12](#12-implementation-milestones-and-twist-runbook)).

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

**Friday's written announcement**, and any written clarification, are the newest organiser sources.
- **No kit change can mean an outdated kit.** They can change a rule while the kit's SHA stays the same. The kit's scorer then no longer scores the event, and nothing in the kit or its pin shows it.
- **The scoring check catches this.** Check S ([§10.1](#101-t0-static-and-contract)) compares the scorer in use with the written rule. Until the organisers say which applies, settlement counts as ambiguous ([§12](#12-implementation-milestones-and-twist-runbook)).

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

**Machine A** is an Apple A18 Pro (6 cores) running macOS 27.2, with CPython 3.11.18 and 3.15.2 and numpy 2.4.6.

- These numbers come from one fast core. The server may be slower, and Devin must re-run them on the Linux x86 machine ([§13.3](#133-for-devin-engineering-measurements)).
- Every cost quoted elsewhere in this document is either a measurement from this section or explicitly labelled an **estimate**.
- **Every cost is CPU time**, because that is what the server charges:
  - loops are timed with the process CPU clock (`time.process_time_ns`);
  - child interpreters are charged their user + system CPU from `getrusage(RUSAGE_CHILDREN)`.
- **What v1.2 changed.** v1 timed M1 and M2 with a wall clock and M3 with `/usr/bin/time` at 10 ms resolution. Those figures are replaced here.
  - The raw output for M1–M4 is retained, with the interpreter and machine record: three runs per interpreter.
  - It is in [`results/architecture-spikes-20261209/`](results/architecture-spikes-20261209/README.md). Ranges are the lowest and highest per-run median.

**M1. Harness overhead per decision** (decode, `state_from_json`, reply encode; CPU µs, range of medians over three runs):

| Moves in history | 0 | 10 | 16 | 25 | 40 |
| --- | ---: | ---: | ---: | ---: | ---: |
| CPython 3.11 | 9.7–12.6 | 18.6–22.6 | 24.4–28.5 | 33.3–37.1 | 45.7–51.6 |
| CPython 3.15 | 15.1–16.2 | 25.4–27.2 | 31.4–34.0 | 40.4–43.4 | 57.2–59.0 |

- **History length.** At a bot's decisions in M8 it was p50 3, p99 16, max 29 moves.
- **Fit.** The least-squares fit is H(h) ≈ 11.7 µs + 0.95 µs × h on 3.11, and 15.8 + 1.05 × h on 3.15.
- **A lower bound.** M1 excludes the stdin read and stdout write system calls. So it is a lower bound on the harness's share.
  - The default model keeps 13 + 1.3 × h as margin ([§7.7](#77-configuration-aip_configpy)).
  - T3 measures the full path.

**M2. Garbage collection.** With numpy imported, a full `gc.collect()` took:
- 887–902 µs of CPU on 3.11 (21,704 tracked objects);
- 1,165–1,228 µs on 3.15 (24,233 objects).

After `gc.freeze()` it took about 0.1 µs.

**M3. Startup** (whole-child CPU ms, launch through exit, seven starts per run):

| Workload | 3.11 | 3.15 |
| --- | ---: | ---: |
| Bare interpreter, `-I -B` | 8.1–8.9 | 12.0–13.0 |
| + the harness's imports | 22.6–22.8 | 28.3–29.3 |
| + `import numpy` | 47.9–49.8 | 58.2–59.2 |
| Real harness with the kit starter, given one `start` and then end of input: load, three spare warm-up turns, real instance, `ready`, exit | 25.3–26.5 | 30.7–32.9 |

- **What M3 measures.** Every row is the child's whole CPU, read after it exits, so interpreter start-up and shutdown are included.
- **The last row is not start-to-ready.** It includes the work after `ready` and the shutdown. The kit charges startup from its first usage sample after launch to the pause after `ready` (`runner.py:409,458–459`). So the row bounds that interval from above, but it does not measure it.
  - HQ's control shows the difference: a child that replies `ready` at once measured 12.8 ms, and the same child doing 120 ms of CPU work after `ready` measured 132.7 ms. Rerun here, the figures were 15.0 and 135.7 ms.
  - Start-to-ready claims need a boundary measurement, which nobody has made yet.
- **Our bot.** The starter imports no numpy. On the same whole-child measure, our bot costs at least the `+ import numpy` row plus our own import work ([§8.2](#82-startup-server-allows-1000000-µs-of-cpu-every-table-and-every-restart)).

**M4. numpy dispatch.**
- Elementwise and index calls on up to 1,000 elements cost 0.33–0.88 µs, and 0.87–1.09 µs at 10,000.
- A fancy index of 1,000 entries into a 60,000-entry table costs 0.61–0.79 µs.
- Below roughly 10,000 elements, **cost scales with the number of numpy calls, not array size.**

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

**Discarded data.** Two earlier passes of the v1.2 reruns were not retained.
- **The first used pre-final versions of the scripts.** It read higher than the retained runs: up to 2.2× for startup CPU, 1.9× for `gc.collect()` and 1.6× for M1. Its cause was not investigated.
- **The second used the final scripts.** It fell within or slightly below the retained ranges, and was replaced by the three-run set.

Only the three retained runs are quoted.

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

**Decision: exact ICM is the point utility U(stacks), applied to outcome stack vectors.**

- **Scope.** It is computed over the survivors only, with payouts `POINTS[:survivors]`. Places for busted seats are fixed, and simultaneous busts are ordered by start-of-hand stack, as in `scoring.py:37–66`.
- **Averaging.** An action's value is the probability-weighted average of U over that action's outcome vectors: fold, win, tie and loss, or one vector per joint multiway result. It is never U of the average stack vector, because U is not linear with three or more survivors ([§6.5](#65-evaluator-odds-outcomes-utility), `RESEARCH.md`).
- **Where points apply is an experiment, not an assumption.**
  - E1 ([§12](#12-implementation-milestones-and-twist-runbook)) compares point and chip utility only on all-in calls that close the action on the cap hand, preflop or river. The end-of-hand stacks there are final, so each outcome's point value is the official score.
  - **On those spots, a bounded override may replace the starter's action** (HQ's Q-O7 ruling). It acts only when the other action earns strictly more expected official points across a frozen set of opponent ranges. Otherwise it plays the starter's action. Its conditions are in §12.
  - Before the cap, terminal ICM only approximates continuation value (`RESEARCH.md`). HQ's matched continuation study ([`results/LATE_CALL_STUDY.md`](results/LATE_CALL_STUDY.md), PR #7) found it picked the wrong action one hand before the cap, in a close spot where the shover held the button. Distance to the cap alone did not show when the approximation works. Point utility before the cap is therefore a separate hypothesis (E4), not part of E1. E4's classes must be defined from what the bot can observe.
  - Chips are the default for every all-in decision outside E1's scope.
- **Small pots** use chip EV, because U is locally linear there.
- **Heads-up**, U reduces to chip EV exactly.
- **Configuration** selects `utility ∈ {icm, chips}`, E1's cap-call utility and the payout vector. That covers the "most chips" reading and any scoring twist.
- **Future Game Simulation** is kept as an **offline** tool for validating charts (Q1).

**Reopen if** any of these happens:
- Q1 shows plain ICM misranks push/fold decisions in more than 5% of spots.
- E1 resolves against point utility at the cap.
- The override's held-out checks show a material regression or a wrong odds model.
- A matched continuation study supports point utility before the cap (E4).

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

Every estimator returns **showdown outcome probabilities, not one equity number**:
- heads-up, `Odds(win, tie, lose)`;
- multiway, the winner set of each pot.

Chip equity, win + tie/2, is derived from these for reporting only. It is never the input to U ([§6.5](#65-evaluator-odds-outcomes-utility)).

| Street | Decision | Rejected alternative and why |
| --- | --- | --- |
| Preflop | Precomputed tables, with win and tie stored separately: odds against k random hands (169 × 5 × 2) and the heads-up class-against-class matrices (169 × 169 win, 169 × 169 tie). Odds against a weighted range are one weighted average with class-level card-removal counts (A8). | 1,326 × 1,326 combo matrix: 3.5 MB as uint16, too big for the package |
| Flop and turn | Budgeted Monte Carlo against sampled ranges: about 256 samples heads-up, in chunks of 64, admitted by deadline. Win, tie and loss are counted separately. A feature estimate (made hand plus outs) is used when the budget is short, and only for non-all-in decisions. | Suit-isomorphic flop tables: 1.3M+ entries and complex canonicalisation. Reconsider only if Q5 shows Monte Carlo noise is costly. |
| River | Exact enumeration against a weighted range of ≤1,081 combos, returning win, tie and loss weights. Use the precomputed board rank and suit keys, plus a per-combo key table, then one vectorised lookup. **Estimate: 30–60 µs**, to be measured. | Monte Carlo: unnecessary on the river |
| Multiway or side pots (two or more opponents can win chips we are eligible for) | Joint Monte Carlo when admitted: one consistent deal of every contesting hand per sample, recording each pot's winner set, ties included. Otherwise the bounded fallback of [§6.5](#65-evaluator-odds-outcomes-utility) (U-3). | Exact multiway enumeration: unaffordable. Combining heads-up equities: invalid, because they can't be multiplied into a joint distribution and carry no winner sets or ties (`RESEARCH.md`). |

### AD-6. Preflop and short-stack policy

Regimes are chosen by effective stack in big blinds. The boundaries are configuration values, to be validated as A3.

| Regime | Policy |
| --- | --- |
| **Deep** (≥25 BB) | Chart lookup by scenario (unopened, facing limps, facing an open, facing a 3-bet, facing a 4-bet or all-in), position and depth bucket, then opponent adjustments |
| **Shallow** (12–25 BB) | The same charts, plus open-shove and 3-bet-shove options |
| **Push/fold** (≤12 BB) | Shove-or-fold and call-or-fold decisions computed at runtime (details below the table) |

In the push/fold regime the bot computes a **best response** to assumed opponent calling ranges:

- Expected utility is computed from one ICM batch: fold-out, plus win, tie and loss per single caller ([§6.5](#65-evaluator-odds-outcomes-utility)). That is at most 16 stack vectors, about 40 µs (M6).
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
GameState ──► bot.TeamBot.act ── guard: try/except, circuit breakers, aip_telemetry ─────────────┐
                 │                                                                               │
                 ├─ aip_clock      t0, deadline = t0 + target − H_est(history), speed ratio r    │
                 ├─ aip_adapter    View ← cards, positions, betting replay, invariant checks     │
                 │                   └─ Unsupported ────────────────────────────► aip_tier0 ─────┤
                 ├─ aip_opponents  observe(View): per-seat counts (instance state only)          │
                 ├─ aip_engine     regime ∈ {deep, shallow, pushfold}, plus a cap-hand modifier  │
                 │     baseline:   aip_preflop | aip_pushfold | aip_postflop  (tables only)      │
                 │     refine:     aip_equity (win, tie, lose) → aip_outcomes (stack vectors)    │
                 │                 → aip_icm (U per vector), opponent tweaks                     │
                 │                 each stage admitted only if it fits the deadline              │
                 └─ aip_actions    Intent ──► legal integer Action (never INVALID / ADJUSTED) ◄──┘
```

- **Cap-hand modifier.** On the cap hand the end-of-hand stacks are final, so point utility is the official score, not an approximation. E1 applies it only to all-in calls that close the action ([§12](#12-implementation-milestones-and-twist-runbook)). Earlier hands are E4's question (Q11).
- **Telemetry.** Every caught exception, fallback decision, disabled module, budget skip and approximation is counted in instance state and exported for benchmarks ([§6.8](#68-decision-telemetry)).

### 5.2 Modules

All modules are shipped flat in the zip ([AD-9](#ad-9-packaging-and-repository-layout)).

| Module | Responsibility | Imports | numpy | Mandatory-path budget (machine A, 3.11) |
| --- | --- | --- | --- | --- |
| `bot.py` | The one `Bot` subclass. Sets the thread environment variables, constructs the engine and its `Telemetry`, guards `act`, freezes the GC heap. | `allin.bot`, `aip_engine`, `aip_tier0`, `aip_telemetry` | — | ≤5 µs |
| `aip_telemetry.py` | Per-instance counters, fault events and their stderr export ([§6.8](#68-decision-telemetry)) | stdlib | no | ≤2 µs per decision (estimate); an emitted line is measured in T3 |
| `aip_config.py` | Event, time and strategy parameters; the mode (competition, benchmark or debug) | stdlib | no | — |
| `aip_clock.py` | Deadline, admission and speed calibration | stdlib | no | ≤3 µs |
| `aip_cards.py` | Card ids, the 169 classes, combo indexing, parsing | stdlib, numpy | at import | ≤5 µs |
| `aip_adapter.py` | `GameState` to `View`, positions, betting replay, invariants, twist detection | `aip_cards`, `aip_config` | no | ≤40 µs |
| `aip_tables.py` | Load and verify `aip_data.npz` against the manifest; expose read-only arrays | numpy | yes | — (import time) |
| `aip_eval.py` | 7-card evaluator, scalar and vectorised | `aip_tables` | yes | ≤10 µs scalar |
| `aip_equity.py` | Showdown odds with win, tie and loss kept apart: preflop tables, exact river, budgeted heads-up Monte Carlo, joint winner-set Monte Carlo | `aip_eval`, `aip_tables` | yes | optional |
| `aip_outcomes.py` | Pots and eligibility from `View.committed`; outcome stack vectors for fold, win, tie, loss or joint winner sets; bust order; fallback selection ([§6.5](#65-evaluator-odds-outcomes-utility)) | `aip_config` | yes | optional (≤15 µs, estimate) |
| `aip_icm.py` | Utility U over a batch of outcome vectors: subset-DP ICM, chips mode, bust ordering | `aip_config` | yes | optional (≤60 µs per batch) |
| `aip_opponents.py` | Per-seat counts, estimates, archetypes, ranges | `aip_cards`, `aip_config` | batch only | ≤20 µs |
| `aip_preflop.py` | Chart lookups and opponent adjustments | `aip_tables` | no | ≤20 µs |
| `aip_pushfold.py` | Shove and call EV against assumed ranges | `aip_icm`, `aip_equity` | yes | ≤60 µs (one ICM batch) |
| `aip_postflop.py` | Strength tiers, one-street EV sizing, commitment | `aip_equity`, `aip_icm` | yes | ≤30 µs baseline |
| `aip_engine.py` | Orchestration: regimes, staged refinement, circuit breakers | all of the above | — | ≤10 µs |
| `aip_actions.py` | Intent to legal `Action` | `allin.bot` | no | ≤3 µs |
| `aip_tier0.py` | The official starter's decision rule, copied verbatim ([§11](#11-failure-modes-and-fallback-behaviour)). Pure Python: no numpy, no data, no other `aip_` imports. | `allin.bot`, `allin.cards` | no | ≤30 µs total |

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
        Order of fallbacks: engine → tier0 (the starter's rule) → check-or-fold literal.
        Every caught exception, fallback and disabled module is recorded in self.telemetry (§6.8)."""

    telemetry: Telemetry             # instance state; read in-process by benchmarks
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
    If the betting replay can't satisfy these, View.exact is False. Stages that need per-seat
    contributions (pots, side pots, outcome vectors) then take the fallback in §6.5 rule U-3."""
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

### 6.5 Evaluator, odds, outcomes, utility

The equity stage must not collapse a showdown into one number before the utility sees it. Under point scoring a tie has its own stack vector and its own point value, which is not the average of the win and loss values. Two distributions with the same chip equity can therefore need opposite decisions. The hand-200 regression below is the acceptance test.

```python
@dataclass(frozen=True, slots=True)
class Odds:                 # hero's showdown result against ONE opponent range, or against a field
    win: float              # hero's hand is strictly best
    tie: float              # hero shares the best hand: the pot is split
    lose: float             # win + tie + lose == 1 (within 1e-9)
    samples: int = 0        # 0 when exact or tabulated

@dataclass(frozen=True, slots=True)
class Line:                 # one candidate action and the responses it assumes
    hero_to: int            # hero's street total after the action (0 for fold)
    callers: tuple[int, ...] = ()   # seats assumed to match it; () when the action closes the betting

@dataclass(frozen=True, slots=True)
class Outcomes:
    stacks: np.ndarray      # (B, seats) int64 end-of-hand stacks, one row per distinct outcome
    prob: np.ndarray        # (B,) float64, sums to 1
    kind: str               # "fold" | "two_player" | "joint" | "bounded" | "baseline"
    reason: str = ""        # fallback reason code (rule U-3); "" when exact

def eval7(cards: Sequence[int]) -> int                          # higher is better; scalar; ≤10 µs (estimate)
def eval7_batch(cards: np.ndarray) -> np.ndarray                # (N, 7) int16 -> (N,) int32
def preflop_odds(hero_class: int, opp_range: np.ndarray) -> Odds            # 169x169 win and tie tables
def preflop_field_odds(hero_class: int, k: int) -> Odds                     # against k random hands; fallback only
def river_odds(hole, board, range_1326: np.ndarray) -> Odds                 # exact
def mc_odds(hole, board, opp_range, n_chunks, clock) -> Odds                # heads-up, budgeted
def mc_joint(hole, board, ranges, pots, n_chunks, clock) -> Joint | None    # winner set per pot per sample

def pots_of(view: View, line: Line) -> Pots | None              # main and side pots with eligible seats; None if not view.exact
def outcomes_fold(view: View) -> Outcomes                       # one vector
def outcomes_two_player(view, line, opp: int, odds: Odds) -> Outcomes       # rule U-1: win, tie, lose
def outcomes_joint(view, line, joint: Joint) -> Outcomes                    # rule U-2
def outcomes_bounded(view, line, field: Odds) -> Outcomes                   # rule U-3 fallback

def utility(stacks: np.ndarray, start_stacks, fixed_places, cfg) -> np.ndarray   # (B, seats) points or chips, by cfg
def value(outcomes: Outcomes, hero: int, start_stacks, fixed_places, cfg) -> float
    """sum_b prob[b] * utility(stacks)[b, hero]. Never utility(sum_b prob[b] * stacks[b])."""
```

Every function takes and returns plain integers or arrays, never `GameState`. Each has a dev-only oracle ([§10](#10-testing-and-benchmarking-requirements)).

**Rules for building outcome vectors.** Each candidate action is valued as `value(outcomes)` and compared with `value(outcomes_fold(view))`. The same outcome vectors go to every utility mode: chips, points, or a later continuation estimate. An ablation therefore changes only U.

- **U-1. Two-player showdown.** After the line, exactly one opponent can win chips hero is eligible for. Folded seats' chips are dead money; every other seat has folded or is assumed to fold under the line.
  - **Input.** One `Odds` against that opponent's range, with `tie` kept separate.
  - **Output.** Up to four vectors: fold, win, tie and loss. A vector with zero probability is dropped.
  - **Tie vector.** It splits each pot hero contests exactly as the engine does, dead money and odd chips included. T1 checks it against `allin.hand.play_hand`.
  - **Uncalled chips** go back to their owner in every vector.
- **U-2. Multiway or side pots.** Two or more opponents can win chips hero is eligible for. That includes a third player all-in for less, whose side pot changes who can win what.
  - **Input.** The joint distribution over winner sets: for every pot j, the set W_j of eligible seats holding the best hand. |W_j| > 1 is a tie. It comes from one consistent deal of all contesting hands per sample (`mc_joint`) or from exact enumeration where affordable.
  - **Output.** Each joint result (W_1, …, W_m) maps to one vector. Pot j is split equally among W_j, with the engine's odd-chip rule. Identical vectors merge, with their probabilities summed.
  - **Busts.** A seat that ends the hand at 0 busts on this hand. Same-hand busts are ordered by start-of-hand stack, and equal start stacks share the places concerned, as in `scoring.place_points`. Seats that busted earlier keep their fixed places.
  - **Invariant.** Every vector conserves the chips in play. A violation is a bug: the guard records a fault ([§6.8](#68-decision-telemetry)), not an approximation.
- **U-3. Fallback.** It applies when any trigger holds. Each use is counted as `approx.<reason>`, which is an expected approximation, not a fault ([§6.8](#68-decision-telemetry)).

  | Trigger | Reason code | Valuation |
  | --- | --- | --- |
  | `View.exact` is False: contributions, and therefore pots, are unknown | `inexact` | No utility refinement. The decision uses the baseline action (kind `baseline`). |
  | U-2 applies, but no joint source: `mc_joint` not admitted by the clock, the equity stage disabled by its breaker, or a contesting seat without a range | `no_joint` | Bounded valuation (below) |
  | More than 32 distinct vectors, the largest ICM batch measured (M6: 46 µs) | `too_many` | Bounded valuation |

  - **Baseline action.** This is the engine's baseline stage ([§5.1](#51-decision-pipeline)). Until preflop charts are promoted (E5 in [§12](#12-implementation-milestones-and-twist-runbook)), it is Tier 0, the starter's rule.
  - **Bounded valuation.** Take hero's field `Odds` against the contesting opponents (`preflop_field_odds`, or the cheapest available estimate). Build three hero-pessimistic vectors:
    - win: hero takes every pot it is eligible for, alone;
    - tie: hero takes the smallest tie share, as if every contesting player split;
    - loss: hero takes nothing.
  - **Who gets the rest.** In each vector, the chips hero doesn't take go to the single eligible opponent that gives hero the lowest U. That opponent is chosen per vector among at most five, so at most 16 vectors in all.
  - **Status.** This is a pessimistic heuristic, not a proven bound, because ICM is not monotone in how opponents' chips are divided. A4 validates it.

**Hand-200 regression** (`RESEARCH.md`, reproduced by [`experiments/spikes/hand200_regression.py`](experiments/spikes/hand200_regression.py) through the official engine and scorer).

- **The spot.** Three players start hand 200 with 4,000 chips each, and places 4–6 are already filled. The button shoves and the small blind folds its 200. Hero is the big blind with 400 posted, facing a call of 3,600 that closes the action: rule U-1.
- **The four vectors** (hero / button / SB) and hero's official points:

| Outcome | Vector | Hero's official points |
| --- | --- | ---: |
| Fold | 3,600 / 4,600 / 3,800 | 25.755109 |
| Call and win | 8,200 / 0 / 3,800 | 35.250000 |
| Call and lose | 0 / 8,200 / 3,800 | 15.000000 |
| Call and tie | 4,100 / 4,100 / 3,800 | 26.898207 |

| Showdown distribution | Chip equity | Value of calling | Required |
| --- | ---: | ---: | --- |
| A: win 0.5, tie 0, lose 0.5 | 0.50 | 25.125000 | **Fold** (25.125 < 25.755) |
| B: win 0, tie 1, lose 0 | 0.50 | 26.898207 | **Call** (26.898 > 25.755) |

A contract that passes one equity of 0.5 to the utility values both as a win-or-loss gamble at 25.125, so it folds B. That is wrong. In `utility="chips"` mode both distributions call: 4,100 > 3,600 expected chips.

The T1 test builds the spot as a `GameState` and drives the real path: `adapt` → `pots_of` → `outcomes_two_player` → `value`, with the two `Odds` injected. It does not hard-code the vectors, so it tests the builder too ([§10.2](#102-t1-unit-tests-with-oracles)).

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

### 6.8 Decision telemetry

**The problem.** The guard catches every exception in our own code and still returns a legal action. So the kit records nothing for a guarded failure: no `ERROR`, no `INVALID`, no death.
- `benchmark.py`'s `comparison_suitability` reads only the kit's counts. It would therefore call a run "suitable" even when our engine failed on every decision and Tier 0 played the whole table.
- The bot has to report its own failures.
- A report must not wait for a later decision, because a table can end after any decision without warning. c1508ab wrote faults and disabled modules at once, but everything else only in the next hand's delta. An unsupported-state or invariant fallback, or a benchmark-mode skip, in a process's last hand was therefore lost, while the process's `hello` made its telemetry look complete.

```python
class Telemetry:                                   # instance state, one per TeamBot; stdlib only
    def answered(self, tier: int | str, cause: str) -> None   # per decision: which level answered, and why
    def fault(self, stage: str, exc: BaseException, hand: int) -> None   # caught exception
    def disabled(self, module: str, hand: int) -> None         # a circuit breaker tripped
    def note(self, key: str) -> None                           # "skip.<stage>", "approx.<reason>", "census.…", "allin_call.…"
    def e1(self, record: dict) -> None                         # one E1 decision record (§12)
    def snapshot(self) -> dict[str, int]                       # cumulative counts, for in-process runners
    def flush(self, hand: int) -> None                         # one delta line (see "When lines are written")
```

Before it returns, every recording method writes any line that the rules below require at once. So `act` never returns with a flagging event still unwritten.

**Counters and their classes.** A key **flags** if it changes a run's verdict. The first occurrence of each flagging key is written at once.

| Key | Meaning | Class | Flags |
| --- | --- | --- | --- |
| `decisions`; `tier.2`, `tier.1`, `tier.0`, `tier.literal` | Decisions, and the level that produced each final action | Information | No |
| `census.<street>.<band>` | Every decision, by street and effective-BB band (≤12, 12–25, >25) | Information | No |
| `allin_call.<street>.<reason>` | Every decision facing an all-in call ([§12](#12-implementation-milestones-and-twist-runbook) E1, condition 1), by `eligible` or the first E1 condition that fails | Information | No |
| `e1.eligible`, `e1.disagree.<chips choice>`, `e1.override.<starter action>`, `e1.keep.<reason>` | E1-eligible decisions. Then: those where the chip and point choices differ; those where the override replaces the starter's action; and, where it keeps that action, why (`starter_better`, `sign_change`, `within_margin`, `no_support`, `ambiguous`). Each eligible decision also writes an `e1` record. | Information | No |
| `fault.<stage>.<ExceptionType>` | An exception caught by the guard, with its stage | **Unexpected failure** | Unsuitable |
| `disabled.<module>` | A circuit breaker disabled a module for the instance ([§11](#11-failure-modes-and-fallback-behaviour) F1) | **Unexpected failure** | Unsuitable |
| `fallback.<cause>` | A decision answered below its intended tier, for one of these causes: `exception`, `disabled`, `unsupported` (adapter), `degraded` (data missing) or `invariant` (outcome conservation, action postcondition) | **Unexpected failure** | Unsuitable |
| `degraded` | Started without valid data ([AD-10](#ad-10-missing-or-corrupt-data-at-startup)); carried in `hello` | **Unexpected failure** | Unsuitable |
| `skip.<stage>`; `fallback.slow` | Clock admission skipped an optional stage; slow mode ran the mandatory path only ([AD-2](#ad-2-time-control)) | **Expected budget skip** in competition mode. In benchmark mode `admit` is always true ([§6.4](#64-clock)), so any skip is an unexpected failure. | Budget-affected; unsuitable in benchmark mode |
| `approx.<reason>` | Rule U-3 fallbacks (`inexact`, `no_joint`, `too_many`); the single-caller approximation (A5) | **Expected approximation**: reported, never a flag | No |

**Export.**

- **In-process.** Runners that construct the bot read `bot.telemetry.snapshot()` after the table. Nothing is lost on this path.
- **Subprocess.** The bot writes lines to stderr, the harness's channel for prints. Each line is the prefix `AIPT1 ` followed by compact JSON, with the instance's line sequence number `n`, counting from 0 at `hello`. The bot never writes files or opens sockets (rules §5.1).

**When lines are written.**

| Line | When |
| --- | --- |
| `hello` | Once per instance, at construction: telemetry version, build version, mode (`competition` or `benchmark`) and degraded flag. The spare instance's lines count too: its three warm-up turns are real code paths. |
| `fault`, `disabled`, `flag` | **At once.** The first occurrence of each flagging key in an instance writes one line, inside the `act` call that caused it, flushed before `act` returns. Later occurrences of the same key are only counted, and travel in deltas. After 50 immediate lines an instance writes one `capped` line and then only counts. By then the run is already flagged, so the cap cannot hide a verdict; it only makes counts per issue kind lower bounds. |
| `e1` | **At once.** One record per E1-eligible decision, before `act` returns. These decisions happen only on the cap hand, so a next-hand delta would never carry them. |
| `delta` | Counter increments since the instance's last line: at the first `act` of each new hand, and after every `act` on the cap hand. Written only if something changed. |

**Why a line written inside `act` survives the end of the table.**

- The harness sends the reply only after `act` returns (`harness.py:185–194`). A line flushed inside `act` is therefore in the stderr pipe before the engine sees the decision.
- The kit drains stderr in a reader thread while the bot runs. `kill()` reaps the process and joins that reader, which reads to end of file. A dead process's output is kept (`runner.py:99–100,120,191–201,254–263,559`).
- If a process is killed mid-`act`, before its line is written, the kit itself sees a timeout or death.
- The runner must read `output()` only after the table's processes are reaped. `play_match` reaps them when its `sandboxed` block ends, before it calls `progress` (`local.py:155–161`, `runner.py:563–574`).

**What can still be lost.** Only non-flagging counts from an instance's last hand, when that hand is not the cap hand:

- the hand our bot busts on;
- the last hand of a table that ends early, with one player left;
- the hand in which a process died, which the kit reports anyway;
- the spare's three warm-up acts. They are all hand 1 (`harness.py:95,143–149`), so under c1508ab the spare never wrote a delta.

Those counts are reported as lower bounds. The in-process runner's counts are exact.

**Write failures.** If writing a line raises in benchmark mode, the guard lets the exception leave `act`. The kit then records an `ERROR`, and the run is unsuitable through the kit's own counts. In competition mode the failure is swallowed and play continues.

**Size and cost.**

- **Size.** Lines stay under 200 bytes. The worst case per process is about 315 lines, about 63,000 bytes: two `hello`s, 51 immediate lines for each instance, 199 next-hand deltas, the cap hand's deltas and one `e1` record. That fits within the 65,536 bytes the kit keeps per process (`runner.py:66`). A clean table writes about 200 lines. If the cap is ever exceeded, the cut marker makes the run unsuitable.
- **Cost.** A counter update is a dict increment, estimated ≤2 µs. An emitted line is one flushed `print` inside `act`. It happens about once per hand, after each decision on the cap hand, and on failure paths. It is charged, and T3 measures it.

**Benchmark integration.** This is a requirement for Devin's `benchmark.py`, which keeps its current fields and points.

1. **Capture stderr.** Launch bots through a launcher that wraps `LocalLauncher(output="capture")` and keeps every `BotProcess` it starts, restarts included.
   - `play_match`'s default launcher inherits stderr, so today nothing is captured (`local.py:144`, `runner.py:286–291`).
   - Read each process's `output()` only after its table's processes are reaped: in `play_match`'s `progress` callback, or after it returns. Never read it during the table.
   - Stage each instrumented entrant's bot directory at its own path, so every process can be attributed to one entrant.
2. **Decide whether an arm is instrumented, and whether its evidence is complete.** An arm is instrumented if its `bot.py` declares `AIP_TELEMETRY = 1`.
   - An instrumented arm with a process that wrote no `hello` gets the issue `telemetry_missing`.
   - If the kit's "output cut" marker appears, the issue is `telemetry_cut`.
   - Evidence the runner cannot confirm is complete gets `telemetry_unverified`. That covers a malformed `AIPT1` line, a gap in an instance's sequence numbers, and an unknown telemetry version.
   - An arm without the marker, such as the starter, is reported as "not instrumented" and raises no issue.
3. **Extend the per-arm `decisions` diagnostics** with `bot_telemetry`, holding:
   - instrumented or not;
   - faults by stage and exception type;
   - disabled modules;
   - fallback decisions by cause and by answering tier;
   - degraded starts;
   - budget skips by stage;
   - approximations by reason;
   - the census, the `allin_call` counts and the `e1` records.
4. **Add issue kinds to `comparison_suitability.issues`.** The first immediate line of a flagging key is enough to raise its kind, so no bot-reported kind depends on a later hand:
   - `guarded_exception`, `module_disabled` and `fault_fallback`;
   - `degraded_start` and `unsupported_state`;
   - `budget_skip_in_benchmark_mode`;
   - `telemetry_missing`, `telemetry_cut` and `telemetry_unverified`.

   `suitable` stays false while any issue exists. The console prints `COMPROMISED`, naming the bot-reported kinds beside the kit's.
5. **Flag budget skips separately.** Add `budget_affected` and `budget_skips_by_arm` beside `timing_affected`, set when a competition-mode arm skipped stages. Competition-mode skips also write their first occurrence at once, so this flag is complete too.
   - The console prints `BUDGET-AFFECTED`.
   - This is not a fault: it is how the entry behaves under the clock. But it is not clean strategy evidence.
6. **Never change official points.** Every flag is reported beside the points.

The in-process strength runner applies the same classification to `snapshot()`. The fixtures that prove it are in [§10.6](#106-strength-benchmarks-t6).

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
   - Inexact views can't build pots, so utility refinement is skipped. The decision uses the baseline action, counted as `approx.inexact` ([§6.5](#65-evaluator-odds-outcomes-utility) rule U-3).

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
| Preflop odds against k random hands, win and tie | (2, 169, 5) float32 | 7 KB |
| Heads-up class matrices: win, tie, and class combo-overlap counts | (169, 169) float32 ×3 | ≈343 KB |
| Preflop strength orderings (candidates for A7) | (k, 169) uint8 | <1 KB |
| Push/fold prior charts: survivors 2–6 × position × depth 1–25 BB | (5, 6, 25, 169) uint8 thresholds | ≈127 KB |
| Preflop deep and shallow charts: scenario × position × depth bucket | (6, 6, 3, 169) uint8 action codes | ≈18 KB |
| Calibration reference workload inputs | small | — |

**Monte Carlo deal pools are generated at import from a fixed seed and are not shipped.** The pool holds index patterns into the live deck, and the deck is permuted per decision, so the same pool yields fresh samples.

### 7.7 Configuration (`aip_config.py`)

These are frozen dataclasses. Only defaults that need validation are shown.

```python
EventConfig(payouts=(40, 25, 15, 10, 6, 4), utility="icm", starting_stack=2000,
            hand_cap=200,                     # Structure.max_hands; GameState has no cap field (table.py:29)
            scoring_confirmed=False,          # set by the build from Check S's saved pass for this kit and written rule;
                                              # False: arm O plays the starter on every eligible spot ("ambiguous")
            blind_levels=((10, 20), …, (200, 400)), hands_per_level=25)
TimeConfig(charged_target_us=500, mandatory_dev_us=150, stage_max_dev_us=120,
           harness_a_us=13.0, harness_b_us_per_move=1.3,   # M1 fit 11.7 + 0.95·h is a lower bound (§2)
           slow_mode_ratio=3.0)
StrategyConfig(pushfold_max_bb=12.0, shallow_max_bb=25.0, mc_chunk=64,
               mc_max_samples_hu=256, min_behind_fraction=0.25, prior_strength=12,
               cap_call_utility="chips",      # E1 closing calls on the cap hand: "chips" (C), "icm" (L), "override" (O)
               override_set="…", override_margin=…,   # Θ's frozen id and hash, and ε: fixed on development data before E1
               allin_utility="chips", max_outcome_vectors=32, …)   # allin_utility: every other all-in (E2)
MODE = "competition"   # "benchmark": fixed sample counts, no deadline; "debug": asserts and stderr logs
```

---

## 8. Computation and memory budgets

### 8.1 Per decision (server charges CPU; limit 1,000 µs)

| Component | Measured or estimated on machine A, 3.11 | Budget, machine A |
| --- | --- | ---: |
| Harness decode and encode (not ours) | Measured 10–52 µs of CPU for 0–40 moves; p99 history of 16 moves: 24–29 µs (M1, a lower bound) | — (subtracted) |
| Adapter, betting replay, invariants | Estimate 10–25 µs | ≤40 |
| Opponent model update | Estimate 5–15 µs | ≤20 |
| Baseline policy (table lookups) | Estimate 5–20 µs | ≤30 |
| Action build, guard and telemetry counters | Estimate <7 µs. An emitted telemetry line (at most once per hand) is measured in T3. | ≤10 |
| **Mandatory path total** | | **≤150** |
| Outcome vectors and ICM batch (≤32 vectors) | ICM measured at 22–46 µs; outcome builder estimated at ≤15 µs | ≤75 per batch |
| Equity refinement | Measured: Monte Carlo heads-up n = 250 ≈ 109 µs median (M5). Estimate: exact river 30–60 µs. | admitted by deadline, ≤120 per stage |
| **Total charged, including harness** | | **≤500 hard target; p50 ≤ 200** |

The safety factor is twofold:

- The hard target is half the limit.
- The mandatory path still fits at r = 3: 150 µs plus 50 µs of harness becomes about 600 µs.

Both factors are guesses until Devin's Linux numbers and, ideally, practice-table behaviour are in (Q-D1).

### 8.2 Startup (server allows 1,000,000 µs of CPU, every table and every restart)

| Step | Machine A, 3.11 | Budget |
| --- | --- | ---: |
| Interpreter, harness imports, numpy | Measured 47.9–49.8 ms of whole-child CPU, launch through exit (3.15: 58.2–59.2 ms) (M3) | — |
| Compiling our modules (`-B`: no `.pyc`) | Estimate <20 ms for under 3,000 lines | ≤30 ms |
| Load and verify `.npz` (shape, dtype, cheap checksum) | Estimate ≤20 ms | ≤30 ms |
| Derived tables, Monte Carlo pools, combo maps | Estimate | ≤60 ms |
| Speed calibration (best of 5) | | ≤10 ms |
| Self-test and warm-up of every code path (push/fold, turn, multiway, heads-up) | | ≤30 ms |
| Spare instance, 3 harness warm-up acts, `gc.collect`, real instance, `gc.freeze` | Measured 0.9 ms for `gc.collect` (M2). With the starter, the whole child measured 25.3–26.5 ms of CPU from launch through exit (M3). That is not start-to-ready. | ≤10 ms beyond imports |
| **Total** | | **≤250 ms (4× headroom)** |

The ≤250 ms gate is checked on the whole-child measure, launch through exit. That measure includes more than the kit charges, so passing it is conservative. A start-to-ready figure needs a boundary measurement.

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
| A4 | The U-3 bounded valuation for multiway or side-pot all-ins chooses the same action as the exact joint-outcome valuation (U-2) in ≥95% of sampled spots. Its disagreements cost ≤0.5 points on average. | §6.5, AD-5 | Mis-called multiway all-ins | Compare against exact joint enumeration on sampled river spots, and large-n joint Monte Carlo earlier, valuing both with the official scorer. Report the trigger frequency from the census (`allin_call.*.multiway`) and from `approx.no_joint` once E2 runs. | ChatGPT, Devin |
| A5 | The single-caller approximation in shove EV (overcalls ignored) changes the decision in ≤5% of spots at these depths | AD-6 | Shoves into multiway calls | Compare with an exact multiway-call tree on sampled spots | ChatGPT |
| A6 | Opponents' calling and shoving ranges are percentile bands of one strength ordering (monotone strategies) | AD-6, AD-8 | Misreads random and maniac bots | Needs a "non-monotone" archetype that detection triggers. Check against house `random`. | ChatGPT |
| A7 | Which strength ordering to use: heads-up equity against random, against 3 random, or by Nash shove/call | §7.4 | Range bands of the wrong shape | Sensitivity of push/fold EV to the ordering | ChatGPT |
| A8 | Class-level card removal in the 169 × 169 approach is within 1 point of the exact 1,326-combo range equity | AD-5 | Small bias in preflop equities | Exhaustive comparison over chart ranges | Devin |
| A9 | Monte Carlo noise at n ≈ 256 heads-up costs negligible EV: decisions flip only within ±6 points of a threshold. Win and tie are estimated jointly, not as one equity. | AD-5 | Wasted budget, or noisy calls | Expected point loss per decision as a function of n and street, valued over W/T/L vectors; minimal n with loss ≤0.1% of pot | ChatGPT |
| A10 | One-street EV sizing with f(size) from opponent statistics ranks {⅓, ⅔, pot, all-in} well enough | AD-7 | Poor bet sizing deep | Compare with a two-street toy model on sampled spots | ChatGPT |
| A11 | Witnessed-action frequencies: preflop statistics of players acting before us are unbiased; postflop statistics are biased by our own continuation selection | AD-8 | Wrong fold equity | Quantify the bias with house bots, where the truth is known | Devin, ChatGPT |
| A12 | Beta priors with about 12 pseudo-observations balance noise against adaptation within 200 hands | AD-8 | Over-reacting or under-reacting | Classification accuracy of house-bot archetypes against hands observed; target ≥90% by hand 60 | ChatGPT, Devin |
| A13 | The event field is mostly starter-derived or LLM-written rule bots with static, exploitable tendencies | AD-1, AD-8 | Exploitation backfires against adaptive bots | Synthetic opponent pool (§10.6), plus practice-table evidence if visible (Q-O5) | Owen, Devin |
| A14 | Clamping intended sizes to the legal range preserves the EV ranking of bet sizes | AD-7, §6.3 | Odd sizes when short | Property test over random states | Devin |
| A15 | The startup speed ratio r predicts stage costs on the server within ±30% | AD-2 | Timeouts or wasted budget | Measure r and stage costs on two machines (A and Linux x86) and two Python versions | Devin |
| A16 | Opponents' timeouts look like folds, which inflates their fold rates; treating these as real tendencies is benign | AD-8 | Bluffing into slow bots that do call | Accept as is. No test beyond A11. | — |
| A17 | The override's frozen odds set Θ, with margin ε, covers what opponents actually go all in with on the cap hand, preflop and river, including card removal and ties | §12 arm O | The override switches away from the starter where the real odds favour the starter | Fix Θ and ε on development data. Then measure coverage on held-out seeds and a held-out opponent family, where every hand is known. Report the spots where the sign of g changes inside Θ, as at PR #7's 51.4294% break-even. | ChatGPT, Devin |

---

## 10. Testing and benchmarking requirements

Each tier gates a milestone ([§12](#12-implementation-milestones-and-twist-runbook)). Oracles that need PokerKit or the kit's simulator are **dev-only** and never imported by `runtime/`.

### 10.1 T0: static and contract

- **Imports.** An allowlist check over `runtime/`. Devin's `experiments/check_submission.py` covers the static part. Add: no `allin.*` imports except `allin.bot` and `allin.cards`; the `aip_` prefix on every module; no stdlib name collisions; exactly one `Bot` subclass in `bot.py`.
- **Syntax.** Everything compiles under Python 3.11.
- **Kit contract snapshot.** Record `GameState` and `Action` field names and types, the `legalise` rules and the `Limits` values in a test, so that a twist-day `git diff` that changes them fails loudly.
- **Check S: scoring against the written rule.** It catches benchmarks scored against an outdated rule. Friday's version is the scoring check in #11's card (`FRIDAY.md` at `b732592`), and a repository test follows ([Q-D6](#133-for-devin-engineering-measurements)).
  - **Why nothing else catches it.** The organisers can change scoring in writing while the kit stays the same. That passes the kit SHA, the gitlink check, the preflight and the contract snapshot, because none of them reads the written rule. Every benchmark `points` value would then follow the old rule.
  - **The fixture** holds:
    - the written rule's source: a document and its date, or the SHA-256 of the saved announcement;
    - the hand cap;
    - the leaderboard measure;
    - the points each seat gets on five reference finishes.

    The expected values are worked out by hand from the written text. They are never produced by running the kit's scorer, or the check would prove nothing.
  - **The assertion.** Each of these must match the fixture exactly (to 1e-9):
    1. **The benchmark's scorer.** Every benchmark score comes from `allin.scoring.table_points` in the loaded kit, called with its default `POINTS`, as `play_match` calls it (`local.py:20,159`). It must reproduce every finish. If recorded tables are rescored ([§12](#12-implementation-milestones-and-twist-runbook)), the rescorer must reproduce them instead.
    2. **Our settlement.** `aip_icm` with `EventConfig.payouts` must reproduce every finish, once they exist.
    3. **The cap.** The cap the tables were played to must equal the fixture's hand cap. That is `allin.table.EVENT_STRUCTURE.max_hands`, unless the run passed `play_match` another structure ([§12](#12-implementation-milestones-and-twist-runbook)). `EventConfig.hand_cap` must equal it too, once it exists.
    4. **The measure.** The benchmark's endpoint, mean points per table, must be the leaderboard measure the written rule names.

    **What #11's check covers.** It runs items 1 and 3 against the loaded kit, on the same five finishes, and records the kit SHA and the announcement's SHA-256. Item 4 is confirmed by hand from the announcement. Item 2 waits for implementation.
  - **Where the written rule comes from.** At the pin, it is the kit README as recorded in `RULES.md`. On Friday it is the announcement or a written clarification; if neither mentions scoring, the kit README again.
  - **The five finishes at the pin.** Points are listed in seat order, and seat 0 survives. The values were worked out by hand, and the kit's scorer agrees with them.

    | Finish | Points by seat |
    | --- | --- |
    | S1. Seats 1–5 bust on different hands: seat 5 first, seat 1 last | 40, 25, 15, 10, 6, 4 |
    | S2. Seats 1 and 2 bust on the same hand, seat 1 from the larger start stack | 40, 25, 15, 10, 6, 4 |
    | S3. As S2, but with equal start stacks: seats 1 and 2 split 2nd and 3rd | 40, 20, 20, 10, 6, 4 |
    | S4. Cap reached with seats 0 and 1 left, on 9,000 and 3,000 | 36.25, 28.75, 15, 10, 6, 4 |
    | S5. Cap reached with seats 0–2 left, on 6,000, 4,000 and 2,000 (Malmuth–Harville) | 31, 27.333…, 21.666…, 10, 6, 4 |
  - **On failure.** No `points` result from that kit counts as evidence until §12's recovery steps are done. Settlement is ambiguous, so the override is off ([§12](#12-implementation-milestones-and-twist-runbook)). The starter upload is unaffected.

### 10.2 T1: unit tests with oracles

| Component | Oracle and acceptance |
| --- | --- |
| Evaluator | All 2,598,960 five-card hands: the ordering matches PokerKit and there are exactly 7,462 distinct values. Also 1,000,000 random 7-card hands, with zero disagreements. Scalar and batch paths must agree. |
| ICM | Matches `allin.scoring.icm` to 1e-9 on 10,000 random tables with 2–6 survivors, including ties and tiny stacks. Bust ordering matches `scoring.place_points`, including `RESEARCH.md`'s simultaneous-bust oracle (35, 30, 15, 8, 8, 4). |
| Outcome builder (U-1, U-2) | Pots, eligibility, splits, odd chips and uncalled returns match `allin.hand.play_hand` on every showdown of 10,000 recorded hands with side pots and ties. Every vector conserves chips. Busts are ordered as `place_points` orders them. |
| **Hand-200 regression** | The [§6.5](#65-evaluator-odds-outcomes-utility) spot, built as a `GameState` and driven through `adapt` → `pots_of` → `outcomes_two_player` → `value`. Checks: the four vectors; the four values to 1e-6 against the official scorer; A folds and B calls; in chips mode both call. The test fails if anything upstream of U collapses win and tie into one equity. |
| **E1 eligibility, cap-call and override fixtures** | The [§12](#12-implementation-milestones-and-twist-runbook) predicate on built `GameState`s. Odds are stipulated, so no equity engine is needed (Devin's development versions: PR #9). **Eligible:** the hand-200 spot and the PR #7 spots in E1's fixture table, including the exact break-even at 51.4294% wins and 2% ties. Also a bettor who covers hero and keeps chips behind, down to a single chip: calling puts hero all in, so it counts. **The cap comes from configuration:** the spot at hand 150 is eligible when `hand_cap` is set to 150. **Each negative case gives its reason:** the same spot at `hand_cap − 1` (`not_cap`); an all-in with another seat still to act, and an all-in already called by a seat with chips behind (both `not_closing`); a short all-in plus a caller (`multiway`); `View.exact` false (`inexact`); a flop all-in and a turn all-in (`no_odds`). **Not counted:** a bet that leaves the bettor one chip behind when hero also keeps chips after calling, and hero's own shove. **Values:** on the eligible spots, every branch value matches the official scorer to 1e-6. L picks the scorer's better action at the stipulated odds, and at the exact tie either action has zero regret. C follows the chip edge. **Override:** O's two tests in §12, the point-odds check and the override fixtures. O switches only when every member of its Θ favours the other action by more than ε. Otherwise it plays the starter's action and records the reason. |
| Fallback (U-3) | Each trigger produces its reason code, at most 16 bounded vectors, and an `approx` count rather than a fault |
| Action builder | For 100,000 random (state, intent) pairs drawn from real engine states, `allin.hand.legalise` returns no note |
| Adapter | Against `HandRecord`s from real `play_table` runs: positions, blinds, `committed` and `start_stacks` exact in ≥99.9% of states; `exact = False` only with multiple all-ins |
| Preflop tables | Symmetry: Win[h, j] = Lose[j, h] and Tie[h, j] = Tie[j, h]. Spot values (for example AA against one random hand) within Monte Carlo error. An independent 1M-sample recomputation of 50 random entries, win and tie separately. |
| River exact odds | Win, tie and loss weights each equal brute-force enumeration through `eval7` on 1,000 random spots. `RESEARCH.md`'s A♠Q♦ on Q♥9♣6♠3♦2♣ gives 868 wins, 6 ties and 116 losses. |
| Monte Carlo odds | Win and tie converge to the exact values within 3σ for fixed n. Joint winner sets match exact enumeration on small river spots. Fixed-seed benchmark mode is reproducible. |
| Opponent model | Synthetic action streams with known frequencies: estimates converge; an empty model equals the priors |

### 10.3 T2: properties over real tables (in-process, our bot in every seat and against mixed opponents)

For every decision:

- `act` returns an `Action` and never raises.
- `legalise` returns no note: zero `INVALID` and zero `ADJUSTED`.
- Benchmark mode is deterministic.
- No state leaks from the spare instance: module-level mutable state is unchanged after the warm-up acts.
- The spare instance is freed after `gc.freeze()`: a weak reference to it is dead once the harness drops it.
- **Tier 0 identity.** `aip_tier0` returns the same action as `examples/starter_bot.py` on every state in the corpus.
- **Telemetry.** On clean runs the counters show zero faults. `decisions` equals the number of `act` calls.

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
  - **Fault injection.** Make every stage raise in turn. Each time:
    - the guard must return the Tier 0 action;
    - the circuit breaker must trip after k failures;
    - telemetry must record `fault.<stage>.<type>`, `disabled.<module>` and `fallback.exception`, while the kit records no `ERROR`.
  - **Last-decision telemetry.** This is the regression for the gap HQ found in c1508ab ([§6.8](#68-decision-telemetry)).
    - **Unit.** For each flagging kind, record it as the instance's final event, with no later `act` or `flush`. The captured stream must hold its line.
    - **Harness.** Start `python -I -B -m allin.harness` on a bot that flags only on a state whose hand number is neither 1 (the warm-ups) nor its configured cap, for example hand 7.
      - Send `start` and one `act` with that state, read the reply, and kill the process.
      - The captured stderr must hold the flag line after the second `hello`, carrying hand 7. A line from the spare's warm-up therefore cannot satisfy the test.
  - **Bad data.** Delete or corrupt the data file. The bot must start in degraded mode and stay legal.
  - **Memory.** Peak resident memory ≤150 MB.
  - **Startup cost.** Whole-child CPU ≤250 ms on 3.11 (machine A) and within the Linux budget. The measure is a cold `python -I -B -m allin.harness` given one `start` request and then end of input, charged from launch through exit, as M3 measures it. It is an upper bound, and reports must label it "whole-child, through exit", not start-to-ready ([§2](#2-measurements-behind-the-design)). A workload that fails is never reported as a timing:
    - **Nonzero exit, or a first reply other than `ready`:** it fails at once.
    - **Still running when the watchdog expires:** it is killed and fails. That covers a bot that never replies `ready`, and one that replies but never exits. The second passes Devin's preflight, which only needs `ready`. It fails here because this measure runs through exit.
    - **The watchdog is a wall-clock limit on each child** (`startup_cost.py --watchdog-s`, 30 s by default). It only stops a hang. It is not the 250 ms budget, and it never enters the reported CPU.
- **T5 packaging.**
  1. `tools/build_submission.py` builds the zip and runs `check_submission`. The zip must be ≤4,000,000 bytes.
  2. It unpacks the zip into an empty temporary directory and starts it with the harness under 3.11, in an environment with **PokerKit not installed** (`allin` installed with `--no-deps`).
  3. It asserts that the bot is not in degraded mode and plays 20 tables with zero problems.
  4. It records the file hashes in `submissions/<date>/metadata`.

### 10.6 Strength benchmarks (T6)

- **Two runners for two questions.**
  - Strength uses **in-process** tables: our class instantiated directly, `allin.table.play_table` and `allin.scoring.table_points`, benchmark mode, parallel across cores, deterministic.
  - **Both runners score with the loaded kit's `table_points`.** Before either runner's points count as evidence, Check S must have passed for that kit SHA and the written rule in force, against the scorer and hand cap the run used ([§10.1](#101-t0-static-and-contract)).
  - **Both record and enforce the same provenance:** `allin` imported from `vendor/all-in-kit`, a clean submodule, and the submodule's HEAD equal to the committed gitlink (`experiments/benchmark.py:88–94`). A changed kit is therefore benchmarked on a review branch that commits its gitlink ([§12](#12-implementation-milestones-and-twist-runbook)).
  - Compliance uses the subprocess runner (Devin's `benchmark.py`) in official-limit mode.
  - Measured on machine A: 300 in-process starter tables took 56 s on one core. Estimate: our bot costs about 0.3–0.4 s per table per core.
- **Opponent pools:**
  - **P0:** the house default (`tag,tag,caller,caller,random`).
  - **P1:** starter ×5.
  - **P2:** self-play, the previous version ×4 against the candidate ×2. E1 is different: it seats five frozen copies of the current entry against each arm, so the other five seats are identical across arms ([§12](#12-implementation-milestones-and-twist-runbook)).
  - **P3:** a synthetic field Devin builds under `experiments/opponents/`. Archetypes:
    - an aggressive shover;
    - a nit;
    - a min-raiser;
    - a station that raises only the nuts;
    - an LLM-style tight-aggressive bot with odd sizes;
    - a starter variant;
    - a bot that times out a lot (folds).
  - Pool weights are pre-declared: P3 40%, P0 20%, P1 20%, P2 20%. **One P3 family is held out from all tuning** and used only for confirmation.
- **Run suitability.** A run is fit for promotion only if every compared arm is clean on two sources: the kit's diagnostics and the bot's own telemetry ([§6.8](#68-decision-telemetry)).
  - **Kit diagnostics** (already in `benchmark.py`): no `ERROR`, `INVALID` or death.
  - **Bot telemetry:** no caught exception, disabled module, fault fallback, degraded start, unsupported state, budget skip in benchmark mode, or missing, cut or unverified telemetry.
  - **Official points are kept unchanged** in every case. Unsuitable runs are reported as `COMPROMISED`.
  - **Budget-affected runs** (competition-mode skips) are compliance evidence, not strength evidence.
  - **Approximation counts** are reported per arm and never flag a run.
- **Telemetry regression fixtures** (Devin, under `tests/fixtures/`, asserted in `tests/test_benchmark.py`):
  - **`benchmark-guarded-failure/`.** Instrumented. Its engine raises on every call; the guard records the fault, trips the breaker after three, and answers with Tier 0. Acceptance:
    - the kit's `ERROR`, `INVALID`, `ADJUSTED` and death counts are all 0, which shows the kit cannot see this failure;
    - `suitable` is false, with `guarded_exception` ≥3 and `module_disabled` ≥1 per process;
    - fallback decisions (`exception`, then `disabled` once the breaker trips) equal all decisions;
    - official points are recorded unchanged.
  - **`benchmark-guarded-clean/`.** The same guard and telemetry around the starter's rule, which never raises. It must be `suitable`, instrumented, with zero faults. This proves the check gives no false positive.
  - **`benchmark-telemetry-silent/`.** It declares `AIP_TELEMETRY = 1` but writes nothing, so it must be unsuitable with `telemetry_missing`.
  - **`benchmark-last-decision-only/`.** This is the end-to-end regression for the last-decision gap. It is instrumented and plays the starter's rule cleanly, so its `hello` and every earlier hand are clean. It records one flagging event only on its last `act` of the table, then returns a legal action.
    - **Setup: the table ends without warning.** The table runs on a short `Structure` whose `max_hands` is below the fixture's configured `hand_cap`. From the bot's side, the last hand is therefore not the cap hand, and no cap-hand delta follows it. This is the case immediate writes exist for: a table ending early, or a bust hand.
      - The seat must stay alive to the table's last hand, for example against passive opponents.
      - The event must fall on the process's last `act`, for example by folding at the seat's first decision of the last hand.
      - The test confirms both from the kit's hand records.
    - **Variants:** `fallback.unsupported`, `fallback.invariant`, a benchmark-mode `skip`, and a caught exception.
    - **Acceptance, for each variant:**
      - the kit's `ERROR`, `INVALID`, `ADJUSTED` and death counts are 0;
      - `hello` is present;
      - `suitable` is false, with the variant's issue kind;
      - official points are unchanged.
    - **Cap-hand variant.** The same table runs to the fixture's configured cap, and the event falls on its last `act` there. This covers the cap-hand delta and the `e1` path. It must be unsuitable too.
    - **Spare-only variant.** Only the first instance built in the process records the event, so it happens only in the spare's warm-up. It must be unsuitable too.
    - **Clean variant.** An `approx` event on the last `act` must stay suitable.
    - **Proof the fixture detects the gap.** Devin runs it once with c1508ab's export exactly: faults and disabled modules written at once, everything else only at the first `act` of a new hand, and no cap-hand deltas.
      - Under that export, every non-exception variant, cap-hand and spare-only included, must wrongly report `suitable`.
      - Under this design, every flagging variant must report `unsuitable`.
  - **Existing fixtures.** `benchmark-broken/` (an uncaught raise) keeps its current kit-detected `COMPROMISED` result, and the starter stays "not instrumented" and suitable.
- **Promotion rule.** This adopts `RESEARCH.md`'s methodology.
  - Pre-declare the question, δ, the seeds and the sample size.
  - Promote a challenger only if all four hold:
    - every run of both arms is suitable, as defined above;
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
| **Tier 0** | The official starter's decision rule, copied verbatim. Pure Python on `GameState` and `allin.cards` only, ≤30 µs. |
| Literal | Check if free, otherwise fold. Equals the harness default but is never charged as an error. |

**Why Tier 0 is the starter's rule.**

| Option | Trade-off |
| --- | --- |
| Our own rule policy | Possibly stronger, but needs its own benchmark to show it is no worse than the starter |
| Check-or-fold literal only | Simplest, but much weaker than the starter over a whole table |
| **The starter's rule** | Weak, but it *is* the reference and the fallback entry. A guarded failure therefore degrades to known, benchmarked behaviour. |

- **Decision: the starter's rule.** The starter uses only `allin.cards`, which Tier 0 may import, and the kit invites copying it.
- **Identity test.** T2 checks that `aip_tier0` and `examples/starter_bot.py` choose the same action on the whole state corpus.
- **Twist day.** If the starter changes, runbook step 1 diffs it and Tier 0 is re-copied.

| # | Failure | Cause | Detection | Response | Test |
| --- | --- | --- | --- | --- | --- |
| F1 | Exception in a stage | Bug, unexpected state | Guard `except Exception` | Tier 0 action. After 3 failures in a module, a circuit breaker disables it for the instance. Each is a telemetry fault, and any fault makes a benchmark run unsuitable for promotion. | T4 fault injection; §10.6 guarded-failure fixture |
| F2 | Decision overrun | Stage slower than predicted, slow server | Clock admission, online harness estimate | Skip optional stages; slow mode if r > 3. Each skip is counted as an expected budget skip ([§6.8](#68-decision-telemetry)). A late reply costs one fold and taxes the next decision. | T3 |
| F3 | GC pause | Large tracked heap | `gc.callbacks` in T3 | `gc.freeze()` after init; few allocations | T3 |
| F4 | Process death (stuck ≥10 ms, killed) | Runaway loop, huge allocation | Not detectable from inside | Bounded loops everywhere, capped array sizes, no recursion on data. After a restart: empty model, correct play (P5). | T4 restart, T3 maximum |
| F5 | Data missing or corrupt | Upload extraction, truncated zip | Manifest shape, dtype and checksum at import | Degraded mode (Tier 1 or 0). T5 refuses to ship a package that degrades. | T4, T5 |
| F6 | Startup over 1 s | Heavy import work on a slow server | T4 startup CPU measurement | Startup budget ≤250 ms; no work at import that scales with data | T4 |
| F7 | Spare instance pollutes state | Module-level mutable state | T2 leak check | Instance-only state (§5.2 rules) | T2 |
| F8 | Illegal or adjusted action | Sizing bug | T2: `legalise` notes | Total action builder (§6.3) | T1, T2 |
| F9 | Unknown state shape (twist) | New fields or semantics | Adapter: `Unsupported`, `View.extras` | Tier 0 for that decision; runbook triage | T0 snapshot, T7 |
| F10 | Betting replay inconsistency | Multiple short all-ins | `View.exact = False` | Baseline action without utility refinement (U-3 `inexact`), counted as an approximation | T1 adapter, T1 fallback |
| F11 | Server Python or numpy differs | Version drift | Calibration and import checks | 3.11-compatible code, no new numpy APIs, `allow_pickle=False` | T0, T5 on 3.11 |
| F12 | BLAS or other hidden threads bill CPU | numpy thread pools | T3 thread check | Thread environment variables set before numpy; no BLAS in the hot path | T3 |
| F13 | Opponent model misled | Non-monotone or adaptive opponents | Archetype detector | Shrinkage; the exploit size is bounded by configuration | T6 P3 |
| F14 | Wrong objective (chips, not points) | Scoring ambiguity | Owen confirms (Q-O1) | `utility = "chips"` switch, tested in T7 | T7 |
| F15 | Outcome vectors unavailable or too many | Multiway spot without a joint source, more than 32 vectors | Outcome builder (U-3 triggers) | Bounded valuation, counted as `approx.<reason>` | T1 fallback; A4 |
| F16 | Telemetry lost, silent or incomplete | Export bug, output cap, a table that ends straight after a flagging event | `benchmark.py` finds no `hello`, the kit's cut marker, a malformed line or a gap in sequence numbers | Flagging events are written inside `act`, so the end of a table cannot hide them. The run is marked unsuitable (`telemetry_missing`, `telemetry_cut` or `telemetry_unverified`). In benchmark mode a failed write raises to the kit. Competition play is unaffected. | T4 last-decision tests; §10.6 silent and last-decision fixtures |
| F17 | Scoring against an outdated rule | The organisers change scoring in writing, and the kit's scorer stays the same, with an unchanged SHA or an unchanged `scoring.py` | Check S ([§10.1](#101-t0-static-and-contract)). The kit SHA, the gitlink check and the preflight cannot see it. | No `points` from that kit count as evidence. The build leaves `scoring_confirmed=False`, so the override is off (settlement ambiguous). Owen asks the organisers. Once they answer, recorded tables are rescored only after a payout-only change; any change that affects play, the hand cap included, needs a rerun ([§12](#12-implementation-milestones-and-twist-runbook)). The starter upload goes ahead, because the starter reads no scoring. | T0 Check S; §12 override fixture `ambiguous` |

---

## 12. Implementation milestones and twist runbook

Today is Wednesday 9 December. Lock-in is Friday 11 December at 18:00. **Every milestone ends with a submittable artefact.**

**The official starter is the reference.**
- It is the fallback entry, copied unmodified into `submissions/` in M0.
- It is the reference arm in every comparison.
- It is Tier 0's decision rule ([§11](#11-failure-modes-and-fallback-behaviour)).

A strategy change replaces the entry only if it beats the current entry under the [§10.6](#106-strength-benchmarks-t6) promotion rule. §4–§8 describe the envelope these steps build within. They are not a commitment to build all of it: each step after E1 starts only when its stated evidence is in.

| Step | Window | Scope | Exit gate |
| --- | --- | --- | --- |
| **M0: safety, telemetry, reference** | Wed evening | `runtime/` layout, `bot.py` guard, `aip_telemetry`, adapter and betting replay, action builder, clock (no calibration yet), Tier 0 (the starter's rule), GC and thread setup, `build_submission.py`. Devin: the `benchmark.py` telemetry integration and the four telemetry fixtures, including the last-decision-only fixture ([§6.8](#68-decision-telemetry), [§10.6](#106-strength-benchmarks-t6)). The unmodified starter is copied into `submissions/` as the fallback entry. | T0; T1 (adapter, action builder); T2 (including the Tier 0 identity test); T4 (fault injection, restart, last-decision telemetry); T5. The telemetry fixtures give the required verdicts. |
| **M1: what E1 needs, nothing more** | Thu morning | `aip_eval`, preflop win and tie tables, `river_odds`, `aip_outcomes` (U-1, and the U-3 checks that route a spot away from it), `aip_icm`, calibration, the census, and the E1 cap-call module with its eligibility predicate, records, arms, frozen odds set Θ and override. No joint source and no U-2 builder: they wait for E3. | T0 Check S; T1 (evaluator exhaustive, ICM, tables, outcome builder, **hand-200 regression**, **E1 eligibility, cap-call and override fixtures**, simultaneous-bust oracle, fallback); T3 on machine A and Linux |
| **E1: closing all-in calls on the cap hand** | Thu midday | The first strategy experiment, below | §10.6 promotion rule, with E1's sparse-result rule |
| **Conditional steps** | Thu afternoon and evening | Only those whose entry evidence holds (table below) | §10.6, each against the current entry |
| **Freeze and rehearse** | Thu night to Fri 14:00 | Tuning through configuration only. T7 rehearsals. Build the starter, the current entry and its Tier 0 single file into `submissions/`. Rehearse #11's card on the venue laptop, Check S included. | All gates green on 3.11 Linux; artefacts hashed; #11's setup block passed on the venue laptop; reveal-to-first-upload dry run ≤15 minutes |

**E1. Point against chip utility, and a bounded override, for closing all-in calls on the cap hand.** This is `RESEARCH.md`'s first challenger and experiment 3, cut down to the spot HQ's matched continuation study recommends ([`results/LATE_CALL_STUDY.md`](results/LATE_CALL_STUDY.md), PR #7). On the cap hand the settlement is exact, and an earlier window is a different hypothesis. HQ ruled on the scope, the sparse threshold and the override on 9 December ([`DECISIONS.md`](DECISIONS.md)). Before any run, these are pre-declared and recorded in `DECISIONS.md`: the questions, the eligibility rule, the frozen odds set, the seeds and the run budget.

- **Questions.** Hold everything else identical. On all-in calls that close the action on the cap hand:
  - **Full table.** Does choosing between fold and call by official points (arm L) raise mean points per table, compared with choosing by chips (arm C)?
  - **Decision level.** Where the bounded override (arm O) replaces the starter's action, does the new action have more expected official points? This must hold across the whole frozen odds set, with nothing else changed.
- **Eligible decisions.** A decision is eligible only if every condition below holds.
  - When condition 1 holds but a later one fails, the first failing condition is counted as its reason (`allin_call.<street>.<reason>`, [§6.8](#68-decision-telemetry)) at every hand. The census for A4 and E2–E4 therefore comes from the same predicate.
  - An ineligible decision is played by Tier 0, the starter's rule, in every arm.

  | # | Condition | Reason if it fails |
  | --- | --- | --- |
  | 1 | **All-in call.** Hero faces `to_call > 0`, and either the bet hero faces was made all in or calling puts hero all in | Not counted: not an all-in call |
  | 2 | **Closes the action.** After the call, no seat can act again in the hand: no other seat is left to act on this street, and at most one seat still in the hand has chips behind | `not_closing` |
  | 3 | **Exact pots.** Contributions and pots are known: `View.exact` | `inexact` |
  | 4 | **Settlement uniquely determined.** Exactly one opponent can win chips hero is eligible for, so rule U-1 gives the fold, win, tie and loss vectors ([§6.5](#65-evaluator-odds-outcomes-utility)). Under each of the four, every seat's final stack and place is then fixed, including odd chips and the order of same-hand busts. E1 has no U-3 fallback. | `multiway` |
  | 5 | **A validated win/tie/loss source for the street.** Preflop it is the heads-up class tables; on the river, exact enumeration. Each must pass its T1 oracle, card removal and ties included. Flop and turn have no source in M1, and E1 needs no new equity engine. So flop and turn spots are counted here and played by the starter (HQ ruling). | `no_odds` |
  | 6 | **Cap hand.** `hand_number == EventConfig.hand_cap`, which mirrors `Structure.max_hands`, 200 at the pin (`bot.py:63`, `table.py:29,52`). `GameState` has no cap field, so the cap comes from configuration. It is checked last, so before the cap the census still separates the other reasons, and `not_cap` counts spots that would be eligible on the cap hand. | `not_cap` |

  - **Candidate actions** are exactly fold and call, in every arm. On these spots no other seat could respond to a raise, so the kit offers none (`min_raise_to` is None, `hand.py:267–268`). The starter's rule therefore folds or calls.
  - **What is exact.** The cap hand's end-of-hand stacks are final, so each vector's point value is the official score: `scoring.place_points`, with ICM over survivors and same-hand busts ordered by start stack. The win, tie and loss probabilities are still estimates. L uses one central range prior from configuration, and O uses the frozen odds set below. As in the study, a choice is exact *conditional on those probabilities*.
  - **At most one per table.** After an eligible call or fold nobody can bet again in that hand, and the cap hand is the last.
- **Arms.** C, L and O are one build and differ only in `cap_call_utility`.

  | Arm | Eligible decisions decided by | Role |
  | --- | --- | --- |
  | R | The official starter, unmodified | Reference and fallback entry |
  | C | Chips over the §6.5 vectors (`cap_call_utility="chips"`) | Control |
  | L | Official points over the same vectors, central prior (`"icm"`) | Full-table candidate |
  | O | The starter's action, unless the bounded override below replaces it (`"override"`) | Decision-level candidate (Q-O7) |

  - **Identical elsewhere.** Every other decision in C, L and O is played by Tier 0, the starter's rule.
  - **Identical work.** On an eligible decision, every arm computes the same things, so their work, timing and telemetry match. Configuration picks which result decides. Each arm computes:
    - the chip value;
    - the point value under the central prior and under each member of the odds set;
    - the override's choice;
    - the Tier 0 action.
  - **Frozen opponents** (HQ ruling). In every pool, the other five seats hold the same frozen bots in every arm, and their hashes are recorded. For E1, P2 (self-play) seats five copies of the frozen current entry against the arm, not §10.6's "previous version ×4 against the candidate ×2".
  - **Fallback.** A fault on an eligible decision falls back to Tier 0, is counted, and makes the run unsuitable ([§6.8](#68-decision-telemetry)). The starter stays the fallback entry.
  - **Dropped from v1.2:** arm I (points on every all-in), the 25-hand window, and preflop shoves and calls before the cap. Those are E4 and E2.
- **The bounded override, arm O** (HQ's Q-O7 ruling).
  - **The comparison.** Let *a* be the starter's action on the spot, and *b* the other one. For each member θ of the frozen odds set Θ, g(θ) is the expected official points of *b* minus those of *a*, over the U-1 vectors.
  - **The rule.** O plays *b* only if g(θ) > ε for every θ in Θ. Otherwise it plays *a*, and the record keeps the reason:
    - `starter_better`;
    - `sign_change`: g changes sign across Θ;
    - `within_margin`: a tie, or a gain no larger than ε;
    - `no_support`: the odds source does not cover the spot.
  - **Ambiguous settlement switches the override off.** Check S ([§10.1](#101-t0-static-and-contract)) is an offline test, so the bot cannot run it.
    - The build sets `EventConfig.scoring_confirmed` to True only from a saved Check S pass for the kit and written rule in force. It defaults to False.
    - While it is False, O plays the starter on every eligible spot, and each is counted as `ambiguous`.
  - **Θ, the frozen odds set.** It is fixed on development data before any E1 run, and its hash is recorded in the pre-declaration.
    - **Contents.** Θ holds a plausible set of opponent ranges for the all-in, crossed with the odds uncertainty of each source. Preflop, that is the class tables' residual error against exact per-combo enumeration. On the river it is zero, because enumeration is exact.
    - **Each member** gives separate win, tie and loss for hero's actual cards, with card removal.
    - **Held-out check.** Θ is checked independently on held-out seeds and a held-out opponent family. In simulation every hand is known, so it can be measured how well Θ covers the all-in ranges opponents actually played.
    - **Research's range audit** is on branch `research/qo7-range-audit` at `3a1dd2b` (`results/QO7_RANGE_AUDIT.md`). It tests two cap-hand spots with three equal stacks of 4,000.
      - **Preflop,** A♠A♦ facing 3,600 more: calling beat the starter's fold under every range tried, by 4.89 to 6.37 points.
      - **River,** Q♠J♦ facing 2,000: the sign depends on the opponent's range, so the starter's call stays.
      - **Not yet usable for Θ.** HQ re-ran its script and got the same results. That shows it reproduces. It is not an independent recomputation, and nobody has judged whether the ranges are realistic. It may inform Θ only once its actions, ranges and seeds are confirmed independently.
  - **ε** covers numerical error and the estimation error above. It is fixed with Θ.
  - **Why one range cannot settle a boundary spot.** HQ's check uses PR #7's balanced fixture with 2% ties, and I reproduced it with the official scorer.
    - The break-even win probability is 51.4294%.
    - Call − fold is −0.0880 points at 51% and +0.1170 at 52%.
    - A Θ that straddles that line changes sign, so O keeps the starter's action.
  - **Cost.** Preflop it costs K table lookups. On the river, one enumeration over the opponent's combos is reweighted K times. It happens at most once per table, and T3 measures it. If the clock doesn't admit it, O plays the starter's action and counts `skip.override`, which is unsuitable in benchmark mode.
  - **Before O is proposed for competition, all of these must hold:**
    1. **Zero regret on the exact oracle fixtures** at the stipulated odds. This is the point-odds check below: Θ holds only those odds, and ε is numerical tolerance. Where the two actions tie exactly, either one counts as optimal.
    2. **Clean matched runs.** Every run is suitable and the pairing check passes.
    3. **Validated latency and startup** (T3, T4).
    4. **Identical behaviour outside the specified spots.** O matches R move for move everywhere else (pairing check).
    5. **Θ passes its held-out checks.** Any material held-out regression of O against R, and any evidence that the odds model is wrong, is investigated and explained first. What counts as material is pre-declared with the run budget.
    6. **O is validated as the artefact that would be uploaded:** the starter plus the override, as its own frozen arm, not inferred from L. Where O and L choose differently, only O's own runs count.
  - **Not a criterion.** The realised points on disagreement tables are a showdown gamble. A lucky or unlucky result there can neither certify nor veto the override.
  - **Entry.** HQ may propose O once all six hold. Owen decides whether it enters.
- **Records.** Each eligible decision writes one `e1` record at once ([§6.8](#68-decision-telemetry)), holding:
  - hand, seat, street, survivors and effective BB;
  - the win, tie and loss probabilities under the central prior;
  - the chip and point values of fold and call;
  - the minimum and maximum of g over Θ, with the override's choice and reason;
  - each utility's choice, the starter's action, the Tier 0 choice, and the action played.

  The runner adds the table seed and the arm. **Actual disagreements** are counted per contrast:
  - **L vs C:** the chip and point choices differ.
  - **O vs R:** the override's choice differs from the starter's action.
- **Pairing check.** R, C, L and O all play the starter's rule until an eligible decision, and the starter draws no random numbers (`examples/starter_bot.py`). Paired tables are therefore identical move for move up to that decision, and it ends all betting in the last hand. So:
  - C's, L's and O's records for the same table seed must match in everything except the action played.
  - A paired table without an actual disagreement must give both arms of that contrast identical points: C and L, and O and R. So must C and R, where C played the Tier 0 choice.
  - Any violation means the arms differ somewhere else, for example through the `random` module that in-process tables share with house bots. The run is then unsuitable (`e1_pairing_broken`).
- **Fixtures for the exact control.** These need no equity engine, because their odds are stipulated. Devin's development versions are in PR #9. Values are recomputed with the official scorer.
  - **What each arm must do.** L and O follow different rules, so they are tested differently.
    - **L** must choose the scorer's better action at the fixture's stated odds. At an exact tie, either action passes.
    - **O, point-odds check.** Set Θ to the fixture's stated odds alone and ε to numerical tolerance. O must then have zero regret: it plays the scorer's better action, and at an exact tie it keeps the starter's.
    - **O, override fixtures** (below). With a wider Θ and a real ε, O must follow its frozen rule. Keeping the starter's action on a `sign_change` or `within_margin` spot is a pass, even where the other action scores better at some odds in Θ.
    - **C's** regret is reported.
  - **The hand-200 regression** ([§6.5](#65-evaluator-odds-outcomes-utility)): fold 25.755109. L folds A and calls B; C calls both.
  - **PR #7's hand-200 column, plus its break-even.** All three players put in 400 preflop, then the shover moves in on the river and the third player folds. The fold value is 25.785714 in the balanced spots, which is a different spot from the regression's.

    | Stacks before the hand (hero / shover / third) | Win / tie / loss | Call − fold, points | Call − fold, chips | L | C |
    | --- | --- | ---: | ---: | --- | --- |
    | 4,000 / 4,000 / 4,000 | 48 / 2 / 50% | −0.703 | +516 | Fold | Call |
    | 5,600 / 5,600 / 800 | 48 / 2 / 50% | −3.840 | +484 | Fold | Call |
    | 4,000 / 4,000 / 4,000 | 51 / 2 / 47% | −0.088 | +768 | Fold | Call |
    | 4,000 / 4,000 / 4,000 | 51.4294 / 2 / 46.5706% | 0.000 | +804 | Either | Call |

  - **Override fixtures.** Each uses a stipulated Θ on the spots above:
    - a Θ wholly on one side of break-even, with every gain larger than ε. O switches if the starter's action is the worse one, and otherwise keeps it (`starter_better`);
    - a Θ that straddles break-even (`sign_change`);
    - a Θ whose gain is within ε (`within_margin`);
    - a spot outside the odds source's support (`no_support`);
    - `scoring_confirmed=False` (`ambiguous`).

    In each of the last four, O must play the starter's action.
- **Evidence.** Conditional evidence and full-table strength are reported separately, whatever the verdict.
  1. **Conditional evidence**, about decisions given the odds:
     - the exact control on the fixtures above;
     - Θ's held-out checks;
     - the override's choices and reasons across Θ.
  2. **Eligible decisions and actual disagreements**, per contrast, arm and pool, by survivors and effective BB, with the exclusion counts by reason.
  3. **Full-table strength.** These are paired official points: L − C, and separately O − R. C − R and L − R are secondary. The mean difference per actual disagreement is a diagnostic, not a criterion.
  4. **Finish distribution** on disagreement tables: places, and busts at the cap.
  5. **Suitability.** Every run must be suitable ([§10.6](#106-strength-benchmarks-t6)), including the pairing check. Check S must have passed for the kit and written rule in force ([§10.1](#101-t0-static-and-contract)). Any arm proposed for entry gets one compliance run through `benchmark.py` in official-local mode.
- **The sparse rule** (HQ ruling: K_min = 30, a reporting threshold only).
  - **Why results are sparse.** Only tables with an actual disagreement can differ, so the mean difference per table is f × g. Here f is the share of tables with a disagreement, and g the mean point difference on them.
  - **Disagreements need three or more survivors at the cap.** With two, points are linear in chips, so C and L agree (AD-3). f has not been measured; E1 measures it.
  - **The count.** For each contrast reported, count the distinct, independent paired tables with an actual disagreement: one per table seed, never twice for one seed.
    - **Fewer than 30:** that contrast is **unresolved (sparse)**, whatever its estimate.
    - **30 or more:** report the paired interval. A strength claim then needs the §10.6 promotion rule, with δ = 0.5 points per table.
  - **The run budget** is fixed in `DECISIONS.md` before the first run. Runs never continue until 30 events arrive. Reaching 30 says nothing about power.
  - **What δ demands.** At the fixtures' gaps (0.088 to 3.84 points), meeting δ needs a disagreement on at least 13% of tables, even at the largest gap.
  - **What noise demands.** Each disagreement is a showdown gamble. At the balanced 48% spot, L − C per disagreement has mean +0.70 and standard deviation 10.2 points. Excluding zero at 95% would take about 800 disagreements.
  - **Expected verdict for L against C: unresolved (sparse).** E1 still delivers:
    - a fault-free, correctly paired build;
    - the exact control;
    - O's conditional evidence;
    - the census that gates E2–E4.
- **Verdict.**
  - **Unsuitable runs.** An unsuitable run, or one without a passing Check S, gives no verdict. It is fixed and rerun.
  - **L against C** is judged by the promotion rule alone. The better of C or L replaces the starter only if it also passes that rule against R.
  - **O against R** is judged by the six override conditions, not by a full-table win. A sparse full-table result stays "unresolved (sparse)" and is reported as such. It does not stop a validated override being proposed.
  - **Otherwise** the incumbent stays. Eligible decisions keep the starter's rule in later builds, like every other decision the entry hasn't changed.
  - **Entry.** Owen makes every entry decision.

**Conditional steps.** Each changes one thing against the current entry, is pre-declared, and is judged by §10.6. An unresolved comparison keeps the incumbent. The census in E1's runs comes from the starter's play, because C, L and O play Tier 0 everywhere else.

| Step | Enters only if | Comparison |
| --- | --- | --- |
| E2. All-in decisions outside E1's scope, valued in chips over the §6.5 vectors: preflop shove-or-fold at ≤ `pushfold_max_bb`, and preflop and river calls of an all-in (v1.2's E1 scope, without the window) | E1's runs were suitable, so the build and its telemetry are verified. E1's census also shows preflop decisions at ≤ `pushfold_max_bb` are ≥10% of the entry's decisions in the pool-weighted mix. | Paired points against the current entry |
| E3. Flop and turn all-ins: budgeted heads-up and joint Monte Carlo, with the U-2 builder (`RESEARCH.md` experiment 4) | E2 has a verdict, and the census shows that flop and turn all-in calls plus multiway spots (`allin_call.*.multiway`, or `approx.no_joint` once E2 runs) make up ≥10% of decisions facing an all-in call | Equity error against decision error and point regret, then paired points against the current entry |
| E4. Point utility before the cap: horizon-adjusted or continuation-based (Q1, Q11) | *Gate accepted by HQ for a later experiment.* A pre-declared matched continuation study, using the method of `results/LATE_CALL_STUDY.md`, must find a deployable class of spots. **Defining the class:** only what the bot can observe, all predeclared: hands remaining, relative position and observable state. Opponent policies are stated, and used only for offline sensitivity tests. **Hold-outs:** seeds and one plausible opponent family. **Passing:** in each prespecified variant used to justify the class, the paired lower bound of the candidate action's point advantage over the incumbent's must be positive. A reversal or an unresolved variant keeps the class exploratory. E1 must also not have resolved against L. **Scope:** E4 never enters E1, and opening E4 promotes nothing. | Paired points against the current entry, with the held-out family, plus the study's spots as fixtures |
| E5. Deep and shallow preflop charts, postflop one-street sizing (AD-6, AD-7) | The per-regime diagnostics of E1's and E2's runs show the entry losing chips in the ≥25 BB regime against P0 or P3 | Paired points against the current entry |
| E6. Opponent model (AD-8) | A11 and A12 pass on house-bot simulations, and E5 has been promoted | Paired points against the current entry, including the held-out family |

**Twist runbook, Friday.** The operating card is HQ's `FRIDAY.md` in PR #11. It was rehearsed on 9 December against the pin and against a disposable kit with the cap cut to 160. Where this section and the card differ, the card governs. This section states only what the architecture needs from it.

- **Where the release is tested: in a separate checkout of team `main`,** #11's `$ALLIN_DESK/team`, with its submodule detached at the release commit. Two repository facts make this the right place and rule out a kit clone anywhere else.
  - **The preflight.** `check_submission` loads the kit relative to its own checkout (`experiments/check_submission.py:26–27`).
    - Run from that checkout, it tests the release.
    - It never tests a kit cloned outside a checkout: it would silently check the old pin instead.
    - #11 also asserts where `allin` was imported from.
  - **Paired benchmarks.** `benchmark.py` refuses a submodule that differs from the committed gitlink, and an `allin` imported from anywhere else (`experiments/benchmark.py:88–94`).
    - Paired runs on a changed kit therefore run on a review branch that commits the new gitlink and the matching lock.
    - The check stays enabled. The in-process strength runner ([§10.6](#106-strength-benchmarks-t6)) records the same provenance and refuses the same mismatches.
  - **The pin on `main`** moves only through a reviewed pull request, and Owen approves changes to the shared repository (#11).
- **Roles, as in #11.**
  - **Owen** pastes the announcement and uploads from Owen's laptop.
  - **Devin** retrieves the release, runs the smoke test, and records each file's source and hash.
  - **Claude** reads the announcement and the full diff, says which scoring, state, legality or timing assumptions changed, names one decisive test, and transcribes the written scoring for Check S.
  - **HQ** names each file and hash to upload. If HQ has not named one by 16:35, Owen uploads the release's starter without waiting (Owen's decision of 10 December, recorded in #11).
- **The first upload is the release's starter,** once #11's smoke test passes in that checkout: the preflight with `--startup`, and one table. It waits for nothing else:
  - not for the T0, T2 or T7 suites, which gate later uploads only;
  - not for M0 or Tier 0 artefacts, which may not exist;
  - not for a scoring clarification, because the starter reads no scoring. It imports only `allin.bot` and `allin.cards` (`examples/starter_bot.py:45–46`).

  A challenger replaces it only after the same smoke test on its exact upload zip and a paired comparison under the new rules (#11).
- **Check S at the reveal, before any score is read** ([§10.1](#101-t0-static-and-contract)). The runnable version is the scoring check in #11's card (`FRIDAY.md` at `b732592`).
  - **Transcribing.** Claude works out the card's `WRITTEN_CAP` and its five `WRITTEN` rows by hand from the written rule. The source is the announcement or a clarification; if neither mentions scoring, the kit README.
  - **Running.** Devin runs it in the release checkout.
    - It checks the loaded kit's hand cap and the five finishes.
    - It stops unless the loaded kit is the release recorded in the evidence directory, has no local changes, and the announcement is saved there.
    - Each run writes a new log with the kit SHA and the announcement's SHA-256.
  - **By hand.** The card's check does not cover the leaderboard measure. Claude confirms it from the announcement.
  - **What counts as evidence.** A benchmark result counts only if a passing Check S exists for its kit SHA and announcement hash, and for the scorer and hand cap that produced it.
- **Same kit SHA, changed written scoring or hand cap.** This is the case nothing else catches.
  - **What passes anyway.** #11's diff is empty. The gitlink check and the preflight pass, because neither reads the written rule.
  - **What goes wrong silently.** Every benchmark follows the old rule. `play_match` scores with the kit's `table_points` and its default `POINTS`, and plays to the kit's `EVENT_STRUCTURE` unless its caller passes another structure (`local.py:20,137,159`). `benchmark.py` passes none.
  - **Check S fails. Then:**
    1. No `points` result from that kit counts as evidence.
    2. Settlement is ambiguous, so the override is off and L is not entered.
    3. Owen asks the organisers which rule applies, as #11 already says.
    4. The starter upload goes ahead regardless.
  - **If the organisers answer with a new kit,** start again from #11's reveal block. Results from the old kit don't carry over.
  - **If they confirm the written rule and the kit stays as it is,** `EventConfig`, Check S's expected values and any rule settings inside the compared bots follow their answer. What changed then decides whether the tables already played can be used:

    | Confirmed change | Tables already recorded | Do this |
    | --- | --- | --- |
    | **Payout-only:** the points paid for each place, or final chips instead of points | Still the right tables, for bot files that have not changed | Rescore them under the confirmed rule |
    | The hand cap | The wrong tables. If the cap moves from 200 to 160, the score depends on the stacks after hand 160. `benchmark.py` saves only the stacks at the end of the table. If the cap rises, the extra hands were never played. | Rerun the same seeds at the confirmed cap |
    | Anything else that affects play: stacks, blinds, seats, cards, betting, the time limit | The wrong tables | Rerun the same seeds under the confirmed rule |
    | Scoring that needs something the records don't hold, such as bounties or a new tie-break | Not enough to score from | Rerun, and save what the new scoring needs |

    - **More than one change, or any doubt about whether play is affected:** rerun, then score under the confirmed rule. Never rescore tables that were played under the wrong cap.
    - **A bot rebuilt or reconfigured for the new rule is a new artefact.** It needs its own runs, even after a payout-only change. That covers L and O, which read `EventConfig`, and the challenger in #8 and #10, which reads the cap and the scoring metric from its `event.toml`.
    - **Check S must pass again** against the scorer and the cap that are actually used: the rescorer, and the structure passed to the rerun. The kit's own defaults still hold the old rule, so #11's check keeps failing against them.
  - **The tools for this don't exist yet** ([Q-D8](#133-for-devin-engineering-measurements)). On an unchanged kit, even a rerun of `benchmark.py` repeats the old cap and the old payouts. Until Q-D8 is built, a written-only change leaves no valid local scores, so the release's starter stays the entry. A file promoted before the reveal was judged under the old rule, so it needs a rerun like any other. The first upload is not delayed.
  - **What Q-D8 can't cover.** The unmodified kit can't play a new card or betting rule at all. If one is announced only in writing, Owen asks the organisers for a kit that has it.
- **The steps**, with #11's times:
  1. **16:15, reveal.** Run #11's reveal and smoke blocks. Claude's reading, the decisive test and Check S proceed in parallel. If `examples/starter_bot.py` changed, Tier 0 is re-copied for later builds.
  2. **16:30, first upload.** The release's starter, as above.
  3. **16:30–17:30, adapt.** Change one thing at a time in configuration or modules, against the passing baseline. Upload the main candidate by about 17:00, so it gets practice tables before the board freezes at 17:30. After the freeze there is no field feedback.
  4. **17:30–17:45, final candidate.** Run full T2, T3 and T5 on the new kit. **The team target is 17:45, and nothing untested is uploaded after it.** Keep the previous passing file ready for rollback, and after any rejected upload check which file the portal lists.

| Twist class (examples) | Where it lands | Prepared by |
| --- | --- | --- |
| Structure (stacks, blinds, levels, cap, antes) | `aip_config`. The state supplies blinds and stacks. With antes, the chart priors go stale but the runtime EV path stays valid. A new cap changes `EventConfig.hand_cap` and Check S's cap. Points recorded under the old structure don't carry over: rerun. | T7 Structure variants |
| Scoring (payout vector, winner-take-all, chips, knockout bounties), whether or not the kit changes | `aip_config.payouts` and `utility`, plus a bounty term in `aip_icm`. Check S's expected values are re-transcribed from the written rule. Recorded tables may be rescored only after a payout-only change. | T0 Check S, T7 `points` variants, AD-3 switch |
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
   - *Feeds:* E4 ([§12](#12-implementation-milestones-and-twist-runbook)).
3. **Q3. Regime boundaries.** At what effective depth (no antes) should the bot switch from raise-or-fold to shove-or-fold, and where do 3-bet shoves start? *Acceptance:* A3.
4. **Q6. Opponent inference from censored, showdown-free observations.**
   - Which statistics are estimable without bias?
   - What Beta priors and strengths should we use?
   - How many observed hands separate the archetypes caller, tight-aggressive, random and starter-like, with ≥90% accuracy?
   - *Acceptance:* A11 and A12 on house-bot simulations.
5. **Q4 and Q5. Outcome approximations.**
   - Q4: the decision error and point cost of the U-3 bounded valuation against exact joint outcomes, by street, opponent count and side-pot structure. Also the n that joint Monte Carlo needs to estimate winner sets per pot.
   - Q5: the point loss from Monte Carlo noise at n = 128, 256 and 512 near thresholds, valued over separate win, tie and loss vectors, and the minimal n per street.
   - *Acceptance:* A4 and A9.
6. **Q11. The hand-cap endgame.**
   - Strategy in the last N hands, given the terminal ICM: when should a big stack fold out, and how should a short stack gamble?
   - Does point utility help before the cap at all, and where? E1 covers only the cap hand, where points are exact. HQ's matched continuation study found that the better action one hand before the cap depended on button position, and near the threshold possibly on opponent policy. A window defined only by hands left is therefore not enough ([`results/LATE_CALL_STUDY.md`](results/LATE_CALL_STUDY.md)).
   - *Acceptance:* a pre-declared matched continuation study, then a paired benchmark (E4).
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
- **Q-O6. Event-night fast path.** This is now settled by HQ's card in PR #11, pending its merge.
  - The release is tested in a separate checkout of team `main`, with the submodule detached at the release.
  - Paired benchmarks need a review branch with the new gitlink.
  - Owen uploads and approves changes to the shared repository.

  v1.3's "fresh clone outside the repository" is withdrawn. The preflight would not have tested that clone ([§12](#12-implementation-milestones-and-twist-runbook)).
- **Q-O7. E1's adoption rule.** *Ruled by HQ on 9 December* (`DECISIONS.md`): a narrow decision-level override on exact, action-closing cap-hand spots, with the starter as fallback. The conditions are in §12 (arm O).
  - A sparse full-table result stays unresolved.
  - A realised outcome on disagreement tables neither certifies nor vetoes the override.
  - Owen keeps the entry decision.
- **Owen.** Please confirm that implementation may start (AGENTS.md rule 1) and that Devin implements under `runtime/`.

### 13.3 For Devin: engineering measurements

- **Q-D1. Re-run the §2 measurements on the Linux x86 machine** (3.11 and 3.12). Use the scripts in `experiments/spikes/` (M1–M7) and report the speed ratio r against machine A.
- **Q-D2. Threads.** Confirm on Linux whether numpy's import starts BLAS threads, and whether they consume CPU while idle (compare `process_time` with `thread_time`).
- **Q-D3. Data load.** Measure `.npz` load time, compressed versus uncompressed, at 2.5 MB.
- **Q-D4. Pairing.** Measure the pairing correlation ρ for the paired benchmark, so §10.6 can size runs.
- **Q-D5. Telemetry in `benchmark.py`.** Implement the [§6.8](#68-decision-telemetry) integration and the four [§10.6](#106-strength-benchmarks-t6) fixtures, including `benchmark-last-decision-only/` and its check against c1508ab-style deltas. Confirm that the capturing launcher adds no measurable CPU to the bot's charged time.
- **Q-D6. Check S as a repository test.** Friday is covered by the scoring check in #11's card, so nothing is needed before the reveal. Afterwards, build the [§10.1](#101-t0-static-and-contract) fixture and test from it. They must pass at the pin and fail when one written value is changed. Add what the card's version leaves out: `aip_icm` and `EventConfig.hand_cap` once they exist, the leaderboard measure, and the latest Check S result in `benchmark.py`'s provenance.
- **Q-D7. A start-to-ready boundary measurement**, if anyone needs a start-to-ready figure: sample the child's CPU when it replies `ready`. M3's whole-child figures are an upper bound only ([§2](#2-measurements-behind-the-design)). The ≤250 ms gate does not need it.
- **Q-D8. Benchmarks under a confirmed rule the kit doesn't hold.** [§12](#12-implementation-milestones-and-twist-runbook)'s recovery steps need both parts if the organisers change a rule only in writing. The kit stays unmodified.
  - **Rerun.** `benchmark.py` takes the confirmed hand cap, or a full `Structure`, and the confirmed payouts. It passes the structure to `play_match(structure=…)` and scores each `TableResult` with `table_points(points=…)`. Its manifest records the structure and payouts it used. Today it records `EVENT_STRUCTURE` whatever was played.
  - **Rescore.** A small tool for payout-only changes reads the saved `tables.jsonl`. `table_points` can't take those records, because it needs each seat's stack at the start of the hand it went out on. The records do hold enough: a knocked-out seat earns the mean payout over its saved `places`, and survivors split the top payouts by `allin.scoring.icm` on their `final_stack`. Chips are `final_stack` itself. It must match `table_points(points=…)` on tables where both can run.
  - **Check S** runs against whichever scorer and structure were used.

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
- **Side-pot eligibility with several short all-ins.** Only approximate. `exact = False`, and the bot skips utility refinement in favour of the baseline action ([§6.5](#65-evaluator-odds-outcomes-utility) U-3).
- **Actions after our last decision.** Never observed.

After a mid-table restart, everything in `View` is rebuilt from the next `GameState`. Only the opponent model is lost, and it falls back to its priors. T1 adds the research's three fixtures as adapter tests:

- the final hand;
- a short all-in that cannot reopen the action;
- a multiway side pot.

**2. Can the utility be swapped without changing anything else?**

Yes, by construction.
- **One utility function.** Utility is the single function `utility(stacks, start_stacks, fixed_places, cfg)`. It is applied to the outcome vectors that `aip_outcomes` builds, and `value()` averages it over them ([§6.5](#65-evaluator-odds-outcomes-utility)).
- **One mode setting.** The mode is set in configuration: `icm`, `chips`, or a future `continuation` estimate.
- **Nothing else reads it.** Ranges, odds, outcome vectors, candidate actions, sizing and the fallback ladder never read the mode. E1 is exactly this ablation.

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

These are drafted here as proposals for HQ review. Owen or Devin moves accepted ones into `DECISIONS.md`. HQ's four rulings of 9 December, on E1's scope, K_min, Q-O7 and E4's gate, are already recorded there. Items 2, 7 and 9 below reflect them.

1. **Architecture.** A table-driven hybrid with bounded refinement and a Tier 0/1/2 fallback ladder. No CFR blueprint, real-time search or learned policy. *Reopen if* the twist removes the time limit or the field proves strong postflop.
2. **Utility.**
   - **Showdown odds.** They keep win, tie and loss separate.
   - **Valuation.** Every all-in decision is valued as the probability-weighted utility of its outcome stack vectors ([§6.5](#65-evaluator-odds-outcomes-utility)). Multiway and side-pot spots that can't be resolved take a bounded fallback, which is counted.
   - **Point utility.** It is exact Malmuth–Harville ICM through the subset dynamic programme, switchable to chips.
     - **E1** tests it against chips only on closing all-in calls on the cap hand, preflop or river, where it is the official score.
     - **The bounded override** may replace the starter's action on those spots under HQ's Q-O7 conditions.
     - **Before the cap**, point utility is a separate hypothesis (E4).
   - *Reopen on* Q-O1, Q1, Check S failing, E1 or E4.
3. **Time control.** A CPU-time anytime deadline (charged target 500 µs), the mandatory path ≤150 µs on machine A, startup calibration, and fixed-count benchmark mode. *Reopen on* Linux measurements (Q-D1) or practice evidence.
4. **Packaging.** `runtime/` is the flat image of the upload zip: `aip_` modules and `.npz` data with a manifest. Degrade rather than crash on bad data. Tier 0 also ships as a single file. *Reopen on* Q-O4.
5. **Adoption rule.** Research results, including ChatGPT's and this document's, are adopted only after an independent recomputation and a non-losing paired benchmark.
6. **Benchmarks.** In-process runs for strength, the subprocess runner for compliance, and CPU-time gates rather than local wall-clock timeouts. A run is suitable for promotion only if both the kit's diagnostics and the bot's own telemetry are clean.
7. **Event night.** Follow HQ's card in PR #11:
   - Test the release in a separate checkout of team `main`, with the submodule detached at the release. The preflight loads the kit relative to its own checkout.
   - Paired benchmarks need a review branch that commits the new gitlink, and the gitlink check stays on.
   - Run Check S before reading any score. After a written-only change, rescore recorded tables only if the change is payout-only. Otherwise rerun.
   - The first upload is the release's starter after the smoke test. Owen uploads.
   - The pin on `main` moves through a reviewed pull request.

   *Reopen if* Owen or HQ change the card.
8. **Decision telemetry.** The bot counts, per instance:
   - caught exceptions;
   - fallback decisions by cause and tier;
   - disabled modules;
   - budget skips;
   - approximations.

   Counts are readable in-process and exported as `AIPT1` stderr lines.
   - The first occurrence of every event that flags a run is written inside the `act` call that caused it, so the end of a table cannot hide it.
   - Evidence the runner cannot confirm is complete is unverified.
   - Any fault, or unverified telemetry, makes a benchmark run unsuitable for promotion. Official points are never altered ([§6.8](#68-decision-telemetry)).
9. **Build order.** The official starter is the fallback entry, the reference arm and Tier 0's rule.
   - The first strategy experiment is E1: point against chip utility for all-in calls that close the action on the cap hand, preflop or river, with arms identical elsewhere and the other five seats frozen.
   - Fewer than 30 paired disagreement tables in a contrast is "unresolved (sparse)". The run budget is fixed in advance.
   - A bounded override (arm O) may still be proposed on conditional evidence (Q-O7 ruling). Owen decides entry.
   - Every later step enters only on its stated evidence ([§12](#12-implementation-milestones-and-twist-runbook)).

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
- **2026-12-09, v1.2** (HQ review of `e2314d4`).
  - **Equity-to-utility contract.** It now keeps win, tie and loss apart and values outcome stack vectors ([§6.5](#65-evaluator-odds-outcomes-utility)):
    - two-player showdowns, rule U-1;
    - multiway and side pots, rule U-2;
    - fallback triggers, rule U-3.
  - **Hand-200 regression.** Added from `RESEARCH.md` and reproduced through the official engine and scorer.
  - **RULES.md.** Added the kit facts that §6.8 relies on: no end-of-table message, the 64 KiB output cap, and stderr captured only on request.
  - **Telemetry and suitability.** Specified decision telemetry and its `benchmark.py` integration, separating expected budget skips and approximations from unexpected failures. Added three fixtures, including the always-failing guarded policy ([§6.8](#68-decision-telemetry), [§10.6](#106-strength-benchmarks-t6)).
  - **Timing scripts.** Fixed both, as Devin's review asked: process CPU clock, nonzero exits naming the failed workload, the kit path passed as an argument.
  - **Measurements.** Re-measured M1–M4 three times on each interpreter, with the raw output and machine record in `results/architecture-spikes-20261209/`. Most figures are lower than v1's. The exception is 3.11's `gc.collect()`, at 887–902 µs against 853.
  - **Milestones.** Restructured §12 around E1, with the starter as the reference, the fallback entry and Tier 0's rule. Later steps are conditional on evidence.
- **2026-12-09, v1.3** (HQ review of `c1508ab`).
  - **E1 narrowed** to all-in calls that close the action on the cap hand (`hand_number == hand_cap`, 200 at the pin), with exact two-player settlement branches, as HQ's matched continuation study recommends ([`results/LATE_CALL_STUDY.md`](results/LATE_CALL_STUDY.md), PR #7, merged here from `main`).
    - **Eligibility:** a six-condition predicate, with the reasons for exclusion counted at every hand.
    - **Arms and pairing:** arm I and the 25-hand window are dropped. C and L play Tier 0 everywhere else and do identical work. E1 adds a pairing check.
    - **Records and fixtures:** E1 records go out at once. PR #7's three hand-200 spots, recomputed with the official scorer, join the exact control.
    - **Sparse rule:** a sparse full-table result is unresolved, with the expected verdict stated (Q-O7).
  - **Conditional steps renumbered.** v1.2's E2–E5 are now E3–E6. The new E2 takes the all-in decisions v1.2's E1 covered before the cap. E4, point utility before the cap, now enters on matched continuation evidence, not on L beating C.
  - **Last-decision telemetry gap closed.**
    - The first occurrence of every flagging event, and every E1 record, is written inside `act`. This rests on the kit's reply order and its stderr reader.
    - Sequence numbers and `telemetry_unverified` cover incomplete evidence, and in benchmark mode a failed write raises to the kit.
    - New regressions: T4 last-decision tests and the `benchmark-last-decision-only/` fixture, which must catch c1508ab's behaviour ([§6.8](#68-decision-telemetry), [§10.6](#106-strength-benchmarks-t6)).
  - **RULES.md.** Added the kit facts these rely on: reply order, stderr draining and reaping, the spare's hand-1 warm-up, and the hand cap.
- **2026-12-10, v1.4** (HQ re-review of `cd96aa9`, comment 7561273551, and HQ's Friday cross-check request, comment 7569106240).
  - **HQ's four rulings**, recorded in `DECISIONS.md` and applied in §12, AD-3, §10, §13 and §14:
    - **Q-O7: a bounded override, arm O.** It replaces the starter's action only where the other action earns strictly more expected official points by more than ε, for every member of a frozen odds set Θ. Otherwise the starter acts. O has six conditions before it can be proposed. It is validated as its own frozen arm, and realised luck neither certifies nor vetoes it. Owen decides entry.
    - **K_min = 30** is a reporting threshold only. It is counted per contrast (L vs C, O vs R) over distinct paired tables. The run budget is fixed in advance, and runs never continue until 30 events arrive.
    - **E4's gate.** Classes are defined only from what the bot can observe. Opponent policies are for offline sensitivity tests. Seeds and one opponent family are held out, and every justifying variant needs a positive paired lower bound.
    - **E1 is preflop and river only.** Each street needs a validated win/tie/loss source, and settlement must be uniquely determined for every seat. The other five seats are frozen across arms, P2 included.
  - **Startup wording corrected** (HQ, Devin's review of `startup_cost.py`).
    - M3, §8.2, the T4 gate, the script's docstring and both READMEs now say "whole-child CPU, launch through exit". The `harness-start` row is an upper bound, not start-to-ready.
    - HQ's ready-then-120 ms control was reproduced: 15.0 against 135.7 ms. No numbers were re-measured. The fail-fast checks are unchanged.
  - **Friday cross-check against PR #11.**
    - §12's runbook now defers to #11's card.
    - The v1.3 "fresh kit clone outside the repository" is withdrawn. `check_submission` loads the kit relative to its own checkout, and `benchmark.py` refuses anything but the committed gitlink.
    - The first upload is the release's starter after #11's smoke test, and waits for nothing else.
  - **Check S** (T0, F17) catches scoring against an outdated rule when the written rule changes and the kit does not. It uses five hand-derived reference finishes, the cap and the leaderboard measure.
  - **RULES.md.** Added the kit facts Check S and the startup wording rely on: `play_match`'s scorer, and when the runner charges startup.
- **2026-12-10, v1.5** (independent review of `7487bce` by ChatGPT, relayed by HQ in comment 7572474771).
  - **Recovery after a written-only change.** v1.4 allowed recorded finishes to be rescored whenever the kit stayed the same. That could score tables played to the wrong cap.
    - Rescoring is now only for payout-only changes and unchanged bot files. A new cap, or anything else that affects play, needs a rerun.
    - The tools for either don't exist yet (Q-D8). Until they do, a written-only change leaves the release's starter as the entry.
  - **E1 tests now match E1's rules.**
    - A bettor left one chip behind is not counted only when hero also keeps chips. When calling puts hero all in, it counts, which is how PR #9's merged predicate already works.
    - L is tested at its stated odds. O is tested at point odds, and separately against its override rule. No rule changed.
  - **Startup watchdog.** `startup_cost.py` now kills a child that outlives a wall-clock limit, and a regression test covers bots that never reply or never exit. No timings were re-measured.
  - **Brought up to date:** Check S now points to the check in #11's card at `b732592`, Q-D6 is reduced to what that leaves out, the range audit is in the shared repository, and §12 has the 16:35 backup Owen confirmed.
