# Proposal: signals 35-39 (Claude scout, 2026-12-05 second batch)

This is a proposal for `QUEUE.md`. It has not been adopted. No return, price, yield, volume or
signal-conditioned statistic was read to write it. The data checks were limited to these:
- directory listings under `data/` (roots and year partitions of `data/norm/v1/<schema>/`, file
  names under `data/macro`, `data/curves`, `data/ops`, `data/intl`);
- the request log `data/databento/manifest.jsonl` (schemas and symbols only);
- `configs/holdouts.toml`;
- event counts from the calendars only:
  - `configs/calendars/treasury_auctions_notes_bonds.csv` (dates, terms, offering sizes);
  - `configs/calendars/fomc_dates.csv` (statement dates);
  - an approximate business-day calendar (US federal holidays), used to count events whose windows
    touch month-end or a statement. Exact counts are made at extract.

Citations were checked on 2026-12-05 by reading the paper's text wherever it could be opened.
Anything not read in the source is marked **unverified**. Numbers marked "own arithmetic" are rough
sizing, not results.

**Cost convention** (as in `QUEUE_proposal_2026-12-05.md`):
- about 0.05 bp of yield per order per USD 3k DV01 leg of Treasury futures (`desk-v1`, rounded
  public figure);
- about 0.1 bp per round trip per leg.

The desk table stays private. Verdicts are judged at USD 3k DV01 per order, with every leg at 3k.
STIR contracts (GE, SR3) are outside `desk-v1` and use `tick-v1`.

## What the choice follows

- **The two requested cards:**
  - **#35 AUC-2**, the long-end auction concession over several days. It is a different target
    from AUC-1, which was spent intraday. Card 35 records its prior exposure in full.
  - **#36 MMOM-1**, cross-tenor maturity momentum. The check found that **Sihvonen's own paper
    argues against the 1-month cross-tenor version.** The card therefore takes its main rule from
    the one study that supports cross-tenor momentum (Durham, NY Fed SR 657) and keeps the 1-month
    lookback as a secondary.
- **Three cards of my own**, on clocks and channels no survivor uses:
  - **#37 PFD-1**: the weeks after an FOMC statement (mutual-fund flow drift), signed by the
    meeting's 2-year move;
  - **#38 SEAS-3**: the annual Treasury return cycle (calendar);
  - **#39 EQS-1**: under-priced Fed easing after equity drops, traded in STIR futures.
- **Breadth, honestly sized.** Only #35 has the power to detect the effect its literature reports
  (L2). #36-#39 are L1: under-powered, or resting on samples that differ from ours. They are cheap,
  because every input is held.
- **Not repeated:**
  - none of the IDs in `registry.toml`, `in_study.toml` or the four earlier proposals;
  - the multi-day auction cycle was declined in `QUEUE_proposal_2026-12-05.md` with "no new reason
    found". Card 35 states the new reasons.

## Ranking

| rank | ID | one-line rule | category › subcategory | book | level | data |
|---|---|---|---|---|---|---|
| 35 | **AUC-2** | Short the long-end future (UB for 30-year, ZB for 20-year auctions) against ZN, DV01-neutral, from the 15:00 mark five sessions before the auction to the 15:00 mark on auction day | Macro events › Treasury supply (multi-day auction cycle) | C/D | **L2** | held: ZN/ZB/UB/ZF 1-minute bars, rolls, auction and FOMC calendars |
| 36 | **MMOM-1** | Monthly, DV01-neutral across ZT, ZF, ZN, ZB and UB: overweight the tenors whose yields fell most (relative to the others) over months t−12..t−1, hold one month | Momentum › Cross-tenor (maturity) momentum | E | **L1** | held: the CARRY-1 extract (15:00 marks) plus ZB/UB marks |
| 37 | **PFD-1** | After each scheduled FOMC statement, hold ZN for 20 sessions against the sign of the 2-year move over the meeting (short after a hawkish move), sized by its scale | Macro events › Central bank (post-FOMC drift) | D | **L1** | held: ZT/ZN marks, FOMC calendar |
| 38 | **SEAS-3** | Long ZN through September-November, short through March-May, flat otherwise and over every month's last three sessions | Calendar and flows › Annual seasonality | E | **L1** (with an L0 replication on the GSW curve) | held: ZN marks, `data/curves/feds200628.csv` |
| 39 | **EQS-1** | After a month in which S&P 500 futures fell, buy the GE (later SR3) contract about four quarters out, sized by the fall, for three months | Rates and funding › STIR, equity-conditioned | E, STIR | **L1** | held: ES 1-minute bars, GE 2010-2023, SR3 2018-2026 |

**Why this order.** Each card was weighed on four things: evidence for this market and horizon,
power, distance from the survivors (FOMC-1 H1, EOM-1, OFI-1b, the ONI-1 lead), and time to first
result.

- **AUC-2 is first.** The NY Fed's own 10-day table, read in the PDF (SR 1188, Online Appendix
  Table A2), shows the 30-year concession: a 2.73 bp rise over the five days before the auction,
  1991-2024, significant at 1%. It also appears in off-the-run bonds (Table A3), which is what
  futures deliver. The six-hour window that AUC-1 spent is about a quarter of the 10-day effect.
  - 30-year auctions push mainly the 30-year bond, not shorter maturities, so a DV01-neutral
    spread against ZN keeps most of the effect and drops most of the noise.
  - About 97 development events detect about 1.0 bp, against a literature size of 1-2.7 bp.
  - The risk is decay: the paper's 2015-2024 total is 1.6 bp and not significant. A gate on the
    2015-2018 half is part of development.
- **MMOM-1 is second.** The power matches the literature: about 91 months detect an annual Sharpe
  near 0.55, and Durham reports information ratios of 0.42-1.01. It is calendar-free and level-free.
  - It is in the same broad family as five rejected curve studies, so its prior is modest.
  - It also tests Gemini's lead R6 (1-month horizon), which the cited paper does not support.
- **PFD-1 is third.** It has the clearest mechanism of the three cards I chose (mutual-fund
  outflows after hikes; Brooks, Katz and Lustig). Its exits sit next to FOMC-1's window without
  overlapping it.
  - Development 2010-2018 has nine hikes and small zero-lower-bound surprises, so power is
    borderline.
  - TSM-1's rejection (1-month ZT trend) is negative prior evidence.
- **SEAS-3 is fourth.** It has a peer-reviewed effect (Kamstra, Kramer and Levi, *Critical Finance
  Review* 2015), a clean calendar clock and almost no correlation with the sleeves.
  - With only eight annual cycles in development it is under-powered.
  - It earns its place because it is nearly free and has a pre-2010 replication path on the GSW
    curve.
