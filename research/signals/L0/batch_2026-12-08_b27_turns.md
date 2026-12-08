# L0 batch 27: funding turns, tax-date bills and floating-rate notes (pre-registration)

Written 2026-12-08 11:50 New York by Claude, before any return of these cards was computed. Three
families not yet tried, each with a counterparty forced by a calendar: dealers shrinking balance
sheets at month- and quarter-ends (the SOFR turn), corporations holding cash for tax payments
(bills maturing before tax dates), and money funds that are the only natural buyers of floating-rate
notes. All three use the cash-lane windows because the instruments start in 2018: development
2018-01-02..2020-12-31 (SR1 from its listing in May 2018), validation 2021-2022, recent 2023-2024,
2025+ sealed. Unless a card says otherwise the batch 20 cash-lane conventions apply (marks, financing,
spike rule, size USD 3k DV01 per cash position, desk-v1 with bills and coupons under 1.5 years in the
2-year bucket, SOFR futures at `tick-v1`, gates 18b items 1, 3, 4, 5 with batch 20's regime item, the
under-100-trades rule and the book track). Round trips are stated before any return.

## T1 TURN-1: is the SOFR month-end and quarter-end turn over-priced in one-month SOFR futures?

SR1 for month M settles at 100 minus the average SOFR over M, so its price carries the expected
month-end (and, in March, June, September and December, quarter-end) funding spike. Dealers that
must report small balance sheets on those dates pay for the spike; if hedgers buy protection at any
price, the futures turn premium exceeds the spike that is realised.

- **Spread (bp):** the implied-rate fly F(M) = R(M) - (R(M-1) + R(M+1)) / 2 from SR1 settlement prices
  (R = 100 - price, in bp), and its realised counterpart from New York Fed SOFR daily averages over
  each month (`data/funding/nyfed_rates`). The fly removes a straight-line policy path; months with
  an FOMC decision inside M-1..M+1 are kept but flagged (reported separately).
