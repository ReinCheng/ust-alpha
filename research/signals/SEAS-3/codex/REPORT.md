# SEAS-3 · Annual Treasury return cycle in ZN

**Reject H1 at L1.** The long-autumn, short-spring rule lost **1.83 yield bp per
active month** in development (51 holds, Newey–West t −0.78) and **7.24 bp** in validation
(24 holds, t −1.23). Both legs lost in both windows. The development and validation gates each
reject the rule. The registered forward holdout is reserved for an L2 study.

Buying 10-year Treasury futures in the fall and selling them in the spring
would have lost money in both periods. The spring shorts lost on average, and the fall longs
accounted for most of the validation loss. The losses were present before trading costs, and
removing each window’s worst month still leaves a loss. With only about eight and a half years
of seasonal cycles in development and four in validation, the test leaves uncertainty about the
seasonal pattern in a longer Treasury history.

## H1 results and decisions

Results are per kept active month at USD 3,000 DV01 per order. Yield bp × 3,000 gives USD amount.
The windows follow the hold month. The NW estimates use lag `max(floor(4 × (T/100)^(2/9)), 2)`
on the chronological series of T active months. The intervals use the asymptotic normal
approximation. Annualized Sharpe for H1 uses six active months per year.

| Window | Kept / scheduled | Gross bp (USD) | Desk round-trip bp (USD) | Desk net bp (USD) | Tick-stress net bp (USD) | NW t (lag) |
|---|---:|---:|---:|---:|---:|---:|
| Development, 2010-06 to 2018-12 | 51 / 51 | −1.77 (−$5,320) | 0.054 ($163) | **−1.83 (−$5,483)** | −2.00 (−$6,002) | −0.78 (3) |
| Validation, 2019–2022 | 24 / 24 | −7.19 (−$21,560) | 0.054 ($163) | **−7.24 (−$21,723)** | −7.41 (−$22,232) | −1.23 (2) |

| Window | Net median bp | Net SD bp | Hit rate | Annualized Sharpe | NW 95% CI, net bp | Tick-stress NW t |
|---|---:|---:|---:|---:|---:|---:|
| Development | −3.99 | 16.52 | 45.1% | −0.27 | [−6.44, +2.79] | −0.85 |
| Validation | −11.29 | 29.56 | 37.5% | −0.60 | [−18.78, +4.30] | −1.26 |

| Registered criterion | Observation | Verdict |
|---|---|---|
| 1. Development desk net > 0 and NW t ≥ 1.5 | −1.83 bp, t −0.78 | **Reject** |
| 2. Validation desk net > 0 | −7.24 bp | **Reject** |
| 3. Development tick-stress net > 0, conditional on 1 and 2 | −2.00 bp | Not applicable |
| 4. Development placebo below H1, conditional on 1 and 2 | −3.47 bp placebo, −1.83 bp H1 | Not applicable |

