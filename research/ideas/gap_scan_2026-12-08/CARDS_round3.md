# Gap scan 2026-12-08, round 3: official purchases by CUSIP, float, STRIPS (new free data)

Scout: Claude agent (round 3), 2026-12-08. Idea selection only. No return, P&L, IC or backtest was
computed. Data were opened only for coverage: dates, columns, row counts, and event counts built from
the operation files, SOMA holdings, MSPD tables, the security master, the auction file and the basis
CTD list. No price was read to count an event. Operation metadata for 2025-2026 (counts of operations
by year and type) was printed once while checking coverage; no price, yield or FedInvest row dated
2025 or later was opened.

Inputs read: `AGENTS.md`, `research/book/AGGREGATOR_2026-12-08.md`, `CARDS.md` and `CARDS_round2.md`
(rounds 1-2 with their dropped lists), `research/signals/OPS-1/README.md` and `FINAL.md`,
`research/signals/L0/batch_2026-12-08_b33_twins.md` (OTRPRE-1, twin hedge), batch 31 common rules,
batch 27 (BILLTAX-1), batch 28 (DEBTCEIL-1), `research/trials.csv` (every ID), `registry.toml`,
`in_study.toml`, and the docstring of `scripts/fetch_fed_treasury_free.py`.

Citations: this scout ran without network. Papers below are ones I am confident exist; each needs a
checked URL, journal, volume and pages before pre-registration (AGENTS.md rule 5). D'Amico and King
(2013) is already cited in OPS-1 with full reference; the others are marked "confirm".

## 0. What guided the choice

- The aggregator memo: only sleeves that hold out of sample help; forced flows on fixed clocks held.
  A Fed purchase operation is the cleanest forced flow there is: a price-insensitive buyer, on a
  pre-announced day, in a pre-announced maturity range, that publishes which CUSIPs it bought.
- OPS-1 already owns the **sector** version in futures (validated thin; peak at the close, given back
  by the next afternoon on Fed days). Every QE card here is **CUSIP-level in cash** and is built so the
  sector move cancels: inside-vs-outside the range edge (QEEDGE-1), accepted-vs-rejected within one
  operation (QEPOST-1), paid price vs survey within one operation (OPPX-1), eligibility switches
  (QEXCL-1). None of them can be read in futures, because FedInvest starts in 2018 (2010 and 2015 hold
  one date each), so 2010-2014 QE gives no CUSIP prices.
- **The recent window is the binding problem.** Fed coupon purchases of size end in 2022-03; 2023-2024
  holds only 15 small-value test operations (USD 25-50 million, zero operations of USD 100 million or
  more). So no QE card can meet the batch-31 rule "recent net > 0" on Fed operations. Each card says
  how it can still be judged (section 2, last column). The best route is the Treasury's own buybacks
  (reverse auctions of off-the-run CUSIPs, 38 economic operations 2024-05..2024-12), which need one more
  free file (buyback results by CUSIP, section 5).
- STRIPS and float cards have events in all three windows and can meet the recent rule.
- QT add-on mechanics and TGA cards were examined and are not proposed (section 4, with arithmetic).

## 1. Ranked list (prior of holding out of sample)

| rank | card | clock / instrument | why this rank (one sentence) |
|---:|---|---|---|
| 1 | QEEDGE-1 | Fed coupon operation day; cash CUSIP just inside the purchase range vs just outside | A regression-discontinuity form of the one documented official-flow effect (local supply), with the sector move and duration cancelled by construction and about 480 development edges. |
| 2 | QEPOST-1 | after each operation's results; CUSIPs the Fed bought heavily vs CUSIPs it rejected, same operation | Inventory logic says rejected offers leave dealers long the rejected CUSIPs while bought ones lost float; the sector give-back OPS-1 found cancels inside one operation. |
| 3 | STRIPNET-1 | monthly MSPD release; CUSIPs being stripped vs reconstituted | The only new-data card with events in development, validation and recent; slow institutional (LDI) demand, low attention, low cost; the sign rests on an arbitrage whose persistence is untested. |
| 4 | OTRFLOAT-1 | OTRPRE-1's window, restricted to on-the-runs with ample float | The cheapest available check of OTRPRE-1's open repo-special risk, but results-informed, mostly a tenor split, and under 100 development events. |
| 5 | RMPBILL-1 | Fed reserve-management bill purchases; heavily bought bills vs rejected bills | A clean CUSIP-level bill flow with an untouched real holdout (the 2025-12..2026 purchases), but no validation or recent events and under 100 development events. |
| 6 | QEXCL-1 | Desk eligibility switches (excluded to included and back) | A real on/off switch of the largest buyer, but the reason for exclusion (CTD, special, per-issue cap) changes the expected sign. |
| 7 | OPPX-1 | the Fed's accepted price vs the FedInvest survey, within one operation | A new price-based signal of where operation pressure sat, but FedInvest survey noise is about the size of the signal for short notes. |
| 8 | LDISTRIP-1 | monthly aggregate long-end net stripping; UB vs ZN | Has every window and a long futures history, but a monthly curve trade is underpowered (MDE about 2 bp) and SUP-1 showed such rules become a static curve bet. |

