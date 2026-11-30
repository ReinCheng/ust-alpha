# EOM-1 · Grok study

## Round 2

Amendments 1–5 are now the primary. The round-1 verdict stands: kill criteria 1–3 pass, and the holdout is still unrun. Full precision is in `results.json`. Figures: `daily_profile.png`, `cumulative_net_pnl.png`.

### What changed

1. **Trading days (amendment 1).** A day is a regular ZN session whose last bar on its own New York date starts at or after 13:00. That drops 68 of 3,106 regular sessions (holiday half sessions ending 12:59, three Good Friday sessions ending 11:14, Hurricane Sandy on 2012-10-29 ending 11:59, Juneteenth 2022-06-20, and 2020-06-30 ending 10:10). Real early closes at 13:00 or 13:14 stay. The calendar has 3,038 trading days. Good Friday 2013-03-29 and 2018-03-30 are already absent from the session file.
2. **Contract (amendment 2).** The entry session's front is held to the exit, unless its first notice day — the last business day of the month before the expiry month — is on or before the exit. Then the entry session's second contract is held, unspliced. The choice uses the roll file and the expiry calendar, both known at entry. 47 of 144 priced months use the second contract (34 development, 13 validation). They are the February, May, August and November month-ends.
3. **Missing prices (amendment 3).** One month is excluded: 2020-02. The chosen contract prints on the exit session and has no bar before 15:00. The exit-front fill cannot price it either.
4. **Statistics (amendment 4).** The placebo kill compares gross with gross. Development decides; validation is reported. The 1.5-tick stress scales the tick and leaves the USD 2.50 fee fixed. Holm covers 74 tests. The deflated Sharpe uses N = 74 and the cross-sectional variance of the 70 cells' Sharpes. Profile days after E, and the next-month hold, are dropped when they cross into the other window (3 profile points, all December 2018; 1 reversal). They are not reassigned.
5. **H-E1 (amendment 5, the round-1 fix).** Nominal notes and bonds, offering at least USD 1 billion, settling from E−5 through E+1 and auctioned on or before E+1, are treated as public at the 15:00 entry on E−3. The Treasury announces at least four business days ahead, so an auction on E+1 is known at entry. Months from 2009-01 through 2010-05 warm the previous-12 median, on a weekday calendar minus US federal holidays and Good Friday, because the extract starts 2010-06-08. Every one of the 103 development months is now classified. Round 1 left 45 unclassified.

2020-06-30 is the one dropped session that is not a holiday. Its last bar on its own date is 10:10, so June 2020's month-end is 2020-06-29 (entry 2020-06-24, ZNU0, net +30.2 price bps). If that Tuesday's afternoon was a vendor truncation rather than a real close, this month-end is one day early.

### Amended primary (ZN, last 3 trading days, 15:00 to 15:00)

| window | n | mean net pbps | mean net yield bp | median net yield bp | NW t | hit | Sharpe ann. | gross pbps | gross t | cost pbps |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| development | 103 / 103 | 17.35 | 2.75 | 3.70 | 4.17 | 0.660 | 1.27 | 18.79 | 4.52 | 1.44 |
| validation | 41 / 42 | 15.85 | 2.52 | 1.11 | 1.90 | 0.561 | 0.98 | 17.24 | 2.06 | 1.39 |

Development lag is 4. Validation lag is 3.

1. Development: mean net 17.35 > 0 and t 4.17 ≥ 2. **Pass.**
2. Validation: mean net 15.85 > 0. **Pass.** The rule does not require a t-statistic. The t-statistic is 1.90.
3. Placebo, development, gross versus gross: other-days mean gross +1.01 price bps, t 0.34. Half the month-end gross is 9.39. **Pass.**
4. Holdout: **not run.** Sessions from 2022-07-01 on are absent.

Overall: `passes_pending_holdout`. Round 1 is confirmed, not overturned. Putting the roll months back changed development from +16.01 (t 3.70, n 99) to +17.35 (t 4.17, n 103) and validation from +17.14 (t 1.88, n 27) to +15.85 (t 1.90, n 41).

### Part B · one refinement

The search had 16 variants, fixed before this run. The rule maximises development annualised Sharpe of net price bps among variants with at least 90 development months and a positive mean yield bp. The tie-break is the mean yield bp, then the simpler specification. The chooser receives the development slice only. Round-1 validation of the literal 99/27 rule was already known. The amended validation numbers below were attached after the choice.