The registration estimated about 3.9 bp per active month as the development effect needed to
reach t = 1.5. Its power estimate was 20–40% for an effect like the one in the paper’s era. The
intervals and annual results below quantify the uncertainty around the realized futures returns.
[SEAS-3 pre-registration, section 4](../README.md#4-power-written-down-now)

## Concentration

| Window | Best hold, net bp | Mean without best | Worst hold, net bp | Mean without worst | Leave-one-year-out NW t |
|---|---|---:|---|---:|---:|
| Development | 2013-05, +35.10 | −2.57 | 2016-11, −52.47 | −0.81 | −1.51 to −0.41 |
| Validation | 2022-03, +72.48 | −10.71 | 2022-09, −81.74 | −4.00 | −3.28 to −0.63 |

Removing the two weakest years leaves −0.29 bp per active month in development (2012 and 2017
omitted, t −0.11) and −2.38 bp in validation (2019 and 2021 omitted, t −0.21). Removing the two
strongest years gives −3.93 bp in development (2013 and 2018) and −12.10 bp in validation (2022
and 2020). The size of the loss depends on a few years, while the direction survives these cuts.

| Window | Autumn long holds | Autumn net bp / hold | NW t | Spring short holds | Spring net bp / hold | NW t |
|---|---:|---:|---:|---:|---:|---:|
| Development | 27 | −2.03 | −0.61 | 24 | −1.60 | −0.49 |
| Validation | 12 | −12.93 | −2.10 | 12 | −1.55 | −0.17 |

The annual contrast sums net yield bp over each calendar year’s active holds. Development
averaged **−10.36 bp per year**, t **−1.03** (3 positive out of 9 year totals, 8 degrees of
freedom). The sample has nine autumns and eight springs. Using only the eight complete years
gives −10.19 bp per year, t −0.89. Validation averaged **−43.45 bp per year**, t **−1.75**
(1 positive out of 4, 3 degrees of freedom). The spring shorts in 2022 more than offset that
year’s autumn loss. Across validation, the autumn leg accounted for 89% of the combined loss.

| Window | Year | Kept | Spring net bp | Autumn net bp | Annual net bp |
|---|---:|---:|---:|---:|---:|
| Development | 2010 | 3 | — | −11.73 | −11.73 |
| Development | 2011 | 6 | −49.08 | +14.96 | −34.12 |
| Development | 2012 | 6 | −29.46 | −17.40 | −46.86 |
| Development | 2013 | 6 | +23.16 | +30.17 | +53.33 |
| Development | 2014 | 6 | −16.57 | +19.80 | +3.23 |
| Development | 2015 | 6 | −4.61 | +0.46 | −4.16 |
| Development | 2016 | 6 | +35.41 | −59.76 | −24.34 |
| Development | 2017 | 6 | −13.85 | −21.38 | −35.23 |
| Development | 2018 | 6 | +16.52 | −9.85 | +6.67 |
| Validation | 2019 | 6 | −42.94 | −46.37 | −89.31 |
| Validation | 2020 | 6 | −53.08 | −2.63 | −55.71 |
| Validation | 2021 | 6 | −12.73 | −43.12 | −55.85 |
| Validation | 2022 | 6 | +90.16 | −63.06 | +27.09 |

## Benchmarks and registered secondary tests

| Benchmark | Dev. holds | Dev. net bp | Dev. NW t | Val. holds | Val. net bp | Val. NW t |
|---|---:|---:|---:|---:|---:|---:|
| (a) Zero | — | 0.00 | — | — | 0.00 | — |
| (b) Always long in H1 months | 51 | −0.37 | −0.18 | 24 | −5.75 | −0.99 |
| (c) Long Dec–Feb, short Jun–Aug | 51 | −3.47 | −1.20 | 24 | −4.03 | −1.19 |
| (d) Every month long | 102 | +0.40 | +0.20 | 48 | −5.05 | −1.19 |

Always long on the same dates outperformed H1 by 1.46 bp per month in development and 1.50 bp
in validation. The three-month placebo also lost in both windows. It ranked below H1 in
development and above H1 in validation.

| Secondary | Dev. n | Dev. net bp | Dev. NW t | Dev. p / Holm p | Val. n | Val. net bp | Val. NW t | Val. p / Holm p |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| S1. One month earlier | 51 | +1.69 | +0.83 | 0.204 / 1.000 | 24 | −4.63 | −0.67 | 0.747 / 1.000 |
| S2. Include month-end | 51 | −4.08 | −1.62 | 0.947 / 1.000 | 24 | −5.85 | −0.95 | 0.829 / 1.000 |
| S3. ZF | 51 | −0.92 | −0.41 | 0.657 / 1.000 | 24 | −8.67 | −1.34 | 0.910 / 1.000 |
| S4. ZB | 51 | −2.23 | −1.01 | 0.844 / 1.000 | 24 | −4.94 | −1.00 | 0.841 / 1.000 |
| S5. Long autumn only | 27 | −2.03 | −0.61 | 0.728 / 1.000 | 12 | −12.93 | −2.10 | 0.982 / 1.000 |

Each p value tests for a positive mean net with the upper standard normal tail of the NW t.
Holm uses the five secondaries in each window. The study scores six signal variants including H1
and logs the three price-based benchmarks alongside them, for nine distinct rules and 18
rule-window records. Deflated Sharpe uses per-active-month Sharpe dispersion across the nine
rules and the skew and kurtosis of each return series. H1’s probability is 0.030 in development
and 0.034 in validation. Using the six signal rules gives 0.036 and 0.032. The trials overlap and
the Sharpe calculation uses the usual independent-observation approximation, so these values
are descriptive alongside the registered NW and annual tests.

The month-end diagnostic pairs S2 desk net with the always-long gross ZN return over the last
three sessions of the same SEAS-3 grid. It uses the front on the first mark, replacing it with the
entry session’s second contract if first notice is due by the exit, following EOM-1’s amended
contract rule. First notice is the last USD settlement business day before delivery month, using
the U.S. federal holiday calendar. Pearson r is **−0.133** in development (51 pairs) and **−0.154**
in validation (24 pairs). Signing the same month-end returns by the SEAS-3 side gives **+0.364**
and **+0.093**.
Relative to H1, S2 lost another 2.25 bp per month in development and gained 1.39 bp in validation.
The extension also changed the chosen delivery in 2 development and 7 validation holds, so the
paired differences include the contract change in those months.
[EOM-1 pre-registration and amendments](../../EOM-1/README.md#amendments)

## October and April versus the paper and L0

Kamstra, Kramer and Levi (2015) describe a peak-to-trough gap above 80 price bp, with the peak in
October and trough in April. The L0 GSW 10-year zero-coupon replication found a full-month
contrast of +52 price bp per active month in 1972–2003 and +76 in 2004–2009. Its month-end-flat
analogue earned +31 and +76 price bp. The full-month early sample drew mainly on autumn strength.
In 2004–2009 the April and May weakness remained, while October averaged −88 price bp and
November +305, with much of November’s gain from 2008. The paper’s exact published sample remains
unverified in the supplied literature review. L0 uses financed excess returns on a fitted cash
curve. The ZN study uses same-contract price moves converted to yield-equivalent bp at fixed duration.
[Kamstra, Kramer and Levi (2015)](https://doi.org/10.1561/104.00000021),
[University of Toronto summary](https://www.utoronto.ca/news/winter-months-sad-us-treasury-securities-study-reveals),
[L0 report](../L0/REPORT.md)

| Month | Dev. n | Dev. long gross bp | Dev. H1 net bp | Val. n | Val. long gross bp | Val. H1 net bp |
|---|---:|---:|---:|---:|---:|---:|
| March | 8 | −3.71 | +3.66 | 4 | +0.25 | −0.30 |
| April | 8 | +5.26 | −5.31 | 4 | −8.66 | +8.60 |
| May | 8 | +3.10 | −3.15 | 4 | +12.89 | −12.95 |
| September | 9 | −0.26 | −0.31 | 4 | −29.64 | −29.70 |
| October | 9 | −1.98 | −2.04 | 4 | −11.98 | −12.03 |
| November | 9 | −3.67 | −3.73 | 4 | +2.99 | +2.93 |

March shorts were the sole profitable month of the H1 calendar in development. April and
November carried the largest cumulative development losses. Validation gains came from April
shorts and November longs. September alone contributed −118.79 bp of total net validation P&L,
with losses also concentrated in May and October. The all-month long benchmark places its
development high in August and low in December. Its validation high is in May and low in
September. October was weak in both windows, and April switched from positive long gross in
development to negative in validation. The paper’s October peak and April trough do not appear
together in these futures windows.

## Implementation and data checks

- **Timing and contracts.** The frozen SEAS-3 extract supplies one-minute bars, the session
  reference, front/second listings and instrument definitions. G is the set of ZN front sessions
  with a C1 mark. New York 14:59 bars finish at 15:00 and the registered fallback selects the
  last own-session bar from 14:00 to 14:58. H1 goes long in September–November and short in
  March–May. Entry is the previous month’s last G mark. Exit is the month’s fourth-to-last G mark,
  leaving the final three sessions flat. S2 extends the exit to the last G mark. All rules use G
  for both endpoints, including ZF and ZB. Each hold uses the exit session’s front for both marks. The
  observed H1 exits all matched the scheduled June delivery for spring or December delivery for
  autumn. In 17 holds the contract was still second on entry and became front on the first held
  session. H1 had zero later front changes. The mean hold lengths were 17.90 and 17.96 G sessions.
  [SEAS-3 pre-registration](../README.md)
- **Units and costs.** The signed simple price return is scaled by 10,000 and divided by 6.3
  for ZN, 4.1 for ZF or 13.5 for ZB. Each hold pays two `desk-v1` orders. `tick-v1` looks up the
  entry date’s tick by instrument ID, symbol and definition date range, adds USD 2.50 per
  contract and converts at the entry mark. The ZN stress averaged 0.227 and 0.224 bp per round
  trip. The ledger contains desk round trips and return units. Tick stress is reported at the
  window level to avoid exposing entry marks through the tick-to-price conversion.
  [Signal process, sections 2b and 3](../../PROCESS.md#2b-shared-conventions-for-daily-mark-studies-from-the-tsm-1-hlw-1-and-ann-1-reviews)
- **Coverage.** The 3,238 ZN reference sessions yield 3,141 G sessions with an exact front C1.
  ZF and ZB also each have 3,141 exact front marks. All 150 H1 endpoints were exact, including
  second-contract entries. `results.json` lists the 97 ZN reference dates outside G. The gap on
  2014-10-03 in the quality file is already outside G, so the October 2014 hold spans it and is
  retained under definition 5. The MDP 2 spread-leg print flag through 2015-11-19 is informational
  under that same definition. The missing C1s on 2020-02-27 and 2020-02-28 move the March 2020
  entry to February 26 on the registered grid. The March hold lost 53.86 bp. Omitting it as an
  influence check leaves validation net at −5.21 bp per active month.
  [Data quality file](../../../../configs/data_quality.csv)
- **Causality.** The direction function reads the holding month from the schedule and uses no
  numeric price. `assert_causal` checked calendar entries at 24 cutoffs. The full replay changed
  every OHLC value available after each tested exit, across 376 root-specific cutoffs and
  3,332,648,616 perturbed values counting repeats. The positions, linked holds and all membership
  and exclusion decisions stayed identical. The 70,084 completed-hold P&L comparisons matched.
  Synthetic checks cover DST, exact 15:00 exclusion, C1 fallback, entry as the second contract,
  quality exclusion precedence, receipt arithmetic, Holm and NW. Realized G and exit-front
  labels are the registered retrospective conventions. In particular, an unexpected missing C1
  near month-end can shift the reference entry back to an earlier session. The perturbation test
  covers price dependence with the clock and reference tables fixed.
- **Conventions and deviations.** H1 and the five registered secondary specifications follow the
  pre-registration. S3 and S4 replace the root for marks, quality matching and costs while keeping
  the ZN grid. The EOM-1 correlation uses the amended contract rule on SEAS-3’s C1 grid and clock,
  so it is a matched overlap diagnostic for this study. The June 2010 benchmark schedules count
  the first calendar month of the registered window and record the unavailable May entry. The
  study uses the pre-2023 extract and cites the existing L0 report for the curve results.

The program reconciles every scheduled month to either a priced trade or its first exclusion.
The full printed table is recorded by rule and window in `results.json`.

| Rule group | Window | Scheduled | Traded | First exclusion |
|---|---|---:|---:|---|
| H1, S1–S4 and benchmark (b), each | Development | 51 | 51 | — |
| H1, S1–S4 and benchmark (b), each | Validation | 24 | 24 | — |
| S5 | Development | 27 | 27 | — |
| S5 | Validation | 12 | 12 | — |
| (c) Three-month placebo | Development | 52 | 51 | June 2010, no prior-month grid entry |
| (c) Three-month placebo | Validation | 24 | 24 | — |
| (d) Every month long | Development | 103 | 102 | June 2010, no prior-month grid entry |
| (d) Every month long | Validation | 48 | 48 | — |

## Round 2 and reproduction

I would use a review round to reconcile any differences in the dated hold ledger, especially
the February 2020 gap and the delivery change for S2. The one-month shift had the strongest
development result of the five secondaries at t 0.83, with a negative validation mean and Holm
p of 1.00. It gives weak grounds for changing the calendar. A follow-up intended for forward
measurement would need a pre-declared holiday and outage policy that can be executed using only
information available by each intended mark.

With `USTALPHA_DATA_DIR` pointing to the frozen SEAS-3 extract, run from the worktree root.

```sh
uv run --locked python research/signals/SEAS-3/codex/study.py
```

`study.py` recreates `holds.csv`, `results.json` and `trials.jsonl`. The results record the
extract manifest digest and the trial records identify the script by SHA-256. An independent
reconciliation rebuilt the C1 grid from the roll table and re-computed the booked P&L, tick stress,
HAC statistics and exclusions for all 18 rule-window results. Two runs produced identical
machine-readable files.

`make format` and `make check` passed with Python 3.15.2. Pytest reported 659 passed, one skipped
and three deselected. The ordinary network deselection and two dotenv fixture deselections kept
the check within the brief’s restrictions. A separate strict mypy run covered `study.py`.