Family notes. QEEDGE-1, QEPOST-1, OPPX-1 and QEXCL-1 use the same operation days: one family for book
admission until their daily correlations are measured (QEEDGE-1 holds d-1 to d, QEPOST-1 and OPPX-1 hold
d to d+5, so they overlap only through consecutive operations). OTRFLOAT-1 is in the OTRPRE-1 family.
STRIPNET-1 and LDISTRIP-1 share the MSPD clock but trade different things (CUSIP RV vs curve).

## 2. Common rules

**Cash lane** (all cards but LDISTRIP-1). As in `CARDS_round2.md` section 2 and batch 31: windows
development 2018-01-02..2020-12-31, validation 2021-2022, recent 2023-2024, seal at 2025-01-01;
signal from `buy_px` (11:30 survey, usable from 13:00), execution at `eod_px` (about 15:30), T+1
settlement, long legs financed at SOFR, short legs at GC with the SOMA lending fee above 5 bp charged
where listed (decision version); `desk-v1` cash buckets at USD 3k DV01 per order on the traded CUSIP,
hedge legs summing to USD 3k DV01; strict cash bracket as batch 21 unless a card says otherwise;
exclusions per card; cluster by event date; floored daily t as in batch 33. Cards under 100
development events cannot pass L0 on t alone (batch 31).

**Futures lane** (LDISTRIP-1): windows 2010-06-07..2018-12-31 / 2019-2022 / 2023-2024; `desk-v1` with
`tick-v1` stress; front by `rolls_volume.parquet`, never across a roll (close and reopen on the roll
day, costs counted).

**Public times of the new inputs** (from the fetch script docstring; each to be checked in the source
archive before pre-registration):

| input | file | public at | rule used here |
|---|---|---|---|
| operation date and maturity range (schedule) | `data/ops/fed_tsy_ops.csv` | Desk's monthly or tentative schedule, before the operation; day by day in 2020-03 | known at the 15:00 mark / `eod_px` of d-1; 2020-03-12..2020-04-30 flagged and reported apart (as OPS-1) |
| CUSIP inclusion list (`inclusionIndicator` I/E) | `data/ops/fed_tsy_ops_details.csv` | operation announcement, `releaseTime` (09:00-14:30, mostly 10:10-11:00) | usable from `releaseTime` of d (assumption: verify that the announcement lists eligible or excluded CUSIPs) |
| par accepted, weighted-average and least-favourite accepted price by CUSIP | same | results after `closeTime` (09:20-14:50) | usable from `closeTime` + 15 minutes; entry at `eod_px` of d only if `closeTime` <= 14:30, else d+1 |
| SOMA holdings and percent outstanding by CUSIP, Wednesdays | `data/supply/soma_tsy_weekly.csv` | Thursday after the as-of date (assumed 16:30) | the last Wednesday whose Thursday is before the decision; between Wednesdays roll forward with operation settlements (`settlementDate`), auction `soma_accepted` at issue, and maturities |
| STRIPS stripped / reconstituted by CUSIP, month m | `data/supply/mspd_strips.csv` | MSPD for month m on about the 4th business day of m+1 | usable from the 6th business day of m+1 (two days of margin; check against the Fiscal Data release calendar) |

Float of a CUSIP at t: F = (outstanding - SOMA par - stripped portion) / outstanding; outstanding from
the auction file (sum of `total_accepted_usd` over auctions before t), SOMA par as above, stripped from
the latest MSPD usable at t.

Coverage facts used below (counts only):
- `fed_tsy_ops_details.csv`: 60,278 CUSIP rows 2008-12..2026; coupon purchases with par accepted >= USD
  100 million: 714 operations on 698 days 2010-06..2018 (futures-lane development, no cash prices), 320
  on 208 days in cash development (2019-08..2020-12), 203 on 197 days in validation, 0 in 2023-2024
  (15 small-value operations). Included CUSIPs per operation: median 38 (2019-2020), 34 (2021-2022).
- Bill purchases: 46 operations 2019-10..2020-03 (reserve management, about USD 320 billion), 2 in
  2019-08/09; none in 2021-2024 except 5 small-value; 2025-2026: 73 operations (counted from metadata).
- `soma_tsy_weekly.csv`: 1,222 Wednesdays 2003-07-09..2026-12-02, 361,242 rows, `percentOutstanding`
  present (arrived during this scout; the monthly `soma_tsy.csv` has a median 22-day lag at announcement
  dates, so the weekly file is the one to use).
- `mspd_strips.csv`: 2001-01..2026-11, 398-460 strippable CUSIPs a month; `reconstituted_amt` is the
  month's flow, `portion_stripped_amt` the stock, so net stripping = change in stripped portion.
- The front CTD is almost always excluded from Fed purchases (`E`), except in 2020 (148 included rows,
  106 with par accepted); 2021-2022 nearly none. A Fed-buys-the-CTD basis card has no validation window
  and is not proposed.

