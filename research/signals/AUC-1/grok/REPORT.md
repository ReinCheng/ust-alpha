# AUC-1 · Grok study, round 2

**Decision: `watch`.** The pre-registered two-leg trade still fails as a stand-alone book. Development gross is positive with a Newey-West t above 2, and the placebo kill does not fire, so the pre-registered rule leaves the effect as a supply-timing observation. Validation net is negative. AUC-1b, the one follow-up design below, does not clear the holdout gate (development net t at least 2.5, and validation net positive). The holdout stays unused.

Full precision is in `results.json`. Figures: `path_auction_vs_control.png`, `cumulative_net_pnl.png`, `auc1b_development_t.png`, `auc1b_cumulative_net_pnl.png`. Recompute with `study.py`. This note does not update `research/trials.csv`: the brief allows writes only under `research/signals/AUC-1/grok/`.

Evidence the design rests on: Fleming, Liu and Nguyen, "Intraday Price Pressure and Order Flow Around U.S. Treasury Auctions", FRBNY Staff Report 1188 (March 2026, revised October 2026), [doi:10.59576/sr.1188](https://doi.org/10.59576/sr.1188). Cash on-the-run yield pressure in that paper, as quoted by the pre-registration, is 0.68–1.19 bp over the six hours in 1991–2024 and 0.33–0.91 bp in 2015–2024. The futures prior written in the pre-registration is a smaller gross effect, about 0.2–0.6 bp, and a net close to zero.

## Round 2

Changes from the round-1 study, in the order of the review:

1. **Small-value test.** The 2021-12-02 20-year reopening is out of every traded set. The filter is the date and the tenor. The offering on that row is USD 25,000,000; the amount is not an input, so the causal check can still poison result fields. The June 2019 USD 25 million 10-year test is already out because its close is 11:00. Validation falls from 318 auctions to 317. Development stays 386.
2. **FRNs.** The extract now has 129 floating-rate note auctions (2014-01-29 through 2024-07-24). Eighteen sessions have an FRN and no other note or bond auction. Those days, and every other FRN day, are blocked as controls. FRNs are not traded.
3. **Control days.** Same weekday, seven days before and seven days after. If that day is blocked, the before control moves only earlier and the after control moves only later, and both stay inside the auction's own window. There is no 21-day cap. A day is blocked when it has any note or bond auction (nominal, TIPS or FRN), an FOMC statement, an early close, a degraded session, or a quality exclusion. The placebo statistic is the per-auction mean of the controls that priced, with the Newey-West t taken over auctions in time order. The paired difference uses the same series. Every development auction and every validation auction has at least one priced control (four development auctions and two validation auctions have only one).
4. **Family.** 224 distinct grid cells. A pre-only cell is stored once, because the post-leg start does not enter it. Plus 4 conditioners. Holm uses N = 228. `n_variants_evaluated` is 228. The 50 AUC-1b variants are a separate search and are not in this Holm family.
5. **Deflated Sharpe.** Bailey and López de Prado (2014). The expected-maximum Sharpe uses the cross-sectional variance of the 228 per-event Sharpes. The selected trial's skew and Pearson kurtosis stay in the standard-error term. N = 228.
6. **Kill 4.** Entry moves from 13:05 to 13:15. Exit stays at 16:05 (`post_x_5_180`). Development removes 53% of post-leg gross, so the flag does not fire. The round-1 code already kept this exit; the output now names the clock.
7. **Conditioner history.** Every earlier nominal auction of the same tenor is in the trail, including 65 primary-tenor auctions before 2010-06-07. Trails skip missing values. The H-C1 median is the expanding median of the trailing dealer-share mean, computed inside the tenor. TIPS and FRNs are not mixed into that history.
8. **FOMC minutes.** The primary set still includes them, because that is the pre-registered set the kills use. Every headline block also reports the same statistic with minutes days removed (`ex_minutes` in `results.json`, and the tables below).

The development primary numbers match round 1. Validation moves by the one excluded auction, by a few hundredths of a basis point. The verdict does not change.

## AUC-1b

**Holdout gate: fail.** Development net Newey-West t is 2.03, below 2.5. Validation net is −0.075 bp. AUC-1 stays `watch`.

Validation of this rule was computed on 2019-01-01..2024-07-31. Round 1 had already opened that sample. A positive validation number would not have been fresh evidence. The negative number is a veto.

### Specification

| Item | Rule |
|---|---|
| Events | Nominal fixed-coupon auctions with a 13:00 New York close, same screens as AUC-1 |
| Extra exclusions | FOMC minutes days; the 2021-12-02 small-value test; no 7-year auctions |
| Sleeve | `D_10y_ub_30y_ub`: 10-year auctions on UB, and 30-year auctions on UB |
| Leg | Post only. Long one DV01. No pre-leg |
| Clocks | Entry: first trade at or after 13:05. Exit: last trade before 14:05 (close + 65 minutes) |
| Sizing | One DV01 unit per auction. No volatility target. No result field |
| Costs | One tick of UB on that date plus USD 2.50, at that auction's 13:05 price, divided by duration 18.5 |
| Windows | Development and validation reported separately, never pooled |

Seven-year auctions are out because there is no 7-year future; ZN is a different duration. Minutes days are out because the 14:00 release sits inside a long post-leg. UB is the contract in the sleeve because one tick is about 0.12 yield bp there, against about 0.45 bp on ZN. The position is the post-result hour only, so the book pays one round trip.

The sleeve is the winner of a fixed 50-variant search. It was not chosen by sorting on validation.

### Search

Five sleeves, three legs, two widths, and two post starts. A pre-only cell ignores the post start and is stored once.

- A: 5y ZF, 10y ZN, 20y ZB, 30y UB (primary map without the 7-year)
- B: same, with 10y on TN from 2016-01-12 and on ZN before that
- C: 30y UB only
- D: 10y UB and 30y UB
- E: 10y on the closest contract (TN, else ZN) and 30y UB

Legs are pre, post, and both. Widths are 60 and 180 minutes. Post starts are close+2 and close+5. That is 5 × (2 + 4 + 4) = 50. All 50 are rows of `round2_proposal.variants_searched`, with development and validation numbers on every row. Twenty of the 50 pass the eligibility filter.

Eligibility uses development only: n ≥ 40, a finite net t, and a 2015-01-01..2018-12-31 slice with n ≥ 20 and mean net above zero. The winner maximises the full-development net Newey-West t. Ties would break toward more auctions, an earlier sleeve, a longer window, and an earlier post start. No tie arose. Validation is not an input to the rank.

| Rank | Variant | Eligible | Dev n | Dev net bp | Dev t | Val net bp |
|---|---|---|---:|---:|---:|---:|
| 1 (selected) | D, post, 60 min, +5 | yes | 184 | 0.209 | 2.03 | −0.075 |
| 2 | D, both, 180 min, +5 | yes | — | 0.419 | 1.88 | +0.201 |
| 3 | D, post, 180 min, +5 | yes | — | 0.230 | 1.69 | −0.058 |
| 4 | D, both, 180 min, +2 | yes | — | 0.369 | 1.59 | +0.242 |
| 5 | D, both, 60 min, +5 | yes | — | 0.198 | 1.50 | −0.135 |
| 6 | C, pre, 180 min | yes | — | 0.321 | 1.43 | +0.273 |

The full development and validation fields for every variant, including n, are in `results.json`. Several variants that lost on development t have a positive validation net. They are not the proposal. The 30-year pre-leg on UB (row 6) is the cell whose validation sign matches the pre-registered pre-leg, and its development t is 1.43.

Deflated Sharpe of the selected cell inside this search of 50: per-event Sharpe 0.140, cross-sectional variance of the 50 Sharpes 0.00453, null Sharpe 0.153, skew −0.20, Pearson kurtosis 4.88, probability 0.43. The development Sharpe does not clear the 50-trial hurdle.

### Development and validation

Validation was already seen in round 1. These numbers are the same sample, applied to a rule that was fit on development.

| | Development | 2015–2018 slice | Validation |
|---|---:|---:|---:|
| Auctions | 184 | 90 | 123 |
| Mean gross bp | 0.328 | 0.137 | 0.037 |
| Gross NW t | 3.17 | 1.19 | 0.26 |
| Mean net bp | 0.209 | 0.026 | −0.075 |
| Net NW t | 2.03 | 0.22 | −0.52 |
| Mean cost bp | 0.119 | 0.112 | 0.112 |
| Hit rate | 0.576 | — | 0.480 |
| Median net bp | 0.287 | — | −0.008 |

No development day has two of these auctions, so a day-clustered t would not merge two trades. The 2015–2018 net is +0.026 bp. That passes a sign filter and does not clear a tick.

By tenor, development gross is 0.416 bp on the 10-year (n = 85, t 2.93, net 0.297, t 2.10) and 0.253 bp on the 30-year (n = 99, t 1.76, net 0.134, t 0.93). Validation gross is 0.155 bp on the 10-year (n = 59, net +0.044, t 0.24) and −0.072 bp on the 30-year (n = 64, net −0.185, t −0.73). The development t is the 10-year auction traded on the ultra bond. The 30-year post hour does not carry it, and the 30-year validation hour is a loss.

Placebo, same control rule as AUC-1. Development control gross is −0.144 bp (t −1.29). The auction-minus-control difference is +0.472 bp (t 3.17). Validation control gross is −0.042 bp (t −0.19) and the difference is +0.079 bp (t 0.31). Development does not look like a same-clock pattern on ordinary days. Validation has little auction-day gross left to compare.

### Why this should, or should not, clear costs after 2024

It should not be expected to. The economic case for looking here is real and narrow. UB converts one tick into about 0.12 yield bp, so a rebound that is too small for ZN can still pay one round trip on UB. The 10-year auction's gross spillover onto UB was the largest development net in the round-1 robustness table. Cutting the hold from three hours to one hour keeps the part of the path nearest the result and drops one of the two round trips. Dropping minutes days removes a 14:00 release that is not the auction. That case is why sleeve D, post only, 60 minutes, is in the search.

The evidence against survival is the part that binds. Inside development, the 2015–2018 net is 0.026 bp, about a quarter of the cost, with t 0.22. The full-sample development t of 2.03 is below the 2.5 gate, and the deflated Sharpe of the 50-variant search is 0.43. Validation gross is 0.037 bp against a cost of 0.112 bp, so the rebound does not pay a tick in 2019–2024. Staff Report 1188 already reports a smaller cash effect after 2014. A book that needs the 2010–2014 rebound, or the 10-year-on-UB cell, to clear a tick has nothing left once that cell fades. The holdout is the only sample that could overturn this, and the gate says not to open it.

### Kill list

| Id | Rule | Now |
|---|---|---|
| B1 | Development net NW t < 2.5 → do not open the holdout | fail (t = 2.03) |
| B2 | Validation mean net ≤ 0 → do not open the holdout. A pass would not be clean evidence | fail (net = −0.075 bp) |
| B3 | 2015–2018 mean net ≤ 0 → do not expect the edge after 2024 | pass (+0.026 bp, t 0.22) |
| B4 | Holdout mean net ≤ 0 → reject | not run |
| B5 | Holdout mean gross ≤ 0 → reject | not run |
| B6 | Holdout control gross ≥ half of auction gross and control t ≥ 2 → reject | not run |
| B7 | Fewer than 30 holdout auctions → do not promote | not run |
| B8 | Dropping any one holdout calendar year flips the sign of mean net → reject | not run |
| B9 | Holdout gross on the traded leg does not exceed that leg's cost → reject | not run |

## (a) What was done

The script reads the study extract through `ustalpha.studies.auc1`. It keeps nominal fixed-coupon note and bond auctions, maps tenor to the front future (5y ZF, 7y ZN, 10y ZN, 20y ZB, 30y UB), and drops anything the pre-registration drops, plus the 2021-12-02 test.

Screens, in code order:

1. Kind is nominal. TIPS and FRNs are out of the trade and in the control block.
2. Auction date is inside 2010-06-07 .. 2024-07-31. Anything from 2024-08-01 on is absent from the extract and is not requested.
3. The 2021-12-02 20-year is out.
4. Competitive close is 13:00 America/New_York. A 13:00 auction on a day that also has an 11:30 auction stays in. The 11:30 auction is the one removed.
5. The New York date is not an FOMC statement or unscheduled statement. Minutes days stay in the primary set and are removed in the ex-minutes tables and in AUC-1b.
6. The session is not an early close: the last front-contract ZN 1-minute bar has New York hour below 14.
7. The session is not a Databento `degraded` day.
8. The session is not a `quality.csv` row with action `exclude`.
9. Tenor is in {5, 7, 10, 20, 30}. 2y and 3y are secondary only.
10. All four primary prices print, on one front contract, with the tick that is in force that day.

Prices use 1-second trade bars of the front contract. Entry is the open of the first bar with `ts >= t`. Exit is the close of the last bar with `ts < t`. For a 13:00 close that is 10:00, 12:59, 13:05 and 16:05. Pre-leg price return is `1e4 * (B − A) / A`. Post-leg price return is `1e4 * (D − C) / C`. The position is short one DV01 unit on the pre-leg and long one DV01 unit on the post-leg. Gross yield-equivalent bp is `(−r_pre + r_post) / duration`, with durations ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5. Face value is $200,000 on ZT and $100,000 otherwise.

Each leg costs one tick of that contract on that date plus $2.50, converted at that leg's own entry price, then divided by duration. The 1.5-tick stress scales the tick only. Net is gross minus the two leg costs. Development is 2010-06-07 .. 2018-12-31 (386 auctions). Validation is 2019-01-01 .. 2024-07-31 (317 auctions). The two windows are never pooled.

Newey-West t uses lag `floor(4 * (T/100) ** (2/9))`, Bartlett weights, and divisor T. Annualised Sharpe is mean/sd times the square root of auctions per year. Hit rate is the share of auctions with net bp above zero.

The secondary family is development only and has 224 distinct cells, as in the Round 2 list. Holm covers those 224 p-values plus the four conditioners. A cell with fewer than 10 auctions gets p = 1. TN is used only from 2016-01-12. Conditioner cuts use only earlier same-tenor nominal auctions, with the 2009 rows included. A tie at the cut goes to the low group.

Self-check, both parts passed:

- Three auctions were re-read from the full session (12 fills). Multiplying every bar outside the entry rule by 1.37 leaves the entry unchanged. Stored prices match the fresh read.
- Rebuilding the primary set after setting every auction result field to −12345 leaves the eligible set, both legs, gross, net and both entry prices unchanged (703 auctions). The small-value exclusion does not read the offering amount, so the poison does not let that auction back in.
- Every matched control is inside the auction's window, at least seven days on the correct side, and off the auction, statement, early-close, degraded and quality-excluded calendars.

### Deviations

- The path figure averages unique control sessions. The placebo t-statistic averages controls inside each auction first, then averages auctions. Both are reported. The kill uses the per-auction series.
- p-values are normal, not Student-t. The 1.5-tick stress does not scale the $2.50 fee.
- The path figure is 1-minute bars. P&L is 1-second bars. The path at close−1 minute is the check that the two clocks agree.
- Conditioner per-event Sharpes, used only in the deflated Sharpe, are the high group's net: two-leg net for H-C1 and H-C4, post-leg net for H-C2 and H-C3. The hypothesis p-value stays on the pre-registered target.
- The holdout is not run.

## (b) Primary result and kill criteria

Headline means are per eligible auction, in yield-equivalent bp. The ex-minutes rows use the same auctions with FOMC minutes days removed.

| | Development | Dev, ex minutes | Validation | Val, ex minutes |
|---|---:|---:|---:|---:|
| Auctions | 386 | 364 | 317 | 294 |
| Mean net bp | 0.051 | −0.060 | −0.094 | −0.121 |
| Median net bp | −0.060 | −0.085 | −0.251 | −0.255 |
| NW t of net | 0.35 | −0.40 | −0.51 | −0.65 |
| Hit rate | 0.487 | 0.478 | 0.461 | 0.456 |
| Annualised Sharpe | 0.12 | −0.14 | −0.23 | −0.29 |
| Mean gross bp | 0.441 | 0.329 | 0.299 | 0.271 |
| NW t of gross | 3.02 | 2.18 | 1.62 | 1.46 |
| Pre-leg bp (t) | 0.170 (1.56) | 0.125 (1.09) | 0.276 (1.81) | 0.266 (1.71) |
| Post-leg bp (t) | 0.272 (2.71) | 0.204 (2.01) | 0.023 (0.17) | 0.006 (0.04) |
| Mean cost bp | 0.391 | 0.388 | 0.393 | 0.393 |

Development gross and net match round 1. Validation net is −0.094 bp after dropping the test auction, against −0.085 bp in round 1. Mean gross dollars per contract are 63.35 in development and 43.45 in validation. Mean net dollars are 22.57 and −1.23. The dollar mean is an unweighted average of one-contract P&L, so the 30-year dominates it. Costs move with the price level. They are not one reference price applied to every year.

| Kill | Verdict | Evidence |
|---|---|---|
| 1 Development net | reject | Mean net 0.051 bp. NW t 0.35 is below 2. |
| 2 Validation net | reject | Mean net −0.094 bp on 317 auctions. |
| 3 Placebo | pass | Control gross is negative in development (−0.338 bp, t −3.49) and about zero in validation (−0.014 bp, t −0.08). Neither window has control gross at least half of auction gross with control t ≥ 2. |
| 4 Execution decay | pass (development) | Entry at 13:15, exit still 16:05, removes 53% of development post-leg gross (0.272 to 0.129). The flag is above 75%. |
| 5 Holdout | not_run | K1–K3 do not all pass. The extract has no row from 2024-08-01 on. |

Kill 4 in validation is a flag and is not the kill-row verdict. Post-leg gross at 13:05 is 0.023 bp and at 13:15 is −0.068 bp. The base is indistinguishable from zero, so the removed fraction (3.88) is not a decay estimate.

The mechanical status is `watch`: kill 1 fails, development gross is 0.441 bp with t 3.02, and kill 3 does not fire. The median development auction loses money. Removing the 22 development minutes days makes the net −0.060 bp. The gross t on the remaining 364 auctions is still 2.18.

## (c) Existence versus SR 1188

Development gross of 0.44 bp sits inside the 0.2–0.6 bp futures prior and below the cash full-sample range of 0.68–1.19 bp. It splits into a pre-leg concession of 0.17 bp (t 1.56) and a post-leg rebound of 0.27 bp (t 2.71). The path, in yield-equivalent bp from the 10:00 open, is +0.164 at close−1 minute and −0.065 at close+180 on 386 auctions. The close−1 point matches the 1-second pre-leg (0.170) to about 0.006 bp. The ex-minutes path is +0.119 at close−1 and −0.045 at close+180 (364 auctions). The shape remains after the minutes days are removed. It is smaller.

Validation gross is 0.30 bp with t 1.62. The pre-leg is 0.28 bp (t 1.81). The post-leg is 0.02 bp (t 0.17). The path is +0.276 at close−1, identical to the 1-second pre-leg, and +0.126 at close+180. Yields are still above the 10:00 open at 16:00. The cash 2015–2024 range is 0.33–0.91 bp. The validation futures gross sits under that range, and the rebound SR 1188 reports in cash is the part that is missing in futures after 2018. These futures numbers are smaller than the cash ranges, which is what a cheapest-to-deliver contract would produce. This study does not recompute CTD durations, so that comparison is qualitative.

| Tenor | Root | Window | n | Gross bp (t) | Pre | Post | Net bp (t) | Cost | Ex-min n | Ex-min net |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 5 | ZF | dev | 90 | 0.59 (1.85) | 0.29 | 0.30 | 0.16 (0.52) | 0.42 | 84 | 0.02 |
| 7 | ZN | dev | 96 | 0.02 (0.12) | −0.14 | 0.16 | −0.44 (−2.68) | 0.46 | 96 | −0.44 |
| 10 | ZN | dev | 99 | 0.57 (1.67) | 0.06 | 0.51 | 0.12 (0.34) | 0.46 | 85 | −0.15 |
| 30 | UB | dev | 101 | 0.58 (2.30) | 0.47 | 0.11 | 0.35 (1.36) | 0.24 | 99 | 0.32 |
| 5 | ZF | val | 63 | 0.84 (2.10) | 1.14 | −0.30 | 0.40 (1.02) | 0.44 | 60 | 0.41 |
| 7 | ZN | val | 69 | −0.16 (−0.49) | −0.14 | −0.02 | −0.63 (−1.92) | 0.47 | 69 | −0.63 |
| 10 | ZN | val | 68 | 0.30 (0.68) | 0.15 | 0.15 | −0.17 (−0.40) | 0.47 | 59 | −0.36 |
| 20 | ZB | val | 51 | 0.21 (0.77) | −0.21 | 0.42 | −0.15 (−0.55) | 0.36 | 42 | −0.15 |
| 30 | UB | val | 66 | 0.34 (0.51) | 0.39 | −0.05 | 0.11 (0.17) | 0.22 | 64 | — |

There is no 20-year auction before 2020-05. The validation 20-year count is 51 after the test auction leaves; round 1 had 52. The 7-year gross is about zero in development, and its development net is the tenor whose loss clears t = 2. The ex-minutes 10-year development net turns negative: the minutes days were carrying that tenor. UB stays positive in both windows. Neither UB t clears 2, and the validation UB post-leg is slightly negative. The validation 30-year ex-minutes net is in `results.json` (`ex_minutes.by_tenor`). Realised round-trip costs match the prior (ZF about 0.42–0.44, ZN about 0.46, ZB about 0.36, UB about 0.22–0.24).

## (d) Placebo, robustness, conditioners, multiple testing

**Placebo.** Per-auction mean of available controls, Newey-West over auctions in time order.

| | Dev control | Dev difference | Val control | Val difference |
|---|---:|---:|---:|---:|
| n | 386 | 386 | 317 | 317 |
| With two controls | 382 | — | 315 | — |
| Mean gross bp | −0.338 | +0.780 | −0.014 | +0.313 |
| Gross NW t | −3.49 | 4.83 | −0.08 | 1.33 |
| Mean net bp | −0.729 | +0.779 | −0.407 | +0.313 |
| Net NW t | −7.51 | 4.83 | −2.49 | 1.33 |

The net difference is close to the gross difference because auction and control costs are almost the same. Development control gross is negative, so it is not a same-clock copy of a positive auction effect. Replacements: development 113 before and 101 after; validation 152 before and 139 after. Missing controls: development 2 before and 2 after; validation 0 before and 2 after. Median distance from the auction to the control is 7 days on both sides, maximum 12. The path figure's control line uses unique sessions (701 in development, 598 in validation) and is labelled as such. At close−1 the development control path is −0.126 bp, against +0.164 on auction days.

Ex-minutes placebo is in `results.json`. The headline ex-minutes auction gross is in the table in (b).

**Robustness** (reported, not in the Holm family).

- 1.5-tick costs. Development net −0.115 (t −0.78), cost 0.556. Validation net −0.262 (t −1.42), cost 0.561.
- Drop FOMC minutes days. Same numbers as the ex-minutes headline. Development gross t still clears 2. The net does not.
- Minutes days only. Development n = 22, gross 2.301 (t 2.60), net 1.873 (t 2.12). Validation n = 23, gross 0.653 (t 1.02), net 0.258 (t 0.41). The 14:00 release sits inside the post-leg.
- Last ZN business day of the month. Zero primary auctions fall on that day. The rows match the full sample.
- New issue versus reopening. Development new issues n = 243, gross 0.303 (t 1.68), net −0.110 (t −0.61). Development reopenings n = 143, gross 0.676 (t 2.97), net 0.323 (t 1.42). Validation reopenings: n = 128, gross 0.223 (t 0.81), net −0.131 (t −0.48). Validation new issues n = 189, gross 0.351 (t 1.73), post-leg −0.054, net −0.069.
- 2010–2014 versus 2015–2018. 2010–2014 n = 196, gross 0.660 (t 2.78), net 0.270 (t 1.14). 2015–2018 n = 190, gross 0.215 (t 1.29), net −0.176 (t −1.05). By year, development gross is large in 2010 (1.50, n = 27) and 2014 (0.89, n = 39) and negative in 2015 (−0.26, net −0.65, t −2.18, n = 47). Validation gross is 0.93 in 2019 and 0.69 in 2021, and negative in 2020 and 2024. No single year has a net t above 2.
- Cross-curve spillover of 10-year auctions. Development UB n = 99, gross 0.885 (t 2.86), net 0.648 (t 2.11). Validation UB n = 68, gross 0.605 (t 1.57), net 0.382 (t 1.00). This cell is outside the pre-registered family. AUC-1b's sleeve D is the short-horizon, ex-minutes version of trading that spillover together with the 30-year, and it does not clear the gate.

**Conditioners**, development only, inside the Holm family. High means the feature is strictly above the causal cut. The 2009 warm-up makes H-C1, H-C3 and H-C4 defined on all 386 development auctions. Round 1 left the early auctions undefined.

| Id | n (high / low) | Target | High − low (t) | p | Holm p |
|---|---:|---|---:|---:|---:|
| H-C1 dealer share, trailing 6 vs within-tenor expanding median | 386 (69 / 317) | gross | +0.58 (1.67) | 0.09 | 1 |
| H-C2 concession above previous-12 median | 340 (170 / 170) | post | −0.06 (−0.28) | 0.78 | 1 |
| H-C3 this dealer share above previous-6 median | 386 (176 / 210) | post | +0.41 (1.93) | 0.05 | 1 |
| H-C4 offering above previous-6 mean | 386 (117 / 269) | gross | −0.31 (−1.10) | 0.27 | 1 |

H-C1 and H-C3 have the predicted sign. Neither clears the family. H-C1 is still lopsided: dealer share trends down, so 69 auctions sit above an expanding median and 317 sit below. High-group gross is 0.92 bp and low-group gross is 0.34 bp. H-C2 does not predict a larger rebound. Inside the high-concession group, new issues (n = 107) have post-leg 0.09 bp and reopenings (n = 63) have post-leg 0.47 bp. H-C4 has the opposite sign from the hypothesis.

**Multiple testing.** `n_variants_evaluated` is 228. Holm rejects 45 of the 224 grid cells at 5%, and 0 of the 4 conditioners. All 45 have negative net. Forty are 2-year or 3-year ZT. Five are short pre or both-leg cells on the 7-year or the 10-year (30- or 60-minute windows, net about −0.26 to −0.53 bp, raw t about −3.8 to −4.8). Those are the cost the pre-registration predicted on a short window when the gross is small. No positive-net cell has a Holm p below 5%.

The highest per-event Sharpe in the 228 is the H-C1 high-side two-leg net: n = 69, per-event Sharpe 0.172. Deflated Sharpe, N = 228, cross-sectional variance 0.070, skew 0.30, Pearson kurtosis 3.17: null Sharpe 0.74, probability 8.8×10⁻⁷. The best grid cell is the 30-year UB pre-leg at 180 minutes: n = 101, net 0.352 bp, per-event Sharpe 0.170, NW t 1.55, Holm p 1. The variance is wide because the family contains the ZT loss cells, so the expected maximum Sharpe under that dispersion is far above either of these two. The best cell does not beat the multiple-testing null.

## (e) Data problems, with evidence

- **FRNs.** 129 rows, kind `frn`, all 2-year, from 2014-01-29. Eighteen dates have an FRN and nothing else. Control construction blocks all of them. None enter the primary set (`not_nominal`).
- **Small-value tests.** 2021-12-02 is the 20-year reopening of USD 25,000,000 at 13:00, and it is excluded by date and tenor. 2019-06-21 is the 10-year test of the same size at 11:00, and the close-time rule already removes it. No other nominal offering in the file is under USD 1 billion.
- **MDP2 era.** Of 703 primary auctions, 238 fall before 2015-11-20. Inside development those 238 have gross 0.498 (t 2.40) and net 0.109 (t 0.53). The later 148 development auctions have gross 0.349 (t 1.86) and net −0.044 (t −0.23). The gross effect is stronger in the early sample and is still positive after the feed change.
- **ZT tick.** ZT front tick is 1/128 through 2018-11-30 and 1/256 from 2018-12-03. ZT is not in the primary set. Each secondary ZT row uses the tick recorded for that date.
- **Early close.** 108 sessions. The last-hour rule matches "no ZN trade after 14:00" in this extract. Four auction rows are tagged early close.
- **Degraded and quality.** 36 degraded dates. Quality action `exclude` covers 2014-10-03 inside the sample. No primary auction is dropped for a missing price, a missing tick, or a contract mismatch.
- **Fills.** Across 703 primary auctions, pre-leg entry delay has median 0s, p95 8s, max 63s. Post-leg entry median 0s, p95 7s, max 56s. Post-leg exit is more than 60s early on 17 auctions (max 165s). The rule uses the last trade before the deadline.
- **TN request.** The expanded control fetch asked for 311 TN dates and priced 310. The missing date is not a primary auction. Primary price failures are zero. AUC-1b's selected sleeve uses UB.
- **One auction per day.** After the filters, the maximum number of primary auctions on a New York date is 1.
- **1-minute versus 1-second.** The development gap at close−1 minute is about 0.006 bp. The validation gap is under 1e-4 bp (the path point equals the 1-second pre-leg at the printed precision).
- **Conditioner warm-up.** 65 nominal primary-tenor auctions dated before 2010-06-07 enter the share and offering trails. Their concessions are missing, because the price extract starts in June 2010, and the concession trail skips them.

Exclusion list, 779 auction rows. Reason counts, and a row can carry more than one: `secondary_tenor` 493, `not_nominal` 310, `close_not_1300` 181, `before_sample` 111, `fomc_statement` 41, `degraded` 9, `early_close` 4, `small_value_test` 1. The jumps from round 1 are the 129 new FRN rows, each of which can carry `not_nominal` and `secondary_tenor`, plus the one test auction.

## (f) What I would change, and why

The pre-registered rule should stay retired as a book. AUC-1b is the change I would actually pre-register, and it fails its own gate, so I would not trade it either.

The variant the development rule did not select, and that a later protocol might still want on economic grounds, is the 30-year pre-leg on UB: one round trip, the leg whose sign matched in both windows of the pre-registered study, development t 1.43. It lost a fair development-t contest to a 60-minute post-leg that then failed validation. I would not promote it from this search. If it is proposed again, it needs its own pre-registration and a sample that this round has not already used.

I would keep one-tick costs as the base case. The 1.5-tick stress makes both primary windows negative. I would keep the 10-year-on-UB spillover out of the primary family unless a new protocol names it before seeing the holdout. This round already spent a look at the short version of it.

Uncertainty that a reader should keep: durations are the fixed approximations from the pre-registration, not auction-day CTD durations. One tick plus $2.50 is an assumption, not a measured spread. Development and validation both sit inside the SR 1188 sample. The post-publication test is the holdout, which this extract does not contain, and which the AUC-1b gate does not open. The early-sample gross is entangled with the MDP2 trade feed. The AUC-1b validation numbers are on a sample round 1 already opened.

## (g) Plain language

The study takes every 1-second trade in the front Treasury future that matches the auctioned tenor, from 10:00 to just before 1:00 p.m. New York and from 1:05 p.m. to just before 4:05 p.m., on nominal 5-, 7-, 10-, 20- and 30-year auctions with a 1:00 p.m. close. It sells that future into the auction and buys it back afterward, once each, and charges one tick plus $2.50 per contract on each round trip at that day's price. In 2010–2018 the future tends to cheapen into the auction and richen afterward, about 0.44 yield basis points before costs and about 0.05 after costs of about 0.39, and the after-cost average is well inside sampling noise (t 0.35) with a negative median. In 2019–2024, after setting aside one USD 25 million test auction, the cheapening into the auction is still about 0.28 yield basis points and the richening afterward is about 0.02, so the round trip loses about 0.09 after costs. Ordinary days do not show the development pattern. A follow-up that buys only the ultra bond for an hour after 10-year and 30-year auctions makes about 0.21 bp after costs in 2010–2018 (t 2.03) and loses about 0.07 bp in 2019–2024. That is short of the bar for a holdout test. The result is a small auction-day move in futures, smaller than the cash move in the New York Fed study, too small to pay for two round trips, and not rescued by trading the cheapest long contract for the hour after the result.