**Chosen specification.** Long one ZF over the last 3 trading days, entry and exit at 15:00 New York, under the same first-notice contract rule. Cost is one tick of that contract on the entry date plus USD 2.50, at the entry price.

| window | n | mean net pbps | mean net yield bp | NW t | Sharpe ann. | mean cost pbps |
|---|---:|---:|---:|---:|---:|---:|
| development | 103 | 12.42 | 3.03 | 4.28 | 1.43 | 0.86 |
| validation (not used to choose) | 41 | 12.12 | 2.96 | 2.39 | 1.17 | 0.86 |

Development Sharpe 1.43 is above the primary's 1.27. A desk would trade ZF instead of naked ZN on that rule: the 5-year is the liquid shorter expression of the same index-extension bid, the yield-bp mean is at least as large, and the tick cost is about 0.9 price bps rather than 1.4. The holdout decision stays on the pre-registered ZN primary. This refinement does not pass or fail EOM-1.

Every searched variant, ranked by development Sharpe:

| variant | dev n | dev net pbps | dev yield bp | dev t | dev Sharpe | dev cost | val n | val net pbps | val t | val Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ZF hold 3 at 15:00 | 103 | 12.42 | 3.03 | 4.28 | 1.432 | 0.86 | 41 | 12.12 | 2.39 | 1.166 |
| DV01 basket hold 3 at 15:00 | 103 | 19.61 | 2.60 | 4.46 | 1.360 | 1.38 | 41 | 18.48 | 2.25 | 1.102 |
| DV01 basket hold 5 at 15:00 | 103 | 23.76 | 3.15 | 4.67 | 1.329 | 1.38 | 41 | 16.58 | 2.08 | 1.159 |
| DV01 basket hold 3 at 16:00 | 103 | 19.32 | 2.56 | 4.50 | 1.328 | 1.38 | 42 | 20.52 | 2.41 | 1.196 |
| ZN hold 5 at 15:00 | 103 | 22.13 | 3.51 | 4.68 | 1.326 | 1.44 | 41 | 15.05 | 1.83 | 1.093 |
| DV01 basket hold 3, vol-targeted | 100 | 23.40 | 3.10 | 4.50 | 1.321 | 1.66 | 40 | 12.83 | 1.46 | 0.839 |
| ZN hold 5 at 16:00 | 103 | 21.79 | 3.46 | 4.64 | 1.301 | 1.44 | 42 | 20.41 | 2.00 | 1.274 |
| UB hold 3 at 15:00 | 103 | 44.11 | 2.38 | 4.31 | 1.277 | 2.19 | 41 | 40.46 | 2.18 | 1.018 |
| ZN hold 3, vol-targeted | 100 | 20.94 | 3.32 | 4.18 | 1.265 | 1.73 | 40 | 9.66 | 1.07 | 0.635 |
| ZN hold 3 at 16:00 | 103 | 17.03 | 2.70 | 4.06 | 1.215 | 1.44 | 42 | 17.91 | 2.09 | 1.097 |
| ZN hold 3, enter 15:00 exit 16:00 | 103 | 16.68 | 2.65 | 3.92 | 1.204 | 1.44 | 42 | 18.41 | 2.20 | 1.155 |
| ZB hold 3 at 15:00 | 103 | 30.23 | 2.24 | 3.99 | 1.176 | 2.35 | 41 | 29.00 | 2.18 | 1.043 |
| DV01 basket hold 4 at 15:00 | 103 | 18.57 | 2.46 | 4.30 | 1.150 | 1.38 | 41 | 15.50 | 1.84 | 0.940 |
| ZN hold 4 at 15:00 | 103 | 17.39 | 2.76 | 4.16 | 1.149 | 1.44 | 41 | 13.89 | 1.67 | 0.890 |
| ZN hold 4 at 16:00 | 103 | 16.30 | 2.59 | 3.69 | 1.057 | 1.44 | 42 | 16.89 | 2.03 | 1.067 |
| ZN hold 2 at 15:00 | 103 | 8.24 | 1.31 | 2.20 | 0.732 | 1.44 | 41 | 5.94 | 0.96 | 0.445 |

