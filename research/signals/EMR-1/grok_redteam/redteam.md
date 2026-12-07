# EMR-1 red team

Scope: the shared implementation of the registered rule on the windows the studies were allowed to read. Development is month-ends 2010-07 through 2018-12 (102 trades). Validation is 2019-01 through 2023-02 (50 trades). Both windows were seen by the search that found the rule (`research/signals/EMR-1/README.md`, section 2a). They are an identity check. This note does not re-estimate the effect, does not read the holdout, and does not apply a gate.

The ledger is Claude's `emr1_trades` at the registered clock, net of the round trip that function returns for ZF. Codex's ledger is compared and not averaged in. Aggregates are `results.json`, produced by `checks.py`. Means are yield bp per trade at the study duration 4.1. t is Newey-West, Bartlett, lag at least 2, autocovariance divided by T, series in date order (`checks.py` `nw_t`, the same estimator as `claude/study.py`).

Rebuilt baseline, which matches the two studies' published nets: development +1.699 (t 4.31, s.d. 4.69); validation +1.625 (t 1.64, s.d. 7.07). Gross is +1.738 (t 4.42) and +1.665 (t 1.68). The gap, about 0.040 bp, is two orders at the extract's desk cost.

## Findings

### 1. Development t 4.31 is the signed outright. The equity sign's own t is 1.46

Checked `benchmark_split` in `checks.py`: constant short ZF on the same sessions and contracts, minus the same round trip, and H1 minus that short. README section 3 says H1 minus the short equals twice the long-trade mean spread over all months, and that the benchmark is reported and is not a gate.

| window | H1 net | constant short | H1 minus short | longs | shorts |
|---|---|---|---|---|---|
| development | +1.699 (t 4.31), n 102 | +0.858 (t 1.73) | +0.840 (t 1.46) | +1.438 (t 1.68), n 29 | +1.802 (t 4.04), n 73 |
| validation | +1.625 (t 1.64), n 50 | −0.500 (t −0.59) | +2.125 (t 2.35) | +3.086 (t 2.42), n 17 | +0.873 (t 0.68), n 33 |

Move: the development mean that belongs to the equity sign is +0.84 bp, and its t is 1.46, against the headline +1.70 and 4.31. Seventy-three of 102 development months are shorts, so the short book carries the development t. In validation the constant short loses and the sign does the work (t 2.35), with the long leg positive and the short leg's t at 0.68. Both studies already print this split. Agreement on t 4.31 is agreement on the signed outright, which includes a month-turn short. The registered holdout gates stay on the signed net, its t, and the long-trade mean.

### 2. Five validation days are 94% of the validation net. Development is broad

Checked `concentration` in `checks.py`. Shares use the sum of net. The series with a day or a year removed stays in date order, so the Newey-West t is the t of that calendar.

Development. Best day +16.18 bp, 9.3% of the sum. Without it: +1.555 (t 3.78), from +1.699 (t 4.31). Best five days: 33.6% of the sum. Without them: +1.186 (t 2.90). Best year 2018: +37.22 bp, 21.5%. Without it: +1.511 (t 3.71). Leave-one-year-out t runs from 3.71 (drop 2018) to 4.54 (drop 2012).

Validation. Best day +18.65 bp, 23.0% of the sum. Without it: +1.278 (t 1.37), from +1.625 (t 1.64). Best five days: 94.3% of the sum. Without them: +0.103 (t 0.12). Best year 2022: +53.17 bp, 65.4%. Without it: +0.739 (t 0.91). Leave-one-year-out t is 1.37, 1.28, 1.56, 0.91, 2.45 for 2019, 2020, 2021, 2022, 2023. Dropping 2023, whose year sum is −21.02 bp, raises the t to 2.45.

The same concentration shows up in the quarter split (`quarter_split`). Development quarter-ends (n 34) are +0.691 (t 1.28); the other months (n 68) are +2.202 (t 4.33). Validation quarter-ends (n 16) are +4.359 (t 1.75); the other months (n 34) are +0.338 (t 0.28).

