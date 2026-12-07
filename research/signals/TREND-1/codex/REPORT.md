# TREND-1 independent round-one study

## Study design and pre-mortem

I expect sustained rate moves to help the rule during the 2014–16 rally and the 2022 sell-off. The 2013 taper reversal, the 2016–18 hiking cycle, and the reversals in 2021 can leave the moving averages pointing in the wrong direction after the market turns. The 256-session warm-up limits what this test can say about the 2010–12 rally. Slow repricing of the policy path is plausible, but these prices alone cannot identify whether investors learned slowly or trend-followers reinforced the move. With about 8.6 years of development, a true Sharpe of 0.2 is too small for a reliable verdict. I will use the pre-registered development and validation gates and check whether validation remains positive with 2022 removed.

The replay uses the front contract's 14:59 New York close, with the last 14:00–14:59 close of the same contract as the C1 fallback. The mark is known by 15:00 and the 15:00 bar closes at 15:01. Gross P&L uses the previous position and is booked at the receiving fill. A roll closes the old position and opens the new target at the same clock. An unchanged position trades twice its absolute size, and simultaneous resizing is included in the two legs. Costs are debited on the fill session. The always-long benchmark begins with one unit of inventory and pays for rolls. Both windows use the same continuous ledger, including the position inherited by validation.

I used a recursive, bias-corrected 36-session EW standard deviation, with the floor computed from up to 252 trailing sessions of that standard deviation. I fitted the speed scalars on the defined development forecasts, including the warm-up when the strategy held flat. I transferred all five ZN constants to TN using the ratio of volatilities on shared development dates. The four single-speed rules and both closing-level Donchian rules share the 256-session warm-up. Donchian reverses on a qualifying opposite entry. Long-only exits at a nonpositive blend, and the confirmation filter holds the current position until five consecutive forecasts have the same nonzero sign. I weighted the breadth diagnostic by inverse frozen reference volatility over the six-root overlap, with each leg retaining its own trading calendar.

I counted all C1-marked sessions in the window statistics and annualized at 252 sessions. A missed fill carries the position. If the held leg lacks a fill, P&L accrues to the next available exact close in that contract. The HAC statistics use Bartlett weights, and conditional results retain the original spacing of the included daily observations. The 20-session hit rate uses overlapping net P&L windows. The holding-event concentration diagnostic groups consecutive sessions with the same nonzero side. The alpha regression uses daily desk-net P&L on both sides. Secondary family p-values are one-sided, with Bonferroni adjustment within the families with several variants and Holm across the six families.

## Results and verdict

**Reject the registered ZN rule.** The development mean barely exceeded zero, the lag-10 t statistic missed the 1.0 threshold, and alpha against always-long was negative. Validation stayed positive after excluding 2022.

All means below are yield bp per session per USD 3,000 DV01 unit. The stress charges one tick and USD 2.50 per contract per round trip, split across the two orders. Dollar P&L is measured per base DV01 unit.

| ZN H1 | Sessions | Gross bp | Desk net bp | Net USD | Stress net bp | NW t (10 / 20) | Annual Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development | 2,142 | +0.0105 | +0.0087 | +26 | +0.0031 | 0.08 / 0.09 | 0.03 |
| Validation | 999 | +0.3448 | +0.3430 | +1,029 | +0.3373 | 1.64 / 1.67 | 0.82 |

| Kill criterion | Evidence | Verdict |
|---|---|---|
| 1. Development net positive and lag-10 t at least 1.0 | +0.0087 bp/day, t 0.08 | Reject |
| 2. Development alpha positive | −0.0436 bp/day, t −0.44 at both lags | Reject |
| 3. Validation positive with and without 2022 | +0.3430 bp/day overall and +0.2633 across 749 sessions before 2022 | Pass |
| 4. At most half of combined net from one year | 2022 contributed 145.39 bp of 361.23 bp, or **40.25%** | Pass |
| 5. Book sleeve eligibility | Criteria 1 and 2 failed. The book t and EOM-1 correlation checks were conditional on passing criteria 1–4. | Ineligible |