Vol targeting uses size 1 until 12 earlier month-end vols exist, then the expanding median of trailing 20-day realised vol divided by the vol known at entry, clipped to 0.5–2. The basket scale uses ZN vol. Thirteen of the sixteen are amended family cells re-read under this rule. Three are new (the asymmetric clock and the two vol scales) and are counted in `n_variants_evaluated` (80). They are outside the Holm family. The family's own best Sharpe is ZF hold 5 at 15:00, which was not in this grid; its deflated Sharpe probability is 0.965 at N = 74.

## (a) What was done

`study.py` rebuilds the study from `ustalpha.studies.eom1`. The primary is long the contract chosen at the 15:00 New York clock on E−3, sold at the same clock on E. Return is `1e4 * (P_exit − P_entry) / P_entry` price bps. Yield bp divides by the fixed duration (ZN 6.3). Cost is one tick of that contract on the entry date, matched on id, symbol and `first_seen`..`last_seen`, plus USD 2.50, divided by the entry price. Face is $100,000 for ZN, so one point is $1,000.

Headline moments are per month, development and validation separately. The Newey-West lag is `floor(4*(T/100)^(2/9))`, Bartlett weights, divisor T. Sharpe uses `sqrt(12)`. Holm uses the two-sided normal tail. The causality check sets every bar after the entry minute to close −1. On all 144 priced primary months the entry price and the decision to trade were unchanged, and the exit price became −1. Example: 2010-06 entry bar `2010-06-25T18:59:00Z`, entry 121.484375, ZNU0.

80 variants are counted: 70 family cells, 4 conditioners, 2 robustness respecifications (1.5-tick cost, drop FOMC or payrolls), 1 exploratory exit-front fill (it prices nothing further), and 3 new refinement implementations. The other 13 refinement rows are family cells and are not counted twice. `research/trials.csv` is outside this brief's write path.

### Deviations

The settlement window for H-E1 stays E−5..E+1. A cumulative sum of every auction up to E+1 would sit above its own past median almost every month, so it is not the index-extension flow. The 2009 warm-up uses the federal holiday calendar plus Good Friday, not CME sessions. One-day profile points use the first-notice contract so a notice day can be priced. 2020-06-30 is dropped by the 13:00 clock, with the uncertainty above. Everything else follows amendments 1–5.

## (b) Primary result and kill criteria

The table and the four verdicts are in Round 2. The validation mean is broader than the round-1 27-month number and still depends on the right tail. June 2022 (net +145.6 price bps) is the largest validation month. Without it, n = 40, mean net 12.61, t 1.45, still above zero. Dropping the 9 validation months with an FOMC statement or a payrolls release inside the hold leaves n = 32, mean net 11.42, t 1.23, median yield bp 1.05. 2021 is −4.0 price bps (n = 12, t −0.21).

## (c) Comparison with Hartley and Schwarz

The pre-registration quotes Hartley and Schwarz, Rodney L. White Center working paper 17-19, version of 2019-11-22: over 1990–2018, 10-year futures about +0.17% in the last three days (t about 8), the 5-year about +0.12%, the 30-year about +0.27%. Other days were not significant. The effect was smaller after 2015 and still significant. Their cost figure in the pre-registration is about 1.4 price bps. The paper was not re-fetched; no URL is added here.

| object | paper, 1990–2018 | this development sample |
|---|---|---|
| 5-year | +0.12% (about 12 pbps) | ZF net 12.42 pbps, gross about 13.3, t 4.28, n = 103 |
| 10-year | +0.17% (about 17 pbps, about 2.7 yield bp) | ZN gross 18.79 pbps (2.98 yield bp), net 17.35 (2.75), t 4.17, n = 103 |
| 30-year | +0.27% (about 27 pbps) | ZB net 30.23 pbps, t 3.99, n = 103. UB net 44.11 is a different contract |
| other days | not significant | development placebo gross +1.01 pbps, t 0.34, n = 103 |
| after 2015 | smaller, still significant | 2010–2014 net 21.72, t 3.73, n = 55; 2015–2018 net 12.35, t 2.29, n = 48 |
| cost | about 1.4 pbps | ZN development mean cost 1.44 pbps |

Yield bp on the t = 3, 15:00 cell sits near 2.2–3.0 across ZF (3.03), ZN (2.75), ZB (2.24) and UB (2.38). Ordering by price bps follows duration. Validation, after the paper, is the same sign on 41 of 42 months.

## (d) Placebo, daily profile, robustness, conditioners, multiple testing

### Placebo

Other days are 3-day ZN longs, same contract rule, ending on each trading day from the 6th of the month through E−6. The month contributes their mean.