Move: development's mean and t survive one day, five days, and any one year. Validation's published mean does not survive its best five days (−1.52 bp on the mean, t from 1.64 to 0.12) or 2022 (−0.89 bp, t to 0.91). Validation has no gate. A holdout t should be read next to its own leave-one-out. This run did not compute one, and it did not read that window.

Regimes inside the same dates (`regime_table`): 2010–2015 +1.449 (t 2.80, n 66); 2016–2018 +2.157 (t 4.20, n 36); 2019–2021 +1.364 (t 1.84, n 36); 2022 through February 2023 +2.297 (t 0.89, n 14, s.d. 11.3). The last band's mean is high and its t is below 1.

### 3. The post-2021 result is the 16:00 clock both studies took from the registration

Checked `clock_block`. On the 26 months from 2021-01, H1 at 16:00 is +1.614 (t 1.07). The same months at 15:00 throughout (R0, Fable's clock) are −0.118 (t −0.08). Full validation at 15:00 is +0.725 (t 0.75), against H1 +1.625 (t 1.64). The 24 validation months through 2020-12, where the two clocks are the same, are +1.637 (t 1.70). Signs differ in one month from 2021 on. January 2021's ES lookback starts on 2020-12-31, which is December 2020's own E. The registered exception is the ES minute on that date, and the session dates match.

Move: the block the search found to be flat at 15:00 (−0.08 bp, the registration's figure) is +1.61 bp at the clock this registration added and neither study had tested before. That is a shared specification, not two independent clocks.

Where the session sits (`path_and_liquidity` legs; simple yield-bp legs, each divided by its own start price). Development: same-session after the mark +0.037 (t 0.27); last close on E to the 10:00 open on E+1 +1.244 (t 3.17); 10:00 to the exit mark +0.456 (t 1.18). Validation: −0.127 (t −0.52), +1.936 (t 3.18), −0.145 (t −0.24). The sum of the three legs matches gross within 0.033 bp in development and 0.046 bp in validation. The studies' own pre-10:00 plus post-10:00 split matches gross within 0.048 bp on all 152 months (`pre10_identity`). The mean in both windows is the overnight into 10:00. The window after the 10:00 ISM print is +0.46 bp in development and −0.14 bp in validation.

### 4. The position is an outright. Removing the 10-year move leaves most of the mean. Removing the same-sign ZN trade leaves little

Checked `level_exposure`. No study hedges. Size is a fixed USD 3k DV01 of the E+1 front. The 10-year yield change is minus ZN's unsigned long return over the same sessions, clocks, and E+1 front, at duration 6.3.

A long ZF loads −0.832 (t −21.8) on that yield change in development and −1.021 (t −23.8) in validation. The intercepts are −0.15 bp (t −1.18) and −0.24 bp (t −1.29). The fixed 4.1 and 6.3 put the two contracts in the same yield units: validation is one-for-one, development is 0.83.

Signed H1 gross on the same yield change, with an intercept:

| window | beta (t) | R² | mean yield change | net at a zero yield change | unconditional net |
|---|---|---|---|---|---|
| development | +0.242 (2.21) | 0.087 | +0.895 bp | +1.482 (t 3.74) | +1.699 (t 4.31) |
| validation | +0.054 (0.25) | 0.003 | −0.685 bp | +1.662 (t 1.72) | +1.625 (t 1.64) |

The "net at a zero yield change" is the intercept minus the round trip. For an OLS with an intercept, that equals the mean of gross minus beta times the yield change, then minus the cost. It is the P&L evaluated at a flat 10-year move.

A no-intercept beta fit on development only (+0.282) and applied unchanged: development residual net +1.446 (t 3.60); validation +1.819 (t 2.05). Validation yields fell, so this hedge adds to the validation mean.

The same-sign ZN trade is a different object. Development no-intercept beta of ZF gross on ZN gross is 0.836, applied unchanged. Residual net +0.146 (t 1.26) in development and +0.438 (t 1.15) in validation. Signed gross correlation is 0.964 and 0.970. ZN gross itself is +1.857 (t 4.55) and +1.421 (t 1.66). That residual uses ZN gross. It does not subtract ZN's desk round trip. The P&L is the move the two contracts share. An outright of USD 3k DV01 is that exposure. There is little ZF residual once the same-sign 10-year trade is removed.

A constant duration rescales gross and a proportional cost together (`duration_invariance`). At 3.5, 4.1 and 5.0 the t is 4.31 and 1.64 in both windows. The means scale (development +1.990, +1.699, +1.393). The par-point gross, side times 100 times the price change over 4.1, has t 4.43 and 1.75 against the registered price-return t of 4.42 and 1.68 (`par_convention_gross`). The price-versus-par weighting moves the t by about 0.01 and 0.07. The extract has no CTD model, so the USD error from a stale 4.1 beyond that rescaling is not measurable. Prices are not reported.

Move on the registered net: about −0.22 bp and t from 4.31 to 3.74 in development if the with-intercept yield loading is removed; validation mean moves by +0.04 bp. The same-sign ZN removal is the large one (−1.55 bp in development, t to 1.26) and it removes the duration bet the rule is.

### 5. The source both studies cite has the bond sign the other way, on the days into the rebalance

Checked the registration's mechanism paragraph against the project notes it names. Harvey, Mazzoleni and Melone, NBER WP 33554 (https://www.nber.org/papers/w33554, PDF https://www.nber.org/system/files/working_papers/w33554/revisions/w33554.rev0.pdf), as recorded in `research/lit/eom_refinements_2026-12-01.md` section 4 and `research/lit/gemini_app/verified_leads_2026-12-01.md` section 2: when equities are overweight, the predicted next-day trade is short equity futures and long 10-year note futures. The calendar signal is about −17 bp in equities and +2 bp in bonds; the threshold signal is about −16 and +4. The notes say both revert within about two weeks, and that the bond evidence is the flow into the rebalance. EMR-1 is short ZF after an ES gain, in the session after the mark. The README already says the abstract has no bond number and no reversal, and that the conditional giveback in the next session is a hypothesis. Etula, Rinne, Suominen and Vaittinen, "Dash for Cash," RFS 2020 (https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2528692), is the competing flow on the days before month-end, in the same lit note.

The index clock is the one the registration uses: Bloomberg's US bond index pricing time moved from 15:00 to 16:00 ET on 14 January 2021 (NISA, Callan, NY Fed, in the same note, section 3; NISA https://www.nisa.com/perspectives/what-a-difference-an-hour-can-make/).

Move on the computed mean: not measurable. It is a shared story. The two code paths can match on a rule the cited bond evidence does not contain. The path split in finding 3 is the competing ISM explanation: the mean is in the overnight before 10:00.

### 6. The entry minute is several ticks wide and several times the usual volume. An upper bound on that range leaves the net positive

Checked `path_and_liquidity`. The mark is the open of the clock bar. The bar's high-low is the range of that minute, which includes any drift after the open. It is an upper bound on the spread, not a spread. Half the entry range plus half the exit range, in yield bp, is the stress called half-range below. The decision cost remains the desk round trip of about 0.040 bp.

| slice | n | median entry range | share above 1 tick | share above 2 | volume vs that minute's front median | half-range net |
|---|---|---|---|---|---|---|
| development | 102 | 3.0 ticks | 0.92 | 0.62 | 4.4× | +1.333 (t 3.39) |
| validation | 50 | 3.0 | 0.94 | 0.72 | 19.0× | +1.080 (t 1.09) |
| 15:00 entries | 126 | 3.0 | 0.92 | 0.62 | 5.1× | +1.316 (t 3.65) |
| 16:00 entries | 26 | 4.5 | 0.96 | 0.81 | 37.7× | +0.930 (t 0.62) |

Across every front session, the 15:00 minute's median volume is 2,056 contracts and its median range is 1.30 price bp (n 3,192). The 16:00 minute is 510 contracts and 0.66 price bp (n 3,184). The traded minute is a high-volume minute with a wider range than a one-tick print. Median time since the previous bar is 1 minute. The open equals the previous close on 58% of development entries and 56% of validation entries. Zero-volume entry bars: 0. Duplicate session-contract-minute rows: 0. Clock bars whose New York date differs from `session_date`: 0. One entry is more than 30 minutes after the previous bar (and that is the only gap above 1 minute). The aggregate does not name that month.

Roll entries, the E+1 front when it is not the front on E: 26 trades. Their median entry range is 3.5 ticks against 3.0 on the other entries, and their volume ratio is 4.6× against 7.5×. Without them: development +1.347 (t 2.99, n 77), from +1.699 (t 4.31); validation +1.581 (t 1.56, n 49), from +1.625 (t 1.64).

Move: paying the half-range upper bound cuts development by 0.37 bp (t 4.31 to 3.39) and validation by 0.55 bp (t 1.64 to 1.09). Dropping the 26 roll entries cuts development by 0.35 bp (t to 2.99) and validation by 0.04 bp. The minute is wide. It is also thick, and the published tick stress in the studies already leaves a positive net. This check does not replace that stress with the bar range.

### 7. Degraded sessions move validation by about 0.11 bp. The MDP2 years are the weaker half of development

Checked `quality_and_condition` against `quality.csv` and `dataset_condition.parquet`. In-sample labels: 3,965 available, 22 degraded. Dates on an E or an E+1 whose label contains "degrad": 2020-02-28 and 2020-07-01. Without those two trades, development is unchanged (both dates sit in validation) and validation is +1.518 (t 1.47, n 48), from +1.625 (t 1.64).

The 2020-02-28 front has 240 bars, a 15:00 bar and a 16:00 bar, clock-bar volume 28,734, and a jump of +5.29 yield bp from the previous bar into the clock open. It is the February 2020 trade. Amendment 1 of the README keeps a session that has the marks. Both studies keep it. 2020-02-27 and 2020-06-30 have no 15:00 or 16:00 front bar in the watched set and are not trades.

The quality file's only touching rows are the MDP2 flag, 2010-06-07 through 2015-11-19, action flag, and the 2014-10-03 vendor-gap exclude, which touches no trade. Inside the flag, development is +1.548 (t 2.94, n 64). After it, development is +1.953 (t 3.55, n 38) and validation, which is entirely after, is the baseline +1.625 (t 1.64).

Move: dropping the two degraded dates changes validation by −0.11 bp and t from 1.64 to 1.47. The MDP2 era does not hold the development mean.

### 8. Two ES lookbacks would flip sign if the contract-change gap were kept. Session gaps do not hold the mean

Checked `es_gap_check` with Claude's `build_marks`. Fifty months have an ES contract change between E_prev and E. The largest |return| the gap convention drops is 5.15 percent. Contract changes whose first new day is within two calendar days of E or E_prev: 0. Sign flips if the gap is kept: 2, both in development (validation net is unchanged at +1.625, t 1.64). Replacing those two gross signs and keeping the cost: development +1.828 (t 4.46), from +1.699 (t 4.31).

Checked `session_spans` and `first_session_split`. Ten trades skip a session (6 development, 4 validation). None is missing from the session list. Calendar gaps: 81 of one day, 5 of two, 48 of three, 15 of four, 3 of five. Next-session trades: development +1.683 (t 4.08, n 96), validation +1.510 (t 1.36, n 46). Skipped-session trades: +1.944 (t 1.31, n 6) and +2.944 (t 3.52, n 4). Calendar gap of at least three days: +1.356 (t 2.45, n 44) and +2.197 (t 2.12, n 22). Seven entries are not the last CME session of the month (2010-12, 2013-11, 2014-11, 2014-12, 2019-11, 2020-06, 2021-05, together with the skipped months 2012-08, 2014-08, 2018-08, 2019-08). Dropping the seven: development +1.806 (t 4.25, n 98), validation +1.575 (t 1.49, n 47). One E+1 falls inside the entry month. Friday entries are +1.468 (t 2.28, n 38) and +2.281 (t 2.07, n 20).

Move: correcting the two ES sign flips raises development by 0.13 bp. Dropping non-last-session entries raises development by 0.11 bp and lowers validation by 0.05 bp. The skipped-session trades are too few to carry either window.

Hygiene of the rebuilt ledger (`ledger_hygiene`): 0 duplicate months, 0 sides that disagree with −sign(x), 0 entries on or after the exit, 0 entry dates out of order.

### 9. Live sleeves share the month-turn. Their P&L correlation on the handoff is about zero in development

Checked `sleeve_overlap`. A shared endpoint is a touch, not an overlap. Published P&L is used only before each sleeve's holdout: EOM-1 through 2022-06-30, FOMC-1 through 2022-12-31, EQS-1 decision months through 2022-09. OPS-1 uses the published `pairs_table` gross bp, and the table has no desk net.

EOM-1, long from 15:00 on E−3 to 15:00 on E. Clock overlaps: 5 (4 development, 1 validation; the validation correlation is undefined at n 1). Of those, 0 have the EOM date on this trade's E, 1 has it on E+1, and 4 are other overlaps. Trades that start exactly at EOM's exit: 121. Trades that start later the same session (the 16:00 clock): 26. Handoff correlation: development +0.010 (n 98), validation +0.386 (n 40). Same-month correlation: development −0.047 (n 102), validation +0.381 (n 41). The overlap correlation in development is −0.97 on 4 days.

FOMC-1, long from 15:00 on T−2 to 15:00 on T+1, scheduled meetings only. Clock overlaps: 16, of which 4 have the meeting on E, 6 on E+1, and 6 are other overlaps. Every overlap has a published net inside the cap. Correlation on the overlapping trades: development −0.870 (n 11), validation −0.750 (n 5). Same-month correlation: +0.098 (n 68) and −0.109 (n 31). Seven EMR trades start at a FOMC exit.

EQS-1, the three-month STIR book, not the shared session. Correlation with the EMR month: development −0.077 (n 101), validation +0.091 (n 47). EQS is open in 70 and 20 of those months.

OPS-1. An operation day falls inside E through E+1 on 65 trades. Correlation of EMR net with the summed operation-day gross: development −0.244 (n 37), validation +0.005 (n 28).

Move on the EMR mean: not measurable. These are correlations, not a residual of EMR on the other book. Development's handoff with EOM-1, which is the portfolio fact the registration describes, has correlation 0.01. The negative FOMC correlations sit on 11 and 5 days.

### 10. The two studies match on every month. That is one implementation of one registration

Checked `agreement`. Claude 152 traded months, Codex 152, 152 matched, 0 unmatched, maximum |gross| gap 0.000000 bp at six decimal places, 0 side mismatches, 0 contract mismatches, 0 exit-date mismatches. Every calendar month from 2010-07 through 2023-02 is a trade. Both functions implement README definitions 1–8: the same sign, the same clocks, the same E rule, the same E+1 front, the same dropped ES gap, the same windows, and duration 4.1. The registration's Fable replica tolerance failed for a reason the amendment records (a different continuous index, and 2020-02-28). This check is the researchers against each other, and they agree. Shared code cannot confirm the mechanism in finding 5 or the clock in finding 3.

## Checks

| check | code | result | move in development / validation net |
|---|---|---|---|
| Baseline identity | `run`, Claude H1 | +1.699 t 4.31 / +1.625 t 1.64 | the published nets |
| Claude vs Codex | `agreement` | 152/152, gross gap 0 at 6 d.p. | 0 |
| Ledger hygiene | `ledger_hygiene` | 0 duplicates, 0 sign errors, 0 bad dates | 0 |
| Constant short and H1 minus short | `benchmark_split` | dev increment +0.840 t 1.46; val +2.125 t 2.35 | dev headline t 4.31 vs sign t 1.46 |
| Long and short legs | `benchmark_split` | dev 29/73, val 17/33, as in the table in finding 1 | shorts carry development; longs carry validation |
| Yield-change regression | `level_exposure` `on_dy10` | beta +0.24 t 2.21, R² 0.09 / beta +0.05 t 0.25, R² 0.00 | −0.22 bp, t 4.31 to 3.74 / +0.04 bp, t 1.64 to 1.72 |
| Dev yield beta applied unchanged | `residual_net_dev_beta` | beta 0.282 | t 3.60 / t 2.05 (val mean +1.819) |
| Same-sign ZN hedge | `on_same_sign_zn` | beta 0.836; corr 0.96 / 0.97 | residual +0.15 t 1.26 / +0.44 t 1.15 |
| Unsigned ZF vs 10y and vs ZN | `zf_long_on_dy10` | beta −0.83 t −22 / −1.02 t −24 | mapping, not a P&L gate |
| Duration 3.5 and 5.0 | `duration_invariance` | t unchanged at 4.31 / 1.64 | mean scales; t 0 |
| Par-point gross | `_par_gross` | t 4.43 / 1.75 | t moves by about 0.01 / 0.07 |
| 16:00 vs 15:00 from 2021-01 | `clock_block` | +1.614 t 1.07 vs −0.118 t −0.08, n 26 | the post-2021 block, about 1.7 bp |
| Full validation at 15:00 | `clock_block` | +0.725 t 0.75 | −0.90 bp and t 1.64 to 0.75 on the 50 |
| Sign disagreements from 2021 | `clock_block` | 1 month | count only |
| January 2021 lookback session | `clock_block` | E_prev is 2020-12-31, December's E | 0 sessions |
| Best day, five days, best year | `concentration` | see finding 2 | dev t stays ≥ 2.90; val five-day removal t 0.12; drop 2022 t 0.91 |
| Leave-one-year-out | `concentration` | dev t 3.71–4.54; val t 0.91–2.45 | one year does not remove development |
| Quarter-end vs other | `quarter_split` | val other months +0.338 t 0.28 | validation mean sits in 16 quarter-ends |
| Regimes | `regime_table` | all four bands have a positive mean; 2022–Feb 2023 t 0.89 | no band is the whole sample |
| Same-session / to 10:00 / after 10:00 | `path_and_liquidity` | the mean is to 10:00 in both windows | after 10:00 is +0.46 / −0.14 |
| Pre-10:00 plus post-10:00 vs gross | `pre10_identity` | max gap 0.048 bp, n 152 | remainder only |
| Entry and exit range, volume | `path_and_liquidity` | 3-tick median entry, volume 4–19× | half-range net +1.333 t 3.39 / +1.080 t 1.09 |
| 16:00 minute vs all sessions | `path_and_liquidity` | range 4.5 ticks, volume 38× a 510-lot median minute | half-range net on those 26: +0.930 t 0.62 |
| Zero volume, duplicate bars, misdated bars | `path_and_liquidity` | 0, 0, 0 | 0 |
| Gap since the previous bar | `path_and_liquidity` | 1 entry above 30 minutes; month not stored | not measurable |
| Roll entries | `_roll_block` | 26; range 3.5 vs 3.0 ticks | −0.35 bp, t to 2.99 / −0.04 bp, t to 1.56 |
| Degraded E or E+1 | `quality_and_condition` | 2020-02-28, 2020-07-01 | 0 / −0.11 bp, t to 1.47 |
| MDP2 flag | `quality_and_condition` | flag, not an exclude; 2014-10-03 exclude touches nothing | after the flag, dev +1.953 t 3.55 |
| ES contract-change gap | `es_gap_check` | 50 changes, 2 sign flips, 0 switches within two days of a mark | +0.13 bp if the two flips are corrected / 0 |
| Session skip, weekend, early E | `session_spans` | 10 skips, 7 early E, 0 missing sessions | dropping early E: +0.11 / −0.05 bp |
| E+1 inside the entry month | `first_session_split` | 1 | the single later-E+1 validation trade is +4.57 |
| EOM-1 clock overlap and handoff | `sleeve_overlap` | 5 overlaps; 121 touches at the exit; handoff corr +0.01 / +0.39 | mean shift not measurable |
| FOMC-1 clock overlap | `sleeve_overlap` | 16 overlaps; corr −0.87 (n 11) / −0.75 (n 5); same-month corr about 0.1 | mean shift not measurable |
| EQS-1 same month | `_eqs_corr` | corr −0.08 / +0.09 | mean shift not measurable |
| OPS-1 days inside the hold | `_ops_overlap` | 65 trades; gross corr −0.24 / +0.00 | mean shift not measurable |
| Paper's bond sign vs the rule | README and the two lit notes in finding 5 | the cited next-day bond trade is long after equities outperform | not measurable |

## Limits

The holdout window was not read. Development and validation remain seen windows. Half the bar range is not a bid-ask. Correlations on fewer than about twelve joint days move around. The one long gap into an entry bar is counted and not named. ZN's desk round trip is not in the ZN residual. There is no CTD duration in the extract.