- **H1 (`TURN-1/H1/qe`):** for each quarter-end month M, sell the turn: long one SR1 of month M
  (receives if its rate comes in lower than priced) against half a contract short of each of M-1 and
  M+1, entered at the 15:00 settlement 20 sessions before the first day of M and held until the
  last trading day of M (the M contract's own expiry), marked daily at settlement. Size: one fly
  unit = USD 3k DV01 on the body (two wing halves of USD 1.5k each), cost `tick-v1` on each leg's
  order (round trip stated before returns).
- **S1 (`TURN-1/S1/all`):** every month, not only quarter-ends.
- **S2 (`TURN-1/S2/ye`):** year-end (December) only; reported, too few events to decide anything.
- **Report:** the implied fly at entry against the realised fly by event, the mean premium (implied
  minus realised) with a t across events, and how much of the fly P&L comes from FOMC-flagged events.
  With about 10 H1 events in development the card is underpowered by construction: H1 can pass L0
  only on the per-event statistic over development plus validation together (read once, at the same
  time, since 2021-2022 adds only 8 events) with t >= 2.0 and both windows positive; recent 2023-2024
  is then the test (positive mean premium, net > 0).

## T2 BILLTAX-1: bills maturing just before corporate tax dates

Corporate estimated taxes are due on 15 April, 15 June, 15 September and 15 December. Treasurers
buy bills maturing just before those dates, so those bills should trade rich against bills maturing
just after, and the richness should build as the date approaches.

- **Bills:** FedInvest `MARKET BASED BILL`, 11:30 survey (`buy_px`) for signals, 15:30 `eod_px`
  (settlement T+1, `research/data_reports/fedinvest.md`) for execution, as in batch 20's bill cards.
  For each tax date D: the "pre" bill = the bill maturing in [D-7, D-1] calendar days with the latest
  maturity; the "post" bills = the two bills maturing nearest after D+7 (inside D+7..D+35).
- **Spread (bp):** yield of the pre bill minus the maturity-interpolated yield of the post bills at
  the pre bill's maturity (linear in days), on the money-market (bond-equivalent) yield.
- **H1 (`BILLTAX-1/H1/build`):** buy the pre bill and sell the post bills (DV01-weighted, USD 3k DV01
  on the long), entered at 15:30 on the session 40 calendar days before D (or the first session after
  the pre bill is issued, whichever is later), exited at 15:30 on the session 5 calendar days before
  the pre bill matures. The short side earns general collateral less SOMA fee as in 18c.
- **S1 (`BILLTAX-1/S1/fade`):** the reverse question: after D, the post bills richen as tax cash
  returns; short the pre bill is impossible after it matures, so S1 buys the nearest post bill against
  the bill maturing 4-6 weeks later, from D+1 to D+15. Reported.
- **Control:** the same construction around the 15th of every non-tax month (placebo dates).
- Development has 12 tax dates (2018-2020), so the card is underpowered; it passes L0 only on t >= 2.0
  across tax dates with the placebo mean at least 50% smaller, and then validation (8 dates) and
  recent (8) are each read once with the results-informed bar (t >= 1, both years positive, ex-best
  two events > 0, gross >= 3x round trip, cost stress positive).

## T3 FRNDM-1: floating-rate note discount margins revert

Two-year Treasury FRNs pay the 13-week bill auction rate plus a fixed spread. Their price moves with
the discount margin (DM) only; money funds are the natural buyers, so DM widens when funds are
redeemed or bill supply is heavy and recovers when they return.

- **DM (bp):** solve each FRN's 11:30 survey price for the constant margin over the most recent
  13-week bill auction high rate (assumed flat) that prices the remaining coupons, using the
  index known at 13:00 (auction results are public on the auction day). Index-lag and the daily
  accrual conventions follow Treasury's FRN rules (cite the TreasuryDirect FRN page in the report).
- **Signal:** the cross-sectional mean DM of all outstanding FRNs with at least 3 months left, as a
  z-score over the previous 60 sessions (`dm_z`), and each FRN's residual against a linear fit of DM
  on remaining maturity (`res_z`, 60-session z of the residual).
- **H1 (`FRNDM-1/H1/level`):** when `dm_z >= 2`, buy the FRN with the most remaining maturity among
  those with at least one year left, size USD 3k of spread DV01 (price change for 1 bp of DM),
  unhedged (an FRN has almost no rate duration), funded at SOFR; exit after 10 sessions or when
  `dm_z <= 0.5`. Cost: desk-v1 2-year bucket at the spread-DV01 size.
- **S1 (`FRNDM-1/S1/rv`):** buy the FRN with `res_z >= 2` and sell the FRN nearest in maturity
  (spread-DV01 matched), 10-session hold. The short earns GC minus SOMA fee.
- **Report:** DM series by year, the number of FRNs per day, and the correlation of `dm_z` with bill
  supply changes (MSPD, `data/supply/mspd_market.csv`, monthly) for the mechanism.

## Who screens

| card | screener | output |
|---|---|---|
| T1 TURN-1 | Codex (STIR data and the SR1 strip are its lane) | `research/signals/L0/codex/b27/` |
| T2 BILLTAX-1 | Claude agent | `research/signals/L0/claude/b27t2/` |
| T3 FRNDM-1 | Claude agent | `research/signals/L0/claude/b27t3/` |

Run ids `codex-r0-20261208`, `claude-r0-20261208`.

## Results

| card | screener | dev trades | dev net bp/trade | t | verdict |
|---|---|---|---|---|---|
| T2 BILLTAX-1 H1 (build) | Claude agent | 12 tax dates | -3.47 | -3.49 across tax dates | rejected at L0: the pre-tax bill does richen in yield (spread -16 bp against -5 bp on placebo dates, mostly two 2019 repo-stress events) but the trade loses on tax and placebo dates alike: a DV01-matched pair of very short bills is net long bills financed at SOFR, and bills yielded below SOFR (about -38 bp of carry per event) |
| T2 BILLTAX-1 S1 (fade) | Claude agent | 12 | -8.88 | -2.69 | rejected (same financing drag; 2019-09 SOFR spike alone -37 bp) |
| T3 FRNDM-1 H1 (level) | Claude agent | 10 | +1.81 | 1.11 | rejected at L0 (t; underpowered). Book-track flag met literally (fails only t, every other gate passes, EOM-1 r 0.02); Claude review: **not admitted for a validation read**: 10 trades, March-April 2020 is 94% of net, 2018 negative, t 0.13 without 2020 and 0.57 after the 2-year yield beta, bill-supply correlation has the wrong sign, and a flat-index DM absorbs expected bill-rate cuts |
| T3 FRNDM-1 S1 (rv) | Claude agent | 70 | +0.03 | 0.11 | rejected (gross 1.4x round trip; regime and stress fail) |
| T1 TURN-1 H1 (quarter-end fly) | Codex | 10 (dev) + 8 (val), 17 paired events | -0.05 dev / +0.41 val | 1.14 pooled premium t | rejected at L0: the implied fly exceeds the realised fly by +1.7 bp an event (positive in both windows) but t 1.14, development net negative (2018-2019 lose, 2020 carries it), gross 0.9x round trip (an SR1 fly costs about 0.84 bp in ticks); recent 2023-2024 left unopened |
| T1 TURN-1 S1 (every month) / S2 (year-end) | Codex | 30 / 3 | +0.09 / +0.13 | 0.08 / 0.08 daily | rejected (S1 premium -0.23 bp: ordinary month-ends are fairly priced) |

**Batch 27 conclusion.** No sleeve. The funding turn and the tax-date bill richening exist in prices (+1.7 bp
and about 16 bp in yield) but are not tradable: the SR1 fly costs about as much as the premium, and short
bills carry a funding drag larger than the richening. The FRN margin paid only in March 2020.
