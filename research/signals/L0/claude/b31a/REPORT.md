# L0 batch 31 screen A (Claude): SETREV-1, CLOSE16-1, LDNFIX-1, SWEEP-1

Binding: `research/signals/L0/batch_2026-12-08_b31_clocks.md` and the card sections Rank 1, 2, 4
and 6 of `research/ideas/gap_scan_2026-12-08/CARDS.md`. Run id `claude-r0-20261208`, cost
`desk-v1` at USD 3k DV01 per order, stress one tick per side. Code `run_b31a.py`, tests
`test_run_b31a.py`. Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent
2023-2024, all read in one run and reported apart. Nothing dated 2025-01-01 or later is read.

## Rulings (written before any return was computed)

The files are silent on these points. Each ruling was fixed before the first run. The only data
read before writing them were tick-grid and volume-quantile checks (no price change was read).

1. **Clock.** `ts_event` is the bar start in UTC. It is converted to New York time with `zoneinfo`.
   px(T) = the close of the last front-contract bar that starts before T (the batch rule). A bar
   exists only if it traded, so a missing second means no trade, and the last trade carries.
2. **Named times.** "14:59:59" and "15:59:59" are read literally: px(14:59:59) uses bars starting
   before 14:59:59. The signal is then public at 15:00:00 (16:00:00). LDNFIX-1 uses px(L - 5 min)
   and px(L). SWEEP-1's event is public at t + 1 s.
3. **Stale prices.** A clock price is valid only if its bar starts within 300 s before the clock.
   Otherwise the session has no value for that card and is not eligible.
4. **Entry fill.** Entry = px(E) at the named entry time E. If the bar behind px(E) starts before
   the decision time (no trade between the decision and E), the fill is the first trade at or after
   E, within 60 s; else the trade is skipped. No fill ever uses a price printed before the decision.
   Exit = px(X). If the exit bar is not later than the entry bar, gross is zero.
5. **Front contract and rolls.** The front is `front_id` of `data/ref/v1/rolls_volume.parquet` for
   the session (chosen on the previous session's volume). Every price of a trade comes from that one
   contract in one session, so no trade crosses a roll. Roll sessions are kept.
6. **Session and date.** Every clock of the clock cards (10:55 to 16:59) is read on the New York
   calendar day equal to the CME `session_date`. For SWEEP-1 a session's bars run from 18:00 New
   York on the previous calendar day to 17:00 on the session date; any other bar of the session is
   dropped. (Checked on the bars: CME holiday trading, for example Martin Luther King Day, carries
   its own `session_date`.)
7. **Session list.** The trading sessions of a window are the ZN sessions with a front bar between
   08:20 and 15:00 New York on the session date and a last bar (before 17:00) that starts at or
   after 15:00. CME holiday and early-close sessions are therefore not sessions (ruling 8c). The
   same list is used for every root, for month-end counting and for the daily series.
8. **Common exclusions (all four cards).** (a) FOMC days: every date in `fomc_events.csv`. The
   scheduled ones are binding; unscheduled ones (8 dates, 2 on weekends) are also excluded as news
   days. (b) SIFMA early closes: 2018-2024 from `ustalpha.cashrv.windows.EARLY_CLOSES`; 2010-2017
   from the SIFMA rule (the Thursday before Good Friday, the Friday before Memorial Day, the day
   after Thanksgiving, and the last weekday before the observed July 4, Christmas and New Year
   holidays). A test checks that the rule reproduces the 2018-2024 list. Three unusual SIFMA days
   are added by hand: 2012-10-29 and 2012-10-30 (Hurricane Sandy) and 2018-12-05 (national day of
   mourning). (c) CME early closes from
   the bars: the last ZN front bar of the session date starts before 15:00. (d) Full-closure eves:
   the next weekday has no ZN session with a front bar between 08:20 and 15:00 (the HOL-1 rule; a
   CME holiday short session counts as open). (e) `configs/data_quality.csv`: 2014-10-03 (action
   `exclude`) and the `vendor gap` flag rows 2020-02-27, 2020-02-28 and 2020-06-30. The MDP 2 era flag (2010-2015) is not an
   exclusion: outright closes were checked on the tick grid in every root and year sampled (no
   off-grid price), so system-priced leg prints do not show as bad prices.
9. **Eligible sessions and z.** A session is eligible for a card (and root and clock) if it passes
   all of that card's exclusions and has a valid s. z = s / sd(s of the previous 60 eligible
   sessions), sample sd (ddof 1). The history may cross window edges (it is all in the past). No
   trade before 60 eligible sessions exist. The trade rule is |z| >= 2 inclusive; s = 0 never trades.
   s is measured in yield bp (price return x 10^4 / D, sign of the price change), so z is unchanged.
