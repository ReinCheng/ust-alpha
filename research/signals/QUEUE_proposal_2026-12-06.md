# Proposal: signals 50-53 (Claude scout, 2026-12-06, round 5)

This is a proposal for `QUEUE.md`. It has not been adopted. No return, price, yield or
signal-conditioned statistic was read to write it. The data checks were limited to these:
- directory listings under `data/norm/v1/<schema>/root=*/` (year or date partitions only);
- the reference table `data/ref/v1/instruments.parquet`: instrument classes, symbols, first-seen
  dates and **minimum price increments** of Treasury futures, their exchange calendar spreads, TAS
  instruments and STIR spreads (contract definitions, not prices);
- the symbol column of one ZN 1-minute bar file (2012), to confirm that exchange calendar-spread
  bars are held (row counts per symbol only);
- the schema and row counts of `data/ref/v1/rolls_volume.parquet` and the header of
  `data/supply/mspd_market.csv`;
- roll counts from the quarterly contract calendar.

Citations were checked on 2026-12-06 by fetching each source. "Text read" means the paper's own
text was opened (PDF converted to text, or the web page); "record" means only a bibliographic
record or abstract; "search summary" means only a search engine's summary was seen and the source
itself could not be opened. Anything not opened is marked **unverified**. Numbers marked "own
arithmetic" or "own prior" are rough sizing, not results. CME's website refused automated
downloads on 2026-12-06 (an IP block for scraping); no attempt was made to get round it, so every
CME document below is **unverified** and should be downloaded by hand.

**Cost convention.**
- Treasury futures outrights (`desk-v1`): about 0.05 bp of yield per order per USD 3k DV01 leg
  (rounded public figure), about 0.1 bp a round trip per leg.
- **Exchange calendar spreads are not covered by `desk-v1`.** A new cost ID is needed (proposed
  `spread-v1`: one tick of the listed calendar spread on the trade date, looked up by instrument and
  date, plus USD 2.50 per contract per leg per round trip; stress: `desk-v1` on both legs, as if the
  spread were legged in outrights). Own arithmetic at USD 3k DV01 per leg, with own priors for
  contract DV01 (ZN USD 65-80, ZB 130-190, UB 200-300 per bp) and the spread tick read from the
  definitions (1/128 of a point, USD 7.8125, for ZN, ZB and UB spreads through most of the
  history; a few later ZT, ZF and ZN spreads list 1/256): **ZN about 0.17 bp a round trip, ZB about
  0.08, UB about 0.05**; ZF about 0.3 and ZT more (small DV01 per contract), so ZT and ZF are
  excluded from the primary tests.
- STIR (SR1, SR3, ZQ, GE): `tick-v1`. Their listed calendar and inter-commodity spreads carry the
  same 0.25 bp tick as the outrights' quarter tick (definitions), so spreads bring no cost relief
  for STIR ideas.
- Verdicts are judged at USD 3k DV01 per order (per leg). 1 bp = USD 3k.

**Power convention.** MDE = 1.5 × sd / √n, the smallest mean net effect that reaches NW t = 1.5 in
development. Noise figures are own priors, not measurements.

## What the choice follows

- **The brief.** Look for forced, predictable, sizeable flows with a known clock and a counterparty
  that must trade; structural futures and STIR mechanics; or cross-asset events with a clean clock;
  each testable on held or free data, with a documented mechanism, not a repeat of a studied
  mechanism, and a gross edge several times a 0.1 bp round trip with power in 2010-2022.
- **What the record says.** The survivors are flow- or event-driven with a forced counterparty
  (EOM-1, FOMC-1, ONI-1, OPS-1, EQS-1 weakly). Every outright rule whose gross edge was near one
  tick died on cost.
- **What this round found.** I worked through every family the brief names (section "Reserves").
  Only one is both untouched by our studies and testable on 2010-2022 data with an edge that can
  clear cost: **the quarterly roll of Treasury futures, traded in the exchange's own calendar
  spread.** Three things are new since the roll was last declined (`QUEUE_proposal_2026-12-05b.md`,
  "no new peer-reviewed reason"):
  1. *Who must trade, and when, is now documented by the Fed and the OFR*: mutual funds hold long
     Treasury futures to track benchmark duration (Barth, Kahn, Monin and Sokolinskiy 2024, text
     read); asset managers avoid delivery and roll their longs in the ten trading days before first
     notice (OFR blog, 2026-08-19, text read); only about 2.6% of open interest goes to delivery,
     and futures at the second roll date (the back contract) were significantly overpriced against
     cash in the last decade (Barth and Kahn, OFR WP 21-01, text read).
  2. *The cost is different.* Our definitions show a calendar-spread tick of 1/128 of a point for
     ZN, ZB and UB (a quarter of the ZN outright tick, an eighth of the ZB and UB tick). In yield
     terms a round trip in the UB or ZB spread costs about half the 0.1 bp outright round trip.
  3. *The data are held.* 1-minute bars of the exchange calendar spreads are in our ZN bar files
     from 2010 (the 2012 file holds bars for `ZNH2-ZNM2`, `ZNM2-ZNU2`, `ZNU2-ZNZ2`, `ZNZ2-ZNH3`),
     and no study has ever read a calendar spread: the 2010-2026 roll windows are clean.
