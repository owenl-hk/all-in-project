# All In Liverpool · Phase-one mathematical research

**Private team working paper · 9 December 2026 · Pre-twist · Research owner: ChatGPT**

Use **average finishing-place points per six-seat table** to compare bots. Build the first comparison around a small, fast policy and one change to its decisions near elimination or the hand cap. The competition bot has yet to be selected.

## Executive summary

1. **Optimise the score the engine awards.** The advertised 10,000 games and chip-count headline omit the actual ranking rule. The participant kit awards **40 / 25 / 15 / 10 / 6 / 4** by finish. When several bots survive hand 200, a stack-based Independent Chip Model (ICM) divides the open awards. A six-seat table distributes exactly 100 points. [Liverpool event][event] · [Official rules §3.3][rules] · [Kit][kit] · [Scorer][score]
2. **A profitable chip call can lower our ranking.** In a legal last-hand example below, calling needs **43.90%** equity in chips and **53.11%** win probability in points under a no-tie model. At a 48% chance to win, calling gains 336 expected chips yet costs 1.04 expected points. Before the cap, future blinds, position and opponent skill affect those thresholds.
3. **Runtime changes which mathematics pays.** The server allows **1 ms CPU per decision** and **1 s CPU at table startup**. On this machine the kit's six-survivor ICM function took **1,617 µs at p99** for one evaluation. An independently checked subset calculation took **86 µs at p99**. One modelled action can require several evaluations. Test the whole decision path, including history and harness overhead. [Kit][kit] · [Runner][runner]
4. **The pilot found substantial variation.** Across 40 matched pairs on the default lineup, the supplied TAG policy beat the starter by an estimated **0.85 points/table**, 95% paired interval **[−3.49, +5.19]**. On a random-heavy lineup, the corresponding exploratory estimate was **+4.66 [0.97, 8.36]**. Both lineups use house opponents. Neither establishes the strength of a team bot against entrants.
5. **The first experiment worth funding** is an ablation of chip-based versus point-based all-in decisions using the same equity estimates, ranges and bet sizes. Keep an unseen opponent-family test for the finalist. At the 16:15 twist reveal on 11 December, recheck the scorer and interface before assigning the remaining build time. [Kit][kit] · [Participant pack](#source-register)

**Evidence convention.** *Verified* identifies a published condition or inspected engine behaviour. *Derived* gives consequences of a stated model, including worked proofs. *Measured* gives local observations. *Hypothesis* identifies a decision that needs testing. All statistics and examples use the pre-twist pin.

## Verified competition conditions

The team checkout is based on project commit `04d4354ca345ac41b63a9771ff57cdbde3c719e3`. Its clean submodule points to organiser revision `5b2b58fe4558e87c3bc6c4835041a9321900a8db`, kit version `2026.12.4`. On 9 December the organiser’s live main branch showed the same full commit, and its published README agreed on scoring and time limits. The organiser’s public rules updated 4 December and participant emails supplied the event conditions. The private final-server scheduler was unavailable for independent inspection. [Official revision](https://github.com/KernlDigital/all-in-kit/commit/5b2b58fe4558e87c3bc6c4835041a9321900a8db)

| Question | Verified answer and operational consequence |
|---|---|
| What takes place on Friday? | Liverpool, 11 December 2026. Teams of one or two build in Python for 90 minutes. Doors 16:00, twist 16:15, build and uploads 16:30, public board freezes 17:30, uploads lock 18:00. The newest passing upload is used. AI coding tools are allowed. Keep unreleased details private. [Rules][rules] · [Kit][kit] · [Participant pack](#source-register) |
| What is a table? | Six bots, 2,000 chips each, 12,000 total. No-limit Texas hold’em on a standard deck, no ante in the pinned engine. Stacks persist across hands. Stop with a sole survivor or after 200 hands. Eight 25-hand blind levels are 10/20, 15/30, 25/50, 50/100, 75/150, 100/200, 150/300 and 200/400. The button advances to a live seat. [Table][table] · [Hand engine][hand] |
| How do ties and the cap work? | Later elimination ranks higher. For same-hand eliminations, the larger **start-of-hand** stack ranks higher. Equal starting stacks share the mean of the places concerned. Survivors receive ICM shares of the highest remaining places. A cap survivor can earn a fractional score. Overall standing uses mean points per table. The public 10,000-game figure does not specify how many tables each entrant receives. [Scorer][score] · [Kit][kit] · [Event][event] |
| What can the policy observe? | Its two hole cards, visible board and street, seat and button, hand and blind-level numbers, small/big blind amounts, total pot, per-seat remaining stacks, current-street bets and in-hand flags, call cost and raise bounds. History is a tuple of street, seat and resolved action for this hand, excluding blinds. Opponents have seat identifiers only. A zero stack in an active hand may indicate an all-in player. [Bot API][api] · [Starter][starter] |
| Which information is missing? | No other hole cards, future cards, entrant identity, field standings, explicit range, side-pot eligibility vector or end-of-hand feed appears in the bot API. Only turns on which the bot is called provide observations. An offline replay can contain all hole cards, including folded cards. Restrict labels from those replays to evaluation or offline training with deployment-visible inputs. [Bot API][api] · [Local runner][local] |
| Which actions are legal? | Fold, check, call or raise to a **total amount committed this street**. Adding chips to raise to target T costs T minus the bot's street bet. Both raise bounds can be absent. Use current bounds, including for short all-ins. The call cost is what this stack can pay. The engine handles side pots and normalises invalid or adjusted actions. [Bot API][api] · [Hand engine][hand] |
| What happens under load? | Server allowance 1 ms CPU per action, 1 s CPU startup per table. A late move checks if free and otherwise folds. A simple timeout retains memory. A dead process forfeits the hand and restarts at its next eligible hand with fresh memory. Three deaths retire it for the table. A caught exception in `act` is recorded separately from process death. The runner also declares wall backstops. The local file runner uses wall time. [Runner][runner] · [Starter][starter] |
| What can be submitted? | One Python file or a ZIP up to 4 MB with top-level `bot.py`. Runtime imports are standard library, `allin` and `numpy`. Ship precomputed assets alongside the bot. Startup includes running a spare instance on three synthetic states and constructing the live instance. Offline PokerKit is an engine dependency. The harness explicitly describes a bot environment without PokerKit, and importing `allin.scoring` pulls it in transitively through `allin.table`. Check imports in the submission environment. [Kit][kit] · [Harness][harness] · [Scorer][score] |
| What does local practice measure? | Default CLI uses 100 tables, seed 1, with two TAGs, two callers and one random opponent. File bots run in subprocesses under the deadline. Named house bots run in-process. Shorter custom lineups truncate the award vector. Full six-seat tests preserve the event payoff. [CLI][cli] · [Local runner][local] · [Scorer][score] |

## Mathematical foundations

### What moves the leaderboard

**Derived.** For finishing place R, each indicator below earns the increment for reaching that tier.

$$
S=4+2\mathbf{1}_{R\le5}+4\mathbf{1}_{R\le4}+5\mathbf{1}_{R\le3}+10\mathbf{1}_{R\le2}+15\mathbf{1}_{R=1}.
$$

Adding the increments up to any finish recovers the published award. At a split or the cap, average this expression over the tied places or ICM finish distribution. This explains the trade-off between survival and winning. Moving probability mass from sixth to fifth gains 2 points per unit, from second to first gains 15. A policy can increase its win rate and lower its average score by moving enough other finishes to sixth. Exchangeable seats average **100/6 = 16.67** points exactly in expectation. This reference applies to a symmetric field, and a high score against five weak opponents can greatly overstate field strength. [Scorer][score]

Expected points are the natural development target when exposures are comparable. High ranking in a finite field also depends on the joint score distribution. Against a specific rival, the variance of our score lead is our variance plus the rival’s variance minus twice their covariance. Beating five house seats supplies neither the rival’s expected score nor this covariance. To forecast top-three probability, specify the field, table allocation and tiebreak, simulate **whole leaderboards**, and report sensitivity to alternative fields. Under independent tournament replicates report a binomial interval for the fraction finishing top three, alongside the simulation assumptions. Even if a team received 10,000 independent tables from a fixed mixture, a distribution-free 95% Hoeffding bound for its own mean score would have half-width 36√[log(40)/(2 × 10,000)] ≈ 0.49 points. This bounds sampling error in one mean. Entry-level exposure, relative scores and opponent uncertainty still determine ranking risk.

### ICM and the exact last-hand decision

For positive surviving stacks with total T, ICM draws a winner with probability equal to their chip share, removes that player, then repeats for the next place. For distinct players j₁ through jᵣ, multiplying the conditional draws gives the probability of that ordered prefix.

$$
\Pr(j_1,\ldots,j_r)=\prod_{k=1}^r\frac{s_{j_k}}{T-\sum_{\ell<k}s_{j_\ell}}.
$$

Sum the probabilities of a player taking each place, weighted by its award, to get that player's value V. Every ordering uses every open award once, proving conservation of points. Multiplying all stacks by the same positive constant preserves ICM probabilities. Actual play can change under this scaling when blinds remain fixed. With two survivors the official cap value simplifies to **25 + 15s/T**. With a sole survivor the payout is 40. For an eliminated player, assign the place earned before evaluating the remaining stacks. [Scorer][score]

**Exact example at hand 200.** Three players start the final hand with 4,000 chips each. The button shoves, the small blind folds after posting 200, and we are the big blind with 400 posted. We can fold or call 3,600. The pot before our call is 4,600. In the table, stacks are ordered as us, button, small blind. The three previously eliminated players already occupy places 4–6.

| Outcome | Final stacks | Our official points |
|---|---|---:|
| Fold | 3,600 / 4,600 / 3,800 | 25.755109 |
| Call and win | 8,200 / 0 / 3,800 | 35.250000 |
| Call and lose | 0 / 8,200 / 3,800 | 15.000000 |
| Call and tie | 4,100 / 4,100 / 3,800 | 26.898207 |

**Proof and check.** Assuming no ties, the chip threshold is 3,600/8,200 = **43.90%**. The point threshold solves p × 35.25 + (1 − p) × 15 = 25.755109, giving **53.11%**. At p = 0.48, chip EV relative to folding is +336 and point EV is −1.035109. With ties, weight the three distinct call outcomes by their own probabilities. Half a win is the correct chip share for a two-way tie, but the tie stack has its own point value. These four outcomes were replayed with the official hand engine and scorer, with seeds 0, 2 and 20 covering win, loss and tie. The 48% input illustrates the threshold and is not an equity estimate for a particular hand. [Hand engine][hand] · [Scorer][score]

**Before hand 200**, terminal ICM is generally an approximation to continuation value. With identical stacks, the player about to post the big blind can have a different continuation value from the player on the button. At the last blind level the table has just 30 big blinds in total, while the opening stacks are 100 big blinds **each**. A large skill edge, an impending blind increase or a very short third stack can alter a decision before settlement. Gilbert proves that with this decreasing ladder and at least three survivors, a nontrivial chip-fair wager that changes only two stacks lowers both participants’ ICM value and benefits the bystanders. With three or more participants in the wager, the theorem can fail. Test a phase-dependent ICM adjustment and measure calibration by hands remaining. [Gilbert][gilbert]

### From hand strength to action value

- **Terminal call, chip objective.** If P is the eligible pot already in the middle, C the additional call, and e our expected fractional showdown share, chip EV relative to folding is e(P+C) − C. This assumes the call closes the action, no further investment and full eligibility for that pot. The kit pot already contains current-street bets. An opponent still able to raise, later-street bets or side pots require more branches. For side pots, sum each pot's size times our eligible share, subtract additional chips paid and account for any uncalled return. Under point scoring, settle each joint outcome to a vector of stacks and bust places, then average its **point** value. Taking ICM of the mean stack vector generally gives a different answer.
- **Value of a bluff.** For a fresh risk B to win P, assuming every caller beats us, no further betting, and no side pots, chip EV is fP − (1−f)B. The break-even probability that *everyone* folds is B/(P+B). For a half-pot bluff this is one third. Across players use conditional fold probabilities in action order. Multiplication of unconditional fold rates assumes independence, which shared cards, previous calls and common board texture undermine.
- **From chips to points.** In a binary all-in decision with fold value F, win value W and loss value L, W>L gives the threshold (F−L)/(W−L). Separate ties, side pots, multiple busts and different callers into distinct outcomes. When two or more may bust, retain start-of-hand stacks for the official tiebreak. If information needed for an exact reconstruction is missing, bound the outcome or choose a simpler model and log how often it applied.
- **Equity under hidden cards.** Condition on our two cards, board, observed actions, stack sizes, position and legal sizing. A joint range over opponents assigns zero mass to colliding cards. Sample full consistent deals without replacement. With range weights, the target density is proportional to the joint range likelihood on legal deals. Sequentially renormalising separate players' ranges without accounting for the remaining legal mass can bias their joint distribution. Heads-up equities cannot be multiplied to get multiway equity. A tie among k winners contributes 1/k of that pot.
- **Exact range sensitivity check.** With A♠ Q♦ on Q♥ 9♣ 6♠ 3♦ 2♣, enumeration of all 990 possible heads-up holdings gave **868 wins, 6 ties, 116 losses**, or **87.98%** equity. Suppose a river bettor instead holds equally weighted legal combinations of AA, KK, QQ, 99, 66, 33, 22 or Q9 for value, plus suited JT and suited 87 as bluffs. There are **28 value combinations**, all beating us, and **8 bluffs**, all losing. Equity falls to **22.22%**. A pot-sized bet needs one third chip equity to call under the terminal assumptions. The second range is illustrative. A more precise estimate of the wrong range would still choose the wrong action. Counts were checked using PokerKit 0.7.7’s complete showdown ranking offline.
- **Sampling precision.** For independent equally weighted samples of fractional pot share X in [0,1], SE of the mean is at most 1/(2√n). At n=100 this is 5 percentage points, before range-model error. Hoeffding's bound gives n ≥ log(2/α)/(2ε²) for absolute error ε with confidence at least 1−α, or 738 draws for ±5 percentage points at 95%. Correlated rollouts and importance weights require different error analysis. Record decision disagreement and lost point EV near thresholds as well as mean equity error. A rank category such as one pair also omits kickers and the distinction between making a pair and playing the board. [Kit card helpers][cards]

## Multiplayer game theory and published research

The six-seat table is constant-sum in points. Five distinct opponents choose separate policies, may have conflicting interests and eliminate one another. A heads-up best response to each opponent in isolation does not determine a best response to their joint play. A shrinking field changes both the ranges and the payoff of confrontation. Optimise expected points over **lineup compositions**, track poor lineups individually, and keep policy inputs limited to what our seat observed.

| Primary research | Established result | What carries over to Liverpool |
|---|---|---|
| Zinkevich, Johanson, Bowling & Piccione, 2007. [CFR][cfr] | Counterfactual regret minimisation decomposes regret across information sets. In two-player zero-sum perfect-recall games, small average regrets in self-play yield an approximate equilibrium of the solved game via average strategies. | Use a small heads-up endgame as an offline reference. Action and card abstraction introduce error, and this theorem gives no six-player tournament exploitability certificate. |
| Lanctot, Waugh, Zinkevich & Bowling, 2009. [MCCFR][mccfr] | Sampled trajectories can reproduce CFR updates in expectation under the sampling scheme, trading iteration cost against noise. | An offline push/fold abstraction could be useful if stacks really are short. Estimating showdown equity samples cards only. It does not perform a regret update or solve betting strategy. |
| Brown & Sandholm, 2019. [Pluribus][pluribus] · [Supplement][pluribus-supp] | A self-play blueprint, restricted bet sizes and depth-limited search achieved strong measured results against professionals in six-player no-limit hold’em. | Test a small legal bet menu and explicitly handle off-menu opposing bets. The published study measured chip performance under its poker format. Its full online search and performance numbers do not transfer to 1 ms decisions, escalating blinds and placement payouts. |
| Johanson, Zinkevich & Bowling, 2007. [Robust counter-strategies][robust] | In two-player hold’em, restricted response methods trade exploitation of a suspected opponent for robustness when the model is wrong. | Compare a small, shrunk opponent adjustment with a fixed policy. This is an empirical adaptation of the idea. The original worst-case guarantee does not apply to our six-player heuristic. |
| Gilbert, 2009. [ICM and risk aversion][gilbert] | Under ICM a fair two-player wager can transfer expected payout to observers. Multilateral wagers need separate analysis. | Use the actual payout vector and bust order to evaluate examples. Simulation is needed to learn how early ICM is a good continuation model. |
| Burch, Schmid, Moravčík & Bowling, 2018. [AIVAT][aivat] | Known policy probabilities and a heuristic value function can yield an unbiased, lower-variance evaluation estimator under the method's conditions. | Common random numbers and paired table scores are easier to audit first. AIVAT is a later research direction if exact policy probabilities are available and a table-point estimator is validated. Naively subtracting “card luck” can bias comparisons. |

**Opponent adaptation hypothesis.** Estimate an observable tendency such as folding to a bet by counting actual opportunities. A Beta(a,b) prior gives posterior mean (f+a)/(n+a+b) after f folds in n observed opportunities under a stationary binomial model. Prior strength a+b, contexts and the maximum policy change are tuning parameters. Log sparse cells. Deduplicate repeated observations of the same move across callbacks. Treat unseen actions after our last decision as missing. A player who folded earlier or went all-in was ineligible for later opportunities. Test on changing, aggressive and unfamiliar styles. Reset per table and handle memory loss mid-table.

**Model-error bound.** If two candidate models give distributions p and q over the same complete table outcomes, then the difference in expected score is at most **36 × TV(p,q)** since scores lie in [4,40]. This follows by subtracting 4 and bounding the change of expectation of a function in [0,36]. More generally, if every estimated action value has absolute error at most ε, an estimated lead greater than 2ε preserves the true ordering. These are sensitivity bounds. A range label or a calibration plot alone cannot supply ε.

## Feasible research directions and computational costs

| Priority | Approach | Expected cost and failure mode | Evidence that would justify use |
|---|---|---|---|
| First reference | Position, effective stack in big blinds, number active, preflop hand class, pot price and a small legal bet menu | Constant-size lookup and a few branches. At most 169 preflop classes under suit symmetry. A chart that ignores prior action or the short stack behind can recommend a losing shove. | Reliable full-path latency, range- and seat-stratified points, then an untouched lineup test. |
| First challenger | Substitute point-based all-in thresholds for chip thresholds near the cap or elimination | Exact for fully specified terminal outcomes. Small-survivor ICM or a compact approximation may fit. Early application misprices skill and future blinds. | Same base policy and ranges, one changed feature. Measure the affected decisions, exact last-hand regret, and full-table paired point differences. |
| Next challenger | Precomputed equity against a few ranges, board and draw features, restricted bet sizes | Online lookup is cheap. Coarse buckets can merge opposite decisions, especially with blockers, board-only hands or side pots. A 169 × 5 opponent counts × 8 depth buckets × 3 contexts table at 2 bytes/cell uses **40,560 bytes** before metadata. Dimensions illustrate storage only. | Compare against exact small cases and a higher-budget offline oracle, then test whether fewer action mistakes improve points. |
| Conditional | Shrunk per-seat response frequencies | Cheap incremental counts. Partial observations, short tables, changing stacks and misclassification can dominate sampling uncertainty. | Beats the same non-adaptive bot on unseen families, with sensitivity to the prior and to memory reset. |
| Offline study | Monte Carlo equity or shallow policy rollouts | Versatile offline. Showdown equity ignores future folds, bets and placement. Rollouts inherit policy and range bias. A rollout that lets future actions see hidden cards overstates achievable value. | Report error against exact river cases, sample counts and model sensitivity. Distil a useful result into a bounded lookup. |
| Defer | Full six-player CFR/MCCFR, game-tree search, or a learned value network | Training data, twist rework, abstraction error and runtime tails all matter. A tiny offline model could fit, but no entrant-strength gain is established. | Reopen only if the simpler challenger leaves a measured decision error, the model fixes it on holdout data and the packaged bot meets time limits. |

**Enumeration budget.** With one opponent, two hero cards and a five-card board, the river has C(45,2) = 990 opponent hands. With a four-card board, there are 46 × C(45,2) = 45,540 river/opponent combinations. From the flop, C(47,2) × C(45,2) = 1,070,190 unordered final-board/opponent assignments for showdown. Ordered turn and river matter if a policy can bet between them. More opponents require disjoint holdings from the same deck. Cache static features and benchmark any claimed fast evaluator. These counts quantify work without assuming a server instruction rate.

### Measured ICM costs

The kit scorer recursively visits ordered finish prefixes. At six survivors it traverses 1,956 nonempty prefixes per stack vector. An exact alternative groups prefixes by the **set of players already placed**. Set $q(\varnothing)=1$. For each subset $A$ and remaining player $j$, let $w=q(A)s_j/(T-\sum_{i\in A}s_i)$. Add $w$ to $q(A\cup\{j\})$ and $w$ times the award for the next place to player $j$’s value. Process subsets in increasing cardinality or integer-mask order. This is exact because every prefix with that same set leaves identical remaining stacks. There are $n2^{n-1}$ transitions, **192** for six players. The win/loss/tie and fold branches can require distinct vectors.

| Survivors | Official recursion p50 / p99, µs CPU | Subset calculation p50 / p99, µs CPU |
|---:|---:|---:|
| 2 | 2 / 7 | 2 / 6 |
| 3 | 7 / 9 | 4 / 5 |
| 6 | 978 / 1,617 | 44 / 86 |

Measured once in CPython 3.15.2 on macOS arm64. For each n from 2 to 6, generated 512 positive stack vectors from `Random(914)`, each component uniformly drawn as an integer in [1,12000], sequentially across n. Absolute scale cancels. Compared both algorithms for all 2,560 vectors. Maximum absolute difference was **6.4 × 10⁻¹⁴ points**. For the timed rows, each function received 32 warm-ups and one process-CPU timing per vector, nearest-rank percentiles. Calls were timed in-process with prebuilt inputs. The six-seat subset maximum was 126 µs in this run. Neither those measurements nor coarse small-n timer readings cover JSON handling, real histories, action selection, concurrent load or the server CPU.

**Runtime acceptance experiment.** Time the submitted file through the official runner and separately profile the decision body on a fixed corpus. Include cold startup and asset load, first real calls after warm-up, longest legal histories, every street, side pots, all active-seat counts, and first decisions after reset. Record p50/p95/p99/p99.9/max, timeouts per 10,000 decisions, errors, adjustments, deaths and score under enforcement. Keep a single-threaded fast reference. A **proposed** local full-path p99 below 0.5 ms provides headroom for investigation, while deployment evidence comes from the official practice environment wherever telemetry is exposed. Report the observed maximum and numerator/denominator for rare failures. A small average hides a costly timeout on a big decision. Measure ZIP size and actual startup CPU with assets.

## Experimental evaluation methodology

### Pilot performed with the official kit

**Design.** Swapped the focal seat between the unmodified official Starter and the official `TightAggressive` class. Both used the file-bot subprocess path under the 1 ms local wall limit. A file containing an empty subclass exposed the original house TAG policy to that path. The five opponents used their ordinary house paths. Ran 40 fresh seed pairs per roster, one table per arm per seed, with alternating arm order. Within each pair the engine seed, focal seat, other seat assignments and initial bot seeds matched. All 160 tables conserved 12,000 chips and 100 points. No team strategy was implemented.

| Five opponents | Pairs | Starter mean | TAG mean | TAG − Starter, points/table (95% paired t interval) | Tables settled by ICM, Starter / TAG |
|---|---:|---:|---:|---:|---:|
| TAG, TAG, caller, caller, random | 40 | 22.34 | 23.19 | +0.85 [−3.49, +5.19] | 24/40 · 21/40 |
| random, random, random, TAG, caller | 40 | 23.39 | 28.05 | +4.66 [+0.97, +8.36] | 10/40 · 10/40 |

**Interpretation.** The default lineup leaves room for either bot to be stronger. The random-heavy lineup favoured TAG in this sample, but the two unadjusted intervals are exploratory. The difference *between* these two effects has not been established. Cap settlements occurred in **65/160** tables, enough to warrant testing cap decisions against these opponents. Single-cap frequencies vary by policy and lineup. The field may avoid the cap much more often. In the default and random-heavy rosters the correlations between paired scores were only **0.086** and **0.180**. A shared seed cannot keep hole-card assignments aligned once eliminations change the live seats. [Table][table] · [Hand engine][hand]

**Timing and reproducibility.** Starter incurred 4/8,762 and 35/9,441 timeouts across the two rosters. TAG incurred 1/5,678 and 22/7,341. The focal seats recorded zero deaths, decision exceptions, invalid replies or adjustments. Runs used the pinned kit, PokerKit 0.7.7, CPython 3.15.2 and macOS arm64. Local wall-clock timeouts can change a replayed result. Reproduce the schedule with `allin.local.play_match(lineup, tables=1, seed=s)`, preserving each roster's printed order. Use seeds 2026120900–2026120939 and 2026121000–2026121039 respectively, Starter first on even offsets. Identify the focal seat by entrant index zero. Do not pool it with the other named TAG seats. Paired observations appear in the appendix.

### Design for a candidate comparison

1. **Freeze the question.** Name the incumbent and one challenger. Specify the single intended change, score in points/table, minimum worthwhile effect δ, opponent-mixture weights, seed lists, sample size or sequential rule and a runtime acceptance rule before opening results. Save kit SHA, policy and asset hashes, Python version, machine, enforced limits and exact command. Compare both arms under the same effective deadline.
2. **Pair at the table level.** Substitute A or B into the same seat against the same five independent opponent instances. Match table/deck and initial per-seat bot seeds. Reset all state between tables. Randomise or alternate arm order. In a custom schedule, rotate the focal seat across six positions and balance neighbour order across independent blocks. Keep replayed rotations of one seed together in the analysis. Under a changing live lineup the paths diverge naturally. Never force a folded seat to receive cards or change marginal game rules just to maintain pairing.
3. **Change families as well as seeds.** Development uses the default lineup and disclosed style variations. Validation uses preregistered mixtures spanning passive, tight, loose-aggressive, shove-heavy, position-aware and plausible authored strategies. The sealed final test uses independently authored or independently specified opponent families, parameters, seat orders and seeds. Include mixed tables, since five copies of a single policy can create an artificial environment. Keep related policy versions in the same split. Log the calibration/tuning data cutoff. Classify the two pilot rosters as development data.
4. **Estimate the paired effect.** For independent blocks b, let Dᵦ be the mean of matched A−B scores over dependent rotations within that block. Under exchangeable independent blocks, a conventional two-sided 95% interval is mean(D) ± t₀.₉₇₅,ₙ₋₁ × sd(D)/√n. A paired cluster bootstrap resamples entire independent blocks, carrying both arms and all seats together. Stratify resampling by field family where sampling is stratified. On a fixed set of families, uncertainty is conditional on those families. A new-opponent claim needs variation across independently sampled families. The CLI reports a separate marginal interval per bot, and can group names across seats. Neither overlapping intervals nor pooled seat-hand observations test our paired contrast. [NIST][nist] · [Local runner][local]
5. **Respect weighting and sample size.** For fixed mixture weights wₕ use Σwₕ mean(Dₕ). For independent strata its estimated variance is Σwₕ² sₕ²/nₕ. Report per-stratum effects and the worst prespecified mixture as well. A fixed-sample planning approximation is n ≈ [(1.96+0.84)sᴅ/δ]² for two-sided 5% size and 80% power against a true effect δ relative to zero. Using the default pilot sᴅ = 13.57, detecting a **0.5-point** effect would take roughly **5,800 independent pairs** at that variance. A 95% half-width of 0.5 alone takes about **2,830**. These are planning examples. Re-pilot a close ablation to estimate its own variance and trade precision against the build window. [NIST][nist]
6. **Decide once on held-out evidence.** Screen variants cheaply on development data. Freeze one finalist and a fixed confirmatory sample. For example, set δ to 0.5 points/table as a proposed practical threshold. Promote if the point estimate exceeds δ, its paired lower 95% bound exceeds zero, and the prespecified field-risk and reliability checks pass. To claim a gain *of at least δ*, require the lower bound to exceed δ. A wide interval means unresolved, so retain the simpler incumbent. If the interval is wholly inside [−δ,+δ], that supports practical equivalence at the reported confidence level. Protect repeated looks with a valid sequential design or a fixed horizon. For several confirmatory challengers, adjust for multiplicity, e.g. Holm, or use fresh confirmation data for the selected one.
7. **Check where the gain comes from.** Track finish distribution including fractional settlements, cap frequency, blind level at elimination, response to big bets, policy disagreements, errors, timeouts and decision-time tails. For cap tables use implied finish probabilities when decomposing the point score. Separate these from observed outright wins. Decompose the score gain by the ladder increments above. Hand counts and chip EV explain mechanisms. The deciding outcome is full-table mean points under enforcement. If a claimed win disappears after replacing one house family, changing bet sizes slightly, or rounding range parameters sensibly, report the sensitivity.

**Efficiency check.** Estimate Var(A−B) = Var(A)+Var(B)−2Cov(A,B) from a pilot. Pairing helps when covariance is positive and may help very little for diverging policies. Do not discard hard seeds or timeout tables. If a harness fault prevents completion, record it and rerun both arms of the block under a predetermined rule. In a league, retain the whole table’s vector and shared opponents when resampling or replaying a leaderboard. A lineup-by-lineup payoff matrix can reveal strong A-vs-B, B-vs-C and C-vs-A cycles that a single scalar strength rating conceals.

## Critical uncertainties and recommendations requiring validation

| Unknown | How it could change the decision | Evidence or trigger |
|---|---|---|
| Twist and final scorer | A change to observation, payoff, blind schedule, deck or settlement could invalidate a chart or reverse an action. | At 16:15 capture the new official SHA and diff the API, hand engine, table, scoring, house bots and runner. Recompute invariants and the last-hand fixture before reusing any benchmark. |
| Field composition, allocation and leaderboard tiebreak | The advertised 10,000 games might yield much fewer exposures per team. A narrow house edge or a forecast under one scheduler may misstate top-three chances. | Look for final scheduling rules, games per entrant, repeated lineups, seed reuse, weighting, tie resolution and whether practice scores carry into the final. Until then, give scenario ranges. |
| Continuation value before the cap | Applying terminal ICM too early can make a strong bot give up profitable aggression. Chip-only decisions can do the reverse late. | On frozen simulated policies, snapshot between-hand states, fork repeated continuations, and compare realised mean points with ICM by stacks, position, survivor count and hands left. Use independent deals and hold out entire source tables. |
| Opponent ranges and observation bias | A river range or an apparent high fold rate can reverse the preferred action. Tiny per-seat samples make extreme adjustments fragile. | Vary plausible ranges and the strength of shrinkage. Examine folds by opportunity, action size and stage. Red-team against an aggressive policy unseen during tuning. |
| Server cost and faults | A correct but slow value estimate turns into a check or fold exactly where the pot is large. Late replies and wall-clock noise affect measured rankings. | Run timed file-vs-file tests for both arms. Measure startup and end-to-end tails, then use actual practice telemetry if available. Compare a bounded fallback with the heavy path on affected states. |
| Accuracy lost by abstraction | Two states sharing equity can have different stack coverage, side pots, future betting or payoff. More chart dimensions may consume the budget without changing decisions. | Track calibration, action flips and point regret against exact terminal fixtures. Ablate each newly added dimension. Cut complexity when its held-out gain is unresolved. |

**Recommended decision order.** First establish a legal reference with a compact preflop policy, credible postflop strength and a deterministic fallback. Next change only the utility of all-in decisions near the cap. Third test range conditioning or a modest exploit, one factor at a time. Then evaluate one frozen finalist against unfamiliar opponents. If time runs short, preserve the last reliable passing upload. Sensitivity to the revealed twist takes precedence over this order.

## Questions for Claude

| Owner | Question | What would settle it |
|---|---|---|
| Architecture | How will the state representation distinguish chips behind, street commitment, hand contribution, an all-in survivor and a bust? What can be reconstructed after a mid-table restart? | Walk the final-hand fixture, a short all-in that cannot reopen action, and a multiway side pot through the public interface. Identify incomplete information explicitly. |
| Architecture | Can we substitute a chip utility, terminal point utility and an estimated continuation utility without changing the ranges, candidate actions or fallback? | Give each implementation the same frozen states and chance outcomes. A meaningful ablation should alter only utility. |
| Architecture | Which calculations belong in build-time assets, startup, and the 1 ms path? Can we fit representative states absent from the three warm-ups? | File-size budget, cold start measurement and per-stage full-path latency for both simple and complex decisions. |
| Independent audit | Does the policy accidentally use folded hole cards, a bot identity, future board cards, offline outcome labels or a live score unavailable at `act`? Does it price ties and multiple busts correctly? | A feature-by-feature source audit plus hand-enumerated terminal counterexamples. Opus can perform this review if a separate auditor is unavailable. |
| Independent audit | Would the claimed gain survive removal of house-specific thresholds, different opponent mixtures and a plausible range misspecification? | A counterexample, a genuinely held-out family, and the paired interval for each prespecified risk check. |

## Experiments for Devin

| Order | Experiment | Output and decision |
|---:|---|---|
| 1 | **Scorer and harness truth checks.** Pin the official SHA. Replay the last-hand fixture and three-way simultaneous bust case below. Check chip and point conservation, seat permutation symmetry of the scorer, all-in/fold flags, tie handling, startup and real timeout fallback. | Pass/fail with failing state and SHA. Resolve discrepancies before rating a policy. With two or three survivors, verify the closed form or a small independent enumeration. |
| 2 | **Reproduce the reference.** Recreate the pilot schedule and run identical-bot A/A substitutions with the file runner. Replay a sample of seeds in both orders. Estimate wall-clock flakiness, paired SD, points per CPU-hour and cap frequency. | Report per-table records, timed failures and expected precision for the available budget. A systematic A/A advantage is a harness finding. |
| 3 | **Chip versus point utility.** Use the same legal actions, ranges, modelled equity and fallback. Change the all-in utility only. Compare always-chip, a late point adjustment and, on development data, an always-ICM diagnostic. | Count policy disagreements by phase and stack coverage. Report their terminal accuracy and full paired points. Check whether avoiding busts sacrifices too many first places. |
| 4 | **Equity error versus decision error.** Stratify river fixtures by blockers, board-only hands, side pots, opponents and proximity to thresholds. Use exact enumeration or high-budget independent sampling offline. Compare fixed lookup, range-conditioned lookup and a small sampling budget. | Mean absolute equity error, calibration by range, action disagreement, point regret and p99.9 latency. Reject improvements in equity precision that fail to change important decisions or cost score under the clock. |
| 5 | **Overfit and adaptation test.** Freeze variants and hide opponent-family implementations and seeds from tuning. Perturb ranges and bet sizes. Compare fixed, shrunk and aggressive adaptation, resetting each table. | Per-family estimates, uncertainty, sensitivity to mixture weights and impact of state loss. Require a gain outside the default lineup. |
| 6 | **Complexity and realistic ranking.** Re-run the strongest simple bot and one finalist at the official limits, same package path, sealed seeds. If scheduling becomes known, replay a league with the full scoreboard. | Paired score interval, maximum/percentile runtime, error counts, ZIP and startup cost. Report conditional top-three probability by field, number of independent league replicates and uncertainty. Keep the incumbent for an unresolved comparison. |
| 7 | **Twist regression during the build.** Diff the updated kit and recompute affected fixtures. Run short checks immediately, retain a passing upload, then confirm the most relevant challenger within the remaining window. | Record what changed, what previous evidence still transfers, and which experiment supports the chosen upload before 18:00. |

The simultaneous-bust oracle takes two survivors with stacks 8,000 and 4,000. Three players bust on hand 200 with starting stacks 1,500, 1,000 and 1,000. The sixth busted on 199. The official awards in that order are **35, 30, 15, 8, 8, 4**. The tied players divide places four and five. This test also prevents allocating ICM shares to eliminated seats.

## Source register

**Competition.** [Kernl Digital’s official rules, updated 4 December 2026][rules] · [Liverpool event page][event] · [Pinned participant README][kit]. The organiser's direct message **“All In: your pack for Friday 11 December”** (4 December) and the follow-up **“All In is this Friday: doors at 4pm”** corroborate the reveal and build schedule. Private upload and registration links are omitted.

**Executable specification at the inspected SHA.** [Scoring and ICM][score] · [Table and blinds][table] · [Hand settlement and legalisation][hand] · [Public bot interface][api] · [Starter and warm-up contract][starter] · [Process limits and fallback][runner] · [Harness][harness] · [Local scheduling and summary][local] · [Default CLI roster][cli] · [House strategies][house] · [Card helpers][cards].

**Primary research and statistics.** [Zinkevich et al., NeurIPS 2007][cfr] · [Lanctot et al., NeurIPS 2009][mccfr] · [Brown & Sandholm, Science 2019][pluribus] · [Pluribus supplementary methods][pluribus-supp] · [Johanson et al., NeurIPS 2007][robust] · [Gilbert, 2009][gilbert] · [Burch et al., AAAI 2018, author preprint][aivat] · [NIST/SEMATECH, paired-mean intervals][nist].

## Appendix · Paired pilot observations

<details>
<summary>Show the 40 seed offsets and four observed focal scores</summary>

Rows with the same offset across rosters used different seeds. Within each roster, the two columns form a pair. Scores are rounded to six decimal places here. The intervals use unrounded observations and one independent seed pair as the unit.

| Offset | Default Starter | Default TAG | Random-heavy Starter | Random-heavy TAG |
|---:|---:|---:|---:|---:|
| 0 | 32.51375 | 15 | 15 | 25 |
| 1 | 15 | 15 | 15 | 25 |
| 2 | 15 | 35.74 | 15 | 40 |
| 3 | 10 | 25 | 25 | 25 |
| 4 | 15 | 15 | 25 | 31.6875 |
| 5 | 15 | 40 | 29.535 | 34.75125 |
| 6 | 25 | 15 | 25 | 25 |
| 7 | 26.375 | 25.625 | 25 | 10 |
| 8 | 15 | 6 | 25 | 27.8725 |
| 9 | 32.405 | 36.38375 | 25 | 29.9525 |
| 10 | 27.7325 | 36.7475 | 15 | 10 |
| 11 | 15 | 15 | 15 | 40 |
| 12 | 10 | 24.425461 | 27.4175 | 37.575 |
| 13 | 28.6875 | 29.31625 | 15 | 40 |
| 14 | 25 | 10 | 34.74875 | 40 |
| 15 | 27.2225 | 6 | 25 | 40 |
| 16 | 25 | 40 | 40 | 40 |
| 17 | 28.827412 | 6 | 15 | 15 |
| 18 | 37.5275 | 15 | 25 | 15 |
| 19 | 30.4375 | 30.72 | 25 | 25 |
| 20 | 15 | 15 | 38.1525 | 40 |
| 21 | 29.73875 | 30.0375 | 32.255 | 15 |
| 22 | 29.4025 | 4 | 15 | 35.425 |
| 23 | 26.42 | 40 | 25 | 25 |
| 24 | 10 | 10 | 25 | 25 |
| 25 | 32.565 | 35.79 | 15 | 40 |
| 26 | 15 | 15 | 25 | 15 |
| 27 | 31.59 | 25 | 15 | 4 |
| 28 | 33.59375 | 40 | 25 | 40 |
| 29 | 32.06125 | 15 | 25 | 34.955 |
| 30 | 10 | 22.037981 | 27.1625 | 25 |
| 31 | 15 | 30.21375 | 15 | 40 |
| 32 | 31.5275 | 18.727769 | 25 | 25 |
| 33 | 15 | 15 | 25 | 35.035 |
| 34 | 15 | 40 | 25 | 10 |
| 35 | 25 | 40 | 15 | 25 |
| 36 | 15 | 15 | 32.99 | 40 |
| 37 | 25 | 15 | 28.23 | 30.78375 |
| 38 | 15 | 25 | 25 | 15 |
| 39 | 15 | 34.91 | 15 | 25 |

</details>

[kit]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/README.md
[score]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/scoring.py
[table]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/table.py
[hand]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/hand.py
[api]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/bot.py
[starter]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/examples/starter_bot.py
[runner]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/runner.py
[harness]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/harness.py
[local]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/local.py
[cli]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/cli.py
[house]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/house.py
[cards]: https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/cards.py
[event]: https://poker.kernldigital.com/liverpool
[rules]: https://poker.kernldigital.com/rules
[gilbert]: https://arxiv.org/abs/0911.3100
[cfr]: https://proceedings.neurips.cc/paper_files/paper/2007/hash/08d98638c6fcd194a4b1e6992063e944-Abstract.html
[mccfr]: https://proceedings.neurips.cc/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html
[pluribus]: https://doi.org/10.1126/science.aay2400
[pluribus-supp]: https://noambrown.com/papers/19-Science-Superhuman_Supp.pdf
[robust]: https://bowlingmh.github.io/publications/b2hd-07nips-rnash.html
[aivat]: https://arxiv.org/abs/1612.06915
[nist]: https://www.itl.nist.gov/div898/handbook/prc/section3/prc312.htm