- **EQS-1 is fifth.** It is peer-reviewed (Schmeling, Schrimpf and Steffensen, *JFE* 2022), STIR,
  and convex in equity selloffs.
  - The paper finds the excess returns significant only in recessions, and development
    (2010-2018) has none.
  - It is kept as an L1 because it diversifies FOMC-1 and EOM-1 in exactly the states where they
    lose.

**Start order:**
1. **AUC-2**: a small extract of 15:00 marks around about 290 auctions. The calendar and bars are
   held.
2. **MMOM-1**: reuses the CARRY-1 extract; ZB and UB marks are added.
3. **SEAS-3**: its L0 GSW replication (1972-2009) runs first. The futures test runs only if that
   replication shows the cycle after 2004.
4. **PFD-1**.
5. **EQS-1**: needs a GE-to-SR3 contract map.

---

## Candidate cards (`PROCESS.md` section 1; written 2026-12-05, before any data was read)

Power is the smallest mean net effect that reaches NW t = 1.5 in development:
minimum detectable mean = 1.5 × sd / √n. Noise figures are own estimates of typical 2010-2018
volatility, not measurements.

**35 AUC-2, the multi-day long-end auction concession (UB or ZB against ZN, DV01-neutral).**
- Question:
  - **Hypothesis.** Ahead of each 30-year bond auction (and, from 2020-05, each 20-year auction),
    dealers and investors make room for the new duration. Long-end yields therefore rise relative
    to the 10-year over the five sessions before the auction (Lou, Yan and Zhang; SR 1188's 10-day
    table). Does a DV01-neutral short of the long-end future against ZN, held from the 15:00 mark
    on session T−5 to the 15:00 mark on auction day T, earn money after the desk's cost, outside
    month-end and FOMC windows, after 2010?
  - **Benchmarks:**
    - (a) zero;
    - (b) control windows: the same spread over five-session windows shifted ten sessions away
      from every 20-year and 30-year auction, month-end and FOMC window. This separates the
      auction cycle from a drift in the 10s30s spread;
    - (c) the same window on ZF against ZN. A spread that has no long-end leg should show no
      concession.
  - **Falsifier.** Any of: development mean net ≤ 0; NW t < 1.5; no gain over (b); or mean net
    ≤ 0 in the 2015-01..2018-12 half (the regime SR 1188 finds weaker).
  - **Decision.** A supply sleeve with about 24 trades a year (30-year and 20-year), DV01-neutral
    and calendar-fixed. A fail closes the auction family in futures for good (intraday by AUC-1,
    multi-day here).
- Sample:
  - **Development:** 103 thirty-year auctions 2010-06..2018-12 (calendar count). None of their
    five-session windows touches a month's last three sessions; 6 contain an FOMC statement and
    are dropped, leaving **about 97 events**. There are no 20-year auctions before 2020-05.
  - **Validation:** 2019..2022, 48 thirty-year and 32 twenty-year auctions (the USD 25 million
    test of 2021-12-02 excluded), about 74 events after FOMC exclusions.
  - **Holdout:** 2023..2026-11-20, 46 thirty-year and 47 twenty-year auctions, about 88 events.
  - **Noise:** a DV01-neutral UB-ZN spread moves about 3 bp a day (own estimate: 30-year and
    7-year CTD yields, daily sd about 5.5 bp, correlation about 0.85), so about 6.5 bp over five
    sessions.
  - **Minimum detectable mean:** 1.5 × 6.5 / √97 ≈ **1.0 bp an event**.
  - **Literature (L2):**
    - SR 1188 Table A2, on-the-run 30-year, 1991-2024: pre-auction rise 2.73 bp (1% level).
      Total 10-day pressure 3.80 bp: 5.64 in 1991-2006, 6.31 in 2007-2014, 1.61 in 2015-2024
      (not significant).
    - Off-the-run 30-year (Table A3): pre-auction 2.76 bp.
    - Own arithmetic for the futures spread in development (2010-2014 strong, 2015-2018 weak),
      after some loss to the 10-year leg: 1-2 bp.
    - The test detects the full-sample size and about half of it. Hence **L2**, with the 2015-2018
      gate.
- Portfolio fit:
  - DV01-neutral, so expected |ρ| < 0.1 with FOMC-1 H1 (statement windows are excluded) and with
    EOM-1 (never holds a month's last three sessions); none with OFI-1b or ONI-1 (different clocks).
  - **The ZN hedge leg is not clean.** The 3-, 10- and 30-year auctions are held in the same week
    every month, so the 10-year auction (usually T−1) also pushes ZN up inside the window.
    - SR 1188 finds 10-year auctions spill across the whole curve, while 30-year auctions stay
      local.
    - So the spread measures the 30-year concession net of the 10-year one. Secondary 3 hedges
      with ZF (the 5-year auction falls at month-end, outside the window).
  - Common stress: long-end supply scares (2023-Q3 term-premium selloff). The trade is short the
    long end in those episodes.
- Level: **L2** on the fast track (Claude and Codex first; Grok and Antigravity from
  `pending_studies.toml`; holdout after four studies), with the holdout reading in Windows below.
- **H1 rule:**
  - **Events.** Nominal fixed-coupon auctions with original term 30 years (from 2010-06-07) or
    20 years (from 2020-05), offering ≥ USD 1 billion, competitive close 13:00 New York, from
    `configs/calendars/treasury_auctions_notes_bonds.csv`. Excluded:
    - events where an FOMC statement (`configs/calendars/fomc_dates.csv`, kind = statement) falls
      in sessions T−4..T;
    - events where any of sessions T−4..T is one of a month's last three trading sessions;
    - early-close sessions;
    - `configs/data_quality.csv` exclude rows.
  - **Legs.** Long-end leg: UB front contract for 30-year auctions, ZB front for 20-year auctions.
    The new 20-year bond lies inside ZB's 15-25 year deliverable range; the new 30-year lies in
    UB's. Hedge leg: ZN front. Rolls per `PROCESS.md` §2b; a window never spans a roll (if the
    roll falls inside, the event is moved to the new contract from the start, or dropped and
    listed).
  - **Position.** At the 15:00 mark (C1 convention) of session T−5: short USD 3k DV01 of the
    long-end leg and long USD 3k DV01 of ZN. Close both at the 15:00 mark of auction day T, about
    two hours after the results.
  - **P&L** (yield bp per USD 3k DV01): Δy_long − Δy_ZN, with Δy = −(price return in price bps) /
    D, fixed D as in AUC-1 (ZN 6.3, ZB 13.5, UB 18.5). Positive when the long end cheapens against
    ZN.
  - **Cost.** `desk-v1`, four orders an event. Stress `tick-v1`.