- **The counter-evidence is stated, not hidden.** Bessembinder, Carrion, Tuttle and Venkataraman
  (JFE 2016, record read) find that a large predictable roll (a crude-oil ETF) attracted liquidity
  rather than predators: spreads narrowed, depth rose, no systematic predatory trading. Gemini
  Deep Research #8 (unverified) reports no verified roll drift. The only direct Treasury evidence is
  CME's descriptive study (search summary only). So the prior for card 50 is moderate, not strong.
- **Fewer cards than asked.** The brief asked for 6-10. Four are proposed: two real studies on one
  extract (50, 51) and two cheap L0 checks (52, 53). Every other family the brief names failed on
  power, data, mechanism or cost, and padding the list with them would only spend study slots. The
  reasons are in the reserves table.

## Ranking

| rank | ID | one-line rule | category › subcategory | book | level | data |
|---|---|---|---|---|---|---|
| 50 | **ROLL-2** | Short the exchange calendar spread (front minus next) in ZN, ZB and UB from the 15:00 mark ten sessions before first notice to the 15:00 mark the session before first position day | Calendar and flows › Futures roll (forced long roll) | C/D | **L1**, raised to L2 if it passes (power for L2) | held: calendar-spread and outright 1-minute bars 2010-2026, CME `statistics` (open interest), roll table; free: CFTC TFF |
| 51 | **RREV-1** | Over the same window, take the calendar spread against its move over the five sessions before the window (the pre-roll move reverses) | Calendar and flows › Futures roll (liquidity resiliency) | C/D | **L1** | shared with ROLL-2 |
| 52 | **RDV-1** | L0: measure how much the futures' DV01 per contract jumps at each roll (cheapest-to-deliver changes) and how large a duration-targeting re-hedge it implies; study only if the implied outright flow is material | Supply and flows › Roll hedge-ratio mismatch | C | **L0** | held: GSW curve, MSPD (coupons and maturities); free: CFTC TFF |
| 53 | **TAS-1** | L0 and forward log: does one-sided trade-at-settlement (TAS) demand predict the move into the 15:00 settlement and its reversal after it? | Order flow and microstructure › Settlement hedging | A | **L0 + forward** (no 2010-2022 sample) | held: TAS instruments from 2021-10 only |

