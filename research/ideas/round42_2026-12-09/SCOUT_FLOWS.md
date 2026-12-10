# Round 42 scout: structural flows and institutional constraints on known clocks

Scout (Claude agent), 2026-12-09. Lens: forced, price-insensitive flows on public clocks. No returns,
P&L, IC or backtests were computed. Data were opened only to count events, check coverage and read
column names (FedInvest, securities master, auctions, basis build). No price after 2024-12-31 was read.

## What the scan found

Every frequent forced-flow clock has already been tested in this repo, mostly with null results:
the auction cycle (AUC, TWINAUC, REOPEN, OTRPRE, NEWISS, BILLREOP, CMB, TIPSAUC), coupon and tax
dates (COUPON15, INV, TAXDAY, BILLTAX, DTSPAY), Fed operations (OPS, QEEDGE, QEPOST, SOMA, SECLEND),
futures delivery and roll (ROLL-2, ROLLFV, SQZ, CTDRICH, DLVSTAT, ROLLPRES), option expiry (PIN, OPX,
EXLIQ), fixes and settlements (SEAS, SETREV, CLOSE16, LDNFIX), funding turns (TURN, QTRBILL, STIR-1),
rebalancers (REB, THR, EMR, RPV, LETF, CTA), issuers (ISSLOCK) and index entry and exit (IDXIN,
IDXOUT, MMF397). Quarter-end, year-end, Japanese fiscal-year and pension-deadline clocks are real but
give fewer than 40 dates in 2010-2020.

The one clock that is both monthly and has held out of sample is the month-end index rebalance. So
the best untested ideas apply the **same forced buyer to segments and hedges not yet tested**. That
gives three cards. They share one mechanism, so at most one of them can become a separate sleeve, and
all three should be read together against EOM-1. I would rather hand over three honest cards than
eight padded ones; everything else I considered is in the dropped list with a reason.

Cash-lane windows below follow the current split: pre-sample 2011-07..2017-12 (as in batch 40),
development 2018-2020, validation 2021-2022, recent 2023-2024, seal 2025-01-01.

---

## Card 1 · TIPSEOM-1: TIPS-specific month-end extension (cash TIPS against a beta-matched nominal hedge)

**Prior of holding out of sample: 0.20** (the highest of the three).

**Mechanism (who is forced, and why).** Funds that track a TIPS index (ETFs and index mutual funds
on the Bloomberg US TIPS index or ICE's inflation-linked Treasury index, plus real-return mandates
benchmarked to them) rebalance at the last business day of the month. Index rules: confirm with
Bloomberg's and ICE's methodology documents. **I checked that in every month from 2011-07 to 2020-12
(114 of 114) a TIPS auction settles on the month-end session** (`auctions.parquet`): 10-year new or
reopened in Jan/Mar/May/Jul/Sep/Nov, 30-year in Feb and Jun-Aug-Oct, 5-year in Apr-Jun-Aug-Oct-Dec.
So the TIPS index adds real duration at every month-end, and trackers must buy it at the close
whatever the price. Passive and benchmarked holders own a larger share of TIPS float than of nominal
float, and TIPS trade at a fraction of nominal volume (both: confirm with a source before
pre-registration). Per dollar, the same rebalance should therefore move TIPS more.

Nominal trackers extend at the same moment (EOM-1), so an unhedged TIPS long would mostly repeat
EOM-1. The card trades only the **TIPS-specific part**: real duration against a nominal hedge sized
by beta.

**Exact rule (H1).**
- Instrument: the on-the-run 10-year TIPS as of E-3, meaning the latest-issued 10-year TIPS CUSIP
  that already has a FedInvest price. This excludes any CUSIP settling on E: a new issue has no
  earlier price.
- Entry: FedInvest `eod_px` (about 15:30 New York) on E-3. Buy USD 3k real DV01.
- Hedge: sell ZN at the close of the one-minute bar ending 15:30:00 New York on E-3. Size: beta x
  real DV01, where beta is the slope of daily 15:30 real-yield changes on ZN-CTD yield changes over
  the 250 sessions ending E-4. Beta is fixed at entry.
- Exit: `eod_px` of the TIPS and the ZN 15:30 bar on E (the last FedInvest session of the month).
- P&L includes the index-ratio accrual over the hold. The ratio is fixed by CPI-U NSA that was
  published before entry.
- Signal: the calendar only. The month-end date and the TIPS settlement on E are public at the
  auction announcement, about a week before.
