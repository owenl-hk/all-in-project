# Development-Only E1 Reference Fixtures

Offline oracle fixtures for E1 (cap-hand closing all-in calls) executed through the official kit hand engine (`allin.hand.play_hand`) and scorer (`allin.scoring.place_points`).

## Provenance

- **Command:** `uv run python experiments/e1_reference_fixtures.py --output-dir results/e1-reference-fixtures`
- **Pinned kit commit SHA:** `5b2b58fe4558e87c3bc6c4835041a9321900a8db`
- **Starter bot SHA-256 (`vendor/all-in-kit/examples/starter_bot.py`):** `daf840f6bd06cdbbc0be1d8a385fb1a419c9fb98e24c218f443dbfe9c2e67bec`
- **Runtime:** Python `3.12.16`, `allin` `2026.12.4`, `pokerkit` `0.7.7`

## Eligible E1 Positive Fixtures (Hand 200)

### `claude_hand200_equal_chip_equity_regression`

- Source: Claude hand200_regression.py (PR #6) | Street: `preflop` | Stacks: `[4000, 4000, 4000]` | Blinds: `[200, 400]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[3600, 4600, 3800]` | 25.755109 |
| win | 0 | `[8200, 0, 3800]` | 35.250000 |
| tie | 20 | `[4100, 4100, 3800]` | 26.898207 |
| lose | 2 | `[0, 8200, 3800]` | 15.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `A_50_0_50` | 0.5000 / 0.0000 / 0.5000 | 0.5000 | -0.630109 | +500.0 | **fold** | call | fold |
| `B_0_100_0` | 0.0000 / 1.0000 / 0.0000 | 0.5000 | +1.143098 | +500.0 | **call** | call | fold |

### `odd_chip_tie_hand200_preflop`

- Source: Claude hand200_regression.py (PR #6) | Street: `preflop` | Stacks: `[4000, 4000, 4000]` | Blinds: `[25, 50]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[3950, 4075, 3975]` | 26.552179 |
| win | 0 | `[8025, 0, 3975]` | 35.031250 |
| tie | 20 | `[4013, 4012, 3975]` | 26.696492 |
| lose | 2 | `[0, 8025, 3975]` | 15.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `odd_pot_50_0_50` | 0.5000 / 0.0000 / 0.5000 | 0.5000 | -1.536554 | +62.5 | **fold** | call | fold |
| `odd_pot_0_100_0` | 0.0000 / 1.0000 / 0.0000 | 0.5000 | +0.144313 | +63.0 | **call** | call | fold |

### `hq_covering_raise_2000_hand200_preflop`

- Source: HQ PR #9 closure regression (covering bettor raises to 2,000) | Street: `preflop` | Stacks: `[2000, 6000, 4000]` | Blinds: `[200, 400]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[1600, 6600, 3800]` | 20.580849 |
| win | 0 | `[4200, 4000, 3800]` | 27.121951 |
| tie | 20 | `[2100, 6100, 3800]` | 21.995298 |
| lose | 2 | `[0, 8200, 3800]` | 15.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `covering_42_0_58` | 0.4200 / 0.0000 / 0.5800 | 0.4200 | -0.489630 | +164.0 | **fold** | call | fold |
| `covering_0_84_16` | 0.0000 / 0.8400 / 0.1600 | 0.4200 | +0.295201 | +164.0 | **call** | call | fold |

### `hq_covering_raise_2400_uncalled_excess_hand200_preflop`

- Source: HQ PR #9 closure regression (covering bettor raises to 2,400 with 400 uncalled excess) | Street: `preflop` | Stacks: `[2000, 6000, 4000]` | Blinds: `[200, 400]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[1600, 6600, 3800]` | 20.580849 |
| win | 0 | `[4200, 4000, 3800]` | 27.121951 |
| tie | 20 | `[2100, 6100, 3800]` | 21.995298 |
| lose | 2 | `[0, 8200, 3800]` | 15.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `covering_excess_42_0_58` | 0.4200 / 0.0000 / 0.5800 | 0.4200 | -0.489630 | +164.0 | **fold** | call | fold |
| `covering_excess_0_84_16` | 0.0000 / 0.8400 / 0.1600 | 0.4200 | +0.295201 | +164.0 | **call** | call | fold |

### `hq_blind_only_hu_350_hand200_preflop`

- Source: HQ PR #9 blind-only closure regression (350 vs 11,650, SB calls last 150) | Street: `preflop` | Stacks: `[350, 11650, 0]` | Blinds: `[200, 400]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[150, 11850, 0]` | 25.187500 |
| win | 2 | `[700, 11300, 0]` | 25.875000 |
| tie | 65 | `[350, 11650, 0]` | 25.437500 |
| lose | 0 | `[0, 12000, 0]` | 25.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `hu_350_50_0_50` | 0.5000 / 0.0000 / 0.5000 | 0.5000 | +0.250000 | +200.0 | **call** | call | call |
| `hu_350_20_0_80` | 0.2000 / 0.0000 / 0.8000 | 0.2000 | -0.012500 | -10.0 | **fold** | fold | fold |

### `hq_blind_only_hu_400_hand200_preflop`

- Source: HQ PR #9 blind-only closure regression (400 vs 11,600, SB calls last 200) | Street: `preflop` | Stacks: `[400, 11600, 0]` | Blinds: `[200, 400]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[200, 11800, 0]` | 25.250000 |
| win | 2 | `[800, 11200, 0]` | 26.000000 |
| tie | 65 | `[400, 11600, 0]` | 25.500000 |
| lose | 0 | `[0, 12000, 0]` | 25.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `hu_400_50_0_50` | 0.5000 / 0.0000 / 0.5000 | 0.5000 | +0.250000 | +200.0 | **call** | call | call |
| `hu_400_20_0_80` | 0.2000 / 0.0000 / 0.8000 | 0.2000 | -0.050000 | -40.0 | **fold** | fold | fold |

### `pr7_hand200_balanced_river`

- Source: PR #7 (experiments/late_call_study.py & results/LATE_CALL_STUDY.md) | Street: `river` | Stacks: `[4000, 4000, 4000]` | Blinds: `[200, 400]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[3600, 4800, 3600]` | 25.785714 |
| win | 0 | `[8400, 0, 3600]` | 35.500000 |
| tie | 115 | `[4200, 4200, 3600]` | 27.134615 |
| lose | 1 | `[0, 8400, 3600]` | 15.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `pr7_primary_48_2_50` | 0.4800 / 0.0200 / 0.5000 | 0.4900 | -0.703022 | +516.0 | **fold** | call | fold |
| `pr7_sensitivity_51_2_47` | 0.5100 / 0.0200 / 0.4700 | 0.5200 | -0.088022 | +768.0 | **fold** | call | fold |
| `hq_boundary_52_2_46` | 0.5200 / 0.0200 / 0.4600 | 0.5300 | +0.116978 | +852.0 | **call** | call | call |
| `hq_exact_tie_indifference` | 0.5143 / 0.0200 / 0.4657 | 0.5243 | +0.000000 | +804.1 | **either** | call | fold |

### `pr7_hand200_short_third_river`

- Source: PR #7 (experiments/late_call_study.py & results/LATE_CALL_STUDY.md) | Street: `river` | Stacks: `[5600, 5600, 800]` | Blinds: `[200, 400]` | Eligible: `True`

| Branch | Seed | Final stacks (seats 0-2) | Hero official points |
| --- | ---: | --- | ---: |
| fold | 0 | `[5200, 6400, 400]` | 30.935140 |
| win | 0 | `[11600, 0, 400]` | 39.500000 |
| tie | 115 | `[5800, 5800, 400]` | 31.771505 |
| lose | 1 | `[0, 11600, 400]` | 15.000000 |

| Distribution | W / T / L | Chip eq | Call - fold pts | Call - fold chips | L (points) | C (chips) | Equity-only |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| `pr7_short_third_48_2_50` | 0.4800 / 0.0200 / 0.5000 | 0.4900 | -3.839709 | +484.0 | **fold** | call | fold |
| `short_third_equal_eq_50_0_50` | 0.5000 / 0.0000 / 0.5000 | 0.5000 | -3.685140 | +600.0 | **fold** | call | fold |
| `short_third_equal_eq_0_100_0` | 0.0000 / 1.0000 / 0.0000 | 0.5000 | +0.836366 | +600.0 | **call** | call | fold |

## Negative E1 Eligibility Controls

| Control | Hand | Street | Seed | Hero | Eligible | Exclusion reason | Description |
| --- | ---: | --- | ---: | ---: | --- | --- | --- |
| `negative_hand199_preflop_not_cap` | 199 | `preflop` | 0 | 0 | `False` | `not_cap` | Closing preflop all-in call on hand 199 (one hand before cap 200). |
| `negative_hand199_river_not_cap` | 199 | `river` | 0 | 0 | `False` | `not_cap` | PR #7 balanced river closing all-in call on hand 199 (position-sensitive before cap). |
| `negative_hand200_flop_no_odds` | 200 | `flop` | 0 | 0 | `False` | `no_odds` | Closing flop all-in call on hand 200; E1 restricts odds sources to preflop and river. |
| `negative_hand200_turn_no_odds` | 200 | `turn` | 0 | 0 | `False` | `no_odds` | Closing turn all-in call on hand 200; E1 restricts odds sources to preflop and river. |
| `negative_hand200_preflop_non_closing_behind` | 200 | `preflop` | 0 | 2 | `False` | `not_closing` | SB faces button shove on hand 200 with BB still behind holding chips to act. |
| `negative_hand200_preflop_non_closing_side_pot_future_streets` | 200 | `preflop` | 0 | 0 | `False` | `not_closing` | BB calls short button shove (1,000) after SB called; both BB and SB keep chips behind for postflop streets. |
| `negative_hand200_river_multiway` | 200 | `river` | 0 | 0 | `False` | `multiway` | River closing all-in call on hand 200 where short seat 2 already called all-in (3-way settlement). |
| `negative_hand200_river_non_allin` | 200 | `river` | 0 | 0 | `False` | `not_allin_call` | Non-all-in min-bet on river hand 200; excluded before census as not an all-in call. |
| `negative_hand200_preflop_covering_bettor_third_live_responder` | 200 | `preflop` | 0 | 2 | `False` | `not_closing` | Covering button (6,000) raises to 2,000; SB (2,000) faces all-in call while BB (4,000) is still live to respond. |
| `negative_hand200_preflop_blind_only_three_live_seats` | 200 | `preflop` | 0 | 1 | `False` | `not_closing` | BTN (4,000) limps 400, SB (400) calls all-in for 200, and covering BB (7,600) still gets a live preflop decision. |