| sample | n months | mean gross pbps | gross t | mean net pbps | net t |
|---|---:|---:|---:|---:|---:|
| development, other days | 103 | +1.01 | 0.34 | −0.42 | −0.14 |
| validation, other days | 42 | −6.31 | −1.45 | −7.70 | −1.77 |
| development, first 3 sessions of the next month | 101 | −9.73 | | −11.17 | −1.80 |
| validation, first 3 sessions of the next month | 40 | −5.71 | | −7.09 | −0.72 |

The validation gross placebo would not trip kill 3 (other-days mean is negative; half the validation month-end gross is 8.62). The next-month hold is negative. Four reversal months are out: the 2014-10-03 vendor gap, the December 2018 window boundary, one missing price, and June 2022 because the exit is outside the extract.

### Daily profile

Gross close-to-close ZN price bps at 15:00, in the contract the one-day first-notice rule would hold. No per-day cost.

Development (n = 103 except where noted): E−9 +3.07, E−8 −3.52, E−7 −3.42, E−6 −0.76, E−5 +0.94, E−4 +4.42, E−3 −0.22, E−2 +9.18 (t 2.61), E−1 +4.88 (t 1.67), E+0 +4.76 (t 2.14), E+1 −5.91 (n = 102), E+2 +0.88 (n = 102), E+3 −4.14 (n = 101). E−2 + E−1 + E is about 18.8 price bps, next to the 3-day gross of 18.79.

Validation: E−2 +9.82 (t 2.57, n = 42), E−1 −1.61 (n = 42), E+0 +9.09 (t 2.88, n = 41). E−6 is +10.23 (t 2.43, n = 42), outside the traded window. Thirteen offsets times two windows is 26 looks, so one t above 2 outside the window is the hit that sample size produces. The traded days are E−2, E−1 and E.

### Robustness (development unless noted)

- By year, net price bps: 2010 +62.6 (n = 7, t 4.06; the sample starts in June), 2011 +16.2, 2012 +27.2, 2013 +3.5, 2014 +16.1, 2015 +6.0, 2016 +25.3, 2017 +0.8, 2018 +17.3. Validation: 2019 +18.5 (n = 12, t 2.37), 2020 +21.9 (n = 11, t 1.69), 2021 −4.0 (n = 12, t −0.21), 2022 +39.2 (n = 6, t 1.59).
- 2010–2014 versus 2015–2018: 21.72 (t 3.73, n = 55) versus 12.35 (t 2.29, n = 48).
- Quarter-end months versus the rest: 17.35 (n = 35) versus 17.35 (n = 68). The H-E2 difference is −0.01, t −0.00.
- Volume front changed during the hold: development 4 months, mean 31.54; validation 13 months, mean 12.08 (t 0.69) versus 17.60 (t 1.87) when it did not. Both sides stay positive. These months are priced, in the second contract when first notice requires it.
- 1.5-tick cost: development mean net 16.73, t 4.03; validation 15.25, t 1.83.
- Drop FOMC or payrolls inside the hold: development n = 86, mean 19.25, t 4.37 (17 dropped). Validation n = 32, mean 11.42, t 1.23 (9 dropped).
- Drop early clocks: development n = 97, mean 16.87, t 4.16. Validation n = 40, mean 16.62, t 1.88.
- Leave-one-out: drop 2011-06 (net −168.5) and development is 19.17, t 4.55, n = 102. The month stays in the headline.
- MDP2 entry (on or before 2015-11-19) versus later development: 19.99 (n = 65, t 3.73) versus 12.85 (n = 38, t 2.14).

### Conditioners

All four have Holm p = 1.

- H-E1, index extension. 103 classified, 0 unclassified. Strictly above the previous-12 median: 21 months, mean net 15.51. At or below: 82 months, mean 17.82. Difference −2.31 price bps, t −0.31. The size channel does not show up. 175 of 507 issues inside classified windows were auctioned after the entry date and are included, which is the point of amendment 5. Unknown tenors: zero. The high bucket is small because issuance is skewed and the cut is strictly above the median.
- H-E2, quarter ends. Difference −0.01, t 0.00.
- H-E3, trailing 20-day realised vol above its expanding median. n = 88 (15 unclassified, the burn-in and a few missing contract paths). High vol: 21 months, mean net 12.40. Low: 67 months, mean 16.41. Difference −4.01, t −0.41. Dollar P&L difference t is −0.44. The "larger dollar effect in high vol" line is not supported here.
- H-E4, the 15:00→16:00 window on E versus the same hour on other days. n = 100. Month-end hour −0.62 price bps, other days −0.13, difference −0.48, t −0.79. The three-day effect is in the close-to-close days E−2, E−1 and E.