Always-long earned **+0.1539 bp/day** in development and **−0.0938 bp/day** in validation after its roll costs. H1's always-long beta was +0.340 in development and −0.092 in validation. Validation alpha was +0.3343 bp/day, with NW t 1.57 and 1.58. Approximate validation precision was 0.42 bp/day at two lag-10 standard errors.

| Inventory and risk | Development | Validation |
|---|---:|---:|
| Long / short / flat, % of sessions after fill | 60.3 / 27.8 / 12.0 | 56.0 / 44.0 / 0.0 |
| Mean absolute position, 3k DV01 units | 0.905 | 1.152 |
| Turnover, units a year | 16.45 | 17.12 |
| Max drawdown, bp | −220.35 | −94.72 |
| Worst 20-session net, bp | −71.84 | −71.19 |
| Positive 20-session windows | 42.2% | 50.1% |
| Desk cost share of gross | 17.0% | 0.54% |

Long and short inventory earned −0.0075 and +0.0477 bp/day in development on 1,290 and 595 sessions, respectively. In validation they earned +0.3321 and +0.3568 bp/day on 560 and 439 sessions. Side is measured over the interval ending at the fill. The development sample includes the 256-session flat start.

## Regimes, concentration and execution

| Regime | Sessions | Net bp/day | NW t (10 / 20) |
|---|---:|---:|---:|
| 2010–15 | 1,392 | −0.0109 | −0.09 / −0.09 |
| 2016–18 | 750 | +0.0451 | 0.23 / 0.24 |
| 2019–21 | 749 | +0.2633 | 1.15 / 1.16 |
| 2022 | 250 | +0.5816 | 1.22 / 1.27 |

The 2013 and 2021 losses and the 2022 gain fit the pre-mortem. The rule lost 48.11 bp in 2014 and 34.27 bp in 2015 despite the expected benefit from falling yields. It gained 74.67 bp in 2018 despite the expected difficulty in the hiking period. The development gross t was 0.10, so the weakness was already visible before costs. Delaying the frozen target by one marked session produced +0.0181 bp/day with t 0.17 in development and +0.3539 with t 1.72 in validation. Contract rolls stayed on their scheduled trading clock under the delay.

| Concentration | Development | Validation |
|---|---:|---:|
| Best day share of window net | 149.9% | 13.2% |
| Best calendar month share | 370.8% | 22.6% |
| Best contiguous holding episode share | 384.9% | 57.5% |
| Net bp/day without best 1% of sessions | −0.1895 | +0.0806 |
| Net bp/day without best 1% of episodes | −0.0305 | +0.2938 |
| Range of leave-one-year-out net bp/day | −0.0368 to +0.0409 | +0.2633 to +0.4717 |

![Direction-aligned cumulative ZN mark returns around forecast sign changes by regime](impulse.png)

Each path is indexed to zero at the sign change and aligned to the new forecast direction. The pointwise 95% bands use 2,000 stationary-bootstrap draws on the session grid with an average block length of 120 sessions to account for overlapping paths. The +60-session band includes zero in each regime with observed flips. The forecast stayed short throughout 2022 and generated no flip path for that year.

![Desk-net ZN equity path versus always-long in both windows, with 2022 shaded](equity.png)

The paths reset to zero at the start of each window for display. Validation had already earned +197.22 bp before 2022. Its most profitable holding episode was long from the first validation session through January 8, 2021.

## Secondary family and breadth

TN earned −0.0486 bp/day in development and +0.4356 in validation, with lag-10 t of −0.32 and 1.79. The equal-risk basket earned +0.0144 bp/day in development and +0.2812 in validation, with lag-10 t of 0.11 and 1.80. The six secondary families all had a Holm-adjusted development p-value of 1.00. The run evaluated 16 variants including H1 and always-long. The trials file has 32 records, each with its gross mean, both HAC t values, gross-to-cost ratio and desk-net statistics.

The basket's partial betas to ZN and the lagged PCA slope factor were −0.595 and +0.211 in development, and −0.011 and +0.274 in validation. The slope uses the second covariance principal component from the preceding 252 common sessions, signed toward the long end of the curve. The regression starts after this warm-up. Removing the univariate ZN level exposure while retaining the intercept gives −0.0016 bp/day in development and +0.2793 in validation on this sample.

## Comparison with the trend literature

