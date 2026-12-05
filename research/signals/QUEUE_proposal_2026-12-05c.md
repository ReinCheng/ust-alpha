# Proposal: signals 40-49 (Claude scout, 2026-12-05, round 4)

This is a proposal for `QUEUE.md`. It has not been adopted. No return, price, yield, volume or
signal-conditioned statistic was read to write it. The data checks were limited to these:
- directory listings under `data/norm/v1/<schema>/root=*/` (year or date partitions only);
- row counts of the CME `status` schema by action, reason, year and symbol type (no prices), to size a
  trading-pause idea (it failed: see the reserves);
- event counts from `configs/calendars/fomc_events.csv` and `fomc_dates.csv` (statements, SEP
  meetings, minutes, statement times) and `configs/holdouts.toml` (declared windows and exposures).

Citations were checked on 2026-12-05 by fetching each source. "Text read" means the paper's own text
was opened (PDF converted to text, or the web page); "record" means only a bibliographic record or
abstract was opened; anything not opened is marked **unverified**. Numbers marked "own arithmetic"
are rough sizing, not results.

**Cost convention** (as in `QUEUE_proposal_2026-12-05b.md`):
- Treasury futures (`desk-v1`): about 0.05 bp of yield per order per USD 3k DV01 leg (rounded public
  figure), so about 0.1 bp a round trip per leg. The desk table stays private.
- STIR (SR1, SR3, GE, ZQ; `tick-v1`): one tick (0.25 bp of rate in the front contract, 0.5 bp
  further out) plus USD 2.50 a contract, about 0.06-0.1 bp, so about 0.3-0.6 bp a round trip.
- Verdicts are judged at USD 3k DV01 per order, every leg at 3k. 1 bp = USD 3k.

**Power convention.** The minimum detectable effect (MDE) is the smallest mean net effect that
reaches NW t = 1.5 in development: MDE = 1.5 × sd / √n. Noise figures are own priors for 2010-2018
(ZN about 6 bp a day, 1.5 bp an hour; ZT about half of ZN at the zero lower bound), not measurements.

## What the choice follows

- **The brief.** Ten cards, numbered 40-49, on held or free data, each on a mechanism with
  peer-reviewed or central-bank evidence, none the same mechanism as a studied, in-study or proposed
  signal, favouring event time, order flow, microstructure, intraday cross-asset links, STIR
  plumbing and relative value inside the futures complex.
- **What the record says.** Survivors (FOMC-1 H1, EOM-1, OFI-1b, ONI-1, OPS-1, ANN-1) earn several
  basis points on few events, or fade identifiable flow. Calendar rules, curve reversion, unconditional
  flow continuation and minute-level lead-lag all died on cost (XA-1, CRV-1, OFI-1 H1, SEAS-1/2).
- **What was left after the screen.** The 931-row catalogue has 49 open rows, mostly weak. The
  strongest new material this round is **central-bank research from 2022-2026 on how markets
  process Fed and ECB information**: predictable FOMC surprises (Bauer and Swanson, *AER* 2023),
  slow adjustment to the dot plot (NY Fed SR 1204, Sept 2026; FEDS 2026-026), transatlantic
  information spillovers (Jarociński, *JIE* 2022) and the minutes (Rosa, FRBNY *EPR* 2013;
  FRBSF EL 2016-37). These give event-time cards on new days with sign-varying positions.
- **Honest about the intraday microstructure cards.** Four cards (#45, #47, #48, #49) have large
  samples but transfer evidence (FX, equities or contemporaneous Treasury results), and their likely
  gross edge is near the 0.1 bp round trip. They are cheap L1 checks ranked last, with an early kill.
- **STIR plumbing.** The three Gemini DR#19 leads were re-checked with SR1 bars now held (section
  after the cards). All three stay off the queue: two are cost-killed by construction (a monthly or
  quarterly average dilutes a one-day funding spike by 1/30 to 1/90), the third is ATT-1. The STIR
  cards proposed instead (#40, #41, #46) are event-time trades on policy information.
- **Not repeated:** none of the IDs in `registry.toml`, `in_study.toml`, `pending_studies.toml` or
  the five earlier proposals (cards 15-39), and no reserve row declined earlier without a new reason.

## Ranking

| rank | ID | one-line rule | category › subcategory | book | level | data |
|---|---|---|---|---|---|---|
| 40 | **SEP-1** | At the 15:00 mark the day after each SEP release, position the STIR contract nearest the end-of-next-year dot toward the new median dot (sized by the dot-minus-market gap); hold to the session before the next SEP meeting | Macro events › Central bank (dot-plot adjustment) | E, STIR | **L1** | held: ZQ, GE (2010-2023), SR3 and SR1 (2018-) bars; free: SEP medians, FRED 3m LIBOR (GE basis) |
| 41 | **MPS-1** | Before each scheduled FOMC statement, take ZT against the sign of stock-plus-commodity news since the last meeting (short after rallies); hold from 10 minutes before to 20 minutes after the statement | Macro events › Central bank (predictable policy surprise) | A | **L1** (holdout declared with stated exposure; forward window) | held: ZT/ES/CL/HG/GC 1-minute bars, FOMC event times; secondary GE/SR3/ZQ |
| 42 | **ECB-1** | On ECB decision days, when euro-area rates and stocks moved together in the announcement window (an information shock), take ZT in the direction of the euro-area rate move from 10:00 ET to the 15:00 mark three sessions later | Cross-asset › Foreign central-bank information spillover | C/D | **L1** | free: EA-MPD surprise database, ECB meeting calendar; held: ZT/ZF bars, GE/SR3 |
| 43 | **LIQ-1** | Size the ONI-1 and OFI-1b fades by the lagged state of liquidity supply (VIX relative to its 1-year median; dealer balance-sheet use as secondary) | Order flow and microstructure › Liquidity-provision state (conditioner) | A/C overlay | **L1** (development and validation only; before ONI-1's holdout) | held: ONI-1/OFI-1b study trade files, `data/macro/vix.csv`; free: NY Fed primary-dealer statistics |
| 44 | **MIN-1** | On FOMC-minutes days, follow ZF's 14:00-14:05 move from 14:06 to 14:55 | Macro events › Central bank (minutes) | A/B | **L1** | held: ZF/ZT 1-minute bars, minutes dates; free: minutes and statement texts |
| 45 | **PNF-1** | After 10:00 ISM and Conference Board releases, follow the strip's signed flow of 10:00-10:10 not explained by the price move, from 10:11 to 10:40, in ZN | Order flow and microstructure › Post-news informed flow | A | **L1** | held: tick-rule flow (`tickflow_1m`), ZN-UB bars, PRE-1's frozen 10:00 calendar |
| 46 | **DOT-1** | Six weeks after each SEP, position the end-of-next-year STIR contract to keep moving away from the stale median dot, in the direction of the market-minus-dot gap; hold to the session before the next SEP meeting | Rates and funding › STIR, stale-guidance anchoring | E, STIR | **L1** | shared with SEP-1 |
| 47 | **RND-1** | After ZN trades one tick through a fresh whole- or half-point handle, hold in the crossing direction for 15 minutes (stop-loss cascades) | Order flow and microstructure › Price levels (stop clustering) | A | **L1** (power for L2; edge vs cost doubtful) | held: ZN/ZF/ZB/UB 1-second bars 2010-2026 |
| 48 | **XFL-1** | When 15-minute signed flow in ZT+ZF diverges from flow in ZN+ZB+UB (DV01-weighted), hold ZN in the front end's direction for 30 minutes | Order flow and microstructure › Cross-tenor flow lead | A | **L1** | held: `tickflow_1m` for ZT-UB |
| 49 | **PER-1** | In each 30-minute US-day slot, hold ZN in the direction of that slot's demeaned average return over the previous 20 sessions when it is extreme | Calendar and flows › Intraday return periodicity | A | **L1** (cheap check, early kill) | held: ZN 1-minute bars |

**Why this order.** Each card was weighed on evidence for this market and horizon, power, edge
against cost, distance from the survivors, and time to a first result.

- **SEP-1 is first.** It has the strongest and most recent central-bank evidence of a *drift*, not
  an impact: NY Fed SR 1204 (text read) finds that a 25 bp dot surprise moves OIS forwards about
  5 bp on the day and that market expectations then keep moving toward the dots, reaching about
  18 bp after roughly two quarters. That is several basis points a trade against a STIR round trip
  of 0.3-0.6 bp (edge/cost near 10x). It trades the STIR book on a clock no survivor uses.
  - The risk is power (28 development events) and the 2014-2016 episode, when the dots converged
    down to the market rather than the reverse. Both are stated in the card.
- **MPS-1 is second.** Bauer and Swanson (*AER* 2023, Table 3, text read) find that public stock,
  commodity, slope and payroll news predicts the 30-minute FOMC surprise, R² 0.12-0.20 over 1990-2019.
  The trade is 30 minutes on 8 days a year, sign-varying, at the desk cost of one ZT round trip.
  - The authors themselves call the predictability *ex post* (markets learning the Fed's reaction
    function), so a real-time rule may find nothing. That is exactly the question the card decides.
- **ECB-1 is third.** It brings about 8-12 new event days a year from outside the US calendar.
  Jarociński (ECB WP 2482, text read; *JIE* 2022) finds that ECB information shocks move the US
  1-year yield 0.33 bp per bp after one day and 0.53 after three, while pure ECB policy shocks do not
  spill over at all: a documented multi-day build-up. The expected size is near the MDE (L1).
- **LIQ-1 is fourth but cheapest.** It needs no new extract and could lift two survivors' Sharpe
  (Nagel, *RFS* 2012: the return to liquidity provision rises with VIX). It must be registered
  before ONI-1's holdout is run.
- **MIN-1 and PNF-1** use unspent event clocks (14:00 minutes days; 10:00 releases after the print)
  with central-bank or peer-reviewed evidence that information is absorbed over an hour, not a
  minute, but no published drift. Both are L1 with priors below the top three.
- **DOT-1** is the other half of the dot-plot evidence (Engstrom, FEDS 2026-026: forecasts stay
  anchored to stale dots). It shares SEP-1's extract, costs almost nothing extra, and its sign can
  oppose SEP-1's, so the two are measured together.
- **RND-1, XFL-1, PER-1 last.** Large samples (MDE 0.02-0.04 bp) but transfer or contemporaneous
  evidence, and an expected gross edge at or below the 0.1 bp round trip: the XA-1 lesson. Each has
  an early kill on development gross before any cost work.

**Start order:**
1. **LIQ-1**: reads the ONI-1 and OFI-1b development and validation trade files plus VIX; register
   before ONI-1's holdout run.
2. **SEP-1 and DOT-1** together: one extract of daily STIR marks and a hand-entered SEP-median table.
3. **MPS-1**: FOMC event times are held; needs ZT around 69 + 31 statements and ES/CL/HG/GC marks.
4. **ECB-1**: download EA-MPD and the ECB calendar first; drop the card if EA-MPD has no 2010-2022
   rows with the Euro Stoxx window.
5. **MIN-1**, then **PNF-1** (reuses PRE-1's frozen 10:00 calendar and OFI-1's flow).
6. **RND-1**, **XFL-1**, **PER-1**: one Codex extract each, development gross first.

---

## Candidate cards (`PROCESS.md` section 1; written 2026-12-05, before any data was read)

**40 SEP-1, the post-SEP drift of STIR expectations toward the median dot.**
- Question:
  - **Hypothesis.** Markets treat the dot plot as a conditional forecast and adjust to it only
    partially on the day, then keep moving toward it for about two quarters (SR 1204). Does a STIR
    position taken at the 15:00 mark the day after each SEP release, signed and sized by the gap
    between the new median dot and the market-implied rate for the same date, earn money after
    `tick-v1` costs?
  - **Benchmarks:** (a) zero; (b) the same holding windows with the sign of the market's own move
    over the SEP meeting (T−1 15:00 to T+1 15:00), which is PFD-1's signal type: the card must add
    information beyond the reaction; (c) the gap measured against the *previous* SEP's dots (stale
    dots), which separates new information from a standing dots-above-market bias.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b) or (c).
  - **Decision.** A STIR sleeve on a quarterly clock, sign-varying, no duration bias by design.
