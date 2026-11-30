# EOM-1 · Month-end duration bid: pre-registration

Written by Claude on 2026-11-30, before any month-end return on the data below was computed (only
counts of month-ends were looked at). Changes after this point go under "Amendments" with a date
and a reason; the original text stays.

```
name / family / version: EOM-1 / calendar_flow.month_end_extension / v1
lineage:        ideas CL-005 (insurer end-of-month pattern), CL-003 and CL-014 (month-end close
                activity), GM-306; evidence: Hartley and Schwarz, "Predictable End-of-Month
                Treasury Returns" (Rodney L. White Center working paper 17-19, version of
                2019-11-22); NY Fed Liberty Street Economics, "End-of-Month Activity Across the
                Treasury Market" (2025-10) and "Treasury Trading at the Close" (2026-09).
mechanism:      Bond index providers extend index duration at each month end (new issues enter,
                aged bonds roll out). Funds and insurers benchmarked to those indices buy duration
                into the month-end rebalancing, a predictable, temporary demand shock that richens
                Treasuries in the last days of the month (Hartley and Schwarz 2019: 1990-2018,
                10-year futures +0.17% over the last 3 days of the month, t about 8; 30-year +0.27%;
                5-year +0.12%; other days of the month not significant; positive in every
                five-year subperiod; insurers are large net buyers on index rebalancing dates).
question:       Does the month-end bid persist after the paper's sample in Treasury futures, net
                of costs, and how much of it falls in the 15:00-16:00 ET close window?
target:         ZN front contract (primary); ZT, ZF, TN, ZB, UB and a DV01 basket (secondary).
                P&L in price bps and in yield-equivalent bp (price bps / duration).
inputs+latency: 1-minute trade bars of the contract chosen at entry; the trading-day calendar
                (CME sessions); the Treasury auction calendar (issue dates, for H-E1). All inputs
                are known before entry: the rule is a calendar rule.
universe/time:  every calendar month, 2010-06 .. 2026-10.
landing shape:  book C (overnight to 2 days, here 3 trading days); also a conditioner for
                intraday books in the last days of a month.
kill criteria:  section 6, fixed now.
```

## 1. Definitions

All times America/New_York. Data from the study extract (`ustalpha.studies.eom1`).

1. **Trading days.** CME sessions with a regular trading day (ZN 1-minute panel, more than 300
   bars). \(E_m\) = the last trading day of calendar month \(m\); \(E_m - k\) = the k-th trading day
   before it.
2. **Contract.** The front contract of session \(E_m - t\) (`rolls`: previous session's volume
   leader), held to the exit; never switched inside a holding period.
3. **Clock.** Price at a day = last trade before 15:00:00 (primary; the futures settlement
   window and the close of the paper's daily data). Secondary clock: 16:00:00 (after the
   month-end close window where the NY Fed finds most month-end activity). On a day whose trading
   ends before the clock (early close), the last trade of the day.
4. **Primary trade.** Long one unit at the clock on \(E_m - 3\); sell at the clock on \(E_m\)
   (the position earns the returns of the last three trading days of the month, the paper's
   \(t = 3\)).
5. **Return.** \(r = 10^4 (P_{exit} - P_{entry}) / P_{entry}\) price bps; yield-equivalent bp
   = \(r / D\) with D: ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5 (as in GK-112 and AUC-1).
6. **Costs.** One round trip per month: one tick of that contract on that date (`instruments`,
   matched on id, symbol and date) + USD 2.50, at the entry price. Stress: 1.5 ticks.
7. **Net** = return − cost.

## 2. Windows (declared in `configs/holdouts.toml`, section `[eom1]`)

| window | month-ends | dates | use |
|---|---|---|---|
| development | 103 | 2010-06 to 2018-12 | all design work; inside the paper's sample |
| validation | 42 | 2019-01 to 2022-06 | confirm, no re-tuning; after the paper's sample |
| holdout | 52 | 2022-07 to 2026-10 | run once, by Claude, at the end |

The study extract physically removes every row from 2022-07-01 on. Earlier studies touched some
of these days only incidentally: the AUC-1 extract (09:45-16:30 on weekdays to 2024-07) and the
AUC-1b holdout (UB, 10:00-13:55 on auction days to 2026-11) contain month-end days, but no
month-end statistic was ever computed; this is declared, not hidden.