- Secondary (development only; every variant counted; Holm):
  1. **Post-auction rebound**: the reverse spread from the 15:00 mark of T to the 15:00 mark of T+5
     (the second half of the inverted V; SR 1188 finds the 30-year post leg −1.07 bp, not
     significant). Events whose window touches month-end are dropped (most 20-year events).
  2. Full inverted V: H1 plus secondary 1.
  3. ZF hedge instead of ZN (keeps the 10-year auction out of the hedge).
  4. Swap the contract mapping (30-year to ZB, 20-year to UB).
  5. Outright short of the long-end leg, no hedge (the level effect).
  6. **Days before auction day only**: 15:00 mark of T−5 to 15:00 mark of T−1. This is the part of
     the window no earlier study read conditioned on auctions (see Windows), and it is reported in
     every window, holdout included.
- **Data:**
  - Held:
    - ZN, ZB, UB and ZF 1-minute bars 2010-2026 (`data/norm/v1/ohlcv-1m/root={ZN,ZB,UB,ZF}`);
    - rolls (`data/ref/v1/rolls_volume.parquet`);
    - auction calendar (FiscalData plus TreasuryDirect rows, already reconciled for AUC-1);
    - FOMC calendar.
  - New extract `auc2`: 15:00 marks of ZF, ZN, ZB and UB for sessions T−6..T+6 around every 20-year
    and 30-year auction, plus the control windows of benchmark (b). Rows after 2022-12-31 removed.
- **Windows:**
  - Development 2010-06-07..2018-12-31 (30-year only), validation 2019-01-01..2022-12-31 (30-year
    and 20-year), holdout 2023-01-01..2026-11-20, by auction date. Forward from 2026-12-01: about
    24 new events a year.
  - Family `event_supply.auction_cycle_multiday` (an alias neighbour of AUC-1's
    `event_supply.auction_pressure`). Footprint: the DV01-neutral long-end-minus-ZN spread on 15:00
    marks from T−5 to T around 20-year and 30-year auctions.
  - **Prior exposure, stated in full:**
    - **AUC-1** (development and validation, 2010-06..2024-07) read ZF, ZN, ZB and UB 09:45-16:30
      on every 5- to 30-year auction day, and computed outright auction-day legs. 30-year→ZB and
      20-year→ZB were in its secondary family. So the auction-day part of H1's window (session T)
      was read through 2024-07, for an outright question.
    - **AUC-1b's one holdout run** read **UB 10:00-13:55 on every 5-, 10-, 20- and 30-year auction
      day of 2024-08..2026-11**, outright. It found the auction-day inverted V gone: pre-leg +0.06
      bp (t 0.28), gross +0.03.
      - That run chose a rule on the same mechanism (auction supply pressure) from those prices.
      - So **the auction-day session of every 30-year event in 2024-08..2026-11 is
        mechanism-exposed** for UB. The 20-year legs (ZB) and the ZN hedge were not read.
    - **Sessions T−5..T−1** were never read conditioned on an auction. EOM-1's holdout read
      month-end marks (excluded here). FOMC-1's holdout read meeting windows (excluded). SEAS-1,
      SEAS-2c and COMBO-1 holdouts read some UB 15:00 and evening prices of 2023-2026, without
      conditioning on auctions.
    - **REF-1** read ZB on the day before the quarterly refunding estimates (2010-2022). In
      February, May, August and November that day falls about 7-8 sessions before the 30-year
      auction, just outside T−5.
    - **The holdout is therefore partly exposed.** A holdout pass needs both:
      - H1 net > 0 on all events;
      - secondary 6 (T−5..T−1, never read) net > 0.

      The forward window is the only fully clean confirmation.
- **Evidence:**
  - Lou, Yan and Zhang, "Anticipated and Repeated Shocks in Liquid Markets", *RFS* 26(8), 2013,
    1891-1912. The record is verified:
    https://econpapers.repec.org/RePEc:oup:rfinst:v:26:y:2013:i:8:p:1891-1912 . I read the 2011
    working paper (FMG Discussion Paper 684): https://www.fmg.ac.uk/sites/default/files/publications/DP684.pdf .
    - Sample: 2-, 5- and 10-year **notes only**, 1980-01..2008-06; no 30-year bond.
    - On-the-run yields rise in the 5 days before the auction and fall in the 5 days after:
      +2.53 / −2.32 bp (2-year), +2.67 / −2.73 (5-year), +1.57 / −2.00 (10-year).
    - A duration-hedged long-short around 2-year auctions (t = 10 days) earns 8.62 bp an auction
      (t 3.65), Sharpe 1.08 (1.44 in the last 10 years). The published tables were **not read**.
  - Fleming, Liu and Nguyen, "Intraday Price Pressure and Order Flow Around U.S. Treasury
    Auctions", NY Fed Staff Report 1188 (2026). Text and Online Appendix read:
    https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf .
    - Online Appendix Table A2, on-the-run, 10-day window (Y−5 to Y5), 1991-06..2024-07, 30-year:
      total pressure 3.796 bp; pre 2.731; post −1.066. By sub-period: 5.636 (1991-2006), 6.314
      (2007-2014), 1.609 (2015-2024, not significant).
    - Table A3 (first off-the-run) is the same: 30-year pre 2.762.
    - The six-hour window is about 25% of the 10-day effect.
    - Spillovers: 30-year auctions create significant pressure mainly in the 30-year bond (0.90 bp
      intraday), little at shorter maturities. 5-, 7- and 10-year auctions spill across the curve.
    - The 20-year is excluded because issuance was suspended from 1986-06 to 2020-05.
    - Investment funds rose to about 70% of awards in recent years, the paper's explanation for the
      decline.
  - Gemini Deep Research #17 (`research/lit/gemini_app/rv_2026-12-03.md`) cites an "OHLCV blog":
    a +17.7 bp ZB-vs-ZN price gap around about 77 post-2020 20-year auctions (t 2.6), +17.0 without
    month-end days. **Unverified**: a search on 2026-12-05 found no such study. The card's design
    does not rely on it.
