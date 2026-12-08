# L0 batch 19: independent screen (Claude) of LBASIS-1 H1 and C0 check 2

Run `claude-r0-20261208`. Development window 2018-01-02 to 2020-12-31. Script `screen_b19_claude.py` (sha256 `898562e3…7f27893004097`). Tests `test_screen_b19_claude.py`: 18 known-answer tests, all pass. Outputs: `results.json`, `trials.jsonl` (40 rows) and `fig_cumulative.png`.

**Last date read per dataset:** basis v1 2020-12-31; futures marks 2020-12-31; FedInvest 2020-12-31; NY Fed rates 2020-12-31. Nothing dated 2021 or later was read, and the script checks this.

**Code I did not read:** `src/ustalpha/cashrv/`, `src/ustalpha/basisrv/` and `research/signals/L0/codex/`.

## Rulings (written into the script before any return was computed)

1. **Sessions.** A session is a FedInvest price date (750 in development). Each is also a CME session for all six roots; the script checks this.
   - No trade is entered if its scheduled exit falls after the window.
   - A trade whose delayed exit would fall after the window is dropped and counted.
2. **Decision at 13:00 New York.** The only input is the basis row with snapshot survey, front contract, cusip equal to the CTD, and `available_at` at or before 13:00 New York.
   - If that row is missing, there is no trade that day in that root.
   - End-of-day data never enter the decision.
3. **Early closes.** I hard-coded the SIFMA 14:00 cash early closes for 2018-2020 (18 days).
   - No entries and no marks on those days.
   - An exit due on one moves to the next full session.
4. **Entry.** At day t's 15:30 snapshot: the CTD's end-of-day cash price and the contract's 15:30 mark.
   - The batch 18b spike rule applies: no entry if the end-of-day and 11:30 yields differ by more than 10 bp.
5. **Exit.** Ten sessions after entry. If the cash spike rule fails on that day, take the first of the next three priced sessions that passes. If all three fail, exit on the third.
6. **First notice day (FND).** FND is the last session before the contract month.
   - An entry is allowed only if its scheduled exit is at or before FND minus 2 sessions.
   - FND minus 3 is run as a sensitivity check.
   - The volume-roll front is always the held contract during every hold (checked; rolls in this data happen on or after FND).
7. **Accounting per 100 face of the CTD.**
   - Cash leg: dirty price change between the T+1 Fedwire settlement dates, plus coupons with nominal date in (entry settle, exit settle], minus financing of the entry dirty price.
   - Financing is actual/360, each calendar night at the latest SOFR dated on or before that night. EFFR is used before 2018-04-02. BGCR is a diagnostic.
   - Futures leg: conversion factor (CF) times the futures price change. Fractional contracts, no variation-margin interest.
   - Daily mark-to-market adds up exactly to trade P&L (checked to 1e-9).
8. **Units.** P&L in bp = points divided by the CTD's DV01 per 100 (a ±0.5 bp bump of the entry yield). USD = bp × 3,000.
9. **Costs.** desk-v1 at USD 3k DV01 per order. Four orders per trade: cash at the CTD's nearest cash bucket (a tie takes the costlier bucket) and futures at the root. Each order is booked on the day it happens.
   - Stress case: every cost doubled, plus SOFR + 10 bp funding.
10. **Statistics and gates.**
    - Daily net covers all 750 sessions (zero when flat). SE = max(iid, Newey-West lag 10, lag 21).
    - Regimes are sums of daily net.
    - Gross gate: mean gross per trade ≥ 3× the mean round trip.
    - Delay check: the same trade list entered one session later keeps a positive mean gross.
11. **C0 check 2.** Net basis (NB) is the basis table's end-of-day `net_basis_sofr_pts`.
    - Set A: H1 trades.
    - Set B: one hold per contract, from its first valid front session to the last exit before FND.
    - The literal test decides: |P&L − ΔNB| ≤ 0.02 points for every trade.
    - Also reported: an accounting residual with the flat-rate funding term removed.
12. **P&L split.**
    - Carry = (implied repo at entry − SOFR at entry) × the run-off in financed exposure.
    - Net-basis change = the rest.
    - Also reported: cash carry versus gross-basis change.
13. **Z3N** is not run here.

Round trip per trade at 3k, stated before returns: 0.068 to 0.084 bp by root; mean 0.075 bp.

## C0 check 2: accounting identity

| set | trades checked | literal: share within 0.02 | literal max | accounting residual max | literal pass |
|---|---|---|---|---|---|
| A (H1 trades) | 3,195 | 78.2% (698 outside) | 1.31 pts | 0.0003 pts | **no** |
| B (hold to last pre-FND exit) | 60 of 72 contracts | 30% | 0.69 pts | 0.0003 pts | **no** |