10. **Units.** Gross bp = side x 10^4 x (exit / entry - 1) / D with D = ZF 4.5, ZN 6.3, TN 8.4, ZB
    15, UB 22 (REL-1; TN as in XA-1). bp of yield per USD 3k DV01. Spreads: each leg at 3k DV01,
    P&L = sum of the legs.
11. **Costs.** Net = gross minus two desk-v1 orders per leg at USD 3k DV01 through
    `ustalpha.eval.desk_cost`. ZN, ZF and ZB come from `data/studies/l0b30/desk_cost.toml`. That
    file has no UB or TN, so UB and TN come from `data/studies/l0b11/desk_cost.toml`, the same
    desk-v1 table (the run checks that the shared roots are identical). Parameters are never written
    out. Stress: one tick per side plus USD 1.25 per contract per side (the tick-v1 fee), in bp at
    the entry price: tick / price x 10^4 / D per side. Ticks: ZF 1/128, ZN and TN 1/64, ZB and UB
    1/32 (checked on the bars: every sampled front close is on that grid and the smallest move is
    one such tick in every root and year).
12. **Month-end.** E = the last session of the calendar month in the session list (ruling 7).
    E-3..E are its last four sessions. CLOSE16-1 and LDNFIX-1 exclude E-1, E and the first session of
    the next month. SETREV-1's card does not exclude month-end, so its H1 keeps those days; E-3..E
    alone and H1 without E-3..E are reported. The z history of every month-end report uses the H1
    eligible history.
13. **Option-expiry Fridays.** The monthly Treasury option expiry: the last Friday that is at least
    two business days before the last business day of the month (US federal holidays). Report only.
14. **SETREV-1 S2.** Day's move dm = 14:55 price minus the previous session's 15:00:00 price of the
    same contract (px(15:00:00), as yield bp). On a session with no previous 15:00 price of the same
    contract, S2 has no value. OLS s = a + b dm on the previous 250 eligible S2 sessions (intercept
    included). The residual of the session and of the previous 60 eligible sessions use those same
    coefficients; z = residual / sd(previous 60 residuals). Side = -sign(residual).
15. **SETREV-1 report items.** Exits 15:05, 15:30, 16:00; latency 5 s (entry px(15:00:05)) and 60 s
    (px(15:01:00)); E-3..E alone; option-expiry Fridays alone. Spreads: UB-ZB and TN-ZN, long the
    first leg and short the second, each leg 3k DV01; s = the first leg's yield-bp change minus the
    second's over 14:55..14:59:59; z against its own 60-session history; side = -sign(s); two legs
    costed. TN starts 2016-01-12 (`data_quality.csv`: earlier TN rows are another contract).
16. **CLOSE16-1 operations.** Excluded: a Fed Treasury operation (`data/ops/fed_tsy_ops.csv`, any
    type) or a Treasury buyback (`data/ops/tsy_buybacks.csv`) with a close time after 15:30 that day.
    S1: ES front (rolls file) 1-minute bars, s_ES = px(16:00) - px(15:50) as a log return, with px
    by ruling 1 on 1-minute bars; z against the previous 60 eligible sessions with an ES value. A
    trade needs ZN |z| >= 2 and ES |z| >= 2; the side is still -sign(ZN s). Month-end report: the
    rule run on E-1, E and first sessions only.
17. **LDNFIX-1 clock.** L = 16:00 Europe/London converted to New York with `zoneinfo` on the
    session date. Mismatch days are the sessions where L is 12:00 (the tz database finds the US/UK
    daylight-saving gaps). Exclusions: E-1, E, first session of the month; a Fed operation that day
    with a close within 10 minutes of L (inclusive); a coupon auction announcement day (notes, bonds,
    TIPS and FRNs in `auctions.parquet`, `announcement_date`); Treasury buyback days from 2024-05-01.
    The z history is the series of s at each session's own L. S2: on mismatch days only, arm "12"
    is H1; arm "11" is the same rule at 11:00 New York with its own 11:00 history (the 11:00 series
    on every session) and the operation exclusion at 11:00.