- **Edge vs cost (own arithmetic):**
  - Cost: 4 orders × 0.05 = 0.2 bp an event.
  - Gross 1-2 bp (development), perhaps 0.5-1 bp after 2015, so edge/cost is 2.5-10x.
  - Money: at a net 1.0 bp, USD 3k an event × 24 events a year (with 20-year) ≈ USD 72k a year
    (about USD 290 a day). Annual Sharpe about 0.75 (1.0 / 6.5 × √24).
- **Risks:**
  - Decay after 2015, the paper's own finding; the 2015-2018 gate and the holdout test it.
  - The 10-year auction inside the window contaminates the hedge (secondary 3).
  - Fixed durations drift as CTDs change. UB's CTD duration moves with yield level (2022).
  - Holdout exposure (above).
  - CPI often falls in the 30-year auction week; DV01-neutrality removes most of the level move,
    not the slope move.

**36 MMOM-1, cross-tenor (maturity) momentum on a DV01-neutral basket (monthly).**
- Question:
  - **Hypothesis.** Durham (NY Fed SR 657) finds that duration buckets whose returns were highest
    over months t−12..t−2 keep outperforming the others, at no net duration. Does the futures
    version earn money after the desk's cost after 2010? The version ranks ZT, ZF, ZN, ZB and UB by
    their relative yield change, holds one month and is DV01-neutral.
  - **Benchmarks:**
    - (a) zero;
    - (b) the static basket (the average H1 weights over development, held constant), which
      separates timing from a fixed curve tilt;
    - (c) a level control: H1's monthly net regressed on the month's ZN yield change. It must not
      be a level bet in disguise.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first cross-sectional curve sleeve, calendar-free. A fail closes curve
    momentum after TSM-1 (time-series) and the HLW-1 / CARRY-1 / FLY-1 curve rejections.
- **Check against spent families (requested):**
  - **TSM-1**: time-series momentum of ZT/ZF outright, a level bet. Different signal (relative
    yields) and target (DV01-neutral). Not spent, but TSM-1 found 1-month ZT momentum losing
    before cost (t −1.60, −1.32), which bears on secondary 1.
  - **XMOM-1**: equity-to-bond, cross-asset. Not this family.
  - **CRV-1**: 60-minute curve and fly reversion, intraday. Opposite sign at a different horizon;
    not spent.
  - **FLY-1**: weekly value plus carry on the 2-5-10 fly. Its pre-registration also reported a
    12-week fly-momentum diagnostic, so curvature momentum has been glimpsed in development and
    validation.
  - **HLW-1**: a 2s10s position signed by the 6-month (secondary 1: 1-month) change in the
    **2-year level**, not by relative performance. Closest neighbour: in hiking cycles both go
    flattener. Measure ρ.
  - **Conclusion**: the family `curve.maturity_momentum` is unspent; its neighbours are rejected.
- **What the cited paper says (requested):**
  - Sihvonen, "Yield Curve Momentum", *RF* 2024, studies **time-series** momentum.
  - The Dec-2021 draft I read tests cross-sectional momentum across 1-10 year bonds (section 8.6,
    Lewellen weights on past 1-month returns). It finds a mean of 0.0003% a month and an annual
    Sharpe of 0.087. The paper explains this by momentum loading on one level factor that moves all
    maturities alike.
  - So Gemini's "R6, Sihvonen 1-month cross-tenor momentum" is **not supported by Sihvonen**. The
    published version's section was not read (paywalled).
  - H1 therefore follows Durham's lookback. The 1-month lookback is secondary 1, at the 1-month
    holding horizon asked for.
- Sample:
  - Decisions on the 10th trading session of each month (away from EOM-1), from 2011-06 (needs 12
    months), so about **91 development months**. Holds do not overlap.
  - Noise: a DV01-neutral basket with gross 2 units moves about 8 bp a month (sd, like 2s10s).
  - Minimum detectable mean: 1.5 × 8 / √91 ≈ **1.26 bp a month**, an annual Sharpe of about 0.55.
  - Literature (own arithmetic):
    - Durham's long-short information ratios of 0.42-1.01 (1998-2013) imply about 1.0-2.3 bp a
      month at this noise. Detectable at the upper half.
    - Sihvonen's 1-month cross-section (Sharpe 0.09) implies about 0.2 bp, undetectable.
    - Hence **L1**.
- Portfolio fit:
  - DV01-neutral and calendar-free: expected |ρ| < 0.1 with FOMC-1, EOM-1, OFI-1b and AUC-2.
  - With the rejected HLW-1 flattener and CARRY-1 steepener: ρ to be measured (likely ±0.3 in
    trending curve years).
  - Common stress: curve reversals at policy turns (2019, 2024), when slope momentum crashes.
- Level: **L1** (Claude and Codex, development and validation; holdout declared, not run). Raise to
  L2 if development passes and validation does not veto.
- **H1 rule:**
  - **Marks and returns.** 15:00 marks and single-contract daily returns as in TSM-1/HLW-1
    (`PROCESS.md` §2b). Yield-equivalent returns r = price return / D, with D = 1.9 (ZT), 4.1 (ZF),
    6.3 (ZN), 13.5 (ZB), 18.5 (UB). TN is excluded (listed 2016).
  - **Signal.** For tenor k at decision t: m_k = Σ r_k,d over sessions t−252..t−22 (months t−12 to
    t−2; the latest month is skipped, as in Durham). The relative score is s_k = m_k − mean_j m_j.
  - **Weights.** w_k = 2 × s_k / Σ_j |s_j|. Then Σ_k w_k = 0 (DV01-neutral) and Σ|w_k| = 2. Position
    in tenor k = w_k × USD 3k DV01. Long tenors that outperformed.
  - **Hold** to the next decision. Rebalance every leg to its new weight; cost = Σ|Δw_k| × the
    per-order `desk-v1` cost at 3k, rolls two orders per leg. Stress `tick-v1`.
  - **Monthly P&L** = Σ_k w_k × Σ r_k,d over the hold, in yield bp per USD 3k DV01 unit.