- **Literally, C0 check 2 fails.**
- **The cause is how the table measures net basis.** It runs one day's SOFR flat to delivery, while P&L pays the SOFR actually realized each night. When SOFR moves, the leftover carry is revalued:
  - the September 2019 repo spike (a single fixing of about 525 bp);
  - the 2019 rate cuts;
  - March 2020.
- **Remove that term and every trade matches within 0.0003 points.** For A trades where SOFR moved 2 bp or less, 99.3% are within 0.02 (maximum 0.031).
- **My gross basis equals the table's exactly**, but both use the same futures-mark reader and cash prices, so this is not an independent check of the inputs.
- **Set B checks 60 of its 72 contracts.** I believe the other 12 lack a SOFR-based NB at one end (contracts entered before SOFR began on 2018-04-02), but I did not confirm this.
- **My reading:** the P&L accounting is right. The pre-registered tolerance cannot hold for a flat-rate net basis over holds that cross rate moves. Whether C0 counts as passed is Claude's call.

## LBASIS-1 H1 (`LBASIS-1/H1/uncond10`)

**Trade counts:** 4,436 decisions became 3,483 trades. Dropped: 760 by the FND rule, 106 early closes, 54 past the window end, 33 by the spike rule.

| measure | value |
|---|---|
| gross bp per trade | 0.219 (standard deviation 1.09) |
| net bp per trade | 0.144 (net hit rate 51.8%) |
| net USD per trade (3k) | about 430 |
| daily mean net | 0.669 bp, **USD 2,008 a day** |
| average open trades | 46.6 (about USD 140k DV01 gross) |
| SE: iid / NW10 / NW21 | 0.435 / 0.415 / 0.435 |
| **floored daily net t** | **1.54** (gross t 2.33) |

| gate | result | pass |
|---|---|---|
| t ≥ 2.0 | 1.54 | **no** |
| net 2018-2019 > 0 | +156 bp | yes |
| net 2020 > 0 | +346 bp | yes |
| net excluding March-April 2020 > 0 | +192 bp | yes |
| gross ≥ 3× round trip | 2.92× | **no** (just short) |
| cost stress: desk-v1 doubled + SOFR+10bp | −0.049 bp a day (USD −148) | **no** |
| one-session delay: gross > 0 | +0.224 bp per trade (3,398 trades) | yes |

**Verdict: rejected at L0** (three gates fail).

- March-April 2020 alone gives +310 of the +502 bp total net, which is 62%.
- In the cost stress, doubling costs takes about 0.35 bp a day; the extra 10 bp of funding takes the rest, mostly in ZT.
- FND minus 3 sensitivity: t 1.53, net 0.146 bp per trade. The FND choice does not matter.
- Session one carries 13.7% of the mean gross, so there is no sign of stale quotes.
- With BGCR financing, gross is 0.236 bp per trade.

**By root** (per trade, bp; daily t floored the same way):

| root | trades | gross | net | gross / round trip | daily t |
|---|---|---|---|---|---|
| ZT | 581 | 0.579 | 0.509 | 8.3× | 1.42 |
| ZF | 589 | 0.304 | 0.236 | 4.5× | 1.52 |
| ZN | 586 | 0.186 | 0.102 | 2.2× | 0.84 |
| TN | 566 | 0.089 | 0.022 | 1.3× | 0.22 |
| ZB | 581 | 0.051 | −0.026 | 0.7× | −0.36 |
| UB | 580 | 0.102 | 0.018 | 1.2× | 0.34 |

**By entry year** (per trade, bp):

| year | trades | gross | net | daily mean net |
|---|---|---|---|---|
| 2018 | 1,175 | −0.007 | −0.082 | −0.42 |
| 2019 | 1,190 | 0.297 | 0.222 | 1.04 |
| 2020 | 1,118 | 0.374 | 0.299 | 1.38 |

**P&L split** (mean bp per trade):
- Implied repo minus SOFR carry: +0.100. Net-basis change: +0.119.
- Cash carry: +0.586. Gross-basis change: −0.367.
- About half of the gross is the expected carry. The other half is net basis widening in the trade's favour, mostly in ZT and in spring 2020.

## Doubts

- **Early-close list.** The SIFMA list for 2018-2020 is from memory and not checked against a source.
- **Funding model.** Financing uses the entry dirty price and is not reduced by coupons received. Variation-margin interest is ignored. Contracts are fractional.
- **Shared inputs.** The CTD choice, CF, settlement dates and futures marks all come from the basis table and `read_futures_marks`. The other screener shares these inputs, so the screens are independent in code but not in data.
- **SE floor.** The iid SE is larger than the Newey-West SEs (daily P&L is negatively autocorrelated, probably mark noise), so the floor uses iid.
- **Book size.** The book holds about 47 tranches, roughly USD 140k gross DV01. The USD 2,008 a day is for that whole book, not for a single 3k position.
- **Spring 2020.** Without March-April 2020 the daily mean is 0.27 bp, and 2018 loses money. The positive result relies on 2019 and the 2020 dislocation.