---

## 3. Cards

### Rank 1. QEEDGE-1: the CUSIP just inside the purchase range richens against the one just outside

**Mechanism.** On an operation day the Fed buys only CUSIPs inside the announced range. Dealers who
plan to sell to the Fed source those CUSIPs in advance, and holders inside the range wait for the
Fed's bid. A CUSIP maturing a few weeks outside the boundary has almost the same duration and the same
macro exposure, but no official bid that day. The inside-minus-outside spread over the operation day
is the local-supply (flow) effect with the sector move and the curve differenced out. D'Amico and King
(JFE 2013) found the 2009 purchases lowered the yields of purchased CUSIPs relative to close
substitutes; Kandrac and Schlusche, "Flow effects of large-scale asset purchases" (Economics Letters,
2013; confirm) is a related operation-day study. OPS-1 found the futures version positive in
development and validation and thin on the buyback holdout. The range edges of 2019-2022 operations
sat at fixed points (about 2.25, 4.5, 7 and 20 years), so the same type of pair repeats every week.

**H1 rule.**
- Event: each Fed outright coupon purchase operation (nominal coupons; par accepted >= USD 100
  million, the Desk's labelled small-value operations excluded) on session d with range [lo, hi], and
  each edge e in {lo, hi} at least 1.1 years after d.
- Inside set: nominal notes and bonds maturing within 183 days inside e. Outside set: within 183 days
  outside e, not inside the range of any Fed coupon operation on sessions d-1..d+1. Both sets exclude
  current on-the-runs, CUSIPs auctioned within 10 sessions, front or next CTDs (`basis/v1`), and
  CUSIPs that were `E` in the previous operation covering them.
- Pair: the inside CUSIP nearest e, long, USD 3k DV01; the outside CUSIP nearest e, short, DV01-matched.
- Entry `eod_px` of d-1 (range known from the schedule). Exit `eod_px` of d (after the close, which is
  <= 14:50 on every development operation but one).
- Statistic: net per edge in yield bp; daily net (sum of the day's edges) with floored daily t;
  clustered by date.
- Reported, not decided: 2020-03-12..2020-04-30 apart; 20-year edge apart (old 30-year bonds against
  20-year bonds, twin-like); path to d+1, d+3, d+5.

**Secondaries.**
- S1: exit `eod_px` of d+3 (does the flow effect stay, i.e. a stock effect at the edge, or go back).
- S2: two-sided bracket: the two nearest inside CUSIPs against the two nearest outside, duration-matched
  (less survey noise per edge, more orders).

**Data.** `data/ops/fed_tsy_ops.csv` (range, close), `fed_tsy_ops_details.csv` (inclusion of the
previous operation), `data/cash/securities/securities.parquet`, `auctions.parquet`,
`data/cash/fedinvest/year=2018..2024/`, `data/derived/basis/v1/` (CTDs),
`data/funding/nyfed_seclending/details/`, `data/macro/sofr.csv`.

**Events (master and operation files).**

| window | edges with a pair | dates | median CUSIPs inside / outside (183 days) |
|---|---:|---:|---|
| development (2019-08..2020-12) | 477 | 201 | 5 / 3.5 |
| validation | 266 | 197 | 3 / 2 |
| recent | 0 | 0 | small-value only (placebo) |

Counted before the "not inside an operation on d-1..d+1" rule, which will remove some 2020 edges
(adjacent buckets were bought on consecutive days). Frequent edges in development: 4.5 y (67), 2.2-2.3 y
(101), 20 y (148), 7 y (101).

**Power.** One-session pair sd about 0.5-0.7 bp for 2-7 year pairs (survey noise, NOISE-1) and about
0.15 bp at 20 years; per-date mean about 0.5 bp. MDE about 2 x 0.5 / sqrt(201) = 0.07 bp. Plausible
effect 0.2-1.0 bp (the 2009 sector effect was 3.5 bp a day; 2020 operations were larger). L0 bar for four
cash orders about 0.33 bp.

**Closest prior tests.** OPS-1 (futures pair, sector coverage through the CTD; 15:00 d-1 to the close).
CRES-1 (residual reversion), NEWISS-1, OLDOTR-1 (single-CUSIP cash RV), IDXOUT-1 and MMF397-1 (other
eligibility lines, which turned out to be curve bets; here both legs sit within 183 days of each other).
No card compared CUSIPs across a purchase-range boundary.

**Windows and the recent rule.** Development and validation only on Fed operations. It can meet "recent
net > 0" only through the analogue: Treasury buybacks 2024-05..2024-12 (38 economic operations, each
with a maturity bucket "a to b" whose edges play the same role), which needs buyback results by CUSIP
(section 5). Prior exposure: OPS-1's holdout read futures pairs on those buyback days; no cash price on
them has been read. Declare the buyback version and its 2024 window before any 2024 cash price is read;
otherwise the card is a forward watch for the next Fed coupon programme.

---

### Rank 2. QEPOST-1: after the results, bought CUSIPs beat rejected CUSIPs of the same operation

**Mechanism.** The Desk's reverse auction accepts the offers cheapest against its own fitted curve. After
the close, the CUSIPs it bought heavily have lost float, and the dealers who sold them are flat. The
included CUSIPs it bought none of were offered too rich: the dealers who offered them still hold that
inventory and must place it elsewhere. Both forces favour bought over rejected after the operation. The
sector give-back that OPS-1 and its red team found after Fed operations is common to both legs and
cancels. D'Amico and King (2013) separate flow and stock effects at the CUSIP level; Song and Zhu,
"Quantitative easing auctions of Treasury bonds" (JFE, 2018; confirm) study the Fed's CUSIP-level
reverse auctions and dealer offers.

**H1 rule.**
- Event: each Fed coupon purchase operation (as QEEDGE-1) with results; entry `eod_px` of d if
  `closeTime` <= 14:30, else of d+1.
- H (long): included CUSIPs whose par accepted / outstanding is in the operation's top third and >=
  0.5%. Z (short): included CUSIPs with zero accepted. Exclude current on-the-runs, CUSIPs auctioned
  within 10 sessions, and front or next CTDs.
- Each h in H is paired with the z in Z of nearest maturity (within 1 year; else h is dropped),
  DV01-matched, USD 3k DV01 on h. The operation's P&L is the mean over its pairs.
- Exit `eod_px` of d+5.
- Report beside the decision: the regression of pair P&L on the pair's fitted-curve residual spread at
  entry (CRES-1 control: is this just residual reversion?), the path d+1..d+20, and 2020-03..04 apart.

**Secondaries.**
- S1 (twins): only pairs where h and z mature on the same day (same-maturity twins with different
  accepted shares). No curve, no fit.
- S2 (stock effect): exit `eod_px` of d+20.

**Data.** `fed_tsy_ops_details.csv` (`parAmountAccepted`, `inclusionIndicator`, `closeTime`),
`auctions.parquet` (outstanding), master, FedInvest 2018-2024, `basis/v1`, SOMA lending fees, SOFR.

**Events.**

| window | operations (all have >= 1 heavy and >= 1 zero-accepted included CUSIP) | dates | twin events (S1, accepted-share gap >= 0.5 pp) | twin dates |
|---|---:|---:|---:|---:|
| development | 320 | 208 | about 1,250 | 141 |
| validation | 203 | 197 | about 510 | 101 |
| recent | 0 | 0 | 0 | 0 |

Median heavy CUSIPs per operation: 6 (development), 3 (validation); median zero-accepted included: 18 and
21. Accepted share of outstanding among bought CUSIPs 2019-2022: median 0.3%, 90th percentile 1.4%.

**Power.** Five-session pair sd about 0.8 bp; per-operation mean about 0.5 bp; with overlapping holds
N_eff about 100. MDE about 0.10 bp. Plausible effect 0.2-0.8 bp; bar about 0.33 bp.

**Closest prior tests.** OPS-1 S3 (the futures pair's give-back from the close to 15:00, t 2.06 in
development) and Grok's path report: sector-level, the opposite question. CRES-1 (fitted-residual
reversion, rejected): the Fed's acceptance is a residual signal with a real buyer behind it; the CRES
control above separates the two. SECLEND-1 (SOMA lending demand by CUSIP, rejected). No card used the
operation's CUSIP results.