- Nearest studied or proposed: **PFD-1** (post-FOMC drift in ZN signed by the meeting's 2-year
  move, in study), **ZQ-1** (unconditional fed funds premium, rejected), **EQS-1** (equity-conditioned
  STIR, proposed). SEP-1 differs from all three in its signal: the Fed's own published path versus
  the market path, not the market's move, a premium or equities.
- Sample:
  - Dots exist from 2012-01. SEP meetings with dots: **28 in development** (2012-01..2018-12), 15 in
    validation (2019-2022; March 2020 had no SEP), 15 in the holdout (2023-01..2026-09). Calendar
    count from `fomc_events.csv`. Holds do not overlap (one SEP to the next).
  - Noise (own priors): change over about 60 sessions in a 4-8 quarter ahead implied rate, about
    8 bp at the zero lower bound (2012-2015), 20 bp in 2016-2018; about 15 bp across development.
  - **MDE** at |w| = 1: 1.5 × 15 / √28 ≈ **4.3 bp of rate a trade**.
  - **Literature (own arithmetic from SR 1204's impulse response):** after a 25 bp surprise the market
    moves 5 bp on the day and about 13 bp more over two quarters, so about 35-40% of the remaining
    gap closes per quarter. SR 1204 reports surprises with standard deviations of 12-26 bp across
    horizons, so a typical trade earns 4-8 bp: at the MDE. Hence **L1**.
  - Against cost: 0.3-0.6 bp a round trip, so edge/cost about 10x if the effect holds.
- Portfolio fit:
  - Starts when FOMC-1 H1 exits (T+1 15:00) and holds through the next quarter; overlaps PFD-1's
    20-session window (ZN, signed by ZT's meeting move). Correlation with PFD-1 to be measured on
    development positions; both may be "short after hawkish news".
  - No overlap with EOM-1, OFI-1b, ONI-1 or OPS-1 in mechanism. Through month-ends it is a STIR
    position, not duration in the long end.
  - Common stress: policy turns where the Fed abandons its own dots (2015-2016, 2019, 2022).
- Level: **L1** (Claude and Codex; development and validation; holdout declared, not run). Raise to
  L2 if development passes and validation does not veto.
- **H1 rule:**
  - **Target date.** The end of the year after the SEP year ("next year" dot). Market-implied rate:
    the ZQ contract for December of that year while it is liquid enough (2+ trades a day in the
    15:00 bar, checked at extract), otherwise the GE contract (to 2017-12) or SR3 contract (from
    2018-06) whose reference quarter covers that date.
  - **Basis adjustment.** GE references 3-month LIBOR, not the funds rate: subtract the trailing
    60-session mean of (3m LIBOR fixing − EFFR) from the GE-implied rate (FRED, free; known at the
    15:00 mark). SR3 references SOFR: subtract the trailing 60-session mean of (SOFR − EFFR). These
    adjustments are frozen now and not tuned.
  - **Gap.** G = median dot (midpoint of the target range convention as published) − adjusted
    market-implied rate at the 15:00 mark of T+1, in bp.
  - **Position.** w = clip(G / 25 bp, −1, 1) × USD 3k DV01 in the chosen contract; short futures
    when G > 0 (rates expected to rise toward the dots).
  - **Exit.** 15:00 mark of the session before the next SEP statement. Contracts never span a roll:
    if the chosen contract's last trade date falls inside the hold, use the next contract from entry.
  - **P&L** in bp of rate per USD 3k DV01: w × (implied-rate change), positive when the market moves
    toward the dot. **Cost** `tick-v1` per contract at the entry date; stress `tick-1.5`.
- Secondary (development only; every variant counted; Holm):
  1. Current-year dot with SR1/ZQ (shorter horizon; SR1 from 2018-05).
  2. Two-year-ahead dot ("year after next") with GE/SR3.
  3. Hold one month instead of to the next SEP.
  4. Sign only (|w| = 1).
  5. Survey-based surprise instead of the market gap: median dot minus the NY Fed survey median of
     expected dots (Survey of Primary Dealers / Market Participants, free from about 2014), as in
     SR 1204.
  6. ZT instead of STIR (desk-v1), for the cost comparison.
- **Data:**
  - Held: ZQ 1-minute bars 2010-2026, GE 2010-2023, SR3 and SR1 2018-2026
    (`data/norm/v1/ohlcv-1m/root={ZQ,GE,SR3,SR1}`), `statistics` for settlements, `data/macro/effr.csv`,
    `sofr.csv`.
  - Free: SEP median projections (Board website, one row per SEP; about 58 rows to enter by hand and
    freeze before extract); 3-month LIBOR history (FRED, discontinued series kept online).
  - New extract `sep1`: daily 15:00 STIR marks and settlements around each SEP; rows after
    2022-12-31 removed.
- **Windows:**
  - Development 2012-01-01..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-09-30 (15 SEPs; holds end before 2026-11-20), forward from 2026-12.
  - Family `monetary_policy.dot_plot_adjustment`. Footprint: STIR 15:00 marks from T+1 after each SEP
    meeting to the session before the next.
  - **Prior exposure:** ZQ-1's holdout (ZQ settlements 2023-2026) was declared and never run. STIR-1's
    holdout (SR1/ZQ 2024-12..2026-10) was declared and never run. FOMC-1's holdout read ZN only, to
    T+1. PFD-1 reads ZN from T+1 in development and validation. No STIR statistic conditioned on
    dots was ever computed. The holdout is clean for STIR prices; it is labelled "neighbour-exposed"
    because PFD-1's window overlaps in time.
- **Evidence:**
  - D'Amico, King and Torralba, "How Do Market Expectations React to the FOMC Dot Plot?", NY Fed Staff
    Report 1204, September 2026. **Text read**:
    https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1204.pdf
    - Surprises are median dots minus survey expectations (SME, and its predecessors SPD and SMP;
      Bloomberg survey), standard deviations 12-26 bp across horizons.
    - Market expectations from OIS forwards (daily), and intraday from fed funds futures and
      Eurodollar (to 2021) or SOFR futures (2021-2023); quarterly data September 2015-June 2026.
    - "a dot path 25 basis points above expectations": the market initially rises about 5 bp; a VECM
      shows the OIS forward reaching about 18 bp over about two quarters, as the SEP and the market
      converge; neither is consistent with fully rational expectations.
  - Engstrom, "Anchored to the Dot Plot", FEDS 2026-026, May 2026. **Abstract page read**:
    https://www.federalreserve.gov/econres/feds/anchored-to-the-dot-plot-central-bank-projections-and-interest-rate-expectations.htm
    (supports DOT-1; cited here for the convergence of dots and market).
- **Edge vs cost (own arithmetic):** 4-8 bp a trade gross against 0.3-0.6 bp. At a net 4 bp, four
  trades a year earn USD 48k a year at USD 3k DV01 (about USD 190 a day); annual Sharpe about 0.5
  (4/15 × √4). Size, not Sharpe, would rise with DV01 budget, since the STIR leg is liquid.
- **Risks:**
  - 2014-2016: the dots sat above the market and fell to it. H1 would have been short STIR into a
    rally. Benchmark (c) and a by-year table expose this.
  - SR 1204's sample starts in 2015; development starts in 2012.
  - Basis adjustments (LIBOR, SOFR) are approximations; GE in 2012-2013 carries credit noise.
  - 28 events: one year can decide development.

**41 MPS-1, predictable FOMC policy surprises traded in ZT across the statement.**
- Question:
  - **Hypothesis.** Markets under-estimate how strongly the Fed responds to news (Cieslak 2018;
    Bauer and Swanson 2023), so stock and commodity moves since the last meeting predict the sign of
    the surprise at the next statement. Does ZT, positioned 10 minutes before each scheduled
    statement against the sign of that news (short ZT after a stock and commodity rally) and closed
    20 minutes after, earn money at the desk cost, using only information available at entry?
  - **Benchmarks:** (a) zero; (b) a constant short ZT through every statement window (a hawkish-
    surprise bias, 2015-2018 and 2022); (c) placebo: the same rule at the same clock on the same
    weekday one and two weeks later (no statement).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b) and (c).
  - **Decision.** An eight-a-year event sleeve whose sign varies with news; a pass would also give
    COMBO-1 a hedge for FOMC-1's statement risk.
- Nearest studied: **FOMC-1 H1** (long ZN T−2..T+1, an unconditional drift, validated) and **FOMC-1 H2**
  (follow or fade the statement move at the press conference, rejected); **PFD-1** (after the
  meeting); **EQS-1** (proposed: equity-conditioned STIR, monthly). MPS-1 differs: it predicts the
  *surprise itself* from pre-meeting news, in a 30-minute window, with a sign-varying position.
- Sample:
  - Scheduled statements: **69 in development** (47 at 14:00, 14 at 14:15, 8 at 12:30), 31 in
    validation, 31 in the holdout (`fomc_events.csv`). Unscheduled statements excluded.
  - Noise (own prior): ZT 30-minute statement-window yield change, sd about 1.5 bp (about 1 bp at
    the zero lower bound, 2-3 bp in 2016-2018).
  - **MDE** at |w| = 1: 1.5 × 1.5 / √69 ≈ **0.27 bp a meeting**.
  - **Literature (own arithmetic):** Table 3 of Bauer and Swanson: a 10% S&P 500 rise predicts about
    1.5 bp of surprise tightening; R² 0.12-0.20 (1990-2019, N = 217, surprise sd several bp before
    2008). For 2010-2018 the predictable part of ZT's window move is perhaps 0.3-0.6 bp in sd, so a
    sign rule earns 0.2-0.5 bp gross, less at the zero lower bound: around the MDE. Hence **L1**.
  - Against cost: about 0.1 bp a round trip (desk-v1), edge/cost 2-5x if the effect holds.
- Portfolio fit:
  - Same days as FOMC-1 H1 (which is long ZN across the statement). When MPS-1 is short ZT it
    partly hedges FOMC-1's statement risk; when long, it adds to it. Expected daily ρ with FOMC-1
    on statement days near zero (sign-varying); measure it.
  - EQS-1 (proposed) goes long STIR after equity falls over a month: same sign as MPS-1 after
    falls, different horizon. Measure.
  - Holds 30 minutes, so it adds almost no overnight risk.
- Level: **L1** (Claude and Codex; development and validation). Holdout declared with exposure,
  plus a forward window.
- **H1 rule:**
  - **News since the last meeting** (from the 15:00 mark of the session after the previous scheduled
    statement to the 15:00 mark of the session before this statement):
    - r_ES = log change of the ES front contract;
    - r_COM = equal-weighted log change of CL, HG and GC front contracts (a held proxy for Bauer and
      Swanson's Bloomberg commodity index);
    - each scaled by its own trailing 60-session daily sd × √(sessions in the interval), so no burn-in
      is needed: z_ES, z_COM.
  - **Composite** c = (z_ES + z_COM) / 2. Weights are equal and fixed now (the paper's coefficients
    on stocks and commodities are similar in size; its estimates use our development years, so they
    are not used).
  - **Position.** w = −clip(c, −1, 1) × USD 3k DV01 in the ZT front contract: short ZT (expect a
    hawkish surprise) after rallies. Enter at the close of the 1-minute bar ending 10 minutes before
    the statement time in `fomc_events.csv`; exit at the close of the bar ending 20 minutes after.
  - **P&L** in yield bp per USD 3k DV01. **Cost** `desk-v1`, two orders; stress `tick-v1`.
- Secondary (development only; every variant counted; Holm):
  1. GE/SR3 2nd-4th contract instead of ZT (the paper's instruments; `tick-v1`).
  2. ZQ contract of the meeting month (target surprise).
  3. Add the 10-year-minus-EFFR slope change (GSW, lagged two days for publication) and the payrolls
     change minus its 12-month mean (`payems.csv`; no consensus is held) to the composite.
  4. Expanding-window OLS weights from 2013 (after 24 meetings).
  5. Exit at the 15:00 mark instead (includes the press conference).
  6. Meetings away from the zero lower bound only (2016-2018, 2022).
- **Data:** all held: ZT, ES, CL, HG, GC 1-minute bars; GE, SR3, ZQ bars; `fomc_events.csv`
  (statement times); GSW, EFFR, payrolls. New extract `mps1`: ZT 1-minute bars from 13:30 to 15:05
  (12:15-13:05 for 12:30 statements) on statement days, and daily 15:00 marks of the news futures.
- **Windows:**
  - Development 2010-06-07..2018-12-31, validation 2019-2022, holdout 2023-01-01..2026-10-31
    (31 statements), forward from 2026-12.
  - Family `monetary_policy.predictable_surprise`. Footprint: ZT in the 30 minutes around scheduled
    statements.
  - **Prior exposure:** FOMC-1's holdout read ZN 15:00 marks T−2..T+1 at every 2023-2026 meeting and
    published the gross per meeting (the ZN level move over each meeting is public). No ZT intraday
    statement-window statistic and no news-conditioned FOMC statistic was ever computed. The holdout
    is kept and labelled "neighbour-exposed"; the forward window is the clean confirmation.
- **Evidence:**
  - Bauer and Swanson, "An Alternative Explanation for the 'Fed Information Effect'", *AER* 113(3),
    2023, 664-700, https://doi.org/10.1257/aer.20201220 . **Text read** (author copy):
    https://sites.socsci.uci.edu/~swanson2/papers/fedinfo.pdf
    - Table 3: surprises (target, path, NS) regressed on news; 30-minute windows; FOMC months
      1990-01..2019-06, N = 217; R² 0.12, 0.15, 0.20. S&P 500 coefficient 0.141-0.155, commodity
      0.076-0.171, slope −0.011 to −0.022, payrolls 0.018-0.125 (bootstrapped se).
    - The authors argue the predictability is ex post, from markets learning the Fed's reaction
      function, and that risk premia are too small to explain it.
  - Bauer and Swanson, "A Reassessment of Monetary Policy Surprises and High-Frequency
    Identification", NBER Macroeconomics Annual 37 (2022), https://www.nber.org/papers/w29939 .
    **Record read**; no out-of-sample test reported on the page. Watson's discussion calls the
    predictability partly sampling error (search summary, **unverified**).
  - Cieslak, "Short-Rate Expectations and Unexpected Returns in Treasury Bonds", *RFS* 31(9), 2018,
    3265-3306. **Record read**:
    https://econpapers.repec.org/RePEc:oup:rfinst:v:31:y:2018:i:9:p:3265-3306.
- **Edge vs cost (own arithmetic):** at a net 0.3 bp a meeting, eight meetings earn USD 7k a year:
  small. The value is as a hedge and as a test of a mechanism that, if real, belongs in every FOMC
  sleeve's sizing. Annual Sharpe at that size about 0.55 (0.3/1.5 × √8).
- **Risks:** ex post predictability may vanish in real time (the paper's own reading); the zero lower
  bound; three statement times in development; press conferences at 14:15 in 2011-2012 fall inside
  some windows (12:30 statements are clean).

**42 ECB-1, ECB information shocks and the US front end over three days.**
- Question:
  - **Hypothesis.** When an ECB announcement moves euro-area rates and stocks in the same direction,
    investors read it as news about the economy; that news spills over to US yields and keeps
    building for days (Jarociński: 0.33 bp per bp after one day, 0.53 after three; pure ECB policy
    shocks have no US effect). Does ZT, positioned at 10:00 ET on the ECB day in the direction of the
    information shock and held to the 15:00 mark three sessions later, earn money after costs?
  - **Benchmarks:** (a) zero; (b) the same rule signed by the *total* ECB rate surprise (no
    information split): the paper says it should be weaker; (c) the same rule signed by the pure
    policy component (should earn nothing).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A cross-asset event sleeve on European days; a fail closes foreign-central-bank
    spillovers (declined earlier on impact-only evidence; this card has the multi-day evidence).
- Nearest studied: **INTL-1** (US-foreign 10-year spread, weekly, rejected) and **XA-1** (futures
  leading Treasuries at minutes, rejected). ECB-1 differs: an identified announcement shock with a
  documented multi-day build-up. The earlier reserve row ("ECB information shocks move US yields on
  impact; no drift found", `QUEUE_proposal_2026-12-05.md`) is answered by Table 2 of the paper,
  read this time: the effect grows from h = 1 to h = 3.
- Sample:
  - ECB monetary-policy meetings: about **86 in development** (monthly to 2014, eight a year from
    2015; own count, exact at extract), about 32 in validation, about 30 in the holdout. Windows that
    contain a US FOMC statement or touch a month's last three sessions are dropped (FOMC-1, EOM-1):
    perhaps 70 development events.
  - Noise (own prior): ZT yield change from 10:00 day t to 15:00 day t+3, sd about 3.5 bp.
  - **MDE** at |w| = 1: 1.5 × 3.5 / √70 ≈ **0.63 bp an event**.
  - **Literature (own arithmetic):** 0.2 bp per bp of information shock between h = 1 and h = 3 (the
    part after the first day), up to 0.5 per bp from the announcement. Information shocks have an sd
    of roughly 2-3 bp (ECB total surprise sd 4.18 bp, 1999-2019, about a third of variance
    information), so 0.3-0.8 bp an event: at the MDE. Hence **L1**.
  - Against cost: about 0.1 bp a round trip, edge/cost 3-8x.
- Portfolio fit: new days (ECB Thursdays), sign-varying, so expected |ρ| < 0.1 with FOMC-1, EOM-1
  (excluded windows), OFI-1b and ONI-1. Common stress: euro crises (2010-2012), when the paper's
  rolling estimates peak; that strength may not repeat.
- Level: **L1** (Claude and Codex).
- **H1 rule:**
  - **Shock.** From the EA-MPD "Monetary Event" window (press release to 15 minutes after the press
    conference): i = first principal component of the 1-, 3-, 6-month and 1-year OIS surprises,
    scaled to the 1-year OIS (as in the paper), s = Euro Stoxx 50 surprise. "Poor man's"
    information shock: iCBI = i if sign(i) = sign(s), else 0 (frozen now; the rotation method is
    secondary 1).
  - **Entry** at the close of the 10:00 ET 1-minute bar on the ECB day (the window ends about 09:45
    ET in every regime; the shock is computable from live OIS and Stoxx quotes by then).
  - **Position.** w = −clip(iCBI / 3 bp, −1, 1) × USD 3k DV01 in ZT: short ZT when euro rates rose
    with stocks (US yields expected to rise).
  - **Exit** at the 15:00 mark three sessions later (t+3); never across a ZT roll.
  - **P&L** in yield bp per USD 3k DV01. **Cost** `desk-v1`; stress `tick-v1`.
- Secondary (development only; every variant counted; Holm):
  1. Rotation decomposition (variance share 0.68, as in the paper).
  2. The pure drift: 15:00 mark of t+1 to 15:00 mark of t+3 (the h = 1 to h = 3 increment).
  3. GE/SR3 3rd-5th contract instead of ZT (closest to the paper's US 1-year; `tick-v1`).
  4. ZF instead of ZT.
  5. Hold to t+5.
  6. Euro-crisis years removed (2010-2012).
- **Data:**
  - Free: the Euro Area Monetary Policy Event-Study Database (EA-MPD; Altavilla, Brugnolini,
    Gürkaynak, Motto and Ragusa), stated to be kept updated by the authors; ECB meeting calendar.
    **The download location was not confirmed in this check**: if the 2010-2022 rows with Euro Stoxx
    surprises cannot be obtained, the card is dropped (6E is not a substitute for euro rates).
  - Held: ZT, ZF 1-minute bars; GE, SR3.
- **Windows:**
  - Development 2010-06-07..2018-12-31, validation 2019-2022, holdout 2023-01-01..2026-11-20.
  - Family `cross_asset.foreign_cb_information`. Footprint: ZT from 10:00 ET on ECB days to 15:00 at
    t+3.
  - **Prior exposure:** no ECB-conditioned statistic was ever computed. Earlier holdout runs (SEAS-1,
    SEAS-2c, OFI-1, COMBO-1) read 2023-2026 Treasury prices unconditionally; EOM-1's read month-end
    marks (excluded here). The holdout is clean for this question.
- **Evidence:**
  - Jarociński, "Central bank information effects and transatlantic spillovers", ECB Working Paper
    2482 (revised June 2021); published *Journal of International Economics* 139 (2022), 103683
    (record via search). **Text read**:
    https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2482~ad463bbd96.en.pdf
    - 261 ECB announcements, 1999-01..2019-06, EA-MPD surprises.
    - Table 2, US 1-year Treasury yield, βCBI (rotation): 0.33 (h = 1), 0.45, 0.53 (h = 3), 0.49, 0.46
      (h = 5), significant at 10% or better for the first five days; poor man's 0.52 to 0.68. βMP is
      small and insignificant at all horizons. 10-year Treasury responds similarly (figure).
    - Rolling windows: the effect is insignificant early, strongest in samples ending 2012, weaker
      after; it remains in a low-stress subsample.
  - Altavilla et al., "Measuring euro area monetary policy", ECB WP 2281 (2019), **record read**:
    https://www.ecb.europa.eu/pub/pdf/scpwps/ecb.wp2281~3303fd281b.en.pdf ; VoxEU column describing
    the database (**record read**): https://cepr.org/voxeu/columns/euro-area-monetary-policy-event-study-database
- **Edge vs cost (own arithmetic):** at a net 0.4 bp an event and about 9 events a year, USD 11k a
  year; annual Sharpe about 0.35. Breadth, not size.
- **Risks:** the effect may be a 2010-2012 euro-crisis phenomenon (the paper's rolling estimates);
  EA-MPD availability; the shock sign rule (poor man's) throws away mixed events.

**43 LIQ-1, the liquidity-provision state as a sizing rule for ONI-1 and OFI-1b.**
- Question:
  - **Hypothesis.** The two passing flow fades (ONI-1, overnight; OFI-1b, 10 minutes) are paid for
    supplying liquidity. That compensation rises when intermediaries withdraw (Nagel: reversal-
    strategy returns are predictable with VIX) and when dealer balance sheets are heavily used
    (Duffie et al.). Does sizing each trade by the lagged state raise net P&L per unit of risk?
  - **Benchmarks:** (a) the equal-size rule as registered; (b) sizing by ZN's own trailing realized
    volatility (to show that VIX adds something beyond volatility of the traded contract).
  - **Falsifier.** In development: the slope of trade P&L on lagged VIX z ≤ 0 or NW t < 1.5, or the
    sized rule's net Sharpe not above (a) and (b).
  - **Decision.** A sizing rule for two survivors, not a new sleeve: it can only raise their Sharpe
    or be dropped.
- Nearest studied: **ONI-1** and **OFI-1b** themselves (the trades are theirs); **CX-012** (dealer
  capacity gate, catalogue open row) is folded in as secondary 1. No studied signal sized by
  liquidity state.
- Sample:
  - ONI-1: about 380 development trades (ONI-1 README), sd about 2.2 bp a trade. OFI-1b: about 2,142
    development days.
  - **MDE** for the ONI-1 top-minus-bottom VIX tercile difference: 1.5 × 2.2 × √(2/127) ≈
    **0.41 bp**; ONI-1's development mean is +0.16 bp net, so only a doubling of the edge between
    terciles would be seen: under-powered alone; OFI-1b adds daily observations. Hence **L1**.
  - **Literature:** Nagel reports high returns and Sharpe ratios for reversal strategies when VIX is
    high (abstract; exact elasticity not read). Duffie et al.: functioning worsens when dealer
    balance-sheet use is heavy (record).
- Portfolio fit: no new correlation; it concentrates the two fades' risk in high-VIX periods, which
  are also the periods when FOMC-1 and EOM-1 have lost (to measure in COMBO-1).
- Level: **L1**, development and validation only. **It must be registered before ONI-1's holdout
  run**, and enters that run only as a pre-declared secondary; OFI-1b's holdout is spent, so its
  use is forward only.
- **H1 rule:** for each ONI-1 trade, k = VIX close of the trade day (known before the 18:30 entry)
  divided by its trailing 252-session median; size = clip(k, 0.5, 2) / mean(clip(k, 0.5, 2)) over
  the trailing 252 sessions (so average DV01 is unchanged) × USD 3k DV01. Same for OFI-1b with the
  previous day's VIX close. P&L and costs exactly as the ONI-1 and OFI-1b pre-registrations
  (`desk-v1`; costs scale with size).
- Secondary (development only; every variant counted; Holm):
  1. Dealer capacity: NY Fed primary-dealer net Treasury positions over Treasuries outstanding
     (weekly, used from the release date), top tercile versus the rest (CX-012).
  2. Gate instead of size: trade only when k > 1.
  3. UK bank holidays and US half-days (thin books).
  4. ZN's trailing 20-day realized volatility in place of VIX.
  5. The change in VIX over five days in place of its level.
- **Data:** held: the ONI-1 and OFI-1b study trade files (development and validation),
  `data/macro/vix.csv`; free: NY Fed primary-dealer statistics (weekly, to build; not held).
- **Windows:** ONI-1's and OFI-1's declared windows; development and validation only. Family
  `order_flow.liquidity_provision_state` (a conditioner on `order_flow.*`). Prior exposure: the
  trade-level P&L of both rules in development and validation has been seen by Claude in aggregate,
  never split by VIX or dealer state; this is a real but limited exposure, stated in the
  pre-registration.
- **Evidence:**
  - Nagel, "Evaporating Liquidity", *RFS* 25(7), 2012, 2005-2039. **Record and NBER abstract read**:
    https://econpapers.repec.org/RePEc:oup:rfinst:v:25:y:2012:i:7:p:2005-2039 ;
    https://www.nber.org/papers/w17653
  - Duffie, Fleming, Keane, Nelson, Shachar and Van Tassel, "Dealer Capacity and U.S. Treasury Market
    Functionality", NY Fed Staff Report 1070 (2023). **Record read**:
    https://www.newyorkfed.org/research/staff_reports/sr1070
  - Boyarchenko, Larsen and Whelan (*RFS* 2023), ONI-1's source, for the dealer-inventory mechanism
    (verified in ONI-1's pre-registration).
- **Edge vs cost:** no new cost (same orders, resized). If the edge doubles in the top tercile,
  ONI-1's net per unit risk rises perhaps 20-40% (own guess).
- **Risks:** high-VIX periods are few (2010-2011, 2015-2016, 2020, 2022), so the result can rest on
  2020; sizing up in stress raises tail risk; a look at seen trade files is a mild exposure.

**44 MIN-1, the FOMC minutes as a slowly processed long text.**
- Question:
  - **Hypothesis.** A data release is a single number, priced within a minute (Fleming and Remolona;
    GK-112). The minutes are a long document released at 14:00 three weeks after the meeting; Rosa
    finds two-year Treasury volatility jumps at release and stays significantly elevated until about
    15:00. If that hour is slow incorporation, ZF's first-five-minute move should continue to 14:55.
  - **Benchmarks:** (a) zero; (b) the same rule on non-minutes days at 14:00 (same weekdays one week
    before and after); (c) fading instead of following (two-sided report).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** About eight events a year on unspent days; a fail closes the minutes family.
- Nearest studied: **GK-112/GK-112C** (fade or ride the first minute after 08:30 data: rejected /
  exploratory watch) and **SPK-1** (Board speeches, in study). MIN-1 differs in information type (a
  long text, not a number), clock (14:00, three weeks after the meeting) and evidence (a central-bank
  study of the minutes themselves). FOMC-1 never holds a minutes day.
- Sample:
  - Minutes releases: **68 in development**, 32 in validation, 32 in the holdout (`fomc_dates.csv`).
  - Noise (own prior): ZF yield change 14:06-14:55 on minutes days, sd about 1.0 bp (Rosa: the
    5-minute two-year yield sd at release is 1.6 bp against 0.4 bp normally).
  - **MDE**: 1.5 × 1.0 / √68 ≈ **0.18 bp**; plus 0.1 bp cost, a gross of about 0.3 bp is needed.
  - **Literature:** volatility and same-day moves only; no drift is reported. Hence **L1**.
- Portfolio fit: new days (minutes Wednesdays, three weeks after FOMC), 50-minute holds, sign-
  varying: expected |ρ| < 0.05 with every survivor. Minutes days can coincide with a 13:00 auction
  result (kept; flagged).
- Level: **L1** (Claude and Codex).
- **H1 rule:** on each minutes day, d = ZF yield change from the 13:59 bar close to the 14:05 bar
  close (1-minute bars); position sign(d) × USD 3k DV01 (long yield = short ZF when yields rose) from
  the 14:06 bar close to the 14:55 bar close (before the 15:00 settlement window, which SEAS-1's
  holdout spent). No trade if |d| < 0.25 bp. P&L in yield bp; `desk-v1`; stress `tick-v1`.
- Secondary (development only; every variant counted; Holm):
  1. Tone: minutes tone minus statement tone with a word list frozen before any data are read
     (Nechio and Wilson's design), position from 14:06.
  2. ZT instead of ZF; GE/SR3 2nd-year contract (`tick-v1`).
  3. Hold to the next day's 15:00 mark.
  4. Stale minutes (GK-084): events where a payrolls release between meeting and minutes moved ZF by
     more than 1.5 sd; expect a smaller or reversed continuation.
  5. Size by |d| / trailing sd of d.
- **Data:** held: ZF, ZT 1-minute bars; minutes dates; free: minutes and statement texts (Board
  website) for secondary 1.
- **Windows:** development 2010-06-07..2018-12-31, validation 2019-2022, holdout
  2023-01-01..2026-11-20 (32 releases). Family `monetary_policy.minutes`. Footprint ZF 13:59-14:55 on
  minutes days. **Prior exposure:** SEAS-1's and XA-1's holdouts read some fixed 14:30-15:00 windows
  of 2023-2026 unconditionally; no minutes-conditioned statistic was ever computed. Labelled clean
  for the question, neighbour-exposed for 14:30-14:55.
- **Evidence:**
  - Rosa, "The Financial Market Effect of FOMC Minutes", FRBNY *Economic Policy Review* 19(2), December
    2013, 67-81. **Text read**:
    https://www.newyorkfed.org/medialibrary/media/research/epr/2013/0913rosa.pdf
    - Sample 2005-01..2011-03, five-minute quotes. Two-year yield volatility about three times normal
      at release, significantly higher "until around 3 p.m. ET"; the 5-minute sd at release is 0.016
      (1.6 bp) for minutes and for ISM, against 0.004 normally; the effect was smaller in 2008-2011
      than in 2005-2007.
  - Nechio and Wilson, "How Important Is Information from FOMC Minutes?", FRBSF Economic Letter
    2016-37. **Text read**:
    https://www.frbsf.org/research-and-insights/publications/economic-letter/2016/12/impact-of-fomc-minutes-on-bonds/
    - 2009-2016: the 5-year yield moves "a little under 5 basis points" on minutes days against 6½ on
      statement days and 3 on a median day; moves are largest when the minutes' tone differs from the
      statement's; no significance tests; same-day changes only.
- **Edge vs cost (own arithmetic):** if continuation earns 0.3 bp gross, net 0.2 bp × 8 a year: tiny
  money (USD 5k a year); a pass mainly validates the slow-text mechanism for SPK-1 and SEP-1.
- **Risks:** declining informativeness (Rosa; minutes have lost surprise since press conferences);
  the first five minutes may already contain all of it; 14:00 coincides with other news on some
  days.

**45 PNF-1, informed order flow after 10:00 releases.**
- Question:
  - **Hypothesis.** After a public release, trading becomes more informative (Green 2004) and
    customer flow in the following minutes reveals how the news maps into rates, most when the news
    is hard to read (Menkveld, Sarkar and van der Wel 2012). If dealers learn from that flow with a
    lag, the part of 10:00-10:10 signed flow not reflected in the price predicts ZN over the next 30
    minutes.
  - **Benchmarks:** (a) zero; (b) the price-only version (sign of ZN's 10:00-10:10 move: GK-112C's
    mechanism on this clock); (c) the same flow rule at 11:00 on the same days (no release).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b) and (c).
  - **Decision.** A post-news flow sleeve on about 36 days a year; a fail closes event-conditioned
    flow at the desk cost (after OFI-1 H1 closed unconditional flow).
- Nearest studied: **OFI-1 H1** (five-minute flow continuation at all times: rejected, development NW
  t about −41 net), **OFI-1b** (strip-wide flow fade), **PRE-1** (the drift before 10:00, rejected),
  **GK-112C** (price continuation after 08:30). PNF-1 differs: flow beyond price, conditioned on a
  release, on the 10:00 clock. OFI-1's conditioners were 08:30 days and FOMC days only.
- Sample:
  - ISM manufacturing, ISM services and Conference Board confidence: about 3 a month, **about 300 in
    development** (103 months), about 140 in validation (PRE-1's frozen calendar; same-day pairs
    counted once).
  - Noise: ZN 10:11-10:40 yield change, sd about 0.8 bp. **MDE**: 1.5 × 0.8 / √300 ≈ **0.07 bp**;
    with 0.1 bp cost a gross of about 0.17 bp is needed.
  - **Literature:** contemporaneous informativeness only; no predictive size. Hence **L1**.
- Portfolio fit: 10:00-10:40 on release days; overlaps OFI-1b (any time, fade) in mechanism family
  but with the opposite sign (follow informed flow versus fade extreme flow): measure ρ on common
  days. No overlap with FOMC-1, EOM-1 or ANN-1 (08:30 releases).
- Level: **L1**.
- **H1 rule:**
  - F = DV01-weighted sum of tick-rule signed volume in ZF, ZN, ZB and UB from 10:00 to 10:10
    (`tickflow_1m`), standardized by its trailing 60-event sd; P = ZN 10:00-10:10 yield change,
    likewise standardized. Residual flow u = F − b·P, with b estimated on prior events only
    (expanding, from the 20th event; until then b = 0).
  - If |u| ≥ 1: position sign(u) (buying flow → long ZN) × USD 3k DV01 from the 10:11 bar close to
    the 10:40 bar close. `desk-v1`; stress `tick-v1`.
- Secondary: 1. raw F instead of u; 2. |first-minute move| in its top tercile only (Green: more
  informative after larger initial impact); 3. ZF target; 4. hold to 11:00; 5. add new-home sales and
  JOLTS releases; 6. true aggressor flow in the 12 months held (forward calibration only, as OFI-1F).
- **Data:** held: `tickflow_1m` (OFI-1), ZF-UB 1-minute bars, PRE-1's 10:00 release calendar.
- **Windows:** development 2010-06-07..2018-12-31, validation 2019-2022, holdout 2023-2026. Family
  `order_flow.post_release_1000`. Footprint ZF-UB flow and ZN prices 10:00-10:40 on release days.
  **Prior exposure:** PRE-1 read ZN 09:30-10:05 on these days in development and validation (its
  hold ends at 10:05); its holdout (2023-2026) was declared and not run. OFI-1's holdout read ZF
  10-minute returns 2023-01..2025-07 unconditionally. No post-10:00 flow statistic was computed.
- **Evidence:**
  - Green, "Economic News and the Impact of Trading on Bond Prices", *JF* 59(3), 2004, 1201-1234.
    **Working-paper abstract read** (search; published text not opened):
    https://faculty.georgetown.edu/evansm1/New%20Micro/Green%20news%20and%20trading%20on%20bond%20prices.pdf
  - Menkveld, Sarkar and van der Wel, "Customer Order Flow, Intermediaries, and Discovery of the
    Equilibrium Risk-Free Rate", *JFQA* 47(4), 2012, 821-849. **Record and abstract read**:
    https://ideas.repec.org/a/cup/jfinqa/v47y2012i04p821-849_00.html (holds for 30-year Treasury
    futures; customer flow most informative when forecasts are dispersed).
- **Edge vs cost:** unknown; the card is a test of whether informativeness is delayed enough to
  trade. If gross is 0.2 bp, net 0.1 bp × 36 events: USD 11k a year.
- **Risks:** tick-rule flow is a weak proxy (8-16% coverage of signed volume in the 1-second panel,
  `docs/DATA.md`); OFI-1's experience; dispersion data (paid) are not held.

**46 DOT-1, stale dots between SEP releases (the anchoring half).**
- Question:
  - **Hypothesis.** Between quarterly SEPs, forecasters and (more weakly) markets stay anchored to the
    last dots after news has moved away from them (Engstrom). Six weeks after each SEP, does a STIR
    position in the direction of the gap between the market path and the stale median dot (betting
    the market keeps moving away from the dot) earn money until the next SEP?
  - **Benchmarks:** (a) zero; (b) the market's own six-week trend in the same contract (momentum),
    so that the dot adds information; (c) SEP-1 positions held through the same window.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** Completes a "dots cycle" STIR sleeve with SEP-1 (toward new dots, then away from
    stale ones).
- Nearest studied: **ZQ-1** (premium, rejected), **TSM-1** (front-end momentum, rejected: benchmark
  b), **SEP-1** (this proposal). DOT-1's signal is the stale guidance, not a premium or a trend.
- Sample: **28 development decisions** (one per inter-SEP period, 2012-2018), 15 validation.
  Noise over about 6 weeks, about 10 bp. **MDE** ≈ 1.5 × 10 / √28 ≈ **2.8 bp**. Literature:
  Engstrom finds the market-based relation "weaker" than for surveys (size not read). Hence **L1**,
  with low power stated.
- Portfolio fit: opposite in timing to SEP-1 (late versus early in the quarter); the pair's
  correlation is part of the decision. No overlap with Treasury survivors.
- Level: **L1**, run on SEP-1's extract.
- **H1 rule:** decision at the 15:00 mark 30 sessions after each SEP statement (skipped if fewer than
  10 sessions remain before the next SEP meeting); g = adjusted market-implied rate for the
  end-of-next-year date (SEP-1's contract and basis rules) − the latest median dot; position
  w = clip(g / 25 bp, −1, 1) × USD 3k DV01, long rates (short futures) when g > 0; exit at the 15:00
  mark of the session before the next SEP statement. `tick-v1`.
- Secondary: 1. current-year dot; 2. decision at 20 or 40 sessions; 3. condition on |g| > 15 bp;
  4. survey anchoring (NY Fed survey median versus dots) instead of the market gap.
- **Data:** SEP-1's extract.
- **Windows:** SEP-1's dates. Family `monetary_policy.dot_plot_anchoring`. Footprint: STIR 15:00
  marks in the second half of each inter-SEP period. Prior exposure: as SEP-1.
- **Evidence:** Engstrom, FEDS 2026-026 (abstract page read, above; PDF not opened:
  https://www.federalreserve.gov/econres/feds/files/2026026pap.pdf). SR 1204 (text read) reports the
  converse at release, which is SEP-1.
- **Edge vs cost:** a few bp a trade against 0.3-0.6 bp, if the effect exists in markets at all.
- **Risks:** weak market-based evidence; 28 events; opposite signs to SEP-1 could make the pair a
  wash.

**47 RND-1, stop-loss cascades through round price handles in ZN.**
- Question:
  - **Hypothesis.** Stop-loss orders cluster just beyond round numbers, take-profit orders at them
    (Osler, FX). A first trade one tick through a whole- or half-point ZN handle should set off
    stops and continue for 15 minutes more than a crossing of an arbitrary level.
  - **Benchmarks:** (a) zero; (b) the same rule at placebo levels (handles plus 7/32 and 23/32), the
    paper's own comparison; (c) any 15-minute move of the same size at a non-handle price.
  - **Falsifier.** Development round-minus-placebo gross ≤ 0, or mean net ≤ 0, or NW t < 1.5.
  - **Decision.** If gross is real but below cost, the result still serves execution: do not fade
    and do not rest passive orders just beyond a fresh handle.
- Nearest studied: **OFI-1** H2 (reversal after large five-minute moves) and **OFI-1b** (fade of
  strip-wide flow), **XA-1**. RND-1 is conditioned on a price level, not on flow or a move size.
- Sample: ZN 1-second bars, 07:00-17:00 ET; a fresh crossing needs 30 minutes without touching the
  handle; release, FOMC, auction-result and settlement windows excluded. Own estimate: about 0.7
  fresh half- or whole-point crossings a session, **about 1,400 in development**. Noise: ZN 15-minute
  yield sd about 0.75 bp. **MDE** ≈ 1.5 × 0.75 / √1,400 ≈ **0.03 bp**.
  - **Literature (own arithmetic):** dollar-mark moved 0.061% in the 15 minutes after crossing a round
    number against 0.054% after an arbitrary number (Osler, SR 150): about 13% more. Applied to a
    typical 0.6 bp 15-minute ZN move, about 0.08 bp: **below the 0.1 bp round trip**. Hence **L1**
    with an early kill, although the sample could support L2.
- Portfolio fit: intraday, sign-varying, any day; overlaps OFI-1b in time; measure ρ.
- Level: **L1**.
- **H1 rule:** on the first 1-second bar whose high (low) is at least one tick above (below) a fresh
  ZN handle (price ending in 00/32 or 16/32), position in the crossing direction × USD 3k DV01 at the
  next 1-second bar's close; exit 15 minutes later at a 1-second close. `desk-v1`; stress `tick-v1`.
- Secondary: 1. whole points only; 2. take-profit reversal at a handle touched but not crossed;
  3. ZF (quarter points), ZB and UB (whole points); 4. holds of 5, 30 and 60 minutes; 5. Asian and
  European hours.
- **Data:** held: `data/norm/v1/ohlcv-1s/root={ZN,ZF,ZB,UB}` 2010-2026.
- **Windows:** development 2010-06-07..2018-12-31, validation 2019-2022, holdout 2023-2026. Family
  `microstructure.price_level_stops`. Prior exposure: no level-conditioned statistic ever computed.
- **Evidence:**
  - Osler, "Currency Orders and Exchange Rate Dynamics: An Explanation for the Predictive Success of
    Technical Analysis", *JF* 58(5), 2003, 1791-1819. **Record read**:
    https://ideas.repec.org/a/bla/jfinan/v58y2003i5p1791-1819.html (NY Fed SR 125:
    https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr125.pdf , not opened).
  - Osler, "Stop-Loss Orders and Price Cascades in Currency Markets", *Journal of International Money
    and Finance* 24(2), 2005, 219-241 (record via RePEc listing). **Text read** (NY Fed SR 150):
    https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr150.pdf
    - Order data 1999-08..2000-04 (9,655 orders); price tests on minute quotes for dollar-mark,
      dollar-yen and dollar-pound, 1996-01..1998-04, 9:00-16:00; 15-minute post-crossing moves larger
      at round numbers in 51 of 58 ten-day intervals; effects significant for hours, not days.
  - Treasury futures evidence: none found.
- **Edge vs cost:** likely ≤ 1x. Kept because it is cheap, high-power and informs execution.
- **Risks:** a crossing defined ex ante is not the paper's ex post "crossed after 15 minutes"; CME
  stop orders are exchange-held (stop-limit logic), unlike FX dealer stops.

**48 XFL-1, front-end flow that the long end has not matched.**
- Question:
  - **Hypothesis.** Order flow in the 2- and 5-year moves the level and slope of the curve, and its
    price effect is permanent (Brandt and Kavajecz). If the long-end futures absorb front-end
    information with a lag, a 15-minute divergence between front-end and long-end signed flow
    predicts ZN over the next 30 minutes in the front end's direction.
  - **Benchmarks:** (a) zero; (b) ZN's own flow continuation (OFI-1 H1, rejected); (c) the price
    version (ZT's 15-minute move leading ZN).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b) and (c).
  - **Decision.** Closes cross-tenor flow lead-lag if it fails.
- Nearest studied: **OFI-1** (own and strip-basket flow; H1 rejected, OFI-1b fade watch), **CRV-1**
  (curve reversion, rejected), **XA-1** (cross-futures lead at minutes, rejected). XFL-1 differs only
  in its signal (the front-minus-long flow gap); its prior is low and is stated as such.
- Sample: about 1 trade a session at |z| ≥ 2, **about 2,000 in development**. Noise ZN 30-minute
  sd about 1.06 bp. **MDE** ≈ 1.5 × 1.06 / √2,000 ≈ **0.04 bp**. Literature: contemporaneous,
  daily; a Fed paper (FEDS 2018-065, search summary, **unverified**) places level discovery in
  10-year futures, against the premise. Hence **L1** with an early kill.
- Portfolio fit: intraday; opposite in spirit to OFI-1b (follow versus fade); measure ρ.
- Level: **L1**.
- **H1 rule:** D = DV01-weighted tick-rule flow of ZT+ZF minus that of ZN+ZB+UB over the last 15
  minutes, z-scored on its trailing 20-session distribution at the same clock; at |z| ≥ 2 (at most
  one entry an hour), position sign(D) in ZN × USD 3k DV01 for 30 minutes. Excluded: 08:25-09:00,
  09:55-10:15, 12:55-13:15, FOMC 13:50-15:00, 14:55-15:05. `desk-v1`.
- Secondary: GE (policy-path) flow as the leader; holds 15/60 minutes; |z| ≥ 3; UB target.
- **Data:** held: `tickflow_1m` for ZT-UB (OFI-1's build); GE 1-minute bars to 2023.
- **Windows:** OFI-1's dates (development 2010-2018, validation 2019-2022, holdout 2023-2025-07 spent
  by OFI-1b's run on ZF flow): **holdout forward only** from 2026-12. Family
  `order_flow.cross_tenor_lead`.
- **Evidence:**
  - Brandt and Kavajecz, "Price Discovery in the U.S. Treasury Market: The Impact of Orderflow and
    Liquidity on the Yield Curve", *JF* 59(6), 2004, 2623-2654. **Record read** (NBER w9529):
    https://www.nber.org/papers/w9529 ; effect sizes from `research/lit/academic_evidence_map.md`.
  - Brandt, Kavajecz and Underwood, "Price Discovery in the Treasury Futures Market", *Journal of
    Futures Markets* 27(11), 2007, 1021-1051. **Record read**:
    https://econpapers.repec.org/RePEc:wly:jfutmk:v:27:y:2007:i:11:p:1021-1051
- **Edge vs cost:** likely below 1x; included to close the family cheaply.
- **Risks:** tick-rule flow; cross-tenor arbitrage at milliseconds (Dobrev and Schaumburg).

**49 PER-1, intraday return periodicity in ZN.**
- Question:
  - **Hypothesis.** Investors who trade at the same time each day (Bogousslavsky's infrequent
    rebalancers) make a half-hour's return persist at daily lags (Heston, Korajczyk and Sadka: about
    40 days in stocks). Does the recent average return of a 30-minute ZN slot, net of the slot's
    long-run mean, predict that slot today?
  - **Benchmarks:** (a) zero; (b) the slot's expanding long-run mean alone (SEAS-2's hour-of-day
    rule, rejected); (c) the previous slot's return today (intraday momentum, SEAS-1-like).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** Closes intraday seasonality in its time-varying form.
- Nearest studied: **SEAS-2** (unconditional time-of-day drift, rejected; its family holdout is spent
  by SEAS-2c) and **SEAS-1** (last half-hour momentum). PER-1's sign changes with each slot's recent
  history, so SEAS-2's constant hour means are removed by construction.
- Sample: 11 slots (09:00-14:30 ET) × about 2,100 development sessions; at |z| ≥ 1.5 about 13% of
  slot-days trade: **about 3,000 trades**. Noise 30-minute ZN about 1.06 bp. **MDE** ≈ 1.5 × 1.06 /
  √3,000 ≈ **0.03 bp**. Literature: stocks only (cross-section); futures evidence not found; a 2025
  working paper ties the stock effect to VWAP and market-on-close trading (search, **unverified**).
  Likely gross ≤ cost: **L1 cheap check**.
- Portfolio fit: intraday, sign-varying; no overlap with event sleeves.
- Level: **L1**.
- **H1 rule:** for slot k on session t, m = mean ZN yield return in slot k over sessions t−20..t−1
  minus the slot's expanding mean since 2010-06 (before t), z-scored by the slot's trailing sd of m;
  if |z| ≥ 1.5, position sign(m) × USD 3k DV01 over slot k. Excluded: 08:30 and 10:00 release
  slots on release days, FOMC days, the 14:30-15:00 slot (spent). `desk-v1`.
- Secondary: lookbacks 5 and 40 sessions; 15-minute slots; ZF and UB; slots outside US hours.
- **Data:** held: ZN 1-minute bars (SEAS-2's extract).
- **Windows:** **SEAS-2's family holdout is spent**: development and validation as SEAS-2; holdout
  forward only, from 2027 (the SEAS-2 rule in `configs/holdouts.toml`). Family
  `calendar.intraday_periodicity` (neighbour of SEAS-2's).
- **Evidence:**
  - Heston, Korajczyk and Sadka, "Intraday Patterns in the Cross-section of Stock Returns", *JF* 65(4),
    2010, 1369-1407. **Record read**: https://ideas.repec.org/a/bla/jfinan/v65y2010i4p1369-1407.html
    (working paper https://arxiv.org/pdf/1005.3535.pdf, not opened).
  - Bogousslavsky, "Infrequent Rebalancing, Return Autocorrelation, and Seasonality", *JF* 71(6), 2016,
    2967-3006. **Record read**:
    https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:6:p:2967-3006
- **Edge vs cost:** likely below 1x.
- **Risks:** a single contract has no cross-section to diversify noise; SEAS-2's footprint is close.

---

## Gemini DR#19 leads re-checked with SR1 bars held

SR1 is now held as 1-minute bars, `statistics` and `status` 2018-2026 (`data/norm/v1/*/root=SR1`), and
SR1 `trades` for the last 12 months. This changes data access, not the economics.

| lead | verdict | why |
|---|---|---|
| SR1:ZQ turn pricing (quarter-end and tax-date SOFR spikes; Klingler and Syrstad as cited by Gemini) | **not proposed** | This is STIR-1 H1-H3 (rejected by Claude and Codex: gross +0.26 to +0.42 bp a trade below the 0.62 bp cost of two legs). Bars do not lower cost. The arithmetic is structural: SR1 settles on the month's arithmetic average SOFR, so a spike of X bp lasting d days moves the contract by X·d/30. At 2018-2019 sizes (10-20 bp for 1-2 days) that is 0.3-1.3 bp even if the futures priced none of it, against about 0.31 bp for one SR1 leg (0.25 bp tick + USD 2.50 at USD 41.67 a bp) or 0.6 bp hedged with ZQ. An unhedged single-leg version would need spikes of tens of bp, seen only from late 2025 (Gemini's Oct-2025 figure is **unverified**): 2010-2022 has about 18 SR1 quarter-ends, no power. A forward observation log (implied turn at T−5 versus realized) from 2026-12 costs nothing and is suggested instead. Gemini's "SR1 priced only +0.77 bp" is **unverified**. |
| SR1-SR3 compounding basis | **not proposed** | SR3 settles on compounded SOFR over an IMM quarter, SR1 on arithmetic averages over calendar months. For a flat rate r the compounding gap is about r²·T/2, 3.1 bp at 5% over a quarter (own arithmetic; Gemini's 0.5-3.8 bp range agrees), and it is deterministic given the path, so the exchange price already contains it. A trade must strip 3-4 SR1 against one SR3 across mismatched reference periods: 4-5 legs at 0.3-0.6 bp is 1.5-2.5 bp a round trip, against a residual mispricing for which no evidence exists (Gemini: "desk-calibrated, no audited backtest"). |
| Attention-conditioned post-CPI/NFP reversal (Kroner, FEDS 2025-022) | **not proposed** | ATT-1 (rounds 1 and 2, Claude and Codex): rejected; both round-2 picks lose in validation (−0.16 and −0.28 bp a trade). SR1 adds an instrument, not a mechanism. A retry would spend the 08:30 holdout (2024-01..2025-07) shared by GK-112, ATT-1 and ANN-1, which ANN-1 needs. |

---

## Considered and not proposed (reserves)

| idea | why not now |
|---|---|
| CME velocity-logic pauses (trading halts) in Treasury futures: fade or follow the move into a pause (Hautsch and Horvath, *JFE* 131(2), 2019, record: https://econpapers.repec.org/RePEc:eee:jfinec:v:131:y:2019:i:2:p:378-403 ; Joint Staff Report on 15 October 2014: https://treasurydirect.gov/files/laws-and-regulations/gsa/joint-staff-report-treasury-10-15-2014.pdf) | The held `status` schema starts in 2015. Row counts (action 2 = pre-cross, reason 3 = market event, 2016-2022): about 2,000 rows a year across ZN, ZF and ZT, but almost all in user-defined spreads and options; in the outright ZT-UB contracts there are **9 rows in seven years**. No sample. Hautsch and Horvath find pauses add volatility afterwards, without a direction. Merged into RND-1 as context only. |
| Oil supply news at OPEC announcements and the 2-year yield (Känzig, *AER* 111(4), 2021, record: https://econpapers.repec.org/RePEc:aea:aecrev:v:111:y:2021:i:4:p:1092-1125 ; FRBSF EL 2025-30, text read: https://www.frbsf.org/research-and-insights/publications/economic-letter/2025/12/changing-sensitivity-of-interest-rates-to-oil-supply-news/) | 151 events over 1983-2024 (about 3.6 a year, about 47 in 2010-2022); the 2-year's sensitivity changed sign over time (−3 bp per 3% oil move in the early 2000s, up to +4.5 bp in early 2024); same-day effects only, no drift reported. Under-powered and impact-only. |
| Fed put over the FOMC cycle in STIR (Cieslak, Morse and Vissing-Jorgensen, *JF* 74(5), 2019, record: https://econpapers.repec.org/RePEc:bla:jfinan:v:74:y:2019:i:5:p:2201-2248) | The working paper links even-week stock rebounds after declines to later target cuts and peak fed funds futures volatility in even weeks (search summary); no futures-return result; Gemini DR#19 reports no FOMC cycle in STIR (**unverified**). It is EQS-1's mechanism with a weekly clock: propose as an EQS-1 secondary. |
| Option-implied rate skew traded in SR3/GE (Bauer and Chernov, *JF* 2024, as cited by Gemini DR#19) | Same mechanism as VOL-1 (rejected by three studies on ZN); a STIR instrument does not make it new. Revisit only if VOL-1's Grok or Antigravity study passes. |
| Two-year Treasury versus the SOFR strip (a futures swap-spread proxy) around quarter-ends (balance-sheet costs: Du, Hébert and Li; Jermann, *RFS* 2020; not opened here) | No futures-trading evidence found; one ZT leg against 8 SR3 contracts costs several bp a round trip; SR3 starts in 2018 and GE carries LIBOR credit noise. Belongs to the swap-spread book with cash data. |
| Predicted CPI surprise from the Cleveland Fed inflation nowcast (catalogue CX-044) | Needs consensus forecasts (paid, not held) and would spend the 08:30 holdout. |
| Regional Reserve Bank presidents' speeches and tone (catalogue GM-123; Gauthier, Banque de France WP 1067, as cited by Gemini, **unverified**) | SPK-1's mechanism (Fed communication outside meetings) with other speakers: a follow-up if SPK-1 passes. |
| Futures-open, cash-closed holidays (catalogue GK-109, GK-110) | No study found (search, 2026-12-05); about two days a year, 26 in 2010-2022. |
| Queue imbalance on true top-of-book (Gould and Bonart style) and true aggressor flow | BBO, tbbo and trades are held for 2025-11-30..2026-12-01 only: no 2010-2022 sample. Forward work for OFI-1F, not a card. |
| Micro Treasury yield futures (10Y, 2YY, 30Y, 5YY) as retail flow | Listed in 2021; no development window. |
| Coupon-payment reinvestment on the 15th and month-end | No study found (search); the 15th coincides with refunding settlement (INV-1, rejected) and month-end with EOM-1. |
| Fed agency-MBS purchase operations (`data/ops/fed_ambs_ops.csv`) and Treasury futures | Operations ran almost daily in QE3 and 2020-2022, so there is no event contrast; the stock effect is SUP-1's family. |

## Suggested next steps (for Claude; none done here)

1. Before registering SEP-1 and DOT-1: read SR 1204's Table 1 and VECM coefficients (Γ by horizon)
   and Engstrom's market-based regressions (PDF); freeze the SEP-median table and the basis
   adjustment; decide whether the 2014-2016 episode makes benchmark (c) a gate.
2. Register LIQ-1 before ONI-1's holdout run, and add it to ONI-1's pre-declared secondary list.
3. Before ECB-1: confirm the EA-MPD download (rows 2010-2026 with the Euro Stoxx window); if it is not
   available, drop the card rather than proxy with FX.
4. Declare windows in `configs/holdouts.toml` with the exposure lines above: SEP-1/DOT-1 holdout
   2023-01..2026-09 (STIR, neighbour-exposed by PFD-1's time window); MPS-1 holdout 2023-2026 plus a
   forward window (FOMC-1's holdout read the ZN meeting moves); XFL-1 and PER-1 forward only.
5. Ask Codex for, in this order: the `sep1` STIR marks extract; the `mps1` statement-window extract;
   the `ecb1` table; the `min1` and `pnf1` extracts (reuse PRE-1's calendar and OFI-1's flow); then
   `rnd1` from 1-second bars.
6. In COMBO-1: measure SEP-1 against PFD-1 and EQS-1; MPS-1 against FOMC-1 on statement days; LIQ-1's
   sized ONI-1 against the equal-size version in stress months; PNF-1 and XFL-1 against OFI-1b.
7. Start a zero-cost forward log of the SR1 implied month-end turn against the realized SOFR turn from
   2026-12 (the only form in which the DR#19 funding lead can gain power).