- Secondary (development only; every variant counted; Holm):
  1. **1-month lookback** (sessions t−21..t): Sihvonen's horizon, Gemini R6.
  2. 2s10s only: sign of the 21-session change of (r_ZN − r_ZT) sums; hold the DV01-neutral ZT-ZN
     spread in that direction.
  3. 10s30s only: the same on ZN-UB.
  4. Lookback t−126..t−22 (6-2 months).
  5. Weekly decisions, four overlapping monthly tranches (more observations, same signal).
  6. Signal with FOMC-statement sessions removed. This tests whether the momentum is post-FOMC
     drift (Sihvonen's reading; PFD-1).
- **Data:** the CARRY-1 extract (`data/studies/carry1`: ZT, ZF and ZN 15:00 marks, bars after
  2022-12-31 removed) plus ZB and UB marks from `data/norm/v1/ohlcv-1m`. New extract `mmom1` if the
  CARRY-1 extract lacks ZB/UB. Nothing to buy.
- **Windows:**
  - Development 2010-06-07..2018-12-31 (first decision 2011-06), validation 2019-01-01..2022-12-31,
    holdout 2023-01-01..2026-11-20, by decision date. These are the CARRY-1 dates; CARRY-1, HLW-1,
    FLY-1 and TSM-1 declared the same window and never ran it (all rejected in development).
  - Family `curve.maturity_momentum`; footprint ZT, ZF, ZN, ZB and UB 15:00 marks, monthly.
  - Prior exposure:
    - CARRY-1, HLW-1, FLY-1, TSM-1, SUP-1 and POL-1 computed 2s10s, fly or ZT returns to 2022
      under other signals. Claude has seen that CARRY-1's rule was mostly a steepener and lost in
      the 2022 flattening.
    - FLY-1 reported a 12-week fly-momentum diagnostic before 2023.
    - No cross-tenor momentum statistic was computed, and no curve statistic of 2023-2026.
- **Evidence:**
  - Durham, "Momentum and the Term Structure of Interest Rates", NY Fed Staff Report 657, December
    2013. Text read: https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr657.pdf .
    - Six Barclays Treasury sub-indexes (1-3 to 20-30 years), monthly 1996-12..2013-07.
    - Lookbacks end one month back (2 to n months, n = 5..13).
    - Duration-neutral long-only: about 96 bp a year over the index, information ratio 0.64, at
      the 2-12 window; up to 120 bp, IR up to 0.79.
    - Long-short with zero duration: 91-207 bp a year, IR 0.42-1.01 (207 bp and 1.01 at 12
      months).
    - Positively skewed. The author calls the evidence uneven across lookback windows; the 5-month
      lag is the weakest.
    - Published version not checked.
  - Sihvonen, "Yield Curve Momentum", *Review of Finance* 28(3), 2024, 805-830. Record verified:
    https://econpapers.repec.org/RePEc:oup:revfin:v:28:y:2024:i:3:p:805-830. . I read the
    2021-12-22 draft (AEA 2022): https://www.aeaweb.org/conference/2022/preliminary/paper/zGaBAAG8 .
    - US 1-10y bonds, 1971-08..2019-12.
    - Section 8.6: cross-sectional momentum Sharpe 0.087, against time-series momentum.
    - Momentum is mostly one level factor and is related to post-FOMC drift.
  - Asness, Moskowitz and Pedersen (2013) and Brooks and Moskowitz (2017) are cited in Sihvonen's
    draft for small cross-country bond momentum. **Not read here.**
- **Edge vs cost (own arithmetic):**
  - Durham reports turnover of 0.14-0.34% a month in his long-only version. In futures with four
    or five legs, own guess: Σ|Δw| about 0.5-1 a month, so 0.03-0.05 bp a month, plus rolls of
    about 0.1 bp a quarter per leg.
  - Against a 1-2 bp gross, edge/cost > 10x.
  - Money: at a net 1.5 bp a month, USD 4.5k a month ≈ USD 54k a year (about USD 215 a day), annual
    Sharpe about 0.65.
- **Risks:**
  - Durham's sample (1997-2013) overlaps development 2010-2013 and ends before it.
  - Five correlated tenors give little cross-sectional breadth.
  - Momentum crashes at policy turns.
  - The front tenor (ZT) at the zero lower bound (2010-2015) has almost no variance, so weights
    concentrate on the long end.

**37 PFD-1, post-FOMC drift in ZN, signed by the meeting's 2-year move.**
- Question:
  - **Hypothesis.** After a policy-path surprise at a scheduled FOMC meeting, mutual-fund investors
    move out of (into) short and intermediate bond funds over the following weeks. Arbitrageurs
    absorb that supply slowly, so longer yields keep drifting in the surprise's direction (Brooks,
    Katz and Lustig). Does ZN held for 20 sessions against the sign of the meeting's 2-year move
    earn money after costs?
  - **Benchmarks:**
    - (a) zero;
    - (b) the same rule signed by ZN's **own** move over the meeting (long-end momentum), which
      separates the short-rate surprise from plain momentum;
    - (c) placebo dates: the same rule on non-FOMC dates matched by weekday and month.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b) and (c).
  - **Decision.** A sign-changing sleeve that starts when FOMC-1 H1 exits (15:00 on day +1), on a
    multi-week horizon no survivor uses.
- Sample:
  - 69 scheduled meetings in development 2010-06..2018-12 (the FOMC-1 count). A continuous size
    trades every meeting after an 8-meeting burn-in, so **about 61 trades**.
  - Noise: ZN 20-session yield change, sd about 15 bp.
  - Minimum detectable mean (at |w| = 1): 1.5 × 15 / √61 ≈ **2.9 bp a meeting**.
  - Literature (own arithmetic):
    - BKL: a 10 bp Kuttner surprise raises the 10-year yield 1.7 bp on the day and 14 bp after 50
      days (1989-2008).
    - Mapping a 2-year move of about 3-5 bp at a typical 2010-2018 meeting into a drift of 1-1.5 bp
      per bp of surprise at 50 days, about 40% of it by day 20, gives about 1.5-3 bp per trade.
    - Borderline. Development has nine hikes (2015-12..2018-12) and small zero-lower-bound
      surprises. Hence **L1**.
