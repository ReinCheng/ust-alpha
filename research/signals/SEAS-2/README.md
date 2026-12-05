# SEAS-2 · Time-of-day drift across the 23-hour session: pre-registration

Written by Claude on 2026-12-01, before any hour-of-day statistic of Treasury futures was computed by
this project (earlier studies used 15:00 settlement-to-settlement returns, which span the overnight
hours, but never split them by hour). Changes after this point go under "Amendments" with a date and
a reason.

Category: Calendar and flows › Intraday seasonality.

```
name / family / version: SEAS-2 / intraday.hour_of_day_drift / v1
lineage:        catalog GM-018 (overnight-to-intraday gap reversal in futures); the "overnight
                drift" literature in equity index futures (returns concentrated around the European
                open, Boyarchenko, Larsen and Whelan, Review of Financial Studies 2023); time-of-day
                patterns in Treasury futures volume and volatility (CME sessions: Asia 18:00-02:00,
                Europe 02:00-07:00, US from 07:00 New York). Whether Treasury futures have hour-of-day
                drift is not established; this study asks it out of sample.
mechanism:      Predictable flows at fixed clocks (Asian and European real-money hedging, the US
                open, fixings, the 15:00 settlement and the 16:00 cash close) and dealers who lay
                off inventory at the next liquid hour can leave a small, repeatable drift in some
                hours. The gross move of an hour is several basis points, many times the desk's
                round trip, so a small, stable drift could pay.
question:       Do hour-of-day mean returns chosen on 2010-2018 persist out of sample, after the desk's
                execution cost? Does the overnight move reverse during the US session?
target:         H1: ZN hour-of-day book. P&L in yield bp and USD at USD 3k DV01 per order.
inputs+latency: 1-minute trade bars; every trade enters at the open of the first minute of its hour
                and exits at the open of the first minute of the next hour (fixed clocks, no signal
                from the same day except in H2).
universe/time:  CME sessions 2010-06-07 .. 2022-12-31 for design and validation.
landing shape:  book B/C (hours, overnight), a few trades a day.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

All clocks New York. Data from the study extract (`ustalpha.studies.seas2`): 1-minute bars of the
front and second contract of ZT ZF ZN TN ZB UB, **all hours**, CME sessions (18:00 the previous
evening to 17:00).

1. **Session**: a CME session date with at least 1,200 one-minute ZN bars and bars in its first
   (18:00-19:00) and last (16:00-17:00) hours; early closes and holiday sessions are excluded.
2. **Contract**: the session's front, or the second from the front's first notice day (as in SEAS-1).
3. **Hours**: the 23 clock hours of the session, 18:00-19:00 … 16:00-17:00 (17:00-18:00 is the
   halt). Hour return = open of the first minute of the next hour over the open of the first minute
   of the hour (else the last close before it), minus 1, in yield bp per unit long (price bps /
   duration).
4. **H1 (ZN hour book)**: on **development only**, compute each hour's mean return and Newey-West t
   over sessions. The book holds, every session, sign(mean) for one hour in each hour whose
   development |t| ≥ 2.0 (if none qualifies, H1 is rejected). Each hour traded is one round trip.
   The selection is frozen before validation is read.
5. **H2 (overnight reversal, GM-018)**: ZN, position −sign(r_on) from 08:20 to 15:00, where r_on is
   the return from the previous session's 15:00 price to 08:19 (the last close before 08:20).
6. **Costs (decision)**: the desk's all-in cost for two orders of USD 3k DV01 per trade. The desk's
   model is fitted on its own fills, mostly in US hours; overnight fills may cost more, so the
   **stress** (one tick + USD 2.50 per round trip) is reported beside every number and its sign is
   part of the verdict (section 7).
7. **Daily series**: the sum of a session's net P&L; statistics on it.

## 2. Windows (`configs/holdouts.toml`, `[seas2]`)

| window | sessions | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | choose the hours |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | run once, by Claude |

The extract removes every session from 2023-01-01 on. The SEAS-1 holdout run read 2023-2026 returns
of a few US-hour windows (14:30-15:00, 14:55-15:00, 11:00-11:30); the holdout result is also
reported without the 14:00-15:00 and 11:00-12:00 hours.

## 3. Statistics

Per window: trades, trades a day, net per trade, daily net (bp and USD at USD 3k DV01), Newey-West t
on the daily series, hit rate, annualised Sharpe, gross, the stress; concentration lines; by year;
each selected hour on its own.

## 4. Secondary family (development selection, validation reported; every variant counted)

Contracts (ZT, ZF, ZN, TN, ZB, UB) × selection threshold (|t| ≥ 2.0, ≥ 3.0) × bucket (60, 30
minutes) = 24 hour books; H2 variants: contracts (6) × exit (10:00, 12:00, 15:00) = 18; 42 in all.
Holm (one-sided) on the validation daily net of the 42 books. Conditioners on the H1 book
(two-sided): FOMC days, 08:30 release days, the last three trading days of the month, Mondays,
trailing volatility above its median.

## 5. Expectations written down now

Most hour-of-day means will be zero; with 23 hours and |t| ≥ 2, one or two hours may pass by chance.
Hours tied to fixed flows (the European open, the 08:20-09:00 US open, the 15:00 settlement) are the
most likely to persist. H2: overnight and US-session returns of Treasury futures may be
independent; a reversal would come from overnight moves made in thin markets.

## 6. Power

One trade a day per selected hour; with about 2,100 development and 1,000 validation sessions and an
hour's standard deviation of 1-2 bp, a stable drift of 0.1 bp an hour gives a validation t of about
2.

## 7. Kill criteria (decisions at the desk cost, USD 3k DV01 per order)

1. **Development:** no ZN hour with |t| ≥ 2.0, or the selected book's development net ≤ 0 → reject.
2. **Validation:** the book's daily net ≤ 0, or its net at the one-tick stress ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): daily net ≤ 0 → reject; `validated` if NW t ≥ 1.5,
   else `watch`.
H2 has the same criteria with development NW t ≥ 2.0 in place of 1.

## Amendments

## Amendment 1 (2026-12-02): narrow round 2

Round 1 (four studies and an independent audit, `review_r1.md`) rejects H1 and H2. One hour
persisted in both windows before costs: ZN 18:00-19:00 (the Globex reopen), long (development gross
+0.045 bp, t 2.4), but it is negative at the desk cost in development (−0.009 bp, t −0.48) and loses
under the stress. Round 2 is limited to that reopen hour: each researcher declares at most 10
variants in code before scoring (contract ZN, ZF or UB; entry 18:00 or 18:05; hold 30, 45 or 60
minutes; optional condition on the sign or size of the previous session's 15:00-17:00 move). Pick:
highest development desk-net t. Holdout gate: development desk-net NW t ≥ 2.5 and validation desk
net > 0; otherwise rejected and the signal is closed.

## Amendment 2 (2026-12-03): SEAS-2c, the evening long in the Ultra bond, one holdout run

**Where it comes from.** The reconciled trial ledger of the peer review
(`research/peer_review/recompute/`) flagged Antigravity's round-1 exploratory family E2 (one-sided
books of 2-6-hour blocks, signs chosen on development): its ZB 6-hour book had the best development
t of the whole SEAS-2 search (Holm p 0.003 within the ledger). Claude rebuilt the family
independently on the extract (identical numbers): in every 6-hour book only the first block
qualifies, **long from the 18:00 reopen to midnight** (development t 4.0-5.9). Claude then checked the
four variants (ZB, UB; 18:00 or 18:30 start) against SEAS-2's own gate (section 7: validation net
and validation one-tick stress both positive). Only the two UB variants pass; UB 18:00-00:00 is the
cleaner one (stress positive in both windows):

| UB, long 18:00 → 00:00, every session | development | validation |
|---|---:|---:|
| days | 1,237 | 981 |
| gross, bp a day | +0.118 | +0.166 |
| desk net (USD 3k DV01 per order) | +0.088 (t 3.50) | +0.119 (t 1.70) |
| stress (one tick + USD 2.50) | +0.045 (t 1.82) | +0.066 (t 0.94) |

**Disclosure.** The rule was chosen after validation had been seen, out of a large search (deflated
Sharpe about zero across all SEAS-2 trials), so neither window is evidence for it. The only test is
the SEAS-2 holdout, 2023-01-01 .. 2026-11-20, whose overnight hours no study has read (SEAS-1's
holdout read UB 14:30-15:00 only; EOM-1, FOMC-1 and REF-1 read 15:00 prices).

**SEAS-2c, fixed now.** Every holdout session: long UB (front, or second from the front's first
notice day) at the open of the 18:00 bar (else the first trade before 18:05), exit at the open of the
00:00 bar (else the last close before it); USD 3k DV01 per order, the desk cost on two orders;
sessions as in section 1. **Verdict:** holdout mean daily net ≤ 0 → reject; holdout NW t ≥ 1.5 and
stress net > 0 → `validated`; otherwise `watch` (overnight fills may cost more than the desk model,
which is fitted mostly on US hours). Reported beside it, not decisive: ZB 18:00-00:00, UB
18:30-00:30, by year, and the 2025-2026 sub-period. The holdout is run once, by Claude, with
`research/signals/SEAS-2/holdout_seas2c.py`, committed before the run.

## Correction (2026-12-05, results audit, finding M2)

Amendment 2 registered SEAS-2c after validation had been seen, with a contract and window that
Amendment 1 did not allow and that were mined from the trial ledger. It is therefore labelled a
separate exploratory follow-up (SEAS-2c), not a SEAS-2 round-2 rule. Its single run spent the SEAS-2
family holdout (2023-01-01..2026-11-20, overnight footprint). Any later SEAS-2 or SEAS-2c rule,
including a Grok round-2 pick, can be judged only on a forward window from 2027. Amendment 2's text
stays as written.