**Why this order.**
- **ROLL-2 is first.** A forced, sizeable, clock-driven flow (asset managers rolling about USD 1.7
  trillion of long futures, as read from the OFR blog's chart for Q4 2025) traded in the cheapest
  instrument the desk has, on a window no study has read.
  - The mechanism is structural, not only behavioural. If the back contract trades rich to cash
    (Barth and Kahn) and the front must converge to its cheapest-to-deliver by delivery, the
    spread front-minus-back must fall relative to carry as the front's richness is unwound by
    longs who have to leave. Own arithmetic: an implied repo 10 bp above fair over a 0.1-year
    remaining horizon is about 0.01-0.02 points on a 120-price note, 0.15-0.25 bp of ZN yield; the
    flow pressure itself comes on top.
  - So the plausible gross is 1-3 spread ticks: 2-5 times the UB and ZB round trip, 1-2 times ZN's.
  - **Honest about dollars.** At USD 3k DV01 a leg it earns little: about USD 20-25 a day if the net
    edge is 0.15 bp (12 contract-rolls a year). Its case is Sharpe and capacity: a calendar spread
    carries about a twentieth of an outright's risk, so the same edge per unit of risk can be sized
    far up (own arithmetic: annual Sharpe near 1 if the net edge is 0.15 bp with a per-roll sd of
    0.29 bp). The verdict stays at 3k per leg (PROCESS section 3); size is a use question.
- **RREV-1 is second.** CME's descriptive study (search summary, unverified) reports a strong
  reversion of the pre-roll spread move during the roll. It is the resiliency half of Bessembinder
  et al.: early rollers push the spread, liquidity providers restore it. It is sign-varying and
  costs nothing extra (same extract), so it is measured beside ROLL-2 and judged separately.
- **RDV-1 is third.** The brief's "CTD switch" question, in the one form our data can answer: when
  the next contract's cheapest-to-deliver differs, a fund that targets DV01 cannot roll one for
  one. The L0 decides from data and arithmetic whether the implied flow is material. My prior is
  that it is not (most hedgers roll one-for-one in the spread book), so it is an L0, not a study.
- **TAS-1 is last.** The cleanest forced hedge in the market (TAS sellers hedge in the settlement
  window), but the TAS instruments in our data begin 2021-10-31, there is no Treasury evidence,
  and the 15:00 settlement window of 2019-2026 has been read by SEAS-1's validation and holdout.
  It fails the brief's power requirement. Proposed only as an L0 volume audit and a free forward
  log.

**Start order:**
1. **ROLL-2 and RREV-1** together: one Codex extract (`roll2`): for ZT, ZF, ZN, TN, ZB, UB and each
   quarterly roll 2010-06..2026-11, 1-minute bars of the listed front-next calendar spread and of
   both outrights from FND−40 to FND+2, the daily settlement of both outrights, daily open interest
   by contract (`statistics`), the spread's tick by instrument and date, and the CFTC TFF weekly
   positions (download the 2006-2016 and yearly futures-only files). Rows after 2022-12-31 removed.
   Before registering: download the CME descriptive study by hand and read its window definitions
   and effect sizes; confirm the spread-book cost with the desk (`spread-v1` or a desk figure).
2. **RDV-1** (Claude, about a day, no prices): deliverable baskets from MSPD, conversion factors from
   the exchange formula, theoretical CTD from the GSW curve, DV01 per contract for front and next at
   every roll 2010-2022; TFF asset-manager positions for the dose.
3. **TAS-1**: count TAS volume by root and session 2021-10..2026-11 (volumes only); if TAS volume is
   material, freeze a forward log from 2027-01.

---

## Candidate cards (`PROCESS.md` section 1; written 2026-12-06, before any data was read)

Calendar terms used below (CME rules as summarised in the repo skill `ust-market-microstructure`
and in Barth and Kahn 2021):
- **FND** (first notice day): the last business day of the month before the delivery month.
- **FPD** (first position or intention day): two business days before the first business day of
  the delivery month, that is the session before FND.
- Rolls happen in late February, May, August and November.
- In those months FND is also the month's last trading session (EOM-1's day T), so FPD is T−1.

**50 ROLL-2, the forced long roll in the Treasury calendar spread.**
- Question:
  - **Hypothesis.** Asset managers hold large long Treasury futures positions to track index
    duration and do not take delivery, so each quarter they must sell the expiring contract and buy
    the next one in the days before FND. Their counterparties are basis traders, who can either roll
    their shorts or deliver. If that demand is not fully absorbed in advance, the listed calendar
    spread (front price minus next price) falls over the roll window, beyond what the change in
    carry explains. Does a short calendar-spread position from the 15:00 mark of FND−10 to the 15:00
    mark of FND−2 (the session before FPD) earn money in ZN, ZB and UB after `spread-v1`?
  - **Benchmarks:**
    - (a) zero;
    - (b) a control window: the same spread over the eight sessions ending FND−22, from daily
      settlements of the two outrights (the listed spread trades thinly then, so this benchmark is
      marked, not traded). This separates roll pressure from the spread's normal drift (carry,
      repo expectations, the front contract's delivery-option decay, which works against H1);
    - (c) the same window in ZT and ZF, reported but excluded from the decision (cost).
  - **Falsifier.** Any of: development mean net ≤ 0 pooled; NW t < 1.5 (clustered by roll date);
    no gain over (b); mean net ≤ 0 in the 2015-01..2018-12 half; or the sign in UB and ZB pooled
    opposite to ZN.
  - **Decision.** A low-risk, scalable sleeve on a quarterly clock (12 contract-rolls a year),
    uncorrelated by construction with outright duration. A fail closes the roll family for the
    calendar spread on our data (the earlier ROLL-1 was dropped without a study).
