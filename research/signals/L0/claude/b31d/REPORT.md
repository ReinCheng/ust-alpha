# L0 batch 31, MMF397-1: second independent screen (Claude agent D)

Run id `claude-r1-20261208`, cost `desk-v1` (USD 3k DV01 per order, 2-year cash bucket for every leg).
Code `run_b31d.py` (sha256 in `results.json` and every `trials.jsonl` row); tests `test_run_b31d.py`.
Written from the card text and the batch file alone, blind to the other MMF397-1 screen (`b31c`).
Aggregates only; no prices.

**Verdict: MMF397-1 is rejected at L0 and is not a book candidate.** H1 (long the crossing note
against the next-earlier note) loses money in development (net -0.38 bp per event, t -1.29) and in
recent (-0.31, t -0.60). The bill-hedged check S1 earns a little in development (+0.46, t 0.93) but
loses heavily in 2022 (validation -2.66, t -2.37) and in recent (-1.50, t -1.76). Like IDXOUT-1's
ZT hedge, the bill hedge is a front-end curve position, not an eligibility effect. The anticipation
window S2 is flat to negative in all three windows. No note richens as it crosses 397 days.

## Rulings (written to `results.json` before any trade was simulated)

The full text is in `results.json` ("rulings"). In short:

1. **Data and seal.** Each window is read through `ustalpha.cashrv` (FedInvest by year partition and
   date; SOFR/EFFR; bond calendar). The security master is filtered to first auction on or before
   the window end; only maturity, type, coupon, call date and issue date are used. Latest price date
   loaded: 2024-12-31; latest rate date: 2024-12-30. A test asserts nothing from 2025 was loaded.
