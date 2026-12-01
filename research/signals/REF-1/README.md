# REF-1 · Pre-refunding gains in Treasury futures: pre-registration

Written by Claude on 2026-12-01, before any return of these event days was computed by this
project for this question. Changes after this point go under "Amendments" with a date and a reason.

Category: Macro events › Treasury supply (auctions).

```
name / family / version: REF-1 / event.pre_refunding_drift / v1
lineage:        Gemini app Deep Research lead #9, verified by Grok (research/lit/gemini_app/
                verified_leads_2026-12-01.md, research/lit/ref1_wang_zhao_2025.md).
evidence:       Wang and Zhao, "Pre-Refunding Announcement Gains in U.S. Treasurys" (draft 16 July
                2025, SSRN 4764295; RFS revise-and-resubmit per the authors): on the trading day
                before each quarterly Treasury Refunding Announcement (TRA = the Monday 15:00 ET
                release of marketable borrowing estimates), CRSP 10-year and 30-year Treasury index
                returns average +12.6 and +24.3 bp (1991Q4-2023, 129 events; regression increments
                +10.8 bp, t 2.8, and +22.3 bp, t 3.0, Newey-West); no effect on the TRA day or after;
                larger in 2002-2023; weaker with end-of-month controls (10y t 2.3, 30y t 1.9).
mechanism:      Investors demand compensation for issuance (supply) uncertainty that the TRA resolves;
                the premium is earned the day before and the intraday path rises from the New York
                open (Tradeweb minute data, 2006-2023).
question:       Do long-end Treasury futures earn the pre-TRA return, net of the desk's cost, and does
                it survive the overlap with month-end buying (EOM-1) and the time after the paper?
target:         H1: ZB (30-year). P&L in bp of yield per event and USD at USD 3k DV01 per order.
inputs+latency: the TRA calendar (configs/calendars/treasury_refunding.csv, Treasury press releases,
                known weeks in advance); 1-minute trade bars, all hours.
universe/time:  events 2010-06 .. 2022-12 for design (inside the paper's sample); holdout 2023-01 ..
                2026-11 (after the paper's sample through 2023Q4 overlaps only 2023).
landing shape:  book C (one day), four trades a year.
kill criteria:  section 6, fixed now.
```

## 1. Definitions

All clocks New York; data from the SEAS-2 all-hours extract (`ustalpha.studies.ref1`).

1. **TRA date**: the `estimates_date` of `treasury_refunding.csv` (the Monday borrowing-estimates
   release). **Pre-TRA day D**: the last regular trading day before the TRA date.
2. **Contract**: the front, or the second from the front's first notice day (as in SEAS-1).
3. **Price at 15:00** = close of the last 1-minute bar starting before 15:00 (the settlement window).
4. **H1 trade**: long ZB from 15:00 on the trading day before D to 15:00 on D (settlement to
   settlement, the futures analogue of the paper's daily return). Return in yield bp = price bps /
   13.5.
5. **Costs (decision)**: the desk's all-in cost for two orders of USD 3k DV01; stress: one tick +
   USD 2.50.
6. **Month-end flag**: D is among the last three trading days of its month (the EOM-1 window).

## 2. Windows (`configs/holdouts.toml`, `[ref1]`)

| window | events | use |
|---|---|---|
| development | TRA dates 2010-06 .. 2018-12 (about 34) | design |
| validation | 2019-01 .. 2022-12 (16) | confirm |
| holdout | 2023-01 .. 2026-11 (16) | run once, by Claude |

The extract has no bar from 2023-01-01 on. The paper's own sample covers 2010-2023, so development
and validation are a replication, not out of sample; the holdout is partly (2024-2026) after it.

## 3. Statistics

Per window: events, mean net per event (yield bp and USD), t (events are months apart: plain t),
hit rate, the median, the largest event and the mean without it, by year; gross and stress.
**Placebo**: the same trade on the trading day before every other Monday of the same months.
**Month-end split**: events with D in the last three trading days of the month versus the rest.

## 4. Secondary family (development; every variant counted; Holm)

Contracts (ZN, TN, ZB, UB, and the equal-DV01 basket of the four: 5) × window (settlement to
settlement; 07:30-15:00 on D; 15:00 on D−1 to the TRA itself at 15:00 Monday: 3) × month-end days
(kept, excluded: 2) = 30 cells.

## 5. Expectations written down now

The paper's mean on 30-year cash (+24 bp of price, about +1.4 bp of yield at duration 17) should
appear in ZB as about +1.3-1.8 bp of yield an event before costs; the desk round trip is a few
hundredths of a bp, so costs do not matter. Power is the problem: with a per-event standard deviation
of about 5 bp of yield, 34 development events give t ≈ 1.8 for a 1.5 bp mean, and 16 holdout events
give t ≈ 1.2.

## 6. Kill criteria (decisions at the desk cost, USD 3k DV01 per order)

1. **Development:** mean net per event ≤ 0 or t < 1.5 → reject (a replication must at least show
   the sign and some strength).
2. **Validation:** mean net ≤ 0 → reject.
3. **Holdout** (run once, only if 1-2 pass): mean net ≤ 0 → reject; `validated` if t ≥ 1.5, else
   `watch`.
The month-end split and the placebo are reported beside every decision; if the whole effect sits in
month-end days, the result is reported as EOM-1, not as a new signal.

## Amendments

(none yet)