- Nearest studied or proposed:
  - **EOM-1** (month-end duration bid, watch): its window T−3..T overlaps ROLL-2's last session
    (FND−3 15:00 to FND−2 15:00) in the four roll months a year. EOM-1 trades the outright and rolls
    by contract rule; ROLL-2 holds no net duration (one contract each side, DV01 about equal; RDV-1
    measures the residual).
  - **ROLL-1** (dropped 2026-12-03 on Gemini DR#8, which reported no verified outright or spread
    drift, unverified). ROLL-2 differs in its stated mechanism (forced long roll and front
    convergence), its instrument (the listed spread at its own tick) and its evidence (Fed and OFR
    papers on who rolls).
  - **OPS-1** and **AUC-2** trade DV01-neutral pairs of *different* contracts on official-flow and
    supply clocks; no overlap in days or instrument.
- Sample:
  - **Rolls.** Development 2010-06-07..2018-12-31: **34 quarterly rolls** (August 2010 to November
    2018) in ZN, ZB and UB, **102 contract-rolls**; TN from its first roll in 2016 (12), reported
    separately. Validation 2019-2022: 16 rolls, 48 contract-rolls. Holdout 2023-01..2026-11: 16 rolls,
    48 contract-rolls. Holds never overlap within a contract; the three contracts roll on the same
    days, so inference clusters by roll date.
  - **Noise (own prior).** The spread's change over eight sessions in bp of the front leg's yield:
    about 0.4 bp in ZN and 0.3 in ZB and UB; cross-contract correlation about 0.5. Per-roll average
    of the three: sd about 0.29 bp.
  - **MDE:** 1.5 × 0.29 / √34 ≈ **0.07 bp a contract-roll**, against a cost of 0.05-0.17 bp.
  - **Literature-implied size (own arithmetic, above):** 0.1-0.3 bp gross. The test detects the
    upper half of that range in development.
  - **Level.** L1 first, because the size rests on a descriptive study I could not read and on
    arithmetic. Raised to L2 if development and validation pass (the power is there for L2).
- Portfolio fit:
  - No net duration, so expected |ρ| < 0.1 with FOMC-1, EOM-1, ONI-1 and OPS-1 (different
    instrument, and the only shared session is one EOM-1 day a quarter).
  - Common stress: basis-trade unwinds (March 2020), when futures and calendar spreads can gap.
    The February 2020 roll preceded the March unwind and the May 2020 roll followed it; report
    both. A short-spread position loses if longs stop rolling (delivery taken) or if basis shorts
    rush to buy back the front.
- **H1 rule:**
  - **Events.** Every quarterly roll of ZN, ZB and UB with both the listed front-next calendar spread
    and both outrights trading at the entry and exit marks. FND and FPD from the exchange calendar
    (holiday-aware), never from bar counts. Excluded: early-close sessions at entry or exit;
    `configs/data_quality.csv` exclude rows.
  - **Position.** At the 15:00 mark (C1 convention applied to the spread instrument, fallback the
    last spread bar 14:00-14:59) of FND−10: sell the listed calendar spread, sized at USD 3k DV01 of
    the front leg (contracts = 3000 / front DV01 per contract, rounded). Close at the 15:00 mark of
    FND−2.
  - **P&L** in bp of yield per USD 3k DV01 per leg: −(change in spread price) × contracts × USD per
    point / 3000.
  - **Cost.** `spread-v1` (decision); stress `desk-v1` on both legs.
