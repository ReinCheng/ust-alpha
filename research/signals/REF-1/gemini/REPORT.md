# REF-1 · Pre-Refunding Gains in Treasury Futures — Independent Study (Gemini)

**Verdict: `reject` (Kill Criterion 2 fires; Month-End Attribution also fires).** Pre-registered **H1** (long ZB from 15:00 ET on $D-1$ to 15:00 ET on $D$, USD 3k DV01 per order, desk execution cost) replicates Wang and Zhao (2025) in development (`2010-06..2018-12`, 34 events): **+2.18 bp/event** (+USD 6,542/event, *t* = **+2.65**, hit rate **79.4%**, annualised Sharpe **+0.91**, bootstrap 95% CI `[+0.49, +3.74]` bp). It then **fails in validation** (`2019-01..2022-12`, 16 events — still inside the paper's 1991–2023 sample): **−0.42 bp/event** (−USD 1,253/event, *t* = **−0.58**, hit rate **56.3%**, annualised Sharpe **−0.29**, bootstrap 95% CI `[−1.81, +0.91]` bp; negative in every leave-one-out subset). Moreover, 100% of H1's positive return sits on days overlapping the EOM-1 month-end window: non-EOM3 pre-TRA events lose money in **both** windows (**−0.99 bp** dev, *n* = 8; **−1.81 bp** val, *n* = 4). Even our best **EXPLORATORY** fixed-3k refinement (`ZN`, 08:20 → 16:00 ET on causal EOM3 days; dev **+3.31 bp**, *t* = +4.70; val **+0.80 bp**, *t* = +0.84) adds **+0.01 bp** (*t* = +0.01, *p* = 0.99) over ordinary non-TRA EOM3 days (`+0.78 bp`, *n* = 128) in validation. On this evidence, REF-1 is not a standalone or incremental desk signal beyond EOM-1 and should not consume the 2023–2026 holdout.

---

## (a) What Was Done and Every Deviation

All results are computed deterministically from the SEAS-2 all-hours extract (`ustalpha.studies.ref1`; sessions `2010-06-07..2022-12-30`; nothing from `2023-01-01` on) and public calendars under `configs/` by [study.py](study.py), writing [results.json](results.json).

- **Pre-registered specification (`research/signals/REF-1/README.md`, implemented literally):**
  - **TRA date & pre-TRA day $D$:** `estimates_date` from `configs/calendars/treasury_refunding.csv` (34 development events `2010-08-02..2018-10-29`; 16 validation events `2019-01-28..2022-10-31`). $D$ is the last regular trading day before the TRA date; $D-1$ is the regular trading day immediately preceding $D$. Regular trading days are CME sessions whose own-date last bar reaches at least `14:59` New York (`3,145` sessions; verified zero difference on all 50 events' $D$, $D-1$, and realized `eom3` flags versus the EOM-1 `>= 13:00` and `> 300` bars rule, `3,166` sessions).
  - **Contract rule:** Entry session's `front_id` from `rolls.parquet`, switching causally to `second_id` whenever the front contract's first notice day (last US business day ex-federal holidays of the month before delivery) is on or before exit day; never spliced inside a trade. (Across all 50 TRA events, TRA dates fall in late Jan/early Feb, late Apr/early May, late Jul/early Aug, and late Oct/early Nov, well away from Feb/May/Aug/Nov month-end first notice days; zero TRA events require switching.)
  - **Clock & return units:** Price at clock `hm` = close of the last 1-minute bar starting strictly before `hm` America/New_York (`mode="close_lt"`, README Section 1.3 literal). Open-at-clock (`mode="open_ge"`, open of the first bar starting at or after `hm`) is reported beside every headline as a sensitivity (convention C3). Returns are `gross_pbps = 1e4 * (P_exit / P_entry - 1)` and `gross_bp = gross_pbps / D` with fixed durations `ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4 (from 2016-01-12), ZB 13.5, UB 18.5`.
  - **Decision size & costs:** Every variant in [results.json](results.json) and this report runs strictly at the binding decision size of **USD 3k DV01 per order** (for equal-DV01 baskets, each live leg is executed at USD 3k DV01 per order and per-event yield bp / USD are reported per USD 3k DV01 of equal-weighted exposure). Decisions use the private desk cost model (`ustalpha.eval.desk_cost.load`); stress is one contract tick (`instruments.parquet` on entry date) + USD 2.50 per round trip. Neither desk cost parameters nor raw futures prices appear in any delivered file. Separate sizing explorations (inverse-volatility weights and optimal-size sweeps) were written exclusively to `desk_view_private.json` and are neither chosen nor tabulated here.
  - **Inference & causality:** Development and validation are never pooled. Plain *t*-statistics (events are ~3 months apart), 10,000-draw deterministic percentile bootstrap 95% CIs (`seed = 20261201`), concentration lines (median, 5% winsorised mean, largest absolute event and leave-it-out mean/*t*, full leave-one-out *t* range), one-sided Holm-Bonferroni for the 30 strategy cells, two-sided Welch contrasts for comparisons, and Bailey & López de Prado (2014) Deflated Sharpe Ratio with the cross-sectional variance of the decision-size trial Sharpes. Programmatic causality self-checks all pass: corrupting every bar with `ts >= entry` leaves H1 `15:00` and intraday `08:20` entry prices identical (`abs_tol = 1e-12`), truncating data at `2018-12-31` leaves trailing volatility state identical on every development event, and every `fomc_earlier5` meeting strictly precedes $D-1$.

- **Deviations and clarifications:**
  1. **Zero deviations on H1.** The primary trade, dates, clocks, contract, units, windows, and kill criteria match `README.md` literally.
  2. **Equal-DV01 family basket before TN launch (`2016-01-12`):** `basket4_avail` averages the three live legs (`ZN, ZB, UB`) for the 22 development events prior to `2016-01-12` and all four legs (`ZN, TN, ZB, UB`) for the 12 development and 16 validation events from `2016-01-12` onward.
  3. **Placebo Monday filter:** Primary placebo uses every other **regular-trading** Monday of the same TRA year-months (matching TRA Mondays, which are never US market holidays); all calendar Mondays (including holiday Mondays) are reported beside it as a sensitivity.
  4. **Causal vs realized `eom3`:** `README.md` defines `eom3` as $D$ among the last three trading days of its month. For `2012-10-29` ($D = \text{2012-10-26}$), Hurricane Sandy's unscheduled 12:00 ET early close on Monday `2012-10-29` made Friday `2012-10-26` the 3rd-to-last realized regular trading day ex-post, whereas ex-ante on Thursday `2012-10-25` it was the 4th-to-last scheduled business day. We report the pre-registered realized `eom3` split as primary, show the strictly causal `eom3_causal` (last three US scheduled business days) split beside it, and use **only** `eom3_causal` inside exploratory trading filters.
  5. **Debt-ceiling conditioner omitted (data gap):** No debt-to-limit or extraordinary-measures calendar exists in `configs/` or the extract, and Wang & Zhao's strongest debt-ceiling definition ("ceiling change within 30 trading days *after* the TRA") is non-causal. Rather than inventing dates from memory, we leave debt-ceiling conditioning unbuilt and document the leave-one-out impact of `2011-08-01` (the one event tagged `"Debt-limit week"` in `treasury_refunding.csv`).

---

## (b) Results and Kill Verdicts

### H1 Headline Summary (Long ZB, `15:00` on $D-1$ → `15:00` on $D$, USD 3k DV01 per order)

| Window | Cost / Mark | *n* | Mean (bp) | Mean (USD) | SD (bp) | *t* | Hit | Median (bp) | 5% Wins. (bp) | Largest abs event (date, bp) | Ex-largest mean (*t*) | LOO *t* range | Ann. Sharpe | Boot 95% CI (bp) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---|---:|---|
| **Development** (`2010–2018`) | **Desk (decision)** | **34** | **+2.181** | **+$6,542** | 4.80 | **+2.65** | 79.4% | +2.91 | +2.25 | `2011-08-01` (+12.27) | +1.87 (+2.38) | [+2.38, +3.61] | +0.91 | [+0.49, +3.74] |
| Development (`2010–2018`) | Stress (1t + $2.50) | 34 | +2.036 | +$6,107 | 4.79 | +2.48 | 79.4% | +2.78 | +2.10 | `2012-07-30` (−12.16) | +2.47 (+3.42) | [+2.20, +3.42] | +0.85 | [+0.35, +3.59] |
| Development (`2010–2018`) | Desk, `open_ge` mark | 34 | +2.147 | +$6,442 | 4.81 | +2.60 | 79.4% | +2.96 | +2.21 | `2011-08-01` (+12.27) | +1.84 (+2.33) | [+2.33, +3.55] | +0.89 | [+0.46, +3.72] |
| Development (`2010–2018`) | Gross (rounded) | 34 | +2.21 | — | 4.80 | +2.69 | 79.4% | +2.94 | — | — | — | — | — | — |
| **Validation** (`2019–2022`) | **Desk (decision)** | **16** | **−0.418** | **−$1,253** | 2.89 | **−0.58** | 56.3% | +0.11 | −0.37 | `2022-10-31` (−6.46) | −0.01 (−0.02) | [−1.03, −0.02] | −0.29 | [−1.81, +0.91] |
| Validation (`2019–2022`) | Stress (1t + $2.50) | 16 | −0.549 | −$1,646 | 2.90 | −0.76 | 43.8% | −0.01 | −0.50 | `2022-10-31` (−6.64) | −0.14 (−0.22) | [−1.21, −0.22] | −0.38 | [−1.95, +0.78] |
| Validation (`2019–2022`) | Desk, `open_ge` mark | 16 | −0.411 | −$1,233 | 2.92 | −0.56 | 50.0% | +0.06 | −0.35 | `2022-10-31` (−6.65) | +0.01 (+0.01) | [−1.03, +0.01] | −0.28 | [−1.81, +0.93] |
| Validation (`2019–2022`) | Gross (rounded) | 16 | −0.39 | — | 2.89 | −0.54 | 56.3% | +0.14 | — | — | — | — | — | — |

Gross price returns on ZB average **+29.8 pbps** (SD 64.8, median +39.7) in development and **−5.2 pbps** (SD 39.1, median +1.9) in validation. Execution costs are tiny relative to the ~3–5 bp daily volatility: desk net and 1-tick stress differ by ~0.13–0.14 bp/event, and `open_ge` execution marks match `close_lt` within 0.03 bp.

### Kill-Criteria Verdicts (`README.md` Section 6, Desk Cost, USD 3k DV01)

| # | Pre-registered Criterion | Verdict | Evidence |
|---|---|---|---|
| 1 | **Development:** mean net ≤ 0 or *t* < 1.5 → reject | **PASS** | Mean **+2.181 bp** (+$6,542), *t* = **+2.65** (`P_boot(>0) = 99.4%`). |
| 2 | **Validation:** mean net ≤ 0 → reject | **FAIL (FIRES)** | Mean **−0.418 bp** (−$1,253), *t* = **−0.58** (`P_boot(>0) = 28.1%`); negative even dropping the worst event (`−0.015 bp`). |
| 3 | **Holdout:** run once only if 1–2 pass | **DO NOT RUN** | Rejected at validation; 2023–2026 holdout remains untouched. |
| — | **Month-end attribution rule:** if the whole effect sits in month-end days, report as EOM-1, not a new signal | **FIRES** | Non-EOM3 pre-TRA mean is **−0.993 bp** (*n* = 8, *t* = −0.56) in dev and **−1.808 bp** (*n* = 4, *t* = −2.19) in val; 100% of positive H1 P&L sits inside EOM3. |

### H1 by Year (ZB, Desk Cost & Stress, USD 3k DV01)

| Window | Year | *n* | Desk Net (bp) | Desk Net (USD) | Stress Net (bp) | Hit Rate |
|---|---|---:|---:|---:|---:|---:|
| Dev | 2010 | 2 | +7.48 | +$22,448 | +7.32 | 100% |
| Dev | 2011 | 4 | +6.63 | +$19,895 | +6.46 | 100% |
| Dev | 2012 | 4 | −0.03 | −$90 | −0.17 | 75% |
| Dev | 2013 | 4 | −0.09 | −$270 | −0.24 | 50% |
| Dev | 2014 | 4 | +1.24 | +$3,713 | +1.08 | 75% |
| Dev | 2015 | 4 | +0.29 | +$856 | +0.15 | 75% |
| Dev | 2016 | 4 | +2.79 | +$8,384 | +2.67 | 75% |
| Dev | 2017 | 4 | +2.38 | +$7,140 | +2.24 | 100% |
| Dev | 2018 | 4 | +1.58 | +$4,750 | +1.44 | 75% |
| Val | 2019 | 4 | −1.00 | −$3,006 | −1.14 | 50% |
| Val | 2020 | 4 | +0.05 | +$146 | −0.07 | 50% |
| Val | 2021 | 4 | +0.19 | +$581 | +0.07 | 75% |
| Val | 2022 | 4 | −0.91 | −$2,734 | −1.06 | 50% |

Note that 2010–2011 alone accounts for 56% of the cumulative development P&L (6 events averaging +6.92 bp), though 2016–2018 was also consistently positive (+1.58 to +2.79 bp/yr, 10/12 hits). Validation is flat-to-negative across all four years (`−1.00, +0.05, +0.19, −0.91` bp) rather than driven solely by 2022.

### Every H1 Event (All 50 Events, USD 3k DV01)

| Win | TRA Date | $D$ | $D-1$ | Ctrt | EOM3 (Real/Caus, Rk) | FOMC | Prev Chg | Desk (bp) | Desk (USD) | Stress (bp) |
|---|---|---|---|---|---|---|---:|---:|---:|---:|
| Dev | 2010-08-02 | 2010-07-30 | 2010-07-29 | ZBU0 | 1/1 (1) | far | −$3B | +10.550 | +$31,650 | +10.382 |
| Dev | 2010-11-01 | 2010-10-29 | 2010-10-28 | ZBZ0 | 1/1 (1) | later | −$4B | +4.416 | +$13,247 | +4.253 |
| Dev | 2011-01-31 | 2011-01-28 | 2011-01-27 | ZBH1 | 1/1 (2) | earlier | −$2B | +4.382 | +$13,146 | +4.204 |
| Dev | 2011-05-02 | 2011-04-29 | 2011-04-28 | ZBM1 | 1/1 (1) | earlier | $0B | +1.867 | +$5,599 | +1.691 |
| Dev | 2011-08-01 | 2011-07-29 | 2011-07-28 | ZBU1 | 1/1 (1) | far | $0B | +12.273 | +$36,820 | +12.104 |
| Dev | 2011-10-31 | 2011-10-28 | 2011-10-27 | ZBZ1 | 1/1 (2) | later | $0B | +8.005 | +$24,016 | +7.850 |
| Dev | 2012-01-30 | 2012-01-27 | 2012-01-26 | ZBH2 | 1/1 (3) | earlier | $0B | +3.212 | +$9,637 | +3.067 |
| Dev | 2012-04-30 | 2012-04-27 | 2012-04-26 | ZBM2 | 1/1 (2) | earlier | $0B | +2.248 | +$6,745 | +2.102 |
| Dev | 2012-07-30 | 2012-07-27 | 2012-07-26 | ZBU2 | 1/1 (3) | later | $0B | −12.021 | −$36,063 | −12.155 |
| Dev | 2012-10-29 | 2012-10-26 | 2012-10-25 | ZBZ2 | 1/0 (3) | earlier | $0B | +6.441 | +$19,322 | +6.300 |
| Dev | 2013-02-04 | 2013-02-01 | 2013-01-31 | ZBH3 | 0/0 (19) | earlier | $0B | −3.256 | −$9,769 | −3.401 |
| Dev | 2013-04-29 | 2013-04-26 | 2013-04-25 | ZBM3 | 1/1 (3) | later | $0B | +4.822 | +$14,467 | +4.683 |
| Dev | 2013-07-29 | 2013-07-26 | 2013-07-25 | ZBU3 | 0/0 (4) | later | $0B | +3.771 | +$11,313 | +3.614 |
| Dev | 2013-11-04 | 2013-11-01 | 2013-10-31 | ZBZ3 | 0/0 (19) | earlier | $0B | −5.697 | −$17,091 | −5.853 |
| Dev | 2014-02-03 | 2014-01-31 | 2014-01-30 | ZBH4 | 1/1 (1) | earlier | −$2B | +1.881 | +$5,644 | +1.723 |
| Dev | 2014-04-28 | 2014-04-25 | 2014-04-24 | ZBM4 | 0/0 (4) | later | $0B | +2.380 | +$7,138 | +2.223 |
| Dev | 2014-08-04 | 2014-08-01 | 2014-07-31 | ZBU4 | 0/0 (21) | earlier | −$1B | +3.172 | +$9,516 | +3.020 |
| Dev | 2014-11-03 | 2014-10-31 | 2014-10-30 | ZBZ4 | 1/1 (1) | earlier | −$2B | −2.482 | −$7,445 | −2.629 |
| Dev | 2015-02-02 | 2015-01-30 | 2015-01-29 | ZBH5 | 1/1 (1) | earlier | −$1B | +3.819 | +$11,457 | +3.682 |
| Dev | 2015-05-04 | 2015-05-01 | 2015-04-30 | ZBM5 | 0/0 (20) | earlier | −$2B | −9.022 | −$27,067 | −9.149 |
| Dev | 2015-08-03 | 2015-07-31 | 2015-07-30 | ZBU5 | 1/1 (1) | earlier | $0B | +3.849 | +$11,549 | +3.718 |
| Dev | 2015-11-02 | 2015-10-30 | 2015-10-29 | ZBZ5 | 1/1 (1) | earlier | $0B | +2.496 | +$7,487 | +2.365 |
| Dev | 2016-02-01 | 2016-01-29 | 2016-01-28 | ZBH6 | 1/1 (1) | earlier | $0B | +4.889 | +$14,666 | +4.762 |
| Dev | 2016-05-02 | 2016-04-29 | 2016-04-28 | ZBM6 | 1/1 (1) | earlier | −$2B | +2.815 | +$8,446 | +2.691 |
| Dev | 2016-08-01 | 2016-07-29 | 2016-07-28 | ZBU6 | 1/1 (1) | earlier | $0B | +4.644 | +$13,933 | +4.530 |
| Dev | 2016-10-31 | 2016-10-28 | 2016-10-27 | ZBZ6 | 1/1 (2) | later | $0B | −1.169 | −$3,508 | −1.294 |
| Dev | 2017-01-30 | 2017-01-27 | 2017-01-26 | ZBH7 | 1/1 (3) | later | $0B | +2.752 | +$8,255 | +2.614 |
| Dev | 2017-05-01 | 2017-04-28 | 2017-04-27 | ZBM7 | 1/1 (1) | later | $0B | +1.335 | +$4,004 | +1.200 |
| Dev | 2017-07-31 | 2017-07-28 | 2017-07-27 | ZBU7 | 1/1 (2) | earlier | $0B | +3.005 | +$9,013 | +2.870 |
| Dev | 2017-10-30 | 2017-10-27 | 2017-10-26 | ZBZ7 | 1/1 (3) | later | $0B | +2.429 | +$7,287 | +2.292 |
| Dev | 2018-01-29 | 2018-01-26 | 2018-01-25 | ZBH8 | 0/0 (4) | later | $0B | −3.438 | −$10,314 | −3.576 |
| Dev | 2018-04-30 | 2018-04-27 | 2018-04-26 | ZBM8 | 1/1 (2) | later | +$4B | +4.360 | +$13,081 | +4.214 |
| Dev | 2018-07-30 | 2018-07-27 | 2018-07-26 | ZBU8 | 1/1 (3) | later | +$7B | +1.268 | +$3,805 | +1.123 |
| Dev | 2018-10-29 | 2018-10-26 | 2018-10-25 | ZBZ8 | 0/0 (4) | far | +$5B | +4.143 | +$12,430 | +3.993 |
| Val | 2019-01-28 | 2019-01-25 | 2019-01-24 | ZBH9 | 0/0 (5) | later | +$5B | −3.523 | −$10,568 | −3.665 |
| Val | 2019-04-29 | 2019-04-26 | 2019-04-25 | ZBM9 | 1/1 (3) | later | +$1B | +2.172 | +$6,517 | +2.032 |
| Val | 2019-07-29 | 2019-07-26 | 2019-07-25 | ZBU9 | 0/0 (4) | later | $0B | +0.120 | +$362 | −0.012 |
| Val | 2019-10-28 | 2019-10-25 | 2019-10-24 | ZBZ9 | 0/0 (5) | later | $0B | −2.778 | −$8,335 | −2.905 |
| Val | 2020-02-03 | 2020-01-31 | 2020-01-30 | ZBH0 | 1/1 (1) | earlier | $0B | +2.385 | +$7,154 | +2.261 |
| Val | 2020-05-04 | 2020-05-01 | 2020-04-30 | ZBM0 | 0/0 (20) | earlier | $0B | −1.053 | −$3,159 | −1.162 |
| Val | 2020-08-03 | 2020-07-31 | 2020-07-30 | ZBU0 | 1/1 (1) | earlier | +$12B | +0.098 | +$293 | −0.010 |
| Val | 2020-11-02 | 2020-10-30 | 2020-10-29 | ZBZ0 | 1/1 (1) | later | +$16B | −1.235 | −$3,705 | −1.350 |
| Val | 2021-02-01 | 2021-01-29 | 2021-01-28 | ZBH1 | 1/1 (1) | earlier | +$10B | −3.989 | −$11,965 | −4.106 |
| Val | 2021-05-03 | 2021-04-30 | 2021-04-29 | ZBM1 | 1/1 (1) | earlier | +$4B | +0.412 | +$1,237 | +0.283 |
| Val | 2021-08-02 | 2021-07-30 | 2021-07-29 | ZBU1 | 1/1 (1) | earlier | $0B | +2.650 | +$7,949 | +2.527 |
| Val | 2021-11-01 | 2021-10-29 | 2021-10-28 | ZBZ1 | 1/1 (1) | later | $0B | +1.701 | +$5,104 | +1.575 |
| Val | 2022-01-31 | 2022-01-28 | 2022-01-27 | ZBH2 | 1/1 (2) | earlier | −$6B | +1.460 | +$4,380 | +1.329 |
| Val | 2022-05-02 | 2022-04-29 | 2022-04-28 | ZBM2 | 1/1 (1) | later | −$10B | −2.816 | −$8,448 | −2.964 |
| Val | 2022-08-01 | 2022-07-29 | 2022-07-28 | ZBU2 | 1/1 (1) | earlier | −$7B | +4.175 | +$12,524 | +4.029 |
| Val | 2022-10-31 | 2022-10-28 | 2022-10-27 | ZBZ2 | 1/1 (2) | later | −$5B | −6.464 | −$19,392 | −6.639 |

---

## (c) Comparison with Wang and Zhao (2025)

Using the verified reading of Wang & Zhao's 16 July 2025 draft (`research/lit/ref1_wang_zhao_2025.md`):

1. **Headline replication (`2010–2018` matches; `2019–2022` does not):** Wang & Zhao report CRSP 30-year pre-TRA means of **+24.33 pbps** (`1991Q4–2023`, *t* = 3.27) and **+27.55 pbps** (`2002–2023`, *t* = 2.85), and 10-year means of **+12.62 pbps** (`1991Q4–2023`, *t* = 3.32) and **+15.48 pbps** (`2002–2023`, *t* = 3.27). In **development (`2010–2018`, *n* = 34)**, futures actually *exceed* those numbers: **ZB +29.8 pbps gross** (+2.21 bp yield, *t* = +2.69) and **ZN ~+18.9 pbps gross** (+3.00 bp yield, *t* = +3.26). Yet in **validation (`2019–2022`, *n* = 16)** — which lies inside the authors' `2002–2023` subsample — both turn negative: **ZB −5.2 pbps gross** (−0.39 bp, *t* = −0.54) and **ZN ~−3.7 pbps gross** (−0.59 bp, *t* = −0.66). Because Wang & Zhao do not report a post-2015 or post-2018 split, their strong `2002–2023` average appears to be carried by pre-2019 years (including 2002–2018).
2. **Intraday path (`Figures 1 & 5`, Tradeweb 07:30–17:00 ET):** In development, the cumulative gross path from $D-1$ 15:00 closely matches Wang & Zhao's Tradeweb profile: flat overnight to `08:20` (ZN `+0.48 bp`, ZB `+0.27 bp`), climbing sharply through the New York morning from `08:30` to `15:00` (ZN `+0.57 → +3.00 bp`, ZB `+0.37 → +2.21 bp`), continuing marginally to `16:59` (`+3.25` / `+2.50 bp`), and holding up without reversing on TRA Monday `15:00` (`+3.70` / `+2.59 bp`). In validation, overnight `15:00 → 08:20` loses (`−0.71` / `−0.53 bp`), the `08:20 → 16:00` US session recovers only fractionally (`+0.17` / `+0.12 bp`), and the Monday TRA leg loses again (`−0.55` / `−0.58 bp` from `D 16:00` to `TRA 15:00`).
3. **Month-end controls (`Table 3 Panel C`):** Wang & Zhao include a 5-day end-of-month dummy and report an attenuated but positive 30-year pre-TRA coefficient (+14.78 pbps, *t* = 1.88) across `1991Q4–2023`. In CME futures over `2010–2022`, however, the **non-EOM3** pre-TRA mean is negative in both development (`−0.99 bp` ZB, `−0.07 bp` ZN) and validation (`−1.81 bp` ZB, `−2.59 bp` ZN).
4. **FOMC sequence (`Table 11 Panel A`) and quarterly seasonality (`Table 6`):** Wang & Zhao find the pre-TRA return "present almost exclusively" when FOMC occurred in the prior 5 business days (`+34.63 pbps`, *t* = 2.72 on 30y). On ZB in development, `fomc_earlier` (*n* = 18, `+1.57 bp`, *t* = +1.65) and `fomc_later` (*n* = 13, `+1.45 bp`, *t* = +1.06) are essentially equal, while `fomc_far` (*n* = 3, `+8.99 bp`, *t* = +3.63, containing `2010-08-02` and `2011-08-01`) is largest. In validation, `fomc_earlier` (*n* = 8) is weakly positive (`+0.77 bp`, *t* = +0.86, 75% hit) versus `fomc_later` (*n* = 8, `−1.60 bp`, *t* = −1.57). Across quarters, development is positive in all four (`Q1 +1.78, Q2 +1.35, Q3 +3.39, Q4 +2.06` bp), while validation is positive only in `Q3` (`+1.76 bp`, 4/4 hits) and negative in `Q1` (`−0.92`), `Q2` (`−0.32`), and `Q4` (`−2.19`).
5. **MDP2 vs MDP3 era:** Within development, H1 ZB net is virtually identical across `MDP2` (`<= 2015-11-19`, *n* = 22, `+2.14 bp`, *t* = +1.75) and `MDP3` (`2016–2018`, *n* = 12, `+2.25 bp`, *t* = +3.14), so the validation breakdown is not a data-feed artifact.

---

## (d) Secondary Family, Placebo, and Month-End Overlap with EOM-1

### 1. Pre-Registered 30-Cell Secondary Family (USD 3k DV01 per order, Desk Cost)

Selected cells (sorted by development *t*; all 30 cells in [results.json](results.json)):

| Rank | Cell (`contract\|clock\|eom_filter`) | Dev *n* | Dev Net (bp) | Dev *t* | Dev Holm *p* (1-sided) | Val *n* | Val Net (bp) | Val *t* | Val Stress (bp) |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **1** | **`ZN\|ny_0730_1500\|all`** | **34** | **+2.26** | **+3.33** | **0.0319** | **16** | **+0.18** | **+0.24** | **+0.01** |
| 2 | `TN\|ny_0730_1500\|all` | 12 | +2.40 | +3.22 | 0.103 | 16 | +0.45 | +0.53 | +0.29 |
| 3 | `ZN\|settle_settle\|all` | 34 | +2.95 | +3.20 | 0.044 | 16 | −0.65 | −0.72 | −0.82 |
| 4 | `TN\|settle_settle\|all` | 12 | +2.49 | +3.05 | 0.128 | 16 | −0.29 | −0.34 | −0.45 |
| 5 | `ZN\|to_tra_1500\|all` | 34 | +3.65 | +3.04 | 0.064 | 16 | −1.14 | −0.70 | −1.31 |
| 6 | `basket4_avail\|ny_0730_1500\|all` | 34 | +1.93 | +3.00 | 0.070 | 16 | +0.30 | +0.40 | +0.15 |
| 7 | `basket4_avail\|settle_settle\|all` | 34 | +2.40 | +2.86 | 0.094 | 16 | −0.38 | −0.50 | −0.53 |
| 8 | `ZB\|ny_0730_1500\|all` | 34 | +1.77 | +2.72 | 0.123 | 16 | +0.27 | +0.36 | +0.14 |
| 9 | `ZB\|settle_settle\|all` (H1) | 34 | +2.18 | +2.65 | 0.135 | 16 | −0.42 | −0.58 | −0.55 |
| 11 | `UB\|ny_0730_1500\|all` | 34 | +1.69 | +2.53 | 0.165 | 16 | +0.32 | +0.39 | +0.22 |
| 12 | `UB\|settle_settle\|all` | 34 | +2.01 | +2.46 | 0.182 | 16 | −0.17 | −0.24 | −0.27 |
| 16–30 | **All 15 `ex_eom3` cells** | 2–8 | **−2.15 to +0.73** | **−1.38 to +0.15** | **1.000** | 4 | **−2.77 to −1.34** | **−4.89 to −1.18** | **all < −1.44** |

- **Multiple testing:** Only **2 of 30** cells survive one-sided Holm at $\alpha = 0.05$ in development (`ZN|ny_0730_1500|all`, Holm *p* = 0.032; `ZN|settle_settle|all`, Holm *p* = 0.044). The best cell (`ZN|ny_0730_1500|all`) has a **Deflated Sharpe Ratio of 0.119** ($N = 30$) — low because 34 events carry low statistical power — and yields only **+0.18 bp** (+$541/event, *t* = +0.24, median **−0.46 bp**, ex-largest `2022-01-31` **−0.22 bp**, stress **+0.01 bp**) in validation.
- **Zero persistence on `ex_eom3`:** Across all 5 contracts and all 3 clocks (15 cells), **not one** `ex_eom3` cell exceeds *t* = +0.15 in development, and **all 15 of 15** `ex_eom3` cells are deeply negative in validation (`−1.34` to `−2.77` bp, *t* = `−4.89` to `−1.18`).
- **Window pattern:** Every single `settle_settle` and `to_tra_1500` cell is negative in validation (`−0.17` to `−1.42` bp), while all five `ny_0730_1500|all` cells are weakly positive (`+0.18` to `+0.45` bp, *t* = +0.24 to +0.53) because the NY morning rally partially offset overnight losses.

### 2. Placebo Test (Trading Day Before Every Other Regular Monday of the Same TRA Months, ZB)

| Window | Sample | *n* | Desk Net (bp) | *t* | Hit | Stress Net (bp) | H1 − Placebo (bp) | Welch *t* (2-sided *p*) | Boot Diff 95% CI (bp) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Development** | Regular Mondays (primary) | 113 | −0.234 | −0.51 | 53.1% | −0.377 | **+2.414** | **+2.56** (0.013) | [+0.55, +4.20] |
| Development | All calendar Mondays (sens.) | 128 | −0.290 | −0.69 | 53.1% | −0.433 | +2.470 | +2.68 (0.010) | [+0.67, +4.26] |
| **Validation** | Regular Mondays (primary) | 52 | −1.263 | −1.88 | 42.3% | −1.395 | **+0.846** | **+0.86** (0.397) | [−1.12, +2.78] |
| Validation | All calendar Mondays (sens.) | 59 | −1.219 | −1.99 | 42.4% | −1.351 | +0.801 | +0.85 (0.402) | [−1.08, +2.68] |

In development, H1 beats same-month placebo Mondays cleanly (`+2.41 bp`, *t* = +2.56). In validation, ordinary Mondays' prior trading days fell `−1.26 bp` (reflecting the 2021–2022 bear market), so H1's `−0.42 bp` was slightly less bad than placebo (`+0.85 bp`, *t* = +0.86, indistinguishable from zero).

### 3. Month-End Split and 2×2 Overlap with EOM-1

76% of all TRA events (26/34 dev, 12/16 val; 25/34 dev under `eom3_causal`) have $D$ inside the last three trading days of the month (the EOM-1 window).

**H1 ZB split by EOM3 (desk cost, USD 3k DV01):**

| Window | Subset | *n* | Mean (bp) | Mean (USD) | *t* | Hit | Median (bp) | Ex-largest (*t*) | Boot 95% CI (bp) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| Dev | **`eom3` (realized)** | **26** | **+3.157** | **+$9,472** | **+3.68** | 88.5% | +3.11 | +2.79 (+3.45) | [+1.46, +4.68] |
| Dev | **`non_eom3` (realized)** | **8** | **−0.993** | **−$2,980** | **−0.56** | 50.0% | −0.44 | +0.15 (+0.10) | [−4.35, +2.14] |
| Dev | *Contrast (`eom3 − non_eom3`)* | — | **+4.151** | — | **+2.11** (*p*=0.060) | — | — | — | [+0.59, +7.87] |
| Dev | `eom3_causal` / `non_eom3_causal` | 25 / 9 | +3.026 / −0.167 | — | +3.43 / −0.09 | 88% / 56% | — | — | — |
| Val | **`eom3` (realized = causal)** | **12** | **+0.046** | **+$137** | **+0.05** | 66.7% | +0.94 | +0.64 (+0.86) | [−1.74, +1.65] |
| Val | **`non_eom3` (realized = causal)** | **4** | **−1.808** | **−$5,425** | **−2.19** | 25.0% | −1.92 | −1.24 (−1.47) | [−3.15, −0.47] |
| Val | *Contrast (`eom3 − non_eom3`)* | — | +1.854 | — | +1.52 (*p*=0.159) | — | — | — | [−0.40, +3.97] |

**2×2 Interaction Across All Regular Trading Days (Pre-TRA × EOM3, Desk Net bp/day):**

| Instrument & Clock | Window | Pre-TRA & EOM3 (*n*, bp, *t*) | Non-TRA & EOM3 (*n*, bp, *t*) | Non-TRA EOM3 Fri (*n*, bp) | Pre-TRA & Non-EOM3 (*n*, bp, *t*) | Increment on EOM3 (bp, Welch *t*) |
|---|---|---:|---:|---:|---:|---:|
| **ZB** `15:00→15:00` | **Dev** | **26, +3.16 (+3.68)** | 283, +0.45 (+1.71) | 42, −0.74 | 8, −0.99 (−0.56) | **+2.71 (+3.02)** |
| **ZN** `15:00→15:00` | **Dev** | **26, +3.87 (+4.11)** | 283, +0.55 (+1.99) | 42, −0.68 | 8, −0.07 (−0.03) | **+3.32 (+3.38)** |
| **ZB** `15:00→15:00` | **Val** | **12, +0.05 (+0.05)** | **132, +0.78 (+2.10)** | 18, +1.56 | 4, −1.81 (−2.19) | **−0.74 (−0.76)** |
| **ZN** `15:00→15:00` | **Val** | **12, −0.00 (−0.00)** | **130, +1.10 (+2.35)** | 18, +1.81 | 4, −2.59 (−2.72) | **−1.10 (−0.91)** |
| **ZN** `08:20→16:00` (`eom3_causal`) | **Dev** | **25, +3.31 (+4.70)** | 277, +0.40 (+1.74) | — | 9, +0.44 (+0.29) | **+2.92 (+3.93)** |
| **ZN** `08:20→16:00` (`eom3_causal`) | **Val** | **12, +0.80 (+0.84)** | **128, +0.78 (+2.07)** | — | 4, −1.89 (−2.39) | **+0.01 (+0.01)** |

This 2×2 table cleanly resolves the relationship with **EOM-1** (which earned `+2.75 bp` dev and `+2.52 bp` val over 3-day ZN month-end holds, advancing to `watch` on holdout):
1. In **2010–2018**, Pre-TRA days coinciding with EOM3 exhibited an apparent super-additive surge (`+2.71` to `+3.32 bp` above ordinary EOM3 days, Welch *t* = +3.0 to +3.9, and even larger vs non-TRA EOM3 Fridays or non-TRA Jan/Apr/Jul/Oct EOM3 days), whereas non-EOM3 Pre-TRA days earned zero or negative.
2. In **2019–2022**, the underlying **EOM-1** bid remained alive and significant (`+0.78 bp` ZB, *t* = +2.10; `+1.10 bp` ZN, *t* = +2.35; `+0.78 bp` ZN `08:20→16:00`, *t* = +2.07), while the **REF-1 increment vanished completely** (`−0.74 bp` ZB H1, `−1.10 bp` ZN settle-settle, `+0.01 bp` ZN `08:20→16:00`) and non-EOM3 Pre-TRA days lost sharply (`−1.81` to `−2.59` bp).

---

## (e) Data Problems and Hygiene Audit

Every finding below was verified directly from `ustalpha.studies.ref1` and `configs/`:

1. **Zero holdout leakage and clean bar integrity:** All 6 roots span `2010-06-08..2022-12-30` (TN from `2016-01-12` after dropping **12,043** legacy pre-Ultra-10Y rows declared in `quality.csv`); zero duplicate `(ts, instrument_id)` rows, zero unsorted groups, zero bad OHLC bars, and zero NaNs across 21.1 million retained bars.
2. **Phantom Sunday session:** `sessions.parquet` contains 1 Sunday session (`2018-08-05`); excluded automatically by the `last_bar_ny >= 14:59` own-date regular-trading-day filter (`3,145` regular sessions out of `3,238` raw).
3. **Hurricane Sandy (`2012-10-29`, 2012Q4 TRA):** CME closed early at 12:00 ET (last bar `2012-10-29 11:59:00`). Two concrete effects:
   - On `to_tra_1500` cells, the exit bar is 181 minutes before `15:00` (all other 49 events have `gap_out_min <= 1.0` min). Excluding `2012-10-29` shifts development `to_tra_1500` only mildly (ZN `+3.65 → +3.45 bp`, ZB `+2.56 → +2.33 bp`, UB `+2.44 → +2.23 bp`).
   - Because `2012-10-29` was not a regular trading day ex-post, Friday `2012-10-26` (H1 ZB `+6.44 bp`) flips from non-EOM3 ex-ante (`eom3_causal = False`) to EOM3 ex-post (`eom3 = True`, rank 3).
4. **First notice day on Memorial Day (`2021-05-31`):** Using weekday-only `BMonthEnd` places June-2021 FND on Memorial Day `2021-05-31` instead of Friday `2021-05-28`, dropping `2021-05-28` across all five roots in the 2×2 EOM table and 1 calendar-Monday placebo. Skipping US federal holidays (`USFederalHolidayCalendar`) recovers `2021-05-28` cleanly; 1–3 remaining roll-month non-TRA EOM3 days (`FND − 1`, e.g., `2022-08-30`) are absent from the front+second extract because the roll finished early. Zero TRA events or regular placebo Mondays are affected.
5. **Degraded dates & `2014-10-03` vendor gap:** `dataset_condition.parquet` flags 36 degraded dates, and `quality.csv` flags `2014-10-03` (0 records); **zero** overlap any of the 50 TRA `[D−1, D, TRA]` windows or any regular placebo Monday.
6. **Sparse pre-open bars at `07:30`:** On `ny_0730_1500`, `ZT` has 4 events with entry-bar gaps of 3–8 minutes, `ZF`/`UB` have 1 event each (`2018-07-30`, 3 min), and `TN` has 1 (`2016-02-01`, 4 min); `ZN` and `ZB` have `gap <= 2.0` min on all 50 events.
7. **Auction calendar reopening nuance:** `2019-11-05`'s 3-Year refunding note was a reopening of an older 10-Year CUSIP; identifying the three quarterly refunding auctions by mid-month (`15th–18th`) Feb/May/Aug/Nov issue date handles it cleanly (`count == 3` in every quarter 2009–2022).
8. **Debt-ceiling data gap:** No causal daily debt-subject-to-limit series is present in the repo (`2011-08-01` is the only date explicitly noted in `treasury_refunding.csv`).

---

## (f) EXPLORATORY Search: How Far Can REF-1 Be Pushed?

**Clearly labelled EXPLORATORY (selected strictly on development, strictly at USD 3k DV01 per order).** We evaluated a structured **240-variant** fixed-3k grid:
- **8 books:** `ZT`, `ZF`, `ZN`, `ZB`, `UB`, `basket_belly` (`ZF+ZN`), `basket_long` (`ZB+UB`), `basket_core4` (`ZF+ZN+ZB+UB`);
- **6 clocks:** `dm1_1500→d_1500`, `d_0730→d_1500`, `d_0820→d_1500`, `d_0820→d_1600`, `dm1_1500→d_1600`, `d_1500→tra_1500`;
- **5 strictly causal filters:** `all`, `eom3_causal`, `ex_first_day` (dropping events where $D$ is day 1–3 of Feb/May/Aug/Nov), `fomc_earlier5` (scheduled FOMC in prior 5 trading days), `prev_ref_not_cut` (prior quarter's 3y+10y+30y refunding package change $\ge 0$).

For full multiple-testing transparency, **`n_variants_evaluated = 536`** counts every trial ever touched: 30 pre-registered family cells + 240 fixed-3k exploratory cells + 240 prior inverse-vol sizing variants (moved to `desk_view_private.json` under the binding decision-size rule) + 26 standalone development probes (curve spreads, extra clocks, conditioner diagnostics).

### Exploratory Best Picks (Chosen by Max Development *t* with `dev_n >= 20`, USD 3k DV01)

| Exploratory Pick (all fixed USD 3k DV01) | Dev *n* | Dev Net (bp / USD) | Dev *t* | Dev SR | DSR (270 / 536) | Val *n* | Val Net (bp / USD) | Val *t* | Val SR | Val Ex-Largest (*t*) | Val Stress (bp) | Val Open (bp) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Best overall:** `ZN \| d_0820→d_1600 \| eom3_causal` | **25** | **+3.313** (+$9,938) | **+4.70** | +1.61 | 0.788 / **0.710** | **12** | **+0.795** (+$2,386) | **+0.84** | +0.42 | +0.36 (+0.39) | +0.63 | +0.71 |
| **Best other filter:** `ZN \| d_0820→d_1600 \| ex_first_day` | 30 | +2.869 (+$8,608) | +4.52 | +1.55 | 0.638 / 0.524 | 15 | +0.290 (+$869) | +0.35 | +0.18 | −0.09 (−0.11) | +0.12 | +0.18 |
| **Best unfiltered:** `ZN \| d_0820→d_1600 \| all` | 34 | +2.552 (+$7,657) | +3.74 | +1.28 | 0.248 / 0.157 | 16 | +0.123 (+$370) | +0.16 | +0.08 | −0.24 (−0.32) | −0.05 | +0.04 |

- **Why the exploratory search cannot salvage REF-1 for the desk:**
  1. **Zero incremental alpha over EOM-1:** The best exploratory pick (`ZN | 08:20→16:00 | eom3_causal`) improves over H1 on both windows by dropping the noisy overnight leg (`dm1 15:00 → d 08:20`) and excluding non-EOM3 days. Yet in validation (`+0.80 bp`, *t* = +0.84, bootstrap 95% CI `[−1.02, +2.50]` bp, ex-`2022-01-31` `+0.36 bp`), **ordinary non-TRA EOM3 days earned `+0.78 bp` (*n* = 128, *t* = +2.07)** over the exact same `ZN 08:20→16:00` clock — a REF-1 increment of **+0.01 bp** (Welch *t* = +0.01, *p* = 0.99).
  2. **Overnight-into-Monday and TRA release windows fail:** `d_1500 → tra_1500` earns negative returns across every single contract in validation (`−0.55` to `−1.31` bp across `ZT, ZF, ZN, ZB, UB`).
  3. **Prior refunding size change (`prev_ref_not_cut`) and FOMC sequence do not fix validation:** In validation, `prev_ref_chg > 0` (the 2020–2021 pandemic issuance expansion) averaged `−1.01 bp` (*n* = 6) on H1 ZB, while `prev_ref_chg < 0` (2022 cuts) averaged `−0.91 bp` (*n* = 4); `fomc_earlier5` is weakly positive on H1 (`+0.77 bp`, *n* = 8, *t* = +0.86) but too noisy and too rare (~2 events/year).
  4. **Structural desk ceiling:** Even at the unpenalised development peak (`+3.31 bp` × 2.94 trades/year = ~$29k/year at USD 3k DV01, ~USD 115/trading day, Sharpe 1.61 in-sample / 0.42 validation, DSR 0.71 after 536 trials), a 3–4 event/year macro calendar drift is orders of magnitude below the desk's USD 3k/day and Sharpe 2–3 target. Its only real component in 2019–2022 is already captured at 12× the frequency by **EOM-1**.

---

## (g) Plain-Language Summary

Four times a year, on a Monday afternoon around the turn of the month, the US Treasury announces how much debt it expects to borrow in the coming quarters; a recent academic paper reported that long-term Treasury bonds tend to rally on the trading day before that announcement (usually a Friday). We tested that trade directly in 30-year Treasury futures (`ZB`) at the desk's real execution cost. From 2010 to 2018 the pattern looked strong — bonds rallied on 27 of 34 pre-announcement days, earning about +2.2 yield basis points (+$6,500 per event at $3k DV01), easily beating other Mondays in the same months. From 2019 to 2022, however, the strategy lost money (−0.4 bp per event), triggering our pre-registered rejection rule. Closer inspection reveals why: three-quarters of these pre-announcement days fall inside the last three trading days of the month, when bond index funds routinely buy Treasuries (our existing EOM-1 signal). On the quarter of pre-announcement days that did *not* fall at month-end, the trade lost money in both 2010–2018 and 2019–2022. And in 2019–2022, even our best exploratory tweak — buying 10-year futures during New York hours only on month-end pre-announcement days — earned the exact same +0.8 bp as any ordinary month-end day. There is no separate pre-refunding edge left beyond ordinary month-end buying, so we reject REF-1 and leave the 2023–2026 holdout untouched.