## 3. Statistics

- Headline: mean net per month (price bps and yield-equivalent bp), Newey-West t (lag
  floor(4(T/100)^(2/9))), median, hit rate, annualised Sharpe (12 per year), mean gross.
- **Placebo** (is it month-end or just long duration?): the same 3-day long hold ending on every
  other trading day of the month from \(E_m - 6\) back to the 6th trading day of the month
  (overlapping windows; mean per month, then NW over months), and separately the 3-day hold over
  the **first** three trading days of the next month (does it reverse?).
- Daily profile: mean return of each single day \(E_m - 9 .. E_m + 3\) (close to close).

## 4. Secondary family (development only; every variant counted; Holm)

- contract: ZT, ZF, ZN, TN (from 2016-01-12), ZB, UB, DV01 basket of ZF ZN ZB UB (7);
- holding: last t = 1, 2, 3, 4, 5 trading days (5);
- clock: 15:00, 16:00 (2).
70 cells. Deflated Sharpe of the best with the cross-sectional variance of the cells' Sharpes.

Pre-registered conditioners (one specification each, development only, counted in the family):
- **H-E1 (index extension)**: month-ends whose coupon issuance settling between \(E_m - 5\) and
  \(E_m + 1\) (2-, 5-, 7-year notes issue on the last day of the month; DV01-weighted offering
  amount, known from the auction announcements) is above the median of the previous 12 months →
  larger return.
- **H-E2 (quarter ends)**: quarter-end months versus other months (balance-sheet window dressing
  versus index flow).
- **H-E3 (volatility)**: trailing 20-day realised volatility of the contract above its expanding
  median → larger dollar effect, same yield effect?
- **H-E4 (close window)**: the 15:00 → 16:00 return on \(E_m\) alone (the index close window),
  versus the same window on other days.

Robustness (reported, not in the family): by year; 2010-2014 versus 2015-2018; contract held
across the March/June/September/December roll months versus other months; 1.5-tick costs; FOMC
meetings or payrolls inside the window dropped.

## 5. Expectations written down now

The paper's futures numbers (1990-2018) imply about +17 price bps per month on ZN over the last
three days, about 2.7 bp of yield, against a cost of about 1.4 price bps. Its subperiod table shows
the effect smaller after 2015 but still significant. Our prior: development (2010-2018, inside the
paper's sample) should replicate; validation and holdout (after publication) are where it may
have decayed, as AUC-1 did.

## 6. Kill criteria (fixed now)

1. **Development:** mean net ≤ 0, or NW t < 2.0 → reject.
2. **Validation:** mean net ≤ 0 → reject.
3. **Placebo:** the other-days 3-day hold earns at least half the month-end mean with t ≥ 2 →
   reject (it is a long-duration premium, not a month-end effect).
4. **Holdout** (run once by Claude, only if 1-3 pass): mean net ≤ 0 → reject; otherwise
   `validated` if the holdout NW t ≥ 1.0, else `watch`.

## Amendments

**2026-11-30, after round 1 (`review_r1.md`).** All four studies found that the literal contract
rule cannot price 19 roll months; the fixes below were applied identically by every study in
round 2 and were not chosen to move the result (the literal 99-month number is +16.01, t 3.70; the
amended one is within a few pbps of it).

1. Trading days: a regular session that trades to at least 13:00 New York on its own date (Globex
   holiday half sessions and Good Friday sessions are not bond-market days and cannot be E).
2. Contract: the entry session's front, unless its first notice day (last business day of the month
   before its expiry month) is on or before the exit day; then the entry session's second contract.
3. A month with no entry or exit price in the chosen contract is excluded and listed.
4. Holm over 74 tests; deflated Sharpe with N = 74; 1.5-tick stress scales the tick only; placebo
   compares gross with gross.
5. H-E1 counts offerings of nominal notes and bonds auctioned on or before E+1 (announced at least
   four business days earlier, so public at entry); offerings of at least USD 1 billion.
6. The holdout decision is on the primary under amendments 1-3; a single merged implementation
   refinement from round 2 is reported on the holdout beside it and never decides the status.