- Secondary (development only; every variant counted; Holm):
  1. **Dose: asset-manager share.** Trade only when the asset-manager long position in the contract
     (CFTC TFF, last report published before entry) is in its top half, expanding window. The
     mechanism says the pressure scales with the long roll.
  2. **Late roll.** Size by the share of total open interest still in the front contract at FND−5
     (CME `statistics`), entering at FND−5. Longs who roll late pay most.
  3. **Peak days only:** FND−5 to FND−2.
  4. **The index-roll minute** (Gemini DR#8 item 4, unverified: index products roll at FND−3, 15:00):
     the spread from 14:55 to 15:05 on FND−3.
  5. **After FPD**: from the 15:00 mark of FND−2 to the 15:00 mark of FND+1 (the residual front is
     thin; reported, not decisive).
  6. TN, ZT and ZF, each at its own `spread-v1` cost.
- **Data:**
  - Held: calendar-spread and outright 1-minute bars (`data/norm/v1/ohlcv-1m/root={ZN,ZB,UB,TN,ZF,ZT}`,
    spreads in the same files), daily `statistics` (open interest, settlement), the spread tick by
    instrument and date (`definition`), `data/ref/v1/rolls_volume.parquet`.
  - Free: CFTC Traders in Financial Futures, futures only (2006-2016 combined file and yearly files;
    page read: https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm).
- **Windows:**
  - Development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-11-30 (16 rolls, February 2023 to November 2026), by roll date. Forward from the
    February 2027 roll: 12 contract-rolls a year.
  - Family `calendar.futures_roll_spread`. Footprint: the listed front-next calendar spreads of ZT,
    ZF, ZN, TN, ZB and UB from FND−40 to FND+2 of each roll.
  - **Prior exposure.** No study has read a calendar-spread price (`configs/holdouts.toml` has no
    calendar-spread footprint). EOM-1's holdout read 15:00 outright marks of ZN and ZF on T−3..T,
    which in roll months are FND−3..FND, for an outright month-end question; COMBO-1 and SEAS-1/2
    holdouts read outright marks without roll conditioning. The spread holdout is clean.
- **Evidence:**
  - Barth, Kahn, Monin and Sokolinskiy, "Reaching for Duration and Leverage in the Treasury Market",
    Federal Reserve Board, version of 2024-05-24 (text read: abstract and first pages):
    https://www.frbsf.org/wp-content/uploads/Kahn-paper.pdf ; SSRN 4816018. Mutual funds drive much
    of the time variation in Treasury futures open interest, including over 60% of the recent rise,
    using long futures to match benchmark duration; hedge funds take the short side. No roll or price
    result.
  - Barth and Kahn, "Hedge Funds and the Treasury Cash-Futures Disconnect", OFR Working Paper 21-01,
    2021-04-01 (text read):
    https://www.financialresearch.gov/working-papers/files/OFRwp-21-01-hedge-funds-and-the-treasury-cash-futures-disconnect.pdf .
    About 2.6% of open interest goes to delivery (citing CME); contracts roll before first position
    day; over 1992-2020 futures were on average cheap to cash, "in the last decade" overvalued, most
    clearly at the second roll date (the back contract), with large t-statistics in 2- and 5-year
    futures.
  - Berg and Stemp, "Hedge Funds' Cash Treasury Holdings Reach $2 Trillion", OFR blog, 2026-08-19
    (text read): https://www.financialresearch.gov/the-ofr-blog/2026/08/19/hedge-funds-cash-treasury-holdings/ .
    Asset managers generally avoid delivery and roll their long futures positions during the ten
    trading days before FND; as they roll, the option-adjusted basis of the next contract typically
    becomes more negative (the new contract richens); hedge funds' short futures totalled USD 1.4
    trillion. No calendar-spread figure.
  - Gholizadeh and Narayanan, "A Descriptive Study of U.S. Treasury Futures' Calendar Spread Around
    the Roll Period", CME Group, 2018-08-20:
    https://www.cmegroup.com/market-data/files/a-descriptive-study-of-us-treasury-rolls-aug-20-2018.pdf .
    **Unverified** (search summary only; CME blocked the download): settlement prices 1980-2018; the
    spread tends to fall during the ten-day roll period, and its move over the five days before the
    roll reverses during the roll. Window definitions and effect sizes must be read before
    registration.
  - Counter-evidence: Bessembinder, Carrion, Tuttle and Venkataraman, "Liquidity, resiliency and
    market quality around predictable trades: Theory and evidence", *JFE* 121(1), 2016, 142-166
    (record read): https://econpapers.repec.org/RePEc:eee:jfinec:v:121:y:2016:i:1:p:142-166 . Around a
    large commodity ETF's predictable rolls, spreads narrowed, depth rose and resiliency improved;
    no systematic predatory trading. A pre-announced roll may be fully absorbed.
  - Gemini DR#8 (`research/lit/gemini_app/roll_2026-12-02.md`, unverified): no verified roll drift
    (citing a "Patel 2026"); calendar-spread round trips of 0.043-0.076 bp of yield.

**51 RREV-1, reversal of the pre-roll spread move during the roll.**
- Question:
  - **Hypothesis.** Early rollers and traders positioning for the roll move the calendar spread in
    the sessions before the main roll; when the bulk of the roll arrives, liquidity providers lean
    against that move and the spread gives it back (CME's descriptive finding, unverified; the
    resiliency mechanism of Bessembinder et al.). Does taking the spread against its move from the
    15:00 mark of FND−15 to the 15:00 mark of FND−10, held over ROLL-2's window, earn money after
    `spread-v1`?
  - **Benchmarks:** (a) zero; (b) ROLL-2's unconditional short (RREV-1 must add to it: its
    decision statistic is the P&L of the reversal position minus half of ROLL-2's, so that a rule
    that is short whenever the pre-roll move was up does not pass on ROLL-2's drift alone); (c) the
    same reversal rule on settlement-based spreads forty sessions earlier (FND−45 to FND−40 signal,
    FND−40 to FND−32 hold), where no roll flow exists.
  - **Falsifier.** Development mean net ≤ 0, NW t < 1.5, no gain over (b) or (c), or mean net ≤ 0 in
    2015-2018.
  - **Decision.** Whether the roll window carries a sign-varying edge beside ROLL-2's drift. If both
    pass, they are combined as one sleeve in COMBO-1 (shared trades).
- Nearest studied or proposed: **ROLL-2** (same window and instrument; different signal: the
  direction comes from the pre-roll move, not fixed); **CRV-1** (intraday curve reversion, rejected
  on cost; different instrument, clock and horizon). OFI-1b and ONI-1 fade order flow in outrights.
- Sample: as ROLL-2, 102 development contract-rolls in 34 clusters; the signal is never zero, so
  every roll trades. Noise as ROLL-2: MDE about **0.07 bp a contract-roll**.
- Portfolio fit: as ROLL-2. Correlation with ROLL-2 is positive when the pre-roll move is up
  (both short), negative when down; measured in COMBO-1.
- Level: **L1**, development and validation only; the holdout is declared with ROLL-2's and run in
  the same claim if both are carried to L2.
- **H1 rule:** signal s = spread at the FND−10 15:00 mark minus spread at the FND−15 15:00 mark
  (daily settlements of the two outrights when the listed spread has no bar); position −sign(s), USD
  3k DV01 of the front leg; entry and exit as ROLL-2; cost `spread-v1`.
- Secondary: (1) size by |s| / its trailing 8-roll standard deviation, capped at 2; (2) signal over
  FND−20..FND−10; (3) exit at FND−5; (4) ZB and UB only.
- **Data and windows:** shared with ROLL-2 (same extract, family `calendar.futures_roll_spread`,
  same footprint and prior exposure).
- **Evidence:** CME 2018 study (unverified, as above); Bessembinder et al. 2016 (record read, as
  above). No Treasury paper on the reversal was found.

**52 RDV-1, the hedge-ratio jump at the roll (L0).**
- Question:
  - **Hypothesis.** A futures contract's DV01 is its cheapest-to-deliver's DV01 divided by the
    conversion factor. When the next contract's cheapest-to-deliver is a different bond, its DV01 per
    contract differs from the front's. A fund that targets duration (Barth et al.: funds track
    benchmark duration) must then buy or sell (ratio − 1) of its rolled position in outrights. If the
    ratio is far from one at some rolls, that is a predictable one-sided outright flow in the long end.
  - **L0 question (no prices):** what is the distribution of the next-to-front DV01 ratio for ZN,
    TN, ZB and UB at each roll 2010-2022, and what outright DV01 flow does it imply when multiplied by
    the asset-manager long position (CFTC TFF), compared with the outright volume of the roll window?
  - **Falsifier (L0 stop).** Stop if the median |ratio − 1| is below 2%, or if the implied flow is
    below 5% of the window's outright volume at more than three quarters of rolls.
  - **Decision.** Only if material: a pre-registered L1 on the long-end outright (UB, ZB) over the
    roll window, signed by the implied flow, with a power statement. My prior is that it stops at L0:
    most funds roll one-for-one in the spread book and rebalance duration later, and over eight
    sessions an outright's noise (about 10 bp) dwarfs any plausible flow effect (MDE about 2.5 bp on
    34 rolls).