**Windows and the recent rule.** As QEEDGE-1: development and validation on Fed operations; recent only
through 2024 buybacks by CUSIP (accepted vs offered-but-not-accepted needs the buyback offer file; if
only accepted amounts are published, use accepted vs eligible-not-accepted). Otherwise a forward watch.

---

### Rank 3. STRIPNET-1: CUSIPs being stripped richen; CUSIPs being reconstituted cheapen

**Mechanism.** Dealers strip a note or bond when the sum of its STRIPS is worth more than the bond
(pension and insurance demand for long zero-coupon principal), buying the bond to do so; they
reconstitute when the bond is worth more than its strips, which adds bond supply. Stripping also removes
the bond from the float that can be delivered or lent. Net stripping by CUSIP is published once a month
with a lag of about four business days, by a source few traders read. If the strip demand behind it is
persistent, the same CUSIPs keep being bought the next month. Grinblatt and Longstaff, "Financial
innovation and the role of derivative securities: an empirical analysis of the Treasury STRIPS program"
(Journal of Finance, 2000; confirm) and Daves and Ehrhardt, "Liquidity, reconstitution, and the value of
U.S. Treasury strips" (Journal of Finance, 1993; confirm) study stripping and reconstitution activity
and pricing.

**H1 rule.**
- Input for month m (usable from the 6th business day of m+1): NS = (stripped portion at m - at m-1) /
  outstanding at m, for nominal notes and bonds with at least 5 years to maturity; drop CUSIPs reopened
  in m (outstanding changes), current on-the-runs and front or next CTDs.