18. **SWEEP-1 events.** Price change of second t = close(t) - close of the previous front bar in the
    session. Volume threshold: the 99.9th percentile (numpy linear) of the volume of all front bars
    (seconds that traded) in the same New York clock hour over the previous 20 eligible sessions.
    Event: volume >= threshold and |change| >= 2 ticks (ZN 2/64, ZF 2/128).
19. **SWEEP-1 windows.** Excluded event seconds, every session: within 5 min of 08:30 and of 10:00
    (blanket: most days carry an 08:30 or 10:00 release, and we hold no full calendar of non-BLS
    releases), 14:55-15:05, 18:00-18:05; on note and bond auction days (`treasury_auctions_notes_bonds.csv`)
    from 5 min before the closing time to 7 min after it (results come about 2 min after the close);
    within 5 min of a Fed operation close or a Treasury buyback close. FOMC days are excluded whole.
    Events at or after 16:50 are dropped (the exit would pass the 17:00 halt). The 30-minute rule
    runs from the last accepted event; rejected candidates do not block. Entry: px(t + 6 s), the last
    trade of second t + 5, decision at t + 1 s (ruling 4). S2: px(t + 61 s), decision t + 1 s. Exit:
    px(t + 600 s).
20. **Statistics.** Per-trade net and gross; per-trade iid t. Daily series: net summed per session,
    zero on the other sessions of the window. The decision t is mean / SE with SE = max(iid, NW lag
    10, NW lag 21) of the daily series. Holm over each card's H1, S1, S2 per window (two-sided
    normal p of the floored t), for information.
21. **L0 gates (development).** Floored t >= 2.0; net > 0 in 2 of 3 sub-periods (2010-06-07..2012,
    2013-15, 2016-18); mean gross >= 3x the desk round trip; validation MDE = 2.0 x sd(net per
    trade) / sqrt(4 x development trades per year) <= development mean net. Under 100 development
    trades: underpowered, and a card that passes every gate is "pass, underpowered: review".
22. **Book admission** (batch 16 plus this batch). Net > 0 in development and validation;
    development floored t >= 1.0; mean daily net without the five best days > 0 in each of the two
    windows; the largest calendar year <= 40% of development net and <= 60% of validation net;
    daily correlation with the EOM-1 proxy < 0.3 on pooled development and validation sessions;
    recent net > 0. Only H1 can be admitted. SETREV-1, CLOSE16-1 and LDNFIX-1 are one family: at
    most one is a candidate (the one with the higher development t if several pass).
23. **EOM-1 proxy.** Long ZN from px(15:00:00) of E-3 to px(15:00:00) of E, booked as daily 15:00
    to 15:00 returns on E-2, E-1 and E, each inside one contract (the previous session's 15:00 price
    of the same contract; zero if absent). Zero on other sessions. No cost (a proxy).
24. **Top-5 share.** The five best days' net as a share of the window's total net.

## Data checks

- Seal: the latest session loaded is 2024-12-31. No partition after 2024 was opened.
- Sessions 2010-06-07..2024-12-31 (ruling 7): 3,642. Excluded by the common rules: 198 (FOMC 122,
  SIFMA early 65, closure eves 40, data quality 2; they overlap). CME holiday and early-close
  sessions (111) are not in the list at all.
- CLOSE16-1: no Fed operation or buyback closed after 15:30 on any session, so that exclusion
  removes nothing.
- LDNFIX-1: 242 mismatch sessions (L = 12:00) in 2010-2024. Fed operations closed at about 11:00
  on 62-229 days a year in 2010-2014. With month-end and coupon announcement days also excluded,
  2012 and 2013 have no eligible LDNFIX trade, and only 55 development trades remain (the card
  guessed 90-100).
- SWEEP-1: 116,404 ZN and 201,167 ZF two-tick one-second moves were candidates before the volume,
  news and 30-minute filters.

## Results

Units: bp of yield per trade at USD 3k DV01. Net = after desk-v1 (two orders a leg). Cells:
trades, net bp/trade, floored daily t (per-trade iid t in brackets). "x RT" = development mean
gross over the desk round trip.