- Secondaries (reported, never deciding):
  - S1: 5-year and 30-year on-the-run TIPS separately.
  - S2: a market-value-weighted basket of all TIPS with at least one year left, beta-hedged with
    ZF and ZN.
  - S3: new-issue months against reopening months.
  - S4: the E to E+3 give-back.
  - S5: the unhedged TIPS long, reported only for its correlation with EOM-1.
  - S6: hedge with the matched-maturity nominal cash CUSIP (FedInvest, same 15:30 clock) instead of
    ZN.

**Data.**
- `data/cash/fedinvest` (`security_type == "tips"`, `eod_px`, `buy_px`; 34-49 TIPS CUSIPs a year
  over 2011-2020, median 40 at a month-end).
- `data/cash/securities/{securities,auctions}.parquet` (issue dates, terms).
- `data/macro/cpiaucns.csv` (index ratio).
- `data/macro/tips_fred` (a breakeven cross-check, not for P&L).
- `data/panels/rates_1m` (ZN 15:30).
- Real-yield and accrual code already exists from TIPSAUC-1 and TIPSSEAS-1 (batch 21).

**Events checked.** 114 month-ends, 2011-07..2020-12: 78 in pre-sample 2011-07..2017-12 and 36 in
development 2018-2020. Each is independent, one a month, and each has a TIPS settlement on E. There
are 24 more in validation 2021-2022 and 24 in recent 2023-2024.

**Closest tested cards.**
- EOM-1, the nominal futures outright: this card hedges out the nominal month-end move and keeps the
  real-specific part, so it is near-uncorrelated with EOM-1 by design (S5 measures that).
- TIPSAUC-1: TIPS reopenings around their auction, 22 trades, post-auction clock. This card uses the
  month-end clock every month, on a TIPS issue that is not the auctioned one.
- TIPSSEAS-1: known accrual seasonality. This card has no inflation view.

**Expected gross against cost.**
- Gross: my guess is +0.3 to +1.0 bp of real yield a trade. EOM-1 earns about +2.75 bp of nominal
  yield a month in development, and the TIPS-specific add-on is plausibly a fraction of that.
- Cost: two legs at desk-v1 with USD 3k DV01, about 0.03-0.05 bp each, so about 0.1 bp a round trip.
- Main risk: TIPS bid-ask in practice is wider than desk-v1's nominal-bucket mapping, which is a
  standing ruling. Pre-register a 3x cost stress.
- Second risk (the TIPSSEAS-1 lesson): a fixed 1:1 hedge leaves a nominal level beta, so the beta
  hedge and its residual beta must be reported.

**Honest prior.** 0.20 that it passes L0 on pre-sample plus development and stays positive in
2021-2024. The mechanism is the one that has held. Against it: the TIPS-specific part may be small,
and FedInvest survey noise in TIPS is larger than in nominals.

---

## Card 2 · EOMSEAS-1: seasoned off-the-run issues against the on-the-run over month-end (cash cross-section)

**Prior: 0.12.**

**Mechanism.** Fleming, Palash-Mizner and Shachar (2025) report that on the last trading day of the
month, off-the-run Treasury volume about doubles, against about +46% in benchmark interdealer
trading. The jump is largest in dealer-to-customer trades, which is consistent with passive and
benchmarked funds buying seasoned issues by index weight
(https://libertystreeteconomics.newyorkfed.org/2025/10/end-of-month-activity-across-the-treasury-market;
cited from repo catalog row CL-014). On-the-runs are held by hedgers and relative-value traders and
are the most liquid, so the same forced buying should move seasoned issues more. Prediction: seasoned
off-the-runs richen against the same-sector on-the-run into E.

Counter-force: dealers trim balance sheet at month-ends and quarter-ends (Bostrom, Bowman, Rose and
Xia, FEDS Notes 2025,
https://www.federalreserve.gov/econres/notes/feds-notes/what-happens-on-quarter-ends-in-the-repo-market-20250606.html,
cited from catalog rows GK-012 and GK-261). That could cheapen hard-to-finance seasoned issues
instead, so quarter-ends are reported separately.

**Exact rule (H1).**
- Buckets: four hedge buckets by remaining maturity (2, 5, 10 and 30 years: 1.5-3.5, 3.5-7, 7-12 and
  15-30 years).
- Long leg: at FedInvest `eod_px` on E-3, buy a market-value-weighted basket of seasoned nominal
  CUSIPs in each bucket.
  - Seasoned means issued more than one year ago.
  - Excluded: the on-the-run, the first off-the-run, the CTD of each current futures contract,
    CUSIPs with a SOMA lending fee above 5 bp that day, and bills, TIPS and FRNs.
- Short leg: in each bucket, sell the on-the-run at equal DV01. Each bucket carries USD 3k DV01 a
  leg.