- Long every CUSIP with NS >= +0.5% against its strict cash bracket; short every CUSIP with NS <= -0.5%
  against its bracket (GC, SOMA fee charged). USD 3k DV01 on each traded CUSIP.
- Entry `eod_px` of the 6th business day of m+1. Exit `eod_px` of the 6th business day of m+2.
- Statistic: the month's mean net over long and short positions; t on monthly observations; clustered
  by month.

**Secondaries.**
- S1: same-maturity twins only (for example an old 30-year bond and a 10-year note maturing on the same
  day, or a 20-year bond and an old 30-year bond): long the twin with the higher NS, short the other,
  when the NS gap is >= 0.5 pp.
- S2: signal = the 3-month sum of NS (slow demand), same thresholds.

**Data.** `data/supply/mspd_strips.csv` (`security_class2_desc` holds the underlying CUSIP;
`portion_stripped_amt`, `reconstituted_amt`, `outstanding_amt`), master, auction file, FedInvest
2018-2024, `basis/v1`, SOMA fees, SOFR.

**Events (CUSIP-months with |change in stripped| >= 0.5% of outstanding, all maturities, before the
5-year and reopening filters).**

| window | months | CUSIP-months | of which >= 1% | CUSIP-months with any reconstitution |
|---|---:|---:|---:|---:|
| development | 36 | 878 | 463 | 2,794 |
| validation | 24 | 534 | 243 | 1,887 |
| recent | 24 | 619 | 304 | 2,129 |

**Power.** Monthly bracket-pair sd about 1.0 bp; the month's mean over about 15-25 positions about 0.5
bp. MDE about 2 x 0.5 / sqrt(36) = 0.17 bp. Plausible effect 0.2-0.8 bp a month. Four cash orders a
month per position; bar about 0.33 bp.

**Closest prior tests.** None on STRIPS. SUP-1 (aggregate ex-SOMA supply, curve; rejected), SECLEND-1 and
SOMA-1 (lending demand; rejected), CRES-1 (residual reversion), DEMIN-1 (a price-level clock). Prior
exposure: FedInvest 2018-2024 has been read by many cash cards, never conditioned on STRIPS.

**Windows and the recent rule.** Events in every window; can meet "recent net > 0". Risk: stripping
follows the bond being cheap against strips, so the signal may only confirm a cheapness already
corrected (then the sign is zero, not reversed). The monthly autocorrelation of NS is the first L0
diagnostic (a flow statistic, no price).

---

### Rank 4. OTRFLOAT-1: the on-the-run premium where the float is ample

**Mechanism.** OTRPRE-1 (short the current on-the-run from the new issue's announcement to issue) was
positive in every year 2018-2024 and failed on power and on an unmeasured risk: special repo on the
short leg. Specialness rises when the float is small; D'Amico, Fan and Kitsul, "The scarcity value of
Treasury collateral: repo-market effects of security-specific supply and demand factors" (JFQA, 2018;
confirm) find SOMA holdings of a CUSIP raise its specialness. Float = outstanding minus SOMA (weekly
file) minus stripped (MSPD) is a public proxy for how special an on-the-run can get. If the premium
decay survives where the float is ample, it is not special-repo compensation.