| arm | development | validation | recent | dev gross, x RT | L0 | book |
|---|---|---|---|---|---|---|
| SETREV-1 H1 (ZN) | 104, -0.03, -0.59 (-0.59) | 59, -0.33, -2.85 (-3.07) | 28, +0.32, +1.02 (+1.47) | +0.02, 0.4x | fail | no |
| SETREV-1 S1 (UB) | 107, -0.08, -1.49 (-1.52) | 62, -0.12, -1.18 (-1.18) | 30, -0.20, -2.10 (-2.36) | -0.04, <0 | fail | no |
| SETREV-1 S2 (residual) | 90, -0.07, -1.07 (-1.07) | 58, -0.25, -2.23 (-2.34) | 32, +0.12, +0.53 (+0.71) | -0.02, <0 | fail | no |
| CLOSE16-1 H1 (ZN) | 95, -0.13, -1.59 (-1.63) | 53, -0.06, -0.39 (-0.39) | 18, -0.31, -1.91 (-2.07) | -0.08, <0 | fail | no |
| CLOSE16-1 S1 (ES filter) | 15, +0.12, +0.35 (+0.36) | 9, -0.12, -0.26 (-0.33) | 4, -0.22, -0.67 (-0.62) | +0.17, 3.2x | fail | no |
| CLOSE16-1 S2 (UB) | 92, -0.03, -0.37 (-0.37) | 52, +0.21, +0.81 (+0.98) | 19, +0.07, +0.47 (+0.47) | +0.02, 0.4x | fail | no |
| LDNFIX-1 H1 (ZN) | 55, +0.06, +0.38 (+0.40) | 42, +0.11, +0.54 (+0.57) | 15, -0.22, -0.43 (-0.53) | +0.11, 2.0x | fail | no |
| LDNFIX-1 S1 (ZF) | 47, +0.26, +1.91 (+1.99) | 39, -0.00, -0.02 (-0.02) | 16, -0.42, -0.94 (-1.10) | +0.30, 7.5x | fail | no |
| LDNFIX-1 S2, 12:00 arm | 4, -0.21, -1.48 | 7, -0.32, -0.46 | 4, -1.46, -0.97 | - | info | - |
| LDNFIX-1 S2, 11:00 arm | 2, -1.20, -0.69 | 6, +0.08, +0.11 | 0 | - | info | - |
| SWEEP-1 H1 (ZN) | 3,392, +0.01, +1.03 (+0.97) | 1,888, -0.06, -3.09 (-3.04) | 915, -0.02, -0.63 (-0.65) | +0.07, 1.2x | fail | no |
| SWEEP-1 S1 (ZF) | 2,914, -0.02, -1.22 (-1.24) | 2,266, -0.05, -2.21 (-2.69) | 1,506, -0.01, -0.53 (-0.57) | +0.02, 0.6x | fail | no |
| SWEEP-1 S2 (entry t+60 s) | 3,395, -0.01, -1.01 (-0.94) | 1,889, -0.06, -3.16 (-3.19) | 916, -0.04, -1.26 (-1.32) | +0.04, 0.8x | fail | no |

Cost stress (one tick per side plus fees): every arm is negative in every window. For example
SETREV-1 H1 -0.40 / -0.69 / -0.10 bp, SWEEP-1 H1 -0.36 / -0.43 / -0.45 bp per trade.

### SETREV-1 (fade the 14:55-15:00 push, 15:00:30 to 15:15)

- Development: no effect. Gross +0.02 bp (0.4x the round trip). Sub-periods -0.03, -0.08, +0.00.
  Years alternate in sign. Long and short both lose slightly.
- Validation: the push continues after 15:00. Net -0.33 bp, t -2.85 (Holm p 0.013). 2019 (-0.81)
  and 2022 (-0.53) carry it. So in 2019-2022 the settlement push was information or momentum, not
  pressure that comes back.
- Recent: +0.32 bp, t 1.02, but 2023 alone (11 trades) is 98% of it.
- Report items. Exits: 15:05 +0.03 / -0.20 / +0.03; 15:30 -0.18 / -0.22 / +0.12; 16:00 -0.27 /
  -0.03 / +0.11 (net, dev / val / recent). Latency 5 s: +0.00 / -0.28 / +0.36; 60 s: -0.05 / -0.31
  / +0.25. Month-end E-3..E alone: 37 / 15 / 3 trades, -0.10 / -0.50 / -0.28. H1 without month-end:
  +0.00 / -0.27 / +0.40. Option-expiry Fridays: 4 development trades, none later.