- Exit: `eod_px` on E.
- Signal: the calendar and the securities master, both known before entry.
- Secondaries:
  - S1: each bucket alone.
  - S2: quarter-end months against other months.
  - S3: give-back from E to E+3.
  - S4: CUSIPs whose index amount rises that month (reopenings settled mid-month, which enter the
    index at E) against other seasoned CUSIPs.
  - S5: hedge with the bucket's future at 15:30 instead of the on-the-run; this overlaps Card 3.

**Data.**
- `data/cash/fedinvest`
- `data/cash/securities/{securities,auctions}.parquet`
- the on-the-run and bracket machinery in `src/ustalpha/cashrv/`
- `data/funding/nyfed_seclending` (SOMA fee filter)

**Events checked.** 114 month-ends, 2011-07..2020-12: 78 pre-sample and 36 development. Seasoned
CUSIPs per month-end: median 199, minimum 146. By remaining maturity, the median count is 70 at 1-3
years, 48 at 3-5, 24 at 5-7, 15 at 7-10, 12 at 10-20 and 29 at 20-30. Independent events are the 114
dates; the cross-section only reduces noise within each date.

**Closest tested cards.**
- IDXIN-1: new first issues long from ME-5 to ME; t 0.73, underpowered. This card uses seasoned
  issues, not new ones, and is hedged with the on-the-run.
- CRES-1 and CRES-2: fitted-curve residual reversion, with no clock.
- EOM-1: duration, not the cross-section.

**Expected gross against cost.**
- Gross: my guess is +0.2 to +0.6 bp of yield a trade on the DV01-matched pair. The lower half would
  not reach the 0.5 bp target.
- Cost: two cash legs at desk-v1, about 0.06-0.10 bp. Financing a short on-the-run for three days
  costs little unless the issue is deeply special.
- NOISE-1 showed that FedInvest survey noise is material for single CUSIPs; the basket design is the
  answer to that.

**Honest prior.** 0.12. The volume evidence is direct, but volume is not price, and IDXIN-1 (the
cleanest single-CUSIP index flow) found nothing.

---

## Card 3 · EOMBASIS-1: cash against futures over month-end (CTD net basis, E-3 to E)

**Prior: 0.08.**

**Mechanism.** Index replicators must hold cash bonds; their month-end buying is in cash. The cheapest
link between cash and futures is the basis trader (long cash, short futures), and month-end repo
tightness raises that trader's cost exactly then (FEDS Notes above: SOFR 5-10 bp above ON RRP around
month-ends in 2017). The basis trader therefore absorbs less of the cash demand at month-end, so cash
should richen against futures into E: the CTD's net basis rises. Futures-overlay extenders buying
futures at E push the other way, so the sign is the main uncertainty. It is registered as "cash
richens".

**Exact rule (H1).**
- Contracts: ZT, ZF and ZN, one USD 3k DV01 unit each.
- Contract choice: use the front contract, except in Feb/May/Aug/Nov. In those months E falls inside
  the roll (FND is the first business day of the next month), so use the next contract and its CTD
  (`contract_position == "next"`).
- Entry: at FedInvest `eod_px` on E-3, buy the CTD and sell futures at the CF ratio at the 15:30
  one-minute close.
- Exit: E, same clocks.
- P&L: net basis change plus three days' carry, financed at SOFR. Before 2018 the financing rate is
  EFFR plus a fixed GC spread, with a sensitivity run; three days of carry is small either way.
- Signal: the calendar only.
- Secondaries:
  - S1: each root alone, plus ZB and UB.
  - S2: quarter-ends against other months.
  - S3: give-back from E to E+3.
  - S4: front-contract-only months, with no roll overlap.

**Data.**
- `data/derived/basis/v1`: CTD, conversion factor, gross basis, implied repo and SOFR carry for ZT,
  Z3N, ZF, ZN, TN, ZB and UB. It is built only from 2018-01-02.
- `data/cash/fedinvest` from 2011-07.
- `data/panels/rates_1m`.
- `data/funding/nyfed_rates` (EFFR from 2000; SOFR, BGCR and TGCR from 2018).

**Events checked.** 114 month-ends, 2011-07..2020-12. Only 36 (2018-2020) are in the current basis
build; the other 78 need the existing build script run back to 2011-07. It reads FedInvest, which
covers those months, and futures bars from 2010.

**Closest tested cards.**
- LBASIS-1 and LBASIS-2: long-basis carry, every session, 10-session hold; regime-bound.
- NBTIME-1: basis moving-average timing.
- ROLLFV-1 and CTDRICH-1: roll and delivery clocks.
- None conditions on month-end.