- Nearest: SUP-1 (duration supply, rejected; monthly stock, not a roll flow); ROLL-2 (uses this as
  its residual-duration check).
- Sample: 34 development rolls per contract; L0 only.
- Portfolio fit: if it ever became a rule, an outright long-end sleeve active around rolls, adjacent
  to EOM-1's window in roll months.
- Level: **L0** (literature and data, no backtest).
- Data: held `data/supply/mspd_market.csv` (coupon and maturity of every marketable note and bond,
  for the deliverable baskets), `data/curves/feds200628.csv` (GSW fitted curve, for theoretical
  forward prices and the cheapest-to-deliver), conversion factors from the exchange formula (the
  repo skill `portfolio-hedging` has a tested implementation); free CFTC TFF. GSW fitted prices miss
  actual cheapest-to-deliver prices by a few basis points, enough to mislabel the CTD when two
  bonds are close; report those rolls as ambiguous.
- Evidence: Barth, Kahn, Monin and Sokolinskiy 2024 (text read, above) for duration targeting. No
  study of a roll-time DV01 re-hedge flow was found; this card asks whether one is worth looking for.

**53 TAS-1, trade-at-settlement hedging pressure (L0 and forward log).**
- Question:
  - **Hypothesis.** A trader who sells TAS (a trade at the coming settlement price) to a one-sided
    TAS crowd is short at a price fixed in the settlement window (14:59:30-15:00 New York for most
    roots), so it must buy outrights in that window; the settlement is pushed in the crowd's
    direction and partly reverses after 15:00. The TAS price differential (trades at settlement
    plus or minus ticks) signals which side is crowded.
  - **L0 question (volumes only):** how large is TAS volume per root and session, 2021-11..2026-11,
    relative to settlement-window outright volume? If it is above a few percent on a typical day,
    freeze a rule and log it forward from 2027-01; if not, close.
  - **Decision.** A forward-only lead. No 2010-2022 sample exists, so it cannot meet the brief's
    power requirement and is ranked last.