### Multiple testing

Thirty-one of 74 Holm tests reject at 5%. The pre-registered cell, ZN t = 3 at 15:00, has Holm p = 0.0018.

The highest per-month Sharpe in the 70 cells is ZF, t = 5, 15:00 (n = 103). Its deflated Sharpe probability is 0.965 (SR0 0.227, z 1.81, cross-section variance 0.00878, 70 finite Sharpes, N = 74). That clears a 0.95 convention for the best cell in the family. It was not in the 16-variant refinement grid, and it is not promoted over the pre-registered primary. The holdout test remains ZN t = 3 at 15:00.

## (e) Data problems, with evidence

The extract has 3,107 ZN sessions and 3,106 regular ones. The session that is not regular is unchanged from round 1 (2018-08-05, one bar). Duplicate `(ts, instrument_id, symbol)` keys: zero on every root. Expiry dates matched on id and symbol with no conflicts. The three spot checks recompute gross from the two prices exactly: 2015-06 ZNU5 125.609375 → 126.15625; 2018-12 ZNH9; 2021-03 ZNM1.

One primary month is excluded. 2020-02: the chosen contract trades on the exit session and has no bar strictly before 15:00. The exploratory exit-front fill fails on the same month.

2020-06-30 has 604 bars in the full session panel and a last bar at 10:10 on its own date, so the 11:00–17:00 extract is empty and amendment 1 removes the day. June 2020 is priced through 2020-06-29. See the uncertainty in Round 2.

The 68 dropped regular sessions are listed in `results.json`. Early closes that remain, and are priced: 2010-12, 2011-11, 2013-11, 2014-11, 2016-11, 2018-05, 2019-11. Dropping them cuts the development mean from 17.35 to 16.87.

The vendor gap 2014-10-03 is not a session and is not inside a primary three-day hold. It drops one reversal. Degraded vendor dates inside a priced hold stay in the headline. ZT tick changes from 1/128 to 1/256 on ZTH9; each trade uses its own tick. TN before 2016-01-12 is not traded. The ohlcv-1m flag through 2015-11-19 is the MDP2 split; those months stay in.

## (f) What I would change, and why

I would leave the holdout test on ZN t = 3 at 15:00. The refinement a desk would actually run, on the development Sharpe rule, is the same dates in ZF. I would not lengthen the hold to the family's best cell (ZF t = 5) after seeing it: that cell was outside the declared 16.

I would not condition on H-E1. With every month classified, the high-issuance months earn slightly less, and the t-statistic is 0.3. The month-end bid in this sample is the calendar, not the size of that month's coupon wave.

I would not add a last-hour book. H-E4 is a small negative. The bid is the close-to-close gain on E−2, E−1 and E.

I would keep 2011-06 in the headline. Removing it makes development look stronger. The two clock prices already account for the move.

I would treat 2020-06-30 as a listed data hole rather than a calendar fact if a second source showed a normal afternoon. Under the written 13:00 rule it is not a trading day.

## (g) Plain language

From June 2010 through December 2018, the 10-year Treasury future rose by about 17 price basis points, net of a one-tick cost, across the last three trading days of the month. That matches the window in which Hartley and Schwarz found the futures term premium, and the same three-day long on other days of the month earned about 1 price basis point before costs. From 2019 through June 2022 the same trade, now held in the contract that is not going through first notice, averaged about 16 price basis points on 41 of 42 months. One February 2020 afternoon is missing, and one June 2022 rally is a large part of the later result. The 2022–2026 holdout has not been run. A separate development search would run the same three days in the 5-year future, where the Sharpe is higher and the tick is cheaper; that choice does not decide whether EOM-1 passes.

## Open doubts

The path inside 2011-06 and 2022-06 was not checked bar by bar. Both months match their two clock prices. The H-E1 warm-up calendar is federal holidays plus Good Friday, so a CME-only holiday in 2009 would shift a window by a day; sample months use the extract's own trading days. Whether 2020-06-30 was a real close or a truncated file is not settled by this extract. The paper's t of about 8 was not rescaled in this round.
