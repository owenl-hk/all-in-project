# How far before hand 200 does terminal placement value predict the better call?

**HQ research handoff · 9 December 2026 · pre-twist.** Terminal placement points picked the higher-scoring action as far as 20 hands out in two fixtures with a clear fold margin. In a closer spot they picked the wrong action **one hand before the cap** when the shover held the button. Distance to the cap alone did not identify when the approximation worked.

## Results

Each entry is **call minus fold**. Positive values favour calling. Chips are immediate expected chips. All other values are expected final tournament points. Brackets are pointwise 95% paired Monte Carlo intervals. A bracket crossing zero leaves the action unresolved. Hand 200 is exact conditional on the stipulated win/tie/loss probabilities.

| Stacks and continuation | Win / tie / loss | Chip edge | Hand 200, exact | 1 hand left | 5 hands left | 20 hands left |
|---|---|---:|---:|---:|---:|---:|
| Balanced, hero button, third Starter | 48/2/50% | +516 | −0.703 | −0.84 [−0.94, −0.74] | −0.91 [−1.09, −0.73] | −1.74 [−2.05, −1.43] |
| Short third, hero button, third Starter | 48/2/50% | +484 | −3.840 | −3.94 [−4.06, −3.81] | −3.78 [−3.96, −3.59] | −3.91 [−4.17, −3.65] |
| Balanced, shover button, third Starter | 48/2/50% | +516 | −0.703 | −0.43 [−0.50, −0.37] | −0.84 [−1.00, −0.68] | −1.32 [−1.66, −0.98] |
| Balanced, hero button, third TAG | 48/2/50% | +516 | −0.703 | −0.80 [−0.93, −0.67] | −0.69 [−0.97, −0.42] | −1.22 [−1.65, −0.78] |
| Balanced, hero button, third Starter | 51/2/47% | +768 | −0.088 | −0.16 [−0.25, −0.07] | −0.05 [−0.24, +0.14] | −0.83 [−1.17, −0.50] |
| Balanced, shover button, third Starter | 51/2/47% | +768 | −0.088 | **+0.23 [+0.15, +0.31]** | −0.08 [−0.26, +0.09] | −0.45 [−0.79, −0.10] |
| Balanced, hero button, third TAG | 51/2/47% | +768 | −0.088 | −0.13 [−0.27, +0.01] | +0.13 [−0.15, +0.41] | −0.28 [−0.73, +0.17] |

**Position.** The closer comparison used fresh seeds after the first run suggested position sensitivity. With one subsequent hand, moving the current button from hero to the shover raised the simulated value of calling relative to folding by **0.385 points [0.260, 0.510]** and reversed the preferred action. The terminal scorer sees identical stacks in the two cases. If hero folds, hero posts the next big blind in the first case and the next small blind in the second. If hero wins, the next button is seat 2 in both cases.

**Opponent policy.** At 51% win with five hands left, changing the third seat from Starter to TAG changed the estimated action from fold to call, but the paired effect of the policy change was +0.185 [−0.058, +0.427]. A policy-driven reversal is unresolved. At 20 hands the same change moved the call edge by +0.551 [+0.134, +0.967]. A changed margin alone is insufficient to establish a changed action.

## Reproduction

- **Kit and policies.** Official revision `5b2b58fe4558e87c3bc6c4835041a9321900a8db`, PokerKit 0.7.7, CPython 3.15.2. Seat 0 is hero, seat 1 the shover and seat 2 the third player. Seats 3–5 are out. Hero and shover use the kit’s TightAggressive policy on all subsequent hands. Seat 2 uses the policy listed above. Policies run in-process without timing enforcement to isolate continuation value. [Hand engine](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/hand.py) · [Scorer](https://github.com/KernlDigital/all-in-kit/blob/5b2b58fe4558e87c3bc6c4835041a9321900a8db/src/allin/scoring.py)
- **Decision fixture.** Stacks at the start of the decision hand are (4,000, 4,000, 4,000) or (5,600, 5,600, 800). Blinds are 200/400. All three put in 400 preflop, then check through flop and turn. On the river, players check until seat 1 shoves, seat 2 folds and seat 0 faces the call. This opening sequence is imposed. The assumed showdown probabilities model uncertainty about the shover's hand and stay fixed across horizons and button/policy comparisons.
- **Branch stacks.** In the balanced case, fold / win / tie / loss give (3,600,4,800,3,600) / (8,400,0,3,600) / (4,200,4,200,3,600) / (0,8,400,3,600). With the short third player they give (5,200,6,400,400) / (11,600,0,400) / (5,800,5,800,400) / (0,11,600,400). A loss fixes hero's score at 15. Hand-200 chip and point results weight each branch by its imposed probability. All branch stacks were also verified with the kit's hand engine. With hero button, decision-hand seeds 0/1/115 produced win/loss/tie for both stack profiles. With shover button, seeds 0/2/20 produced them for balanced stacks. Seed 0 was also checked for folding.
- **Continuation and scoring.** For each independent seed, simulate the fold, win and tie branches on matching subsequent deck seeds. Advance the button past empty seats after each hand, retain same-hand bust information, and score survivors with the official placement function. For horizons 0, 1, 5 and 20, score that prefix as the cap. These represent decision hands 200, 199, 195 and 180. Reusing the same path prefixes is valid here because all future blinds are 200/400 and the tested policies ignore the hand number. A fresh table seed is the independent unit. Branches, horizons and seat variants within a seed are paired.
- **Seeds and uncertainty.** The 48% run uses integer seeds 20261211000 through 20261211767 inclusive. The 51% sensitivity run uses 20261221000 through 20261221767. Each seed feeds Python’s Random and generates 20 successive 64-bit deck seeds. Within each seed form D = p(win) × win points + 0.02 × tie points + p(loss) × 15 − fold points. Intervals use mean(D) ± 1.9631 × sd(D)/√768. Direct position and policy contrasts use differences within seed. These intervals quantify simulation uncertainty under fixed policies and equities. They do not quantify error in those assumptions or generalisation to entrants.
- **Commands.** Place the accompanying script in the project’s experiments directory beside the existing vendor directory structure. From the private repository root run the following with the pinned kit installed. The optional CSVs record every seed, branch value and paired difference.

```sh
uv run python experiments/late_call_study.py --csv late_call_primary.csv
uv run python experiments/late_call_study.py --close --csv late_call_sensitivity.csv
```

**Recommendation for Devin.** Use **hand 200 only** for the first chip-versus-placement comparison, holding the equity model and candidate actions fixed. That gives an exact point-utility control for the closing all-in call. The near-threshold position reversal on hand 199 makes an unconditional earlier window a different hypothesis.