2. **Crossings.** Every non-callable fixed-coupon note or bond; X = maturity - 397 days; window by
   the calendar date of X (this reproduces the card's 161/72, 105/48 and 105/48 counts). X0 = first
   FedInvest session on or after X. Crossings with the same X0 are one event.
3. **Window edges.** Entry due X0-10, exit due X0+5 (H1, S1) or X0 (S2), counted in survey sessions.
   No trade spans two windows (crossings near window starts and ends are dropped as "edge").
4. **Marks.** Execution at `eod_px`. A mark is usable if the 13:00 survey price exists and the
   batch-18b spike rule holds (|eod yield - survey yield| <= 10 bp). Notes settle T+1; bills are
   priced T+0 (FedInvest convention) and a bill's eod before a full market closure is not used
   (the pre-holiday bill distortion found in batch 20b).
5. **Entry.** First of X0-10, X0-9, X0-8 that is not an early close and where the crossing note and
   a hedge have usable marks (moving forward keeps the decision causal).
6. **Exit.** The due session or the next three with usable marks for both legs; else the first with
   an eod price (forced; two forced exits in total, both S2 development).
7. **Note hedge (H1, S2).** Latest maturity at least 25 days before the crossing note's, usable on
   the entry session; ties to the most recent issue. Bonds count as hedges. The gap was 31 days in
   every trade.
8. **Bill hedge (S1).** Regular (non cash-management) bill nearest X + 365 days that matures after
   the last possible exit. No bill outstanding at entry matures that late, so the chosen bill is the
   longest one: median 59-61 days shorter than the note, at most 74.
9. **P&L.** Long the crossing note, short the hedge, each USD 3k DV01 at entry. Each leg: dirty price
   change + coupons - ACT/360 financing at SOFR (EFFR before 2018-04-02) on the entry dirty price;
   the short earns general collateral. In bp of yield per unit DV01.
10. **Costs.** Four desk-v1 orders per trade at the 2-year bucket. Stresses: all costs doubled; the
    short leg charged 10 bp a year (specials).
11. **Statistic.** Decision on the carry-inclusive P&L. An event is the equal-weight mean of its
    crossings; t = mean / (sd / sqrt(events)), which clusters by date. The card's pure yield-spread
    change, a crossing-level CR1 cluster t and a Newey-West (lag 2) event t are reported beside it.
12. **L0 gates** (PROCESS section 1, development): t >= 2; net positive in 2 of 2018-2020; gross >= 3x
    round trip; validation MDE <= development mean. Underpowered = fewer than 100 development events
    (dates; 70 here), so the card could not pass L0 on t alone in any case.
13. **Book admission** (batch 16) plus the recent rule. EOM-1 is proxied in cash: long the note nearest
    5 years to maturity from three sessions before month-end to month-end, unhedged (no futures data
    in this brief; batch 18's C0 found this replica correlates 0.99 with ZF).
14. **Diagnostics** (no gate): by year, events near month-end apart, level exposure, impulse path.

## Results per variant and window

Events are X0 dates; crossings are trades. Net and gross in bp per event; t clustered by date.

| variant | window | events (crossings) | gross | net | t | net 2x cost | net with 10 bp specials | top-5 share | net without best 5 |
|---|---|---|---|---|---|---|---|---|---|
| H1 note hedge X-10..X+5 | development | 70 (153) | -0.32 | -0.38 | -1.29 | -0.45 | -0.98 | n/a (total < 0) | -0.77 |
| | validation | 46 (97) | +0.40 | +0.33 | +0.67 | +0.26 | -0.26 | 200% | -0.37 |
| | recent | 46 (97) | -0.24 | -0.31 | -0.60 | -0.38 | -0.92 | n/a | -0.88 |
| S1 bill hedge X-10..X+5 | development | 70 (153) | +0.53 | +0.46 | +0.93 | +0.40 | -0.17 | 157% | -0.29 |
| | validation | 46 (97) | -2.59 | -2.66 | -2.37 | -2.73 | -3.29 | n/a | -3.75 |
| | recent | 46 (97) | -1.44 | -1.50 | -1.76 | -1.57 | -2.15 | n/a | -2.75 |
| S2 note hedge X-10..X | development | 70 (153) | -0.35 | -0.42 | -1.39 | -0.49 | -0.82 | n/a | -0.74 |
| | validation | 46 (97) | -0.14 | -0.20 | -0.42 | -0.27 | -0.59 | n/a | -0.90 |
| | recent | 46 (97) | -0.03 | -0.10 | -0.19 | -0.16 | -0.50 | n/a | -0.64 |

Dropped crossings per window: 6 (development) or 5 (validation, recent) at window edges, and 2-3 with
no usable entry. Most of those are old 30-year bonds near one year to maturity, whose FedInvest
end-of-day yield sits about 18 bp from the survey yield every day; the other two are notes in March 2020.

Net by event year (bp per event):

| variant | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|
| H1 | -0.12 | -0.77 | -0.24 | +1.23 | -0.58 | -1.11 | +0.42 |
| S1 | +0.29 | -0.24 | +1.37 | -0.12 | -5.20 | -1.87 | -1.17 |
| S2 | -0.33 | -0.31 | -0.63 | +0.48 | -0.89 | -0.66 | +0.42 |

Other statistics:
- Crossing-level CR1 t (development, validation, recent): H1 -1.44, +1.08, +0.21; S1 +0.73, -2.20,
  -1.97; S2 -0.71, -0.69, +0.56. The Newey-West event t is within 0.2 of the date-clustered t.
- Pure yield-spread change per event (positive = crossing note richens), development: H1 -0.36 bp
  (t -1.16), S1 +0.36 (t 0.70), S2 -0.36 (t -1.16). Validation: H1 +0.57 (t 1.16), S1 -2.63
  (t -2.33). Carry is not hiding an effect: the spread itself does not move in the predicted direction.
- Gross / round trip (development): H1 negative, S1 7.8x, S2 negative.
- Events near month-end (X0 within two sessions of the month's last session; 29 development events)
  vs others, development net: H1 -0.45 vs -0.34; S1 +0.57 vs +0.39; S2 +0.26 vs -0.90. In validation
  and recent the H1 month-end events are positive (+1.26, +0.75) and the others negative (-0.39,
  -1.06), but in development they are not; this is a post-hoc split and decides nothing.
- Level exposure (event gross on the hedge leg's yield change): H1 beta about 0.03 bp per bp, R^2
  0.05; S1 beta -0.13 and R^2 0.09-0.16 in validation and recent. S1's 2022 loss is a 10-11-month
  vs 13-month curve position in the hiking cycle (the note's yield rises more than that of a bill
  maturing two months earlier). It mirrors IDXOUT-1's ZT-hedge profit in the 2019-2020 cuts.
- Impulse path (yield spread, zero at entry, X0-15..X0+10): H1 development is flat at -0.1 to -0.5 bp
  over the whole path, with standard errors of about 0.2 bp; no richening before or after X0. S1
  validation drifts down to about -2.5 bp after X0 (the curve move above).
- Daily correlation with the cash EOM-1 proxy (development, all sessions): H1 0.10, S1 0.05, S2 0.13
  (0.25, 0.14, 0.29 on joint active days).

## Gates

L0 (development):

| variant | t >= 2 | 2 of 3 years positive | gross >= 3x round trip | validation MDE <= dev mean | underpowered (< 100 events) | L0 |
|---|---|---|---|---|---|---|
| H1 | no (-1.29) | no (0 of 3) | no | no (MDE 0.73 bp, mean -0.38) | yes (70) | **fail** |
| S1 | no (0.93) | yes (2018, 2020) | yes (7.8x) | no (MDE 1.23, mean 0.46) | yes | fail |
| S2 | no (-1.39) | no (0 of 3) | no | no (MDE 0.75) | yes | fail |

Book admission (batch 16) and the batch-31 recent rule:

| check | H1 | S1 | S2 |
|---|---|---|---|
| development net > 0 | no | yes | no |
| validation net > 0 | yes | no | no |
| development t >= 1.0 | no | no (0.93) | no |
| development net without best 5 > 0 | no | no | no |
| validation net without best 5 > 0 | no | no | no |
| no year above 40% of development net | no (total < 0) | no (2020 97%) | no |
| no year above 60% of validation net | no (2021 188%) | no (total < 0) | no |
| abs(correlation with EOM-1) < 0.3 | yes (0.10) | yes (0.05) | yes (0.13) |
| recent net > 0 | no | no | no |
| **book candidate** | **no** | **no** | **no** |

## Limits

- 70 development events (dates) give a minimum detectable effect of about 0.6 bp (2 x 2.5 / sqrt 70).
  The card's plausible effect (0.5-1.5 bp) is at the edge of that, but the point estimates have the
  wrong sign in development and recent, so lack of power does not explain the result.
- FedInvest is a survey; at one year to maturity its end-of-day noise (sd of the pair's event P&L
  about 2.5-3.5 bp) is large next to the effect sought.
- The EOM-1 correlation uses a cash 5-year proxy, not the futures sleeve.
- Hedges are fixed by rule; S1's bill always matures about two months before the note, because no
  bill reaches X + 365 days (ruling 8). A hedge closer in maturity would have to be a note, which
  is H1.