- Nearest: **SEAS-1** (momentum into the 15:00 settlement, rejected; SEAS-1c TN 14:55-15:00
  exploratory) and **SEAS-2**. TAS-1's signal is the TAS crowd's side, not the day's price direction.
- Sample: TAS instruments in our definitions first appear 2021-10-31 (ZTT, ZFT, ZNS, ZBT, UBT; TNT
  2022 only), about 1,250 sessions to 2026-11.
- Windows and exposure: the 15:00 settlement window was read by SEAS-1's validation (2019-2022)
  and holdout (2023-2026), conditioned on the day's move. Every TAS-era session is therefore
  exposed for the settlement window; only a forward log is clean.
- Level: **L0** plus a forward log.
- Evidence (transfer only; abstracts read on 2026-12-06, PDFs from the AEA programme pages):
  - Ge, Kang, Tang and Yang, "Closing Pressure, Predatory Trading, and the Negative Price of Oil"
    (AEA 2023 programme, https://www.aeaweb.org/conference/2023/program/paper/FRQksbtk): closing
    pressure alone explains a WTI settlement of about $7 a barrel on 2020-04-20; adding intraday
    dynamics and TAS arbitrage, their model reaches about −$40. One extreme event in crude oil.
  - Baltussen, Terstegge and Whelan, "The Derivative Payoff Bias" (version of 2024-09, AEA 2025
    programme, https://www.aeaweb.org/conference/2025/program/paper/N7rsBN2N): a.m.-settled US
    equity index derivatives settle at biased opening prices that revert after the settlement,
    attributed to market makers' hedging ("charm"). A settlement-window hedging effect, but in
    equities and at the open.
  - No Treasury study found. Neither paper tests TAS imbalance as a predictor in a liquid
    financial future, so the prior for Treasuries is low.

---

## Reserves: considered and rejected

Each family the brief names is listed, with the reason it is not a card.

| idea | why not |
|---|---|
| Quarterly option exercise into the front contract (Treasury quarterly options expire a few sessions before FPD, so exercised holders must roll or close) | The net outright flow is unsigned: delta-hedged writers are flattened by assignment, and holders who were delta-hedged are flat too; only unhedged holders must trade, and we cannot tell who they are. OPX-1 (expiry pinning) was rejected and DR#18 calls listed OI a small, unsigned slice. Kept as a possible conditioner of ROLL-2 (open interest of in-the-money options at the last quarterly expiry). |
| Mortgage convexity hedging episodes | Declined three times before; the new evidence makes it weaker: active hedgers (GSEs, mREITs, a third of money managers) held about 11% of agency MBS in 2020, down from 24% in 2011 (TMPG presentation, 2021-03-23, text read: https://www.newyorkfed.org/medialibrary/Microsites/tmpg/files/TMPG_Convexity_Hedging_presentation_03_23_21.pdf). MBS duration is paid data; a yield-only proxy is TSM-1's momentum. |
| Treasury cash-management bills, TGA swings, debt-limit TGA rebuilds | The funding book: STIR-1 (rejected: gross 0.26-0.42 bp below the 0.62 bp two-leg cost). STIR spreads carry the same 0.25 bp tick (definitions), so no cost relief. Debt-limit rebuilds: about six episodes in 2010-2022. |
| SLR and quarter-end balance-sheet effects | Futures-only proxies need ZT against an SR3 strip (several bp a round trip; declined in `QUEUE_proposal_2026-12-05c.md`) or cash/repo data we do not hold. In outrights, quarter-ends are month-ends (EOM-1's seen data). |
| Pension and insurer calendar flows | Month-end index extension is EOM-1; 60/40 rebalancing is REB-1 (rejected). The September 15 corporate pension contribution deadline: about 12 events, one large (2018); not searched this round, anecdotal only. |
| Japanese and other foreign fiscal-year flows (March and September) | 13 events each in 2010-2022: MDE several bp of yield a month, no power. No peer-reviewed study (MOF weekly flows: SHORTLIST CX-250, no return evidence; sign convention changes in 2014). |
| SR3 versus ZQ settlement averaging | Deterministic given the path (compounding wedge), so priced; a trade needs 4-5 STIR legs (`QUEUE_proposal_2026-12-05c.md`). |
| Quarterly IMM roll pressure in STIR | A SOFR or fed funds strip does not roll like a Treasury contract; no study found of roll flows in SR3. |
| Delivery-month spread and last-trading-day effects | After FPD the front holds mostly shorts who will deliver and a few longs; the spread is thin and the trade has no forced counterparty left. Reported as ROLL-2 secondary 5 only. |
| Treasury refunding announcement content (Wednesday 08:30 statement) | Four events a year; the measured effects are impact against dealer expectations, with no drift; Fable's REF-1 review finds no literature on a drift into or after the statement. |
| Fed balance-sheet announcements (QE, QT, reinvestment) | A handful of events in 2010-2022; the stock effect is SUP-1's family (rejected) and the flow effect is OPS-1 (in study). |
| Quarterly SLR reporting dates | No market clock: the effect, if any, is the quarter-end itself (above). |
| Large coupon settlement days (15th, month-end) | INV-1 (dealer inventory after settlement, rejected) and STIR-1's funding-day rules. |
| TIC releases (monthly, 16:00) | No study of a yield reaction found (search 2026-12-06); foreign demand is price sensitive (NBER w29313, search summary) but the release reports a month-old flow. |
| Post-auction drift signed by auction demand | Somogyi, Wallen and Xu (draft of 2025-05-22, text read: https://www.frbsf.org/wp-content/uploads/Somogyi-paper.pdf) find long yields fall about 1.04 bp over a 3-day window around auctions, 1994-2021; the December 2025 version (search summary; PDF link returned 404) says the post-auction fall disappeared after 2010. Auction family (AUC-1 rejected, AUC-2 in study). |
| CME margin changes as forced deleveraging | No Treasury study found; the advisory archive is on cmegroup.com, which blocks automated access, so the event list cannot be built by script. |
| CFTC positioning extremes as a stand-alone signal | Descriptive evidence only (SHORTLIST GK-071, GK-171); kept as ROLL-2 secondary 1, where the mechanism gives it a sign. |
| Cash-futures basis (OABNOC, implied repo) trades | The direct form of ROLL-2's mechanism, but needs cash and repo prices we do not hold. |
| Re-costing CRV-1, OPS-1 or AUC-2 on CME inter-commodity spreads (NOB, BOB and others) | An execution question inside those studies (Fable's OPS-1 review already names the bond/ultra-bond spread), not a new signal. |
| Index-fund futures roll at FND−3 15:00 | Gemini DR#8 item 4, unverified; folded into ROLL-2 as secondary 4. |

## Suggested next steps (for Claude; none done here)

1. By hand (CME blocks scripts): download the CME roll study PDF and the ZN, ZB and UB contract
   specification pages; record the calendar-spread tick history, FPD and FND rules and the study's
   window definitions and effect sizes in `research/lit/`. If the study reports no fall in the
   spread over 2010-2018, demote ROLL-2 to L0.
2. Ask the desk for its all-in cost of a calendar-spread order (it may differ from `spread-v1`); a
   desk figure becomes `desk-spread-v1` in PROCESS section 3.
3. Declare `[roll2]` in `configs/holdouts.toml` with the footprint above (the full 2010-2026
   calendar-spread footprint is unread), a holdout of 2023-01..2026-11 and a forward window from the
   February 2027 roll; register ROLL-2 and RREV-1 in one pre-registration with separate gates.
4. Codex: the `roll2` extract (start order 1). Claude: RDV-1's L0 arithmetic and TAS-1's volume
   count, neither of which reads a price.
5. In COMBO-1: measure ROLL-2 against EOM-1 in roll months (one shared session) and report the
   sleeve's Sharpe at sizes above 3k DV01 per leg, with the cost at each size.
