# L0 batch 31, MMF397-1: do notes richen as they cross 397 days to maturity? (screener C)

Screener C (Claude background agent), run id `claude-r0-20261208`, cost `desk-v1` at USD 3k DV01 per
order. Rules: `research/signals/L0/batch_2026-12-08_b31_clocks.md` and
`research/ideas/gap_scan_2026-12-08/CARDS.md`, section "Rank 3. MMF397-1". Code: `run_b31c.py`
(sha256 recorded in `trials.jsonl`); tests: `test_run_b31c.py`; every number: `results.json`.
Written without reading screener D's folder (`b31d`).

**Verdict: rejected at L0.** H1 loses money in development (-0.49 bp per event, date-clustered t
-1.73) and in recent (-0.47, t -0.88); only validation is positive (+0.74, t 1.66), and that comes
from 2021 and from crossings near month-end. Neither secondary passes. No variant is a book candidate.

## Rulings (fixed in the script before any return was computed)

The rule text was silent on these points. The rulings were saved to `results.json` with the event
counts before the first simulation ran.

1. **Data and seal.** Each window is read separately through the `ustalpha.cashrv` readers:
   FedInvest prices (only year partitions up to the window's end), SOFR/EFFR from the library's
   financing reader (`data/funding/nyfed_rates`; `data/macro/sofr.csv` is not needed), and ZF
   15:00-15:30 minute marks, used only for the EOM-1 correlation. The security master gives terms
   only. The auction table is read only for bill CMB flags, up to the window end. Nothing dated
   2025-01-01 or later is read. The script asserts this per dataset, and a test checks it. The last
   dates read were 2020-12-31, 2022-12-30 and 2024-12-31.
2. **Universe.** Every master nominal note or bond (TIPS, FRNs and bills excluded; no callable bond
   falls in range), with X = maturity - 397 calendar days. A crossing belongs to the window that
   contains X.
3. **"Session X-10" on the FedInvest calendar.** s0 is the first FedInvest price date on or after X;
   when X falls on a weekend or holiday, s0 is the next session. Entry is the 10th price date before
   s0 and the H1 exit is the 5th after it. An entry on an early-close day (14:00 close, so the 15:30
   mark is stale) moves back to the previous full session. A due exit on an early close moves to the
   next full session. The library exit rule then applies: the first full session with EOD marks for
   both legs; if none is spike-free within three sessions, the exit is forced on the third.
4. **Window edges.** A crossing is traded only if its entry and exit both lie in its own window.
   Development dropped 6 crossings (3 at each edge); validation and recent dropped 5 each.
5. **Which marks.** Fills are at `eod_px`, the 15:30 New York market, on the entry and exit
   sessions. The trade is fixed by the security master years ahead, so no price enters the
   decision. The EOD value is released at 13:00 on the next price date and is used only as the
   historical record of the 15:30 fill. At entry, every leg must pass the library spike rule: a
   `buy_px` released by 15:30, and EOD and BUY yields within 10 bp of each other. Otherwise there is
   no trade. The 11:30 survey mid (`buy_px`, released 13:00 the same day) is reported only as a
   sensitivity on the pure yield-change statistic.
6. **Neighbour n (H1, S2).** The candidates are nominal notes and bonds maturing at least 25 days
   before c; n comes from the latest such maturity. Several CUSIPs often mature that day, for example
   old 2-, 5- and 7-year notes at month-end. Ties go to the latest original issue date (the youngest
   and normally most liquid issue), then to CUSIP. The first candidate in that order with a valid
   entry mark is used. If none of them has one, there is no trade; the rule never steps further
   back. n has always crossed its own line at least 25 days before X, so before the entry; the script
   asserts this. The hedge is DV01-matched at entry. In practice the n-c maturity gap is 28-31 days.
7. **S1 bill.** The bill must be regular, have a valid entry mark and mature after the H1 exit. The
   one chosen matures nearest X + 1 calendar year; ties go to the earlier maturity, then CUSIP.
   "Regular" means the bill's original auction was not a cash-management bill, as in batch 20b.
   This uses the auction table, not the master's CMB flag: the master flags any bill ever reopened
   as a CMB, which would wrongly exclude the newest 52-week bill. The bill's EOD yield and DV01 use
   T+1 settlement (fedinvest.md correction of 2026-12-08); its BUY and SELL yields are same-day.
   At entry, no bill exists that matures a full year after X. So the hedge is the newest 52-week
   bill, maturing 15-44 days before X + 1 year in development and validation (once 177 days in
   recent). That is about two months before c's maturity (median 61 days).
8. **S2.** Same pair and entry as H1, but the exit is due at s0 (the window X-10 to X).
9. **Accounting.** The `ustalpha.cashrv.pnl` library handles accounting: daily EOD mark-to-market,
   coupons and T+1 settlement on the bond calendar. Financing is ACT/360 at SOFR general collateral
   (EFFR before 2018-04-02). The short leg earns general collateral, with no specials. P&L is in
   yield bp per unit of USD 3k main DV01.
10. **Costs and stresses.** Four `desk-v1` orders per pair, every leg in the 2-year cash bucket.
    That is the nearest bucket for every leg, bills included, as the card says. The 2x stress
    doubles every order cost. The specials stress charges every short leg an extra 10 bp a year on
    its entry dirty price for each financed night (ACT/360), through the library's short-fee hook.
11. **Events and errors.** A trade is one crossing; its cluster is its s0 date. The headline
    "bp/event" is the mean over dates of each date's equal-weighted trade mean, and its t is that
    mean over (sd across dates / sqrt(dates)). Also reported: the per-trade mean with a CR1
    cluster-robust t by date, and the daily-ledger t. The daily ledger sums open trades every
    session; its SE is max(iid, NW10, NW21) over all window sessions, with flat days counted as zero.
12. **L0 gates (development).**
    - (a) Mean > 0, with date-clustered t >= 2 and daily-ledger t >= 2. Both are required, because
      adjacent dates' holds overlap.
    - (b) Date-mean net > 0 in at least two of 2018-2020.
    - (c) Mean gross per trade >= 3x the realised round trip.
    - (d) Validation MDE <= development mean, where MDE = 2 x development sd across dates /
      sqrt(validation dates).
    - (e) At least 100 development trades (crossings).
13. **Book admission (batch 16) plus batch 31's recent check.** All of these must hold:
    - Net > 0 in development and in validation.
    - Development t >= 1 (both t's).
    - Daily mean without the five best days > 0 in each window.
    - No calendar year above 40% of development net, or above 60% of validation net.
    - Correlation with an EOM-1 replica (long the ZF front at 3k DV01 from ME-3 to ME, 15:30 marks)
      below 0.3, both full-sample and on joint active days, in development and in validation.
    - Net > 0 in recent.
14. **Diagnostics (no gate).**
    - Events with s0 within two sessions of a month's last session, reported apart.
    - Top-5 share: the share of total net P&L from the five best dates (blank when the total is not
      positive).
    - An impulse path of the EOD yield spread (c minus hedge), zero at entry.
    - A one-session delay check.
    - A level exposure check.
    - Holm over S1 and S2.

## Events

| window | crossings with X in window | tradable sessions | dates (s0) | no neighbour (spike rule) | H1/S2 trades | S1 trades |
|---|---:|---:|---:|---:|---:|---:|
| development 2018-2020 | 161 | 155 | 70 | 5 (March 2020) | 150 on 68 dates | 150 on 68 dates |
| validation 2021-2022 | 105 | 100 | 46 | 0 (6 c-leg spikes) | 94 on 45 dates | 94 on 45 dates |
| recent 2023-2024 | 105 | 100 | 46 | 3 (March 2023) | 93 on 45 dates | 93 on 45 dates |

The crossing counts match the card (161/72, 105/48, 105/48). About 60% of crossings have s0 within
two sessions of a month-end: maturities at month-end cross at month-end.

## Results (yield bp per event at USD 3k DV01 per leg; t clustered by date)

Round trip: about 0.07 bp per trade (four 2-year-bucket orders). Costs are tiny next to the
noise, so gross and net differ little.

| variant | window | trades / dates | gross | net | t (dates) | t (CR1) | daily t | net 2x cost | net 10 bp specials | top-5 share |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| H1 pair, X-10 to X+5 | development | 150 / 68 | -0.43 | **-0.49** | -1.73 | -1.56 | -0.50 | -0.56 | -1.09 | n/a |
| | validation | 94 / 45 | +0.80 | **+0.74** | 1.66 | 2.02 | 0.45 | +0.67 | +0.14 | 0.80 |
| | recent | 93 / 45 | -0.40 | **-0.47** | -0.88 | -0.22 | -0.08 | -0.54 | -1.09 | n/a |
| S1 bill hedge | development | 150 / 68 | +0.13 | **+0.06** | 0.16 | 0.17 | 0.08 | -0.01 | -0.58 | 7.7 (total near zero) |
| | validation | 94 / 45 | -2.65 | **-2.72** | -2.26 | -2.10 | -1.58 | -2.78 | -3.36 | n/a |
| | recent | 93 / 45 | -1.75 | **-1.82** | -2.18 | -2.78 | -1.36 | -1.88 | -2.47 | n/a |
| S2 pair, X-10 to X | development | 150 / 68 | -0.22 | **-0.29** | -1.02 | -0.45 | -0.18 | -0.36 | -0.69 | n/a |
| | validation | 94 / 45 | +0.33 | **+0.26** | 0.60 | 0.13 | 0.03 | +0.19 | -0.14 | 10.6 (total near zero) |
| | recent | 93 / 45 | -0.12 | **-0.19** | -0.37 | 0.30 | 0.11 | -0.26 | -0.60 | 4.1 |

By year (net bp per event, by the year of s0):

| variant | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---:|---:|---:|---:|---:|---:|---:|
| H1 | -0.07 | -0.77 | -0.64 | +1.35 | +0.09 | -1.31 | +0.26 |
| S1 | +0.27 | -0.27 | +0.21 | +0.03 | -5.59 | -2.35 | -1.35 |
| S2 | -0.28 | -0.31 | -0.28 | +0.60 | -0.10 | -0.71 | +0.26 |

## Gates

| variant | L0 t | L0 2 of 3 years | L0 gross 3x | L0 validation MDE | L0 >= 100 trades | passes L0 |
|---|---|---|---|---|---|---|
| H1 | fail | fail (0 of 3) | fail (gross < 0) | fail | pass (150) | **no** |
| S1 | fail | pass (2018, 2020) | fail (+0.13 vs 0.07 round trip) | fail | pass | **no** |
| S2 | fail | fail (0 of 3) | fail | fail | pass | **no** |

Book admission and the recent check:

| variant | dev net > 0 | val net > 0 | dev t >= 1 | ex best 5 days > 0 (dev / val) | year caps (dev / val) | EOM-1 r < 0.3 (dev / val) | recent net > 0 | book candidate |
|---|---|---|---|---|---|---|---|---|
| H1 | no | yes | no | no / no | no / no (2021 = 91%) | yes / yes | no | **no** |
| S1 | yes (+0.06) | no | no | no / no | no / no | yes / yes | no | **no** |
| S2 | no | yes | no | no / no | no / no | yes / no (joint 0.34) | no | **no** |

Correlation with EOM-1 is low throughout. For H1 it is 0.02 full-sample and 0.05 on 130 joint days
in development, and 0.10 and 0.28 in validation. Holm-adjusted one-sided development p is 0.93 for
both S1 and S2.

## What the diagnostics say

- **No richening at the line.** In development, the mean EOD spread of c over n moves the wrong
  way: c cheapens by +0.2 to +0.4 bp from entry through X+10. In validation it is flat to X
  (+0.28) and then falls (-0.42 at X+5): the only window where c richens, and only after X. In
  recent it cheapens again (+0.39 at X, +0.54 at X+5). The bands are about +/-0.3 to 0.6 bp. The
  card's plausible 0.5-1.5 bp anticipation (S2) is not there in any window.
- **Survey marks.** The pure yield change -(dy_c - dy_n) is -0.48 bp per event (t -1.6) at the 15:30
  marks in development, and -0.06 bp (t -0.24) at the 11:30 survey mids. In recent the 11:30 version
  is -1.35 bp (t -2.97). Neither clock shows richening.
- **Validation's positive H1 is narrow.** 2021 gives +1.35 bp per event and 91% of validation net;
  2022 gives +0.09. Crossings near month-end give +1.18 bp (t 2.12) and the others +0.28 (t 0.40).
  Without the five best days, validation's daily mean is negative. In recent the near-month-end
  group is again positive (+0.86, t 1.64) and the others negative (-1.75, t -2.05). In development,
  however, near-month-end crossings are negative (-0.30). This split was not a registered rule, so
  it decides nothing.
- **The bill hedge (S1) is a curve position, as IDXOUT-1 warned.** The bill matures about two months
  before c, so S1 carries a front-end slope bet. It is flat in development (+0.06) and loses heavily
  in the 2022-2024 hiking years (-5.6 bp per event in 2022). Its level beta in recent is -0.11 bp
  per bp (t -5). Swapping the note hedge for a bill does not reveal an eligibility effect.
- **Delay and exposure.**
  - Entering one session later gives H1 gross of -0.10 (dev), +1.00 (val) and +0.48 (recent) bp per
    trade, matching each window's sign.
  - H1's beta to the neighbour's own yield change is about +/-0.03 bp per bp (|t| about 2, with
    opposite signs in development and validation): no material level loading.
- **The daily-ledger t is much smaller than the date t** (validation H1: 0.45 against 1.66). Daily
  EOD mark noise reverses from one day to the next, and the iid term of the SE floor counts it in
  full. Rejection does not depend on this: development is negative on every measure.

## Limits

- Specials are unknown. Short legs earn general collateral; at a flat 10 bp specials charge, every
  variant is worse.
- **Power is below the card's prior.** The realised sd of the H1 event P&L across development dates
  is 2.35 bp, against the card's prior of 0.8. The MDE is therefore about 0.57 bp on 68 development
  dates and 0.70 bp on 45 validation dates, not 0.19. An effect at the low end of the card's
  plausible 0.5-1.5 bp could be missed. However, the development point estimate is negative
  (-0.49), so even a large positive effect is not supported.
- The tie break among same-maturity neighbours (youngest issue) is a ruling. A different neighbour
  (older 5y or 7y) could give a different pair spread path. It would not change the sign of the
  impulse path, which shows no richening against the youngest neighbour.