- Portfolio fit:
  - Time-disjoint from FOMC-1 H1 (which exits at day +1) and from FOMC-1 H2 (intraday).
  - Sign-changing: expected |ρ| < 0.1 with FOMC-1, EOM-1 (overlaps about one month-end in two; the
    sign is unrelated) and AUC-2 (DV01-neutral).
  - Close to the rejected TSM-1 (1-month ZT momentum) and MMOM-1 secondary 6; opposite of HLW-1's
    6-month reversal (which BKL's "partial reversion after 50 days" reconciles).
  - Common stress: policy pivots, where a hawkish meeting is followed by a crisis rally.
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Meetings.** Scheduled FOMC statements (`configs/calendars/fomc_dates.csv`, kind =
    statement); unscheduled moves excluded.
  - **Surprise proxy.** s = −(Σ r_ZT,d over sessions day 0 and day +1), in 2-year yield bp, from
    the 15:00 mark of day −1 to the 15:00 mark of day +1. This includes the 14:00 statement and the
    press conference. Positive means hawkish.
  - **Scale.** σ̃ = median |s| over earlier meetings (at least 8; strictly earlier). Size
    w = clip(s / σ̃, −1, 1).
  - **Position.** −w × USD 3k DV01 in ZN (short after a hawkish move), opened at the 15:00 mark of
    day +1, closed at the 15:00 mark of day +21. Rolls per §2b. If the next meeting's day −2 comes
    first, close at its 15:00 mark (FOMC-1's window starts there).
  - **P&L.** Yield bp × DV01, net. Cost `desk-v1`; stress `tick-v1`.
- Secondary (development only; every variant counted; Holm):
  1. Hawkish only (w > 0), BKL's finding that hike meetings carry the effect.
  2. Hold to day +50 (BKL's horizon), capped at the next meeting's day −2.
  3. Surprise from the GE (2010-2017) / SR3 (2018 on) contract about four quarters out instead of
     ZT, which moves at the zero lower bound.
  4. UB instead of ZN (BKL find the drift in longer yields).
  5. ZF instead of ZN (mutual-fund outflows hit short and intermediate funds).
  6. Meetings with a Summary of Economic Projections only.
- **Data:** held ZT and ZN 15:00 marks (the CARRY-1 extract), UB, GE and SR3 1-minute bars,
  FOMC calendar. New extract `pfd1`: marks for days −1..+51 around each meeting, rows after
  2022-12-31 removed.
- **Windows:**
  - Development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-09-30, by meeting date. Meetings after 2026-09 cannot complete a 20-session
    hold by 2026-11-20.
  - Family `monetary_policy.post_fomc_drift`; footprint ZN (ZT signal) 15:00 marks, day +1 to
    +21.
  - Prior exposure:
    - FOMC-1's holdout read ZN from day −2 to day +1 at the 2023-2026 meetings, the window in which
      the signal is formed, for its own question. ZT was not read.
    - TSM-1 computed ZT 21-session trends to 2022.
    - No statistic conditioned on the FOMC-day move after day +1 was computed.
- **Evidence:**
  - Brooks, Katz and Lustig, "Post-FOMC Announcement Drift in U.S. Bond Markets", NBER Working
    Paper 25127, October 2018, revised April 2019. Text read:
    https://www.nber.org/papers/w25127 . **Not peer-reviewed**; partly funded by AQR, as disclosed.
    - 157 scheduled meetings, 1989-06..2008-10; robustness extends to 2015-03.
    - The 10-year responds 1.7 bp on the day to a 10 bp surprise and has risen 14 bp after 50 days,
      then partly reverts.
    - The over-reaction comes from meetings with a target increase; the effects are mostly from
      positive surprises.
    - The mechanism is mutual-fund outflows from short and intermediate funds.
  - Sihvonen (*RF* 2024; draft read, above): yield-curve momentum is related to post-FOMC drift.
  - Counter-evidence held here: TSM-1 rejected 1-month ZT momentum in 2010-2018.
- **Edge vs cost (own arithmetic):**
  - Cost 0.1 bp a trade at |w| = 1.
  - Gross 1.5-3 bp, so edge/cost 15-30x if real.
  - Money: at a net 2 bp × mean |w| 0.7, about USD 4.2k a meeting × 8 ≈ USD 34k a year (about USD
    135 a day), annual Sharpe about 0.4.
- **Risks:**
  - Few hikes in development; zero-lower-bound surprises are small.
  - Since 2019 the 15:00 mark on day 0 falls mid-press-conference (handled by using day +1).
  - The mutual-fund channel may have changed with ETFs.

**38 SEAS-3, the annual Treasury return cycle (ZN, calendar months).**
- Question:
  - **Hypothesis.** Kamstra, Kramer and Levi find mean monthly Treasury returns peak in October and
    trough in April, more than 80 bp apart (1952-2004, **unverified** period). They tie it to a
    seasonal risk-aversion proxy and rule out auction and debt-supply schedules, the FOMC cycle,
    macro seasonals and cross-hedging. Does a long-fall / short-spring ZN rule earn money after
    2010, out of their sample?
  - **Benchmarks:**
    - (a) zero;
    - (b) always long ZN in the same months, which separates the long-short contrast from the
      unconditional bond premium;
    - (c) the same rule shifted by six months (placebo).
  - **Falsifier.** Development mean net ≤ 0 or NW t < 1.5. Before that, an L0 gate: the GSW
    replication (secondary 1) shows no positive fall-minus-spring difference over 2005-2009.
  - **Decision.** A calendar sleeve uncorrelated with event sleeves, or the end of seasonality
    claims for Treasuries.
- Sample:
  - Development 2010-06..2018-12: 9 autumn blocks (2010-2018) and 8 spring blocks (2011-2018),
    so **about 51 active months**, 17 independent blocks.
  - Noise: ZN monthly yield change, sd about 20 bp.
  - Minimum detectable mean: 1.5 × 20 / √51 ≈ **4.2 bp per active month**.
  - Literature (own arithmetic): 80 bp of monthly return peak to trough on mid- and long-term bonds
    is about 13 bp of yield. Three-month blocks centred on the peak and trough average perhaps
    ±3-5 bp a month around the mean. Borderline, hence **L1**. The L0 replication adds power from
    the GSW curve (1972-2009), which cannot decide a futures verdict.
- Portfolio fit:
  - Fixed calendar direction:
    - with FOMC-1 H1 (long ZN around meetings), aligned in autumn and opposed in spring, expected
      ρ about 0;
    - with EOM-1, none (month-end sessions are excluded).
  - Unrelated to AUC-2, MMOM-1 and OFI-1b.
  - Common stress: a spring rally or autumn selloff year (2020 spring rally, 2022 autumn selloff).
- Level: **L1**, with an L0 replication first.
- **H1 rule:**
  - **Months.** Long USD 3k DV01 ZN through calendar months September, October and November. Short
    USD 3k DV01 through March, April and May. Flat in other months.
  - **Month-end.** Flat over the last three trading sessions of every month (EOM-1's window). So a
    month's hold runs from the 15:00 mark of the previous month's last session to the 15:00 mark of
    the fourth-to-last session.
  - **Marks, rolls.** §2b. P&L in yield bp × DV01, net.
  - **Cost.** `desk-v1`, about four orders a month; stress `tick-v1`.
- Secondary (development only except 1; every variant counted; Holm):
  1. **L0 replication (run first, not a futures test):** the same months on GSW 10-year zero-coupon
     monthly excess returns (`data/curves/feds200628.csv`; GSW starts 1961). Two periods:
     1972-2004 (inside the paper's sample) and 2005-2009 (after it, before development).
  2. Shift one month earlier (long August-October, short February-April). The onset of the
     seasonal proxy leads the return peak.
  3. Month-end sessions included.
  4. ZF instead of ZN.
  5. Long autumn only.
  6. UB instead of ZN.
- **Data:** held ZN marks (CARRY-1 extract), GSW curve. New extract `seas3` only if UB is needed.
- **Windows:**
  - Development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-11-20 (2026-11 a partial month), by month.
  - Family `calendar.annual_treasury_seasonal`; footprint ZN 15:00 marks in the six active months,
    excluding month-end sessions.
  - Prior exposure:
    - EOM-1's holdout read month-end marks (excluded here); FOMC-1's holdout read meeting windows,
      some inside active months.
    - No month-of-year statistic was ever computed.
    - Everyone knows the 2022 selloff (spring 2022 short gains, autumn 2022 long loses): the
      validation window is common knowledge.
- **Evidence:**
  - Kamstra, Kramer and Levi, "Seasonal Variation in Treasury Returns", *Critical Finance Review*
    4(1), 2015, 45-115. Record and abstract verified:
    https://ideas.repec.org/a/now/jnlcfr/104.00000021.html .
    - More than 80 bp peak to trough in mean monthly returns.
    - The seasonal proxy explains more than 60% of the seasonal variation.
    - White's reality check passed.
    - Not explained by the factors listed in the hypothesis above.
  - Peak in October and trough in April: University of Toronto news release,
    https://www.utoronto.ca/news/winter-months-sad-us-treasury-securities-study-reveals .
  - The sample 1952-2004 comes from a CXO Advisory summary only, **unverified**:
    https://cxoadvisory.com/calendar-effects/mirror-image-seasonality-for-stocks-and-treasuries .
  - The paper's text was not opened (the publisher returned 403).
- **Edge vs cost (own arithmetic):**
  - Cost about 0.2 bp a month against 3-5 bp gross.
  - Money: at a net 4 bp, USD 12k a month × 6 ≈ USD 72k a year (about USD 290 a day), annual Sharpe
    about 0.5.
- **Risks:**
  - The mechanism (seasonal mood) is contested.
  - Eight cycles cannot separate a seasonal from a few large years.
  - Seasonal rules invite month-shifting after the fact (secondary 2 is the only shift allowed).

**39 EQS-1, equity drops and under-priced Fed easing (GE, then SR3).**
- Question:
  - **Hypothesis.** Schmeling, Schrimpf and Steffensen find that excess returns on fed funds
    futures and OIS are expectation errors, not term premia. After stock-market drops, investors
    under-estimate how far the Fed will ease: a fall in stocks predicts positive excess returns on
    a long position, and a rise predicts nothing. After a down month in S&P 500 futures, does a long
    position in the STIR contract about one year out earn money over the next three months, after
    costs?
  - **Benchmarks:**
    - (a) zero;
    - (b) always long the same contract (the unconditional premium, ZQ-1's question, rejected);
    - (c) the symmetric rule (also short after up months), which tests the asymmetry.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A crisis-convex STIR sleeve that earns when FOMC-1 and EOM-1 are most likely to
    lose.
- Why not declined again:
  - `QUEUE_proposal_2026-12-04.md` declined the "Fed put in STIR" (Cieslak and Vissing-Jorgensen)
    because it showed stock declines predict cuts, not that futures under-price them.
  - SSS show exactly the missing part: **futures excess returns** are predictable from past stock
    returns, in and out of sample.
- Sample:
  - About 102 development month-ends; about 35-40% are down months, so about 38 tranches, with
    3-month holds overlapping in clusters. Effective n about 30.
  - Noise: 3-month change in the implied rate of the GE contract four quarters out, sd about 15 bp
    (own estimate; lower at the zero lower bound).
  - Minimum detectable mean: 1.5 × 15 / √30 ≈ **4 bp per full-weight tranche**.
  - Literature:
    - SSS: a 10% monthly drop predicts excess returns of up to 19 bp (full sample, FF futures from
      1990 and OIS from 2001-12, to 2021-09).
    - But excess returns are not significant outside recessions, and development has none.
    - Own arithmetic: near zero in development, large in 2019-2020 (validation).
    - **L1**; read the result with its power.
- Portfolio fit:
  - Long STIR after equity falls: expected ρ about −0.2 with FOMC-1 and EOM-1 in stress months
    (diversifying), about 0 otherwise.
  - Close to ZQ-1's family (STIR premia), whose holdout (contract months 2023-2026) was never run.
  - Common stress: a stagflationary selloff (2022), when stocks fall and the Fed hikes. The trade
    loses then.
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Signal.** r_m = ES front-contract return from the 15:00 mark of the last session of month m−1
    to the 15:00 mark of the last session of month m (rolls per §2b).
  - **Tranche.** If r_m ≤ 0, open a tranche of weight q = min(−r_m / 10%, 1) × ⅓ unit, where 1 unit =
    USD 3k DV01. Long the quarterly contract whose reference quarter starts 9-12 months after month
    m: GE through 2017-12, SR3 from 2018-01, switched at a pre-declared date, never mid-hold.
    Opened at the 15:00 mark of month m's last session; closed at the 15:00 mark of the last session
    of month m+3. At most three tranches are open.
  - **P&L.** −Δ(100 − price) in bp × DV01, net.
  - **Cost.** `tick-v1` (one tick plus USD 2.50 per contract per round trip); stress 1.5 ticks.
- Secondary (development only; every variant counted; Holm):
  1. Hold 6 months.
  2. The contract about two quarters out.
  3. Symmetric (short after up months).
  4. Signal: ES drawdown from its 63-session high instead of the monthly return.
  5. ZT instead of STIR (`desk-v1` cost, a 2-year proxy for the same error).
  6. Condition on dispersion in the NY Fed Survey of Market Expectations (SSS find forecaster
     disagreement predicts the errors). Free availability of percentile history is
     **unverified**; dropped if not available before registration.
- **Data:** held ES 1-minute bars (2010-2026), GE (2010-2023), SR3 (2018-2026) bars and
  statistics, rolls. New extract `eqs1`: month-end marks of ES and the GE/SR3 strip, rows after
  2022-12-31 removed.
- **Windows:**
  - Development 2010-07-01..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-08-31, by tranche start. Tranches must close by 2026-11-20.
  - Family `stir.equity_conditioned_easing_error`; footprint GE/SR3 contracts 2-5 quarters out at
    month-end marks.
  - Prior exposure:
    - ZQ-1 read ZQ settlements (and SR3 held to final, secondary) to 2022 and found small gains at
      the zero lower bound and losses in hiking cycles. Its holdout was not run.
    - STIR-1 read SR1-ZQ spreads.
    - XMOM-1, REB-1, TAIL-1 and VVR-1 read ES before 2023. XMOM-1's holdout (ES from 2023-03) was
      not run.
    - No equity-conditioned STIR statistic was computed.
- **Evidence:**
  - Schmeling, Schrimpf and Steffensen, "Monetary Policy Expectation Errors", *JFE* 146(3), 2022,
    841-858. Accepted version read: https://openaccess.city.ac.uk/id/eprint/30048/ ; BIS WP 996:
    https://www.bis.org/publ/work996.htm .
    - Excess returns are driven by expectation errors; term premia are negligible.
    - A 10% monthly stock drop predicts excess returns up to 19 bp across horizons. Rises carry no
      predictive power.
    - Out-of-sample R² for the stock market is positive and significant (Internet Appendix Table
      IA.10).
    - Excess returns are not significant outside recessions (footnote 33).
  - Cieslak and Vissing-Jorgensen, "The Economics of the Fed Put", *RFS* 34(9), 2021: the
    mechanism (the Fed reacts to stock declines). Verified in the earlier proposal.
- **Edge vs cost (own arithmetic):**
  - Cost about 0.6 bp a full-unit round trip (0.5 bp tick on deferred contracts, plus fees).
  - A typical −3% month (q about 0.1 unit) with a 5-6 bp predicted move nets about 0.5 bp × 0.1
    unit: small.
  - The sleeve's value is in rare large drops (2011-08, 2018-12, 2020-03): about USD 15-30k a
    year at 1 unit. STIR depth allows larger sizes.
- **Risks:**
  - Development has no recession, so a fail there is expected and weak evidence.
  - The GE-to-SR3 splice (LIBOR to SOFR).
  - Hiking-cycle drawdowns (2022) are where the asymmetry fails.

---

## Considered and not proposed (reserves)

| idea | why not now |
|---|---|
| Gemini R6 taken literally (1-month cross-tenor momentum, attributed to Sihvonen) | Sihvonen's draft (section 8.6) finds cross-sectional maturity momentum with an annual Sharpe of 0.087 and explains why (one level factor). Kept only as MMOM-1 secondary 1. |
| Flight-to-safety give-back: short ZN the day after a flight-to-safety day (Baele, Bekaert, Inghelbrecht and Wei, *RFS* 33(2), 2020, record: https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:2:p:689-746. ; FEDS 2014-46 text read: https://www.federalreserve.gov/pubs/feds/2014/201446/201446pap.pdf) | At their threshold (κ = 1.5), 0.79% of days qualify, about 17 development days. The bond give-back after a spell is entirely due to days inside longer crisis periods (ordinal method). Spell ends are known only afterwards. Too few events and an ex-post definition. |
| Pre-FOMC drift in long bonds (Pan and Peng 2026; `research/lit/next_leads_papers_2026-12-01.md`) | A sub-window of FOMC-1 H1, whose holdout is spent: forward-only. |
| TIPS auction hedging pressure in nominal futures | No study found (search 2026-12-05); AUC-1 excluded TIPS, so the footprint is clean, but there is no evidence to register against. |
| Corporate bond issuance hedging (rate locks) | Only press analysis found (Reuters, 2025, via search: https://investing.com/news/economy-news/analysiscorporate-hedging-to-save-debt-costs-may-have-worsened-10yr-selloff-3818564 , **unverified**). Daily issuance data are not free. |
| Treasury futures roll calendar-spread reversion | Only a practitioner study (Gholizadeh and Narayanan, 2018, on the CME site: https://www.cmegroup.com/market-data/files/a-descriptive-study-of-us-treasury-rolls-aug-20-2018.pdf , search summary, **unverified**). Declined before; no new peer-reviewed reason. |
| Pre-holiday effect in Treasury futures | Only press coverage of a bank study (Business Insider, via search, **unverified**) and non-Treasury futures papers. |
| Post-auction drift signed by auction results (tail, indirect share; Somogyi, Wallen and Xu, 2025) | The PDF returned 404; **unverified**. It is the same auction family as AUC-2, and AUC-1's dealer-share conditioners (H-C1, H-C3) found nothing intraday. |
| Gemini's "OHLCV blog" result for 20-year auctions | Searched, not found: **unverified**. AUC-2 tests the question with a design fixed from SR 1188 instead. |
| Survey-minus-futures gap as a STIR premium signal (Liberty Street Economics 2016 note, found by search) | SSS find term premia negligible and expectation errors dominant, so the gap is not a premium to harvest. The dispersion part is EQS-1 secondary 6. |
| Gemini R4, macro-surprise slope drift | 08:30 family (holdout 2024-01..2025-07 reserved); post-FOMC slope drift is PFD-1. |

## Suggested next steps (for Claude; none done here)

1. Before registering AUC-2:
   - re-read SR 1188 Online Appendix Tables A2-A3 for the pre/post split by sub-period (only the
     total is given by sub-period);
   - decide whether the 2024-08..2026-11 auction-day exposure (AUC-1b) makes H1 or secondary 6 the
     holdout decision;
   - declare `[auc2]` in `configs/holdouts.toml` with the prior-exposure lines above and a forward
     window from 2026-12-01.
2. Ask Codex for, in this order:
   - the `auc2` marks extract (with control windows);
   - ZB and UB marks added to the CARRY-1 extract (MMOM-1);
   - the GSW monthly table for the SEAS-3 L0 replication;
   - `pfd1`;
   - `eqs1` with a declared GE-to-SR3 switch date.
3. Run the SEAS-3 L0 replication before declaring `[seas3]`. If 2005-2009 shows no autumn-minus-
   spring difference, drop SEAS-3 to the reserves.
4. For MMOM-1, try to read the published *RF* section on cross-sectional momentum (paywalled) and
   check whether Durham SR 657 was published.
5. In COMBO-1:
   - measure AUC-2 against AUC-1's auction days;
   - MMOM-1 against HLW-1 and CARRY-1 positions;
   - PFD-1 against TSM-1;
   - EQS-1 against FOMC-1 and EOM-1 in down-equity months.