- Spreads (two legs, net): UB-ZB 99 / 52 / 20 trades, -0.06 (t -2.85) / +0.10 / -0.02; TN-ZN 33 /
  45 / 19 trades, -0.04 / -0.04 / -0.09. Neither clears its two-leg cost.
- S1 (UB) loses in all three windows. S2 (residual on the day's move) loses in development and
  validation; removing the day's momentum does not reveal a give-back.

### CLOSE16-1 (fade the 15:55-16:00 push, 16:00:30 to 16:45)

- Development gross is negative (-0.08 bp): the 16:00 push is not given back; if anything it
  continues. 95 trades (under 100: underpowered). Validation -0.06, recent -0.31.
- Exits 16:15 and 16:59 also lose in every window. Month-end days alone (information only) lose
  more: -0.22 / -0.48 / -0.43 bp.
- S1 (only when ES also moved |z| >= 2): 15 development trades, +0.12 bp, t 0.35; 2011 alone
  drives it; validation and recent negative. S2 (UB): negative in development, positive but not
  significant later.

### LDNFIX-1 (fade the push into London 16:00, L+30 s to L+30 min)

- Development +0.06 bp net (gross 2.0x the round trip), t 0.38, on 55 trades. 2011 (5 trades) is
  89% of development net. Without the five best days the mean is negative.
- Validation +0.11 bp (t 0.54), recent -0.22.
- S1 (ZF) is the best development number of the batch: +0.26 bp, t 1.91, gross 7.5x the round
  trip, positive in all three sub-periods and no year above 21%. It fails L0 on t (< 2) and on
  power (47 trades; validation MDE 0.38 bp > 0.26). Validation is flat (-0.00) and recent
  negative (-0.42), so it does not hold out of sample.
- S2, the falsification test: too few trades to read (4 + 7 + 4 on the true 12:00 clock, 2 + 6 + 0
  at 11:00). The true clock loses in all windows. Nothing here says the effect moves with London.

### SWEEP-1 (fade one-second sweeps, t+5 s to t+10 min)

- Development: +0.012 bp net on 3,392 trades (t 1.03). Gross +0.07 bp is only 1.2x the round
  trip. The gain sits in 2010-2012 (+0.035) and is zero after (2013-15 -0.000, 2016-18 -0.003).
- Validation -0.06 bp (t -3.09), recent -0.02. Sweeps are no longer given back after 2013.
- Waiting 60 s (S2) turns development negative (-0.01). ZF (S1) loses everywhere.

### Correlations (daily net, zeros on no-trade days)

On pooled development and validation: SETREV-1 vs CLOSE16-1 -0.00, SETREV-1 vs LDNFIX-1 +0.04,
CLOSE16-1 vs LDNFIX-1 +0.06; with SWEEP-1 at most +0.06. With the EOM-1 proxy: SETREV-1 +0.03,
CLOSE16-1 +0.01, LDNFIX-1 +0.01, SWEEP-1 -0.07. The three clock cards rarely trade on the same day
(8-17 shared days in 13 years), so the "one family" link is in mechanism only, not in P&L. In
recent, SETREV-1 vs LDNFIX-1 is -0.52, but on 4 shared days.

## Verdicts

- **L0:** no arm passes. All H1s fail the t gate and the 3x gross gate. CLOSE16-1 and LDNFIX-1 H1
  are also underpowered (under 100 development trades).
- **Book admission:** no H1 is a book candidate, so the family rule picks none. SETREV-1 and
  CLOSE16-1 fail net > 0 in development and validation. LDNFIX-1 passes net > 0 in both but fails
  t >= 1, the best-five test, the year-share caps and recent net > 0. SWEEP-1 passes the
  development checks except the year cap but loses in validation and recent. All EOM-1
  correlations are below 0.1.
- **Recent net > 0:** SETREV-1 H1 only (+0.32, carried by 2023).
- **What was learned:** benchmark pushes at 15:00 and 16:00 are not given back in ZN. In 2019-2022
  the 15:00 push continued (t -2.85 for the fade). One-second sweeps reverted a little before 2013
  and not since. The London-clock fade is too thin to test once Fed-operation days are removed.