**Expected gross against cost.**
- Gross: my guess is +0.1 to +0.5 bp of yield a trade. On ZN, 1/32 of a point is about 0.45 bp.
- Cost: cash plus futures at desk-v1, about 0.08 bp.
- The low end fails the 0.5 bp target, and the sign is two-sided.

**Honest prior.** 0.08. It is worth running only as a cheap add-on to Card 2's S5 (same code path).
If Card 2 is null, skip it.

---

## Recommended order

Card 1 first. It has its own buyer, a settlement on every E, and low expected correlation with EOM-1.
Cards 2 and 3 share one mechanism and can be screened together. Pre-register all three in one batch
with EOM-1's futures proxy as the positive control. Read 2011-2017 and 2018-2020 together as the
development evidence, and 2021-2022 once.

## Dropped (one line each)

- **Maturity-bucket sub-index crossings (3, 7, 10 and 20 years).** IDXOUT-1, the strongest version
  where every index sells, showed no CUSIP-specific effect after an SR3 hedge. At inner boundaries
  the buying and selling bucket funds largely offset.
- **1-3-month bill index exits (BIL-type).** Tracker AUM was about USD 2-5bn in 2010-2018 against
  more than USD 1.5tn of bills, so no plausible 0.5 bp. It may matter after 2023, but there is no
  development evidence.
- **FRN index at month-end.** The FRN ETFs were under USD 1bn before 2020. Government money funds,
  the main holders, buy at auction rather than on a month-end clock. FRNDM-1 is close.
- **ZT (or ZF) against the SR3 strip over month-end (Treasury-only index demand).** The mechanism is
  clean, but the SR3 leg costs about 0.5 bp a round trip at tick-v1, more than the likely
  Treasury-specific share of the ZT move.
- **Front-end fly (long ZF against ZT and ZN) at month-end.** It is informed by EOMC-1's leg results
  (ZF richens most), so it would not be a clean pre-registration.
- **QE month-end index re-weighting (index amounts reduced by Fed purchases).** The index rule is
  unconfirmed, and there are only about 55 QE month-ends in 2011-2020.
- **Quarter-end dealer window dressing in the cash cross-section, and quarter-end basis (CL-116).**
  Only 38 quarter-ends in 2011-2020. Kept as S2 arms of Cards 2 and 3.
- **The old CTD cheapening after the quarterly roll.** One FND date serves all roots, so there are
  only about 40 independent dates. CTDRICH-1 and SQZ-1 are close.
- **Free float of new issues after SOMA rollover add-ons.** The SOMA add-on per auction is not in
  `auctions.parquet`, and the mechanism is slow, not a clock.
- **Month-end money-fund bill demand (N-MFP reporting, repo displacement).** It is too close to
  TURN-1, QTRBILL-1 and BILLSR3-1, the STIR tick cost dominates, and GK-020 reports bill supply not
  moving bills against SOFR.
- **Weekly Thursday bill-maturity reinvestment (CX-116).** BILLREOP-1 covers the same clock, and its
  development effect was about zero.
- **The GSE mid-month cash cycle in repo (GM-248).** It is predictable and so priced in SR1 and ZQ
  averages. Sizing it needs MBS factor data we do not hold, and the ticks are too coarse.
- **401(k) and payroll-date contributions into bond funds.** They are a few USD bn a fortnight spread
  across all bonds, which is not measurable against Treasury volume, and there is no flow data.
- **ETF creation and redemption hedging (APs at 16:00 and the next morning).** There is no ETF
  share or flow data on disk, and CLOSE16-1 covers the closing push.
- **Equity option expiry and quad witching spilling into Treasuries.** There is no forced Treasury
  trader; it would be a cross-asset forecast, a lane that is closed.
- **Japanese fiscal half-years, the corporate pension contribution deadline (Sep 15), year-end
  G-SIB.** Each gives 9-18 dates in the window. The first is also G10-adjacent.
- **SLGS suspensions in debt-ceiling periods (muni escrows forced into open-market Treasuries).**
  About five episodes.
- **Operation Twist sales by CUSIP (2011-2012).** A regime that ended in 2012, so there is no
  out-of-sample period. OPS-1 already covers sales.
- **Reserve-maintenance "settlement Wednesday".** Inert with abundant reserves since 2008, and
  reserve requirements were removed in 2020.
- **SR3 quarterly IMM expiry rolls; Columbus and Veterans Day (futures open, cash closed).** Fewer
  than 40 dates.
- **Mortgage closings clustering at month-end.** The hedge flow is in TBAs, not Treasuries.