Moskowitz, Ooi and Pedersen documented time-series momentum in 58 futures and forwards, including government bonds. Their main rule uses the sign of the preceding 12 months of excess returns and holds for one month. TREND-1 tests one decision contract using a daily blend of shorter and longer crossovers, in a post-2010 sample and against always-long ZN. The negative development alpha qualifies the evidence for this implementation. [Moskowitz, Ooi and Pedersen, 2012](https://econpapers.repec.org/RePEc:eee:jfinec:v:104:y:2012:i:2:p:228-250)

Hurst, Ooi and Pedersen diversify multiple trend horizons across bonds, equity indices, currencies and commodities over a much longer period. Their portfolio evidence concerns a broader opportunity set than ZN alone. Even the six-root diagnostic here shares a common Treasury curve and shows weak development evidence. [Hurst, Ooi and Pedersen, 2017](https://fairmodel.econ.yale.edu/ec439/hurst.pdf)

## Data coverage and limits

- The extract supplies bars for June 7, 2010 before the first front-calendar row for the five longer histories. TN supplies bars for January 11, 2016 before its first eligible front-calendar row on January 12. I omitted those unmatched dates and excluded 12,207 TN bars before the launch cutoff. JSON records every C1 exclusion. ZN had 96 calendar dates without an eligible mark, with exact fills on all 3,141 marked sessions and both legs on all 50 rolls.
- TN, ZT and UB used the C1 fallback on five, two and one dates, respectively. Marked days with an unavailable ordinary fill numbered seven for TN, five each for ZT and UB, and two for ZF. ZT's May 26, 2017 and November 30, 2018 rolls were delayed to the next marked session because one leg lacked the exact fill bar. Both recovered at the next exact clock and both returns remained in a single contract.
- Stress ticks use the instrument ID, raw symbol and session date. ZT's outright tick halved on the January 14, 2019 trade date. In the extract every earlier ZT outright year exhibited the coarser increment, and January 14 was the first session showing the finer half-step. The dated grid audit also found eight off-grid ZN OHLC bars on three dates in August 2015. They supplied none of the selected marks or fills.
- The provided volume-ranked front calendar is fixed in the causal replay. The next front uses the previous session's volume, including bars after the registered roll decision time. On 7 of 50 ZN roll dates the incoming contract had yet to lead the outgoing contract in session volume at 15:00. A live roll scheduler would need announced dates or a rule based on data already visible by the decision time. The extract contains trades and volumes, so 15:00 quotes, depth and attainable trade size could not be measured.
- With development calibration fixed, corrupting every consumed future mark and fill price left forecasts and positions unchanged at each earlier cutoff, across **104,666,926** price input perturbations. The development estimates themselves use full development by design. A hand ledger checks timing, missing fills, roll accounting, stress, daylight saving and the strict buffer. A separate ZN implementation reconciled all 3,141 forecasts, positions and gross P&L rows, plus the desk means, benchmark alphas and both HAC lags.

## Round two

I would keep this rule rejected under the registered criteria. If the study reopens, the implementation change would be to freeze a roll schedule that can be known by 15:00 and verify the fills against contemporaneous quotes. For a new hypothesis I would preregister a single multi-market trend sleeve with risk-diversified exposures and a fresh evaluation window. The strong validation episode gives little justification for searching shorter lists of ZN speeds on these dates.

## In plain language

The strategy followed the big move toward higher yields in 2022 and also made money in the three validation years before that. Its earlier record was much weaker. After more than eight years of development, a single good day contributed more than the entire net gain, and simply holding ZN did better. Those results fail the rules agreed before the test, so the strategy does not advance to the book.

## Reproduction

Run `uv run --locked python research/signals/TREND-1/codex/study.py` with `USTALPHA_DATA_DIR` pointing at the frozen extract. The `--self-test` option runs the hand ledger alone. The registered holdout was outside the extract. Normalizers, dates, decision traces, exposure fits, and the variant statistics are in [results.json](results.json). The exact code digest is stamped in [trials.jsonl](trials.jsonl).

The replay reproduced the JSON, JSONL and both figures byte for byte. `make format && make check` passed with 1,671 tests passed, one skipped and four deselected. The deselections cover the network test and three tests requiring a vendor panel outside this extract. The study script also passed strict mypy.