**H1 rule.**
- OTRPRE-1 exactly as registered (CARDS_round2 Rank 5 with batch 33's rulings), SOMA-fee version, but
  only for events where P's float ratio F at D (section 2) is >= the median F of the same tenor's
  previous 12 new-issue events (ties at F = 1 count as ample).
- Label: **results-informed** (OTRPRE-1's results by window and year were read before this card).

**Secondaries.**
- S1: the twin-hedged version (OTRPRE-1 S1) on the same ample-float subset.
- S2: the low-float subset; report ample minus low with its t (the specials story predicts low < ample
  after the fee charge).

**Data.** As OTRPRE-1, plus `soma_tsy_weekly.csv` and `mspd_strips.csv`.

**Events.** OTRPRE-1 new-issue events: 165 / 119 / 120 (development / validation / recent). SOMA share
of P at announcement (monthly file, counted): median 0 for 2-, 5- and 7-year in every window; 3-, 10-
and 30-year medians 0.4-20%. So the split is mostly within the 3/10/20/30-year tenors, and the 2/5/7-year
events fall almost all on the ample side. Expected ample subset about 80-110 / 60-80 / 60-80.

**Power.** sd about 0.7 bp; MDE about 2 x 0.7 / sqrt(90) = 0.15 bp. Near or under 100 development events:
by batch 31 it cannot pass L0 on t alone.

**Closest prior tests.** OTRPRE-1 (rejected, lead; this is a subset), REOPENPRE-1, TWINAUC-1, SQZ-1 S1
(float of the CTD). Different only in the float filter.

**Windows and the recent rule.** Every window has events; can meet "recent net > 0". It does not replace
the CUSIP repo data the batch-33 decision asked for; it says whether paying for them is likely to matter.

---

### Rank 5. RMPBILL-1: bills the Fed bought heavily beat bills it rejected (reserve-management purchases)

**Mechanism.** From October 2019 the Fed bought bills to rebuild reserves (about USD 60 billion a month),
by reverse auction across the bill curve, and restarted such purchases in late 2025. Same inventory logic
as QEPOST-1, in bills, whose buyers (money funds) are even more price-insensitive. Round 1 dropped "Fed
reserve-management bill purchases" because all events fall in nine months; two things changed: the
CUSIP-level results now held, and the 2025-12..2026 purchases (73 operations by count) give a real,
sealed, untouched holdout.

**H1 rule.**
- Event: each Fed outright bill purchase operation 2019-08..2020-03-13 (before QE), par accepted >= USD
  1 billion; entry `eod_px` of d (closes 11:00 or 14:00-14:10; 14:10 closes enter at d+1).
- Long included bills with par accepted / outstanding >= 1% (top third if more); short the
  included zero-accepted bill of nearest maturity (within 4 weeks), DV01-matched, USD 3k DV01 on the
  long; exclude cash-management bills and bills maturing within 2 weeks.
- Exit `eod_px` of d+5. Cost `desk-v1` 2-year bucket (batch 18 ruling for bills).

**Secondaries.**
- S1: exit `eod_px` of d+1.
- S2: long heavy bills against the SR1/SR3 strip matching their maturity (does the flow move bills
  against SOFR, not just across bills; `tick-v1` on the STIR leg).

**Data.** `fed_tsy_ops_details.csv` (Outright Bill Purchase), auction file (bill outstanding including
reopenings), FedInvest 2019-2020 bills, SOFR, SR1/SR3 bars for S2.

**Events.** 46 reserve-management operations 2019-10..2020-03 plus 2 in 2019-08/09; 41 have at least
one bill >= 1% and one zero-accepted included bill; median 41 bills included per operation. Validation
none; recent 5 small-value operations. Sealed holdout: 2025-12..2026-11 bill purchases (counted from
operation metadata only).

**Power.** Five-session bill pair sd about 0.5 bp (survey); MDE about 2 x 0.5 / sqrt(41) = 0.16 bp.
Plausible 0.2-1 bp. Under 100 development events: cannot pass L0 on t alone.

**Closest prior tests.** CMB-1, BILLREOP-1, BILLTAX-1, BILLSR3-1, QTRBILL-1 (bill supply and calendar;
all rejected). None used a buyer's CUSIP-level acceptance.

**Windows and the recent rule.** Cannot meet "recent net > 0" (no events). Path if development passes:
declare the 2025-12..2026-11 bill purchases as a one-time holdout (it is already inside the sealed cash
window), run it once, then a forward ledger while purchases continue. Needs an owner ruling, because
the batch-31 rule cannot be met.

---

### Rank 6. QEXCL-1: a CUSIP that regains the Fed's bid richens

**Mechanism.** The Desk excludes some CUSIPs inside a purchase range: futures CTDs, issues trading
special in repo, and issues where SOMA holdings reached the per-issue limit (I recall 35% from 2010 and
70% from 2011; confirm from the Desk's operating statements). When a CUSIP moves from excluded to
included, the largest buyer is back for it; when it moves out, the bid disappears. The switch is
published with the operation announcement.

**H1 rule.**
- Event: a nominal coupon CUSIP whose `inclusionIndicator` is `E` in the previous Fed coupon operation
  covering its maturity and `I` in this one (operation on d, par accepted >= USD 100 million).
- Long it against its strict cash bracket (bracket excludes CUSIPs that are `E` on d), USD 3k DV01.
  Entry `eod_px` of d; exit `eod_px` of d+5.
- Reported: cause class (CTD: front or next CTD in `basis/v1` on d-1; cap: SOMA share from the weekly
  file >= 65%; otherwise "special").

**Secondaries.**
- S1: the reverse switch (I to E): short against bracket (GC, SOMA fee charged).
- S2: H1 without CTD-cause switches (those follow the futures roll calendar and overlap CTDROLL-type
  flows).

**Data.** `fed_tsy_ops_details.csv`, `soma_tsy_weekly.csv`, `basis/v1`, master, FedInvest, SOMA fees.

**Events (switches between consecutive operations covering the CUSIP).**

| window | E to I (dates) | I to E (dates) |
|---|---|---|
| development (2019-2020) | 145 (80) | 132 (63) |
| validation | 106 (65) | 92 (40) |
| recent | 37 (14), small-value operations only | 18 (8) |
| futures-lane 2010-2018 (no cash prices) | 152 (120) | 131 (112) |

**Power.** sd about 0.8 bp over five sessions; MDE about 2 x 0.8 / sqrt(80) = 0.18 bp. Plausible
0.1-0.5 bp; the sign is mixed if most exclusions are "special" (a special CUSIP is already rich and its
specialness, not the Fed, may drive the next week).

**Closest prior tests.** DLVSTAT-1 and MMF397-1 (eligibility lines; rejected), SECLEND-1 and SOMA-1
(specialness), CTDRICH-1. None used the Fed's own eligibility list.

**Windows and the recent rule.** Recent switches exist only in USD 25-50 million test operations: a
placebo, not a test. Same buyback route as QEEDGE-1 if buyback eligibility lists are published.

---

### Rank 7. OPPX-1: where the Fed paid above the survey, the price gives back

**Mechanism.** The accepted price by CUSIP shows where operation pressure sat. Within one operation,
CUSIPs the Fed bought at prices above the FedInvest survey (in yield terms, after removing the
operation-wide gap) were pushed rich by the operation; those it bought below the survey were dumped
cheap by dealers. The first should cheapen and the second recover once the operation is over. Song and
Zhu (2018, above) compare QE auction prices with market prices.

**H1 rule.**
- For each CUSIP i with par accepted > 0 in operation o on d: g_i = (`weightedAvgAccptPrice` - `buy_px`
  of d) converted to yield bp with i's price DV01, minus the operation's median g (removes the market
  move between the close and the 11:30 survey). Public at 13:00 (survey) and after the close (results).
- Long the bottom third of g (bought cheap), short the top third (bought rich), paired by nearest
  maturity, DV01-matched, USD 3k DV01 on the long. Entry `eod_px` of d (d+1 if the close is after
  11:20, so that the survey follows the close). Exit `eod_px` of d+5.

**Secondaries.**
- S1: CUSIPs with at least 10 years to maturity only (survey noise smallest, about 0.07 bp, NOISE-1).
- S2: sort on `leastFavoriteAccptPrice` - `weightedAvgAccptPrice` (dispersion of accepted offers: high
  dispersion = dealers competing hard to sell = inventory pressure), long the top third.

**Data.** `fed_tsy_ops_details.csv` (prices are NA for agency rows only; check coupon coverage at L0),
FedInvest, master, SOMA fees.

**Events.** Accepted CUSIP rows: 8,528 in 320 development operations, 3,050 in 203 validation
operations; usable operations depend on the close-before-11:20 rule (2020 closes are mostly 10:30-11:20;
others enter a day later).

**Power.** Per-operation mean sd about 0.5 bp; MDE about 0.07 bp at 208 dates. Plausible 0.1-0.4 bp; the
signal is about the size of the survey noise for 2-7 year notes.

**Closest prior tests.** CRES-1 and NOISE-1 (survey residuals), QEPOST-1 (same events, quantity sort).

**Windows and the recent rule.** As QEPOST-1. Treasury buyback results publish accepted prices too, so
the 2024 buybacks are the same route.

---

### Rank 8. LDISTRIP-1: long-end stripping demand flattens 10s-30s

**Mechanism.** Net stripping of bonds with 15 years or more to maturity measures pension and insurer
demand for long zero-coupon duration (liability hedging). That demand is slow and lumpy; the monthly
figure arrives about four business days after month-end. When long-end stripping is high against its
own history, long-duration buyers are active and the 10s-30s curve should flatten over the next month.

**H1 rule.**
- LS_m = sum of the change in stripped portion over nominal bonds with >= 15 years to maturity in month
  m, divided by their outstanding; z_m against the previous 36 months (data from 2001, so the warm-up ends
  before development).
- Position w = clip(z_m, -2, 2) / 2 units of (long UB, short ZN, DV01-neutral, USD 3k DV01 a leg a
  unit). Entry at the 15:00 mark of the 6th business day of m+1; exit at the 15:00 mark of the 6th
  business day of m+2; at a quarterly roll inside the hold, close and reopen at the roll-day 15:00
  mark (costs counted).

**Secondaries.**
- S1: UB against ZB (20s-30s only).
- S2: sign only, |z| >= 1 (fewer trades, larger signals).

**Data.** `mspd_strips.csv`, master (maturities), ZN/ZB/UB 1-minute bars and settlements, rolls.

**Events.** 103 development months (2010-06..2018-12), 48 validation, 24 recent.

**Power.** UB-ZN monthly sd about 10 bp; MDE about 2 x 10 / sqrt(103) = 2.0 bp. Plausible 0.5-2 bp:
underpowered at L0 unless the effect is at the top of that range.

**Closest prior tests.** SUP-1 (ex-SOMA supply to GDP, monthly ZN-ZT; rejected: a static curve premium),
MMOM-1, SLOPEMOM-1, CRV-1, IDXDUR-1. Every hold spans a month-end: report the correlation with EOM-1 and
the curve-beta control (H1 minus a static flattener).

**Windows and the recent rule.** Events in every window; can meet "recent net > 0".

---

## 4. Considered and dropped (with the reason)

| idea | why dropped |
|---|---|
| QT add-ons change public auction sizes (2022-2024) | They do not. Federal Reserve Banks' tenders for their own account are awarded in addition to the public offering amount (Treasury auction rules; confirm the wording in a 2023 announcement). The redeemed part (maturing SOMA up to the cap) is paid from the TGA and financed mostly through bills over weeks: an aggregate effect with no CUSIP target. The settlement-date version (reserve drain on the 15th and month-end) is round 1's dropped "SOMA runoff" plus the tested clocks COUPON15-1, TURN-1, TAXDAY-1; with the redeemed amount as a size: about 40 cash-development dates (QT1), 14 validation, 48 recent; a ZT 3-session sd of about 4 bp gives an MDE about 1.3 bp, an implausible effect. |
| QT bill redemptions (when coupon maturities fall below the cap, SOMA redeems bills) | The weekly SOMA file shows which bills ran off, but the Treasury's response is bill auction size, the BILLSR3-1 family (rejected). |
| TGA swings as forced reserve flows into SR1/ZQ | Round 2's arithmetic: SR1/ZQ front round trip about 0.31 bp, L0 bar about 0.93 bp, so a SOFR deviation of k bp lasting d days needs k x d >= 28 bp-days. Outside September 2019, TGA-driven SOFR moves were a few bp for one or two days (about 2-10 bp-days). Below the tick. |
| TGA swings in cash bills or ZT (tax dates, settlement dates, surprise TGA build from the DTS) | Tax dates tested: TAXDAY-1 (ZT before corporate tax dates; rejected), BILLTAX-1 (batch 27). Settlement clocks tested (COUPON15-1, TURN-1). A DTS "surprise" (actual TGA change minus its calendar norm, public d+1 16:00) has no forced counterparty in a ZT trade and its bill expression is the BILLSR3-1 family. DTS format breaks in 2021-10 and 2022 (account renamed) would also need splicing. |
| Debt-limit drawdown and TGA rebuild | One episode per window (2019-08, 2021-12, 2023-06), already the information-only study DEBTCEIL-1 (batch 28 W2). |
| DTS withheld taxes as a payroll nowcast | An information signal, not a forced flow; needs consensus forecasts we do not hold (owner question C). |
| Fed buys the front CTD (basis widens) | The Desk excluded front CTDs except in 2020 (106 accepted rows in 2020, almost none in 2021-2022): no validation window. |
| CUSIP-level QE in futures 2010-2014 (deliverable basket share bought) | No cash prices before 2018; in futures it only conditions OPS-1 S3/R3 (post-close give-back, tested). Kept as a diagnostic: reconstructed SOMA float of each deliverable basket for any future OPS-1 or SQZ-type study. |
| Pre-operation anticipation by CUSIP (CUSIPs bought heavily last time are bought again) | Ambiguous sign (a CUSIP bought heavily is now richer and scarcer, so less likely to be cheapest next time) and it overlaps QEPOST-1's hold; QEEDGE-1 tests the operation-day flow with an ex-ante, unambiguous assignment. |
| Static float level (low-float twin is richer) | A level, not a trade; only changes in float can be traded, and those are QEPOST-1 (purchases) and STRIPNET-1 (stripping). |
| SOMA add-on share of a new issue as a float signal | Add-ons do not reduce the public float (above); NEWISS-1 tested the new issue after issue. |
| Treasury buybacks by CUSIP as a stand-alone card | Data not held (section 5); 2024 is the only unsealed year. Used as the recent-window route for QEEDGE-1, QEPOST-1 and OPPX-1. |

## 5. Data that would help (free)

| data | where | opens |
|---|---|---|
| Treasury buyback results by CUSIP (accepted par and price; offers if published), 2024-05 onward | Treasury Fiscal Data, buybacks security details dataset (same API family as `tsy_buybacks.csv`) | The recent-window route for QEEDGE-1, QEPOST-1, OPPX-1 (38 economic buybacks 2024-05..12), then a forward ledger. Needs owner approval as before. |
| Desk operation schedules and announcements archive (publication times, eligible and excluded lists, per-operation maximum amounts) | New York Fed operation announcements | Confirms the public times assumed in section 2 and gives a tradable size (announced maximum) for every QE card. |

## 6. Coverage checks done (no prices or returns read)

- Operation details: 60,278 rows; types and par by year; close times (2010-2014 mostly 11:00; 2020 10:30
  to 14:50); release times (mostly 10:10-11:00); `inclusionIndicator` I 52,927 / E 7,351.
- Edge pairs (QEEDGE-1) from operation ranges and the master; twin pairs (QEPOST-1 S1) from the master's
  maturity dates; switches (QEXCL-1) from consecutive inclusion flags; CTD purchases from `basis/v1`.
- SOMA share of the outgoing on-the-run at announcement (OTRFLOAT-1) from the monthly file (the weekly
  file arrived later; L0 uses the weekly one).
- MSPD STRIPS: months, CUSIPs a year, CUSIP-months above the 0.5% and 1% thresholds by window.
- DTS: 5,319 days 2005-10-03..2026-12-07; account names change in 2021-10 and 2022; category coverage.
- Buybacks: 38 economic operations in 2024 (31 liquidity support, 7 cash management), closes 14:00.
- None of the eight IDs appears anywhere in `research/` or `configs/`.
