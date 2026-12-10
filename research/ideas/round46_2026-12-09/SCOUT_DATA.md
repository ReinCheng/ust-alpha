# Round 46 scout: datasets on disk that were barely or never used as signal inputs (2026-12-09)

Claude idea scout. Lens: data already under `data/` that no card has used as a signal input.
**No returns, P&L, IC or backtests were computed.** Data files were opened only to check columns,
coverage, frequency, publication stamps (`available_at` where present) and event counts. No price
after 2024-12-31 was read; no price was read at all.

Read first: `AGENTS.md`, `research/book/AGG-WF-1.md`, `research/signals/L0/batch_2026-12-09_b42..b45`,
`research/ideas/bigger_edge_2026-12-09.md`, `research/trials.csv` (215 distinct signal IDs) and the
headings of all 60 `research/signals/L0/batch_*.md` files.

What the recent batches imply for this lens:
- CLOCKWF-1 is the only book that held on unseen 2025-2026 data (Sharpe 1.25). It trades public
  calendar clocks in futures.
- Widening its menu with more plausible clocks added noise (CLOCKWF-2, b44). Cash spreads around
  the same clocks decayed after 2019 (CLOCKCASH-1, b45).
- A useful new sleeve therefore needs (a) information that is **not** a calendar date, so it adds
  breadth uncorrelated with CLOCKWF-1, and (b) a mechanism in which someone is forced, or slow, to
  act on that information.
- Thirty-nine batches of slow macro and positioning cards failed: SUP-1, POL-1, CUST-1, TFF-1,
  ECON-1, FRINV-1, INTL-1 and others. My priors below are low for that reason.

---

## 1. Inventory: every dataset under `data/` (signal-input use)

"Cards using it" counts tested IDs in `trials.csv` or batch files that used the dataset **as a
signal input**. Use only as a cost, carry or financing input is marked "cost only".
Publication time is the file's `available_at` when it has one; otherwise it is the publisher's
documented time, marked "confirm".

| Dataset (path) | Freq | Span on disk | Public time / lag | Cards using it as signal |
|---|---|---|---|---|
| OFR Short-term Funding Monitor repo, `funding/ofr_repo` (+ `ofr_repo_metadata`, 164 mnemonics) | daily | TRI and TRIV1 (tri-party rate, volume, by collateral and tenor) 2014-08-22 on; DVP and GCF (rate, outstanding and transaction volume, by tenor) 2018-05-07 on | preliminary vintage stamped 15:00 ET, 67-140 h after the date (on-file ruling); final about 15 months later | **0** (3 mentions, all in idea files) |
| NY Fed reference rates, `funding/nyfed_rates` | daily | EFFR 2000-07 on (intraday high/low and sd before 2016); OBFR 2016; SOFR, BGCR and TGCR with p1/p25/p75/p99 and volume from 2018-04 | next business day morning (confirm) | about 0 as signal (STIR-1 gates, basis carry: cost only) |
| NY Fed securities lending, `funding/nyfed_seclending` (operations 9,590; CUSIP details 582k rows) | daily | 1999-04 on | results about 12:15 ET (release and close times on file) | 2: SOMA-1, SECLEND-1 (plus the SOMA fee as a cost everywhere) |
| FR 2004 primary dealer statistics, `funding/nyfed_primary_dealer` (2,290 series) | weekly (Wednesday as-of) | 1998 on; series breaks 2001-07, **2013-04**, 2015, 2022, 2024-07 | Thursday 16:15 ET of the following week (8.8-9.9 days after the as-of date, on file) | 4, positions and allotments only: FRINV-1, SWSP-1, INV-1, AUC-1/2 context. **Fails, financing and transactions: 0** (FAILS-1 and DLEV-1 were set aside in b17) |
| Fed Treasury operations, `ops/fed_tsy_ops.csv` (1,716 ops) and `fed_tsy_ops_details.csv` (60k CUSIP rows) | event | 2010-01 on (details 2008-03 on); no ops in 2015 | results the same day after close (closes 09:50-15:05 ET; 11:00 for 868 ops) | 3: OPS-1 (op calendar), QEEDGE-1, QEPOST-1 (CUSIP cross-section). **Operation-level offer-to-cover: 0** |
| Fed agency MBS operations, `ops/fed_ambs_ops.csv` (2,882 ops) | event | 2013-11 on; TBA purchases 1,253 in 2014-2018 and 1,366 in 2020-2022 | same day | 0 |
| Treasury buybacks, `ops/tsy_buybacks.csv` (238 ops) | event | 2000-2002, then 2024-05 on (41 / 66 / 72 ops in 2024 / 2025 / 2026) | same day | OPS-1 buyback arm (unrun holdout footprint from 2024-05) |
| ES option tail, `features/v1/es_option_tail` (per expiry, plus `monthly.parquet`) | daily per expiry; monthly 30-day LJV | 2010-06 on | 22:00-23:00 UTC same day | 1: TAIL-1 (monthly) |
| ZN option open interest, `features/v1/zn_option_oi` | daily | 2010-06 on | next morning (receipt hours in `coverage.parquet`) | 3: PCR-1, OPX-1, EXLIQ-1 |
| ZN option IV, `features/v1/zn_option_iv`; `option_chain` | daily | 2010-06 on | next day 17:00 UTC | 3-4: VRPZN-1, VOL-1, OSKEW-1, GAMMA-2 |
| MSPD marketable debt by CUSIP, `supply/mspd_market.csv`; `mspd_strips.csv` | monthly | 2001-01 on | about the 4th business day (`features/v1/supply.mspd_published`) | 2: SUP-1, STRIPNET-1 |
| SOMA by CUSIP, `supply/soma_tsy_weekly.csv` (with `percentOutstanding`) and `soma_tsy.csv` | weekly | 2003-07 on | H.4.1 day, Thursday about 16:30 ET (confirm) | about 1 (SUP-1 ex-SOMA float); SQZ-1 and DLVSTAT-1 used the CTD float |
| ON RRP volume, `macro/rrp.csv` (FRED RRPONTSYD) | daily | regular from 2013-09 (75 obs in 2013, about 249 a year after) | same day, after the operation (about 13:15 ET; confirm) | 0 (a gate inside STIR-1 only) |
| Foreign official custody, `macro/custody_foreign_official_wmtsecl1.csv` | weekly | 2002-12 on | Thursday 16:30 ET | 2: CUST-1 (b06b and b16) |
| TGA, `macro/dts_operating_cash.csv` | daily | 2005-10 on (account renamed 2021-10 and 2022-04) | DTS 16:00 ET the next business day (confirm) | **0** (TAXDAY-1 used tax dates only) |
| DTS deposits and withdrawals; federal tax deposits | daily | 2005-10 on (many categories end 2020-2023 after reclassification) | as TGA | 1: DTSPAY-1 |
| EPU, `epu/daily_news.csv`; `categorical_monthly.csv` | daily; monthly | 1985 on | next day (daily); monthly with a lag | **daily 0**; monthly 2 (POL-1, SUP-1 control) |
| 10-year JGB, Bund and Gilt yields, `intl/*.csv` | daily | 1986 / 1997 / 1999 on | closing levels; source times differ from ZN marks | 1: INTL-1 |
| Fed Board speeches, `speeches/fed_board_speeches.csv` (1,269 items with release times) and raw texts (1,085 speech pages, 179 testimony pages, PDFs); `board_calendar.csv` (2017-03 on) | event | 2010-01 on | release time printed on the text cover | 2: SPK-1, SPK-2, which use **times and price moves only; the text was never scored** |
| SEP medians (configs) | quarterly | 2012 on | FOMC day | 2: SEP-1, CLOCKWF-2 |
| CFTC legacy and TFF, `cftc/`, `positioning/cftc_tff` | weekly | 1986 / 2006 on | Friday 15:30 ET | 6 or more (TFF-1, TFFAM-1, TFFSTIR-1, CTACRD-1, COI-1, XSROOT-WF-1) |
| TIPS real yields and breakevens, `macro/tips_fred` | daily | 2003 on | next day 21:15 UTC (on file) | 3 or more (BEMOM-1, ECON-1, TIPS cards) |
| Cleveland Fed nowcast vintages | daily | 2013 on (confirm) | daily | 3: NOWCPI-1, -2, -3 |
| GSW curve, `curves/feds200628.csv` | daily | 1961 on | lagged a few days | 8 or more |
| VIX, EFFR, SOFR, payrolls, CPI, GDP (`macro/`) | daily / monthly | various | FRED | several (LIQ-1, VIXREV-1, EVRP-1, ...) |
| EDGAR prospectus filings | daily | 2009-2024 | filing date | 1: ISSLOCK-1 |
| Par swap curve from futures strips, `swaps/v1/par_swap`; OI inventory of every root, `swaps/v1/inventory_daily` | daily | 2010-06 on | settlement time | SWSP-1; MARGIN-1, OIACC-1, SQZ-1 |
| Cash-futures basis, `derived/basis/v1` | daily | 2018 on | end of day | LBASIS-1, LBASIS-2 |
| FedInvest cash, securities master and auctions (`cash/`) | daily / event | 2008 on | about 15:30 ET (`eod_px`) | many |
| Databento bars, statistics and definitions (`norm/`, `databento/`; rates, STIR, FX, equity, energy roots) | 1 s to 1 d | 2010-06 on | real time | many |

**Never or barely used:**
- OFR repo, entirely.
- In FR 2004: fails, financing and transactions.
- Offer-to-cover in the Fed's Treasury and MBS operations.
- The TGA.
- ON RRP volume.
- The daily EPU.
- The **text** of Fed speeches.
- The daily (not monthly) ES tail series.

---

## 2. Cards (ranked by honest prior)

Standard windows unless stated otherwise: development 2010-06..2018, validation 2019-2022, recent
2023-2024. Seal at 2025-01-01. Desk-v1 at USD 3k DV01 (tick-v1 for STIR), costs never printed.
Batch 31 pass rules. Two independent builds.

### Card 1 · OPCOVER-1: offer-to-cover in Fed coupon purchases, traded as a sector futures pair after the results

**Prior: 0.10.**

**Mechanism.** In a Fed purchase operation, dealers and their customers offer bonds in a
pre-announced maturity range, and the Fed accepts the cheapest against its own curve.
- The ratio of par offered to par accepted measures how much of that sector the street wants to
  sell at the moment.
- A high ratio means inventory overhang that the Fed's fixed size did not absorb. The sector should
  then cheapen against its neighbours over the next days as dealers lay off the remainder.
- A low ratio means holders are reluctant: the sector is scarce, and it richens.
- Repo evidence that the flow matters:
  - QEPOST-1 found that the CUSIPs the Fed bought **cheapen** after the operation (intercept t of
    about -5), which suggests a post-operation supply overhang. That card looked at a CUSIP cross
    section inside one operation; this card asks the time-series question at sector level.
  - OPS-1 (the operation calendar) passed round 1 and is on watch.
- Literature on flow effects and operation design:
  - D'Amico and King (2013), "Flow and stock effects of large-scale Treasury purchases", *JFE*
    108(2).
  - Song and Zhu (2018), "QE auctions of Treasury bonds", *JFE* 128 (volume and issue: confirm).

**Data and public time.**
- `ops/fed_tsy_ops.csv` gives, per operation: `totalParAmtSubmitted`, `totalParAmtAccepted`,
  `maturityRangeStart` and `End`, and `closeTime`.
- Results are posted shortly after the close (exact lag: confirm on the NY Fed operation pages). The
  rule therefore waits at least 60 minutes after `closeTime`.
- The maturity range is announced before the operation, so the target root is known in advance.
- Futures: `data/panels/rates_1m`.

**Exact rule (H1).**
1. **Universe.** "Outright Coupon Purchase" operations.
2. **Target root.** For each operation, the futures root (ZT, ZF, ZN, TN from 2016-01, ZB, UB) whose
   deliverable maturity window (CBOT contract rules) overlaps most with the announced maturity
   range.
3. **Pair root.** The adjacent root on the side away from the range, which has the least overlap
   (as in OPS-1).
4. **Several operations on one day with the same target.** Sum submitted and accepted.
5. **Signal.** c = log(submitted / accepted). Let z = (c minus the mean of c over the previous 20
   operations with the same target root) / their sd. Use expanding windows when fewer than 20
   exist; require at least 10.
6. **Position.**
   - z >= +0.67: short the target and long the pair root, DV01-neutral, USD 3k DV01 per leg.
   - z <= -0.67: the reverse.
   - Otherwise flat.
7. **Entry.** The first harness 15:00 mark at least 60 minutes after `closeTime`. All 2010-2014
   closes are 14:00 ET or earlier except a handful; check those at 15:00.
8. **Exit.** The 15:00 mark of D+2. No stacking per root pair.

**Secondaries (reported only).**
- S1: hold to D+5.
- S2: continuous weight clip(z/2, -1, 1).
- S3: "Outright Coupon Sale" operations (MEP 2011-12, 75 operations) with the sign reversed. High
  bids to cover there means strong demand, so the sector richens.
- S4: TIPS purchases, using the ZB/ZF pair as a proxy (information only).
- S5: AMBS TBA purchase offer-to-cover, traded as UB minus ZF (convexity proxy, information only).
- S6, a forward application only: Treasury buyback offer-to-cover (`tsy_buybacks.csv`, 2024-05 on).
  This sits inside OPS-1's unrun footprint, so it is excluded until that holdout is ruled.

**Counts checked.**
- Coupon purchases by period:

  | period | operations |
  |---|---|
  | 2010-2014 (development) | **710** |
  | 2019-2022 (validation) | **526** (2019: 37, 2020: 283, 2021: 180, 2022: 26) |
  | 2023-2024 (recent) | 15 (no power: say so in advance) |

- Development operations by the bucket of the range midpoint: <2.5y 14, 2.5-4.5y 54, 4.5-7y 157,
  7-12y 164, 12-20y 46, 20-31y 275.
- Offer-to-cover over 2010-2018: median 3.3, interquartile range 2.7-4.2, max 28.7.
- 812 distinct operation days in 2010-2014; 95 days have more than one operation.

**Closest tested.**
- OPS-1: a pair opened the session before a scheduled operation. That is a calendar clock, and its
  sign is always "long the covered root".
- QEEDGE-1 and QEPOST-1: CUSIP cross-sections inside an operation.
- OPCOVER-1 differs from all three: it trades after the result, its sign changes with the result,
  and it is not a calendar clock. Expected correlation with CLOCKWF-1 is about 0; operation days
  are not among CLOCKWF's 20 clocks.

**Gross against cost.**
- A DV01-neutral pair of adjacent roots moves about 2-3 bp (sd) over two days.
- An IC of 0.05-0.10 gives about 0.15-0.3 bp a trade gross, against a pair round trip of about
  0.1 bp. That is 1.5-3x: thin but feasible.

**Honest prior: 0.10.**
- For: a forced-flow mechanism, about 1,200 events, and a sign that changes with the result.
- Against:
  - The results are seen by everyone at once, so the repricing may finish within minutes.
  - QE operations exist only in 2010-2014 and 2019-2022, so the card can be live only while the
    Fed (or the Treasury, through buybacks) is operating.

---

### Card 2 · SPTONE-1: tone of the full speech text, not the first 15 minutes of price

**Prior: 0.06.**

**Mechanism.**
- SPK-1 found that Board speeches move ZF (impact 1.6 times that on matched days). Following the
  first 15 minutes of the move earned +0.20 bp net and failed its benchmark.
- Its secondary S2, speeches with monetary-policy titles, earned +0.54 bp per event (t 1.91,
  Holm 0.17). This is a results-informed lead, disclosed.
- The prepared text is long, and the newswire headlines capture only part of it. Hawkish or dovish
  nuance in the full text may be priced over hours to days.
- Neuhierl and Weber (2019), "Monetary policy communication, policy slope, and the stock market",
  *JME* 108 (confirm the pages), link speech tone to subsequent moves in the slope of fed funds
  futures. SPK-1's README cites this paper (abstract only, not read).
- **No card has scored the text**, although 1,085 speech pages and 179 testimony pages are on disk.

**Data and public time.**
- `speeches/fed_board_speeches.csv`: release time S (`time_et`, `time_usable`), `role`,
  `in_blackout`.
- Texts: `speeches/raw/pages/{speech,testimony}/*.htm`, with PDFs as fallback. A text is public at
  S, its embargo time.
- Futures 1-minute bars.

**Exact rule (H1).**
1. **Items.** 2010-2018 speeches and testimony by the Chair, a Vice Chair, a Governor or the Vice
   Chair for Supervision.
   - `time_usable`, outside the blackout, S between 08:00 and 14:45 ET.
   - SPK-1's filter: no 08:30 or 10:00 release in [S-5m, S+16m]. Prerecorded items are excluded.
2. **Scoring.** The text is scored with a **frozen two-list hawk/dove lexicon**, committed with a
   hash before any price is loaded.
   - Candidates: the Gardner, Scotti and Vega (2022, *Journal of Econometrics*; confirm) lexicon, or
     the Apel and Blix Grimaldi (2012, Riksbank WP 261; confirm) list.
   - **No LLM scoring.** A model trained after 2018 leaks hindsight into the score.
3. **Tone.** T = (H - D) / (H + D + 1), counted over sentences that contain a policy anchor word
   (inflation, rate(s), policy, accommodation, tightening, labor market, employment).
4. **Novelty.** z = (T minus the mean of the same speaker's previous 10 scored items) / the sd of T
   over the previous 50 items from all speakers. Use the all-speaker mean when the speaker has
   fewer than 5 earlier items.
5. **Trade.** If |z| >= 1: ZF short when hawkish (z > 0), long when dovish.
   - Entry at P(S+16m), SPK-1's convention.
   - Exit at the next session's 15:00 mark.

**Secondaries.**
- S1: exit at D+5.
- S2: the SR3/ED red pack at tick-v1.
- S3: only items where the ZF move from S to S+15m opposed the tone or was below its median
  absolute size. This is the case where the market missed the tone.
- S4: Chair only.
- S5: testimony only.

**Counts checked.** Usable items outside the blackout, staff excluded:

| period | items |
|---|---|
| 2010-2018 | **479** (Governor 226, Chair 159, Vice Chair 75, VC Supervision 19) |
| 2019-2022 | 266 |
| 2023-2024 | 200 |

With |z| >= 1 (about 30%), expect about 140 development trades.

**Closest tested.**
- SPK-1 and SPK-2 follow the sign of the price move.
- SPTONE-1 trades the sign of the text, which can disagree with the move. Speeches are not
  CLOCKWF clocks, and the sign varies, so expected correlation with CLOCKWF-1 is about 0.

**Gross against cost.**
- Single-leg ZF, about 0.05 bp a round trip.
- ZF's sd from S+16m to D+1 is about 3 bp. A tone IC of 0.05-0.10 gives about 0.15-0.3 bp a trade.

**Honest prior: 0.06.**
- Against:
  - Dictionary tone is crude.
  - Most of the content reaches the newswires at S.
  - The ZLB years (2010-2015) mute the policy-path response in ZF.
- For: it is genuinely new information for the repo, and the event count is adequate.

---

### Card 3 · FAILS-1: Treasury fails to deliver and the on-the-run premium

**Prior: 0.05.**

**Mechanism.**
- Settlement fails spike when particular issues, usually recent on-the-runs, are scarce and
  trade special in repo. See Fleming and Garbade (2005), "Explaining settlement fails", FRBNY
  *Current Issues in Economics and Finance* 11(9) (confirm), and Duffie (1996), "Special repo
  rates", *JF* 51(2).
- The on-the-run premium is the capitalised expected specialness. When aggregate fails are
  published high, the scarcity is already a week old.
- Relief comes from reopenings, new issues, SOMA lending and the TMPG fails charge
  (https://www.newyorkfed.org/tmpg, confirm), so the premium should compress over the following
  weeks.
- Set aside in b17 because "the sign is not settled for futures". This card therefore targets the
  **cash on-the-run spread**, where the mechanism is direct.

**Data and public time.**
- FR 2004 `PDFTD-USTET` (fails to deliver, Treasury excluding TIPS), weekly from 2013-04, public
  Thursday 16:15 ET (on file).
- Before 2013-04: `PDFASUFDA`, the level; `PDFASUFDC` is its weekly change, as the negative values
  show. The descriptions are missing locally: confirm the definition in the NY Fed FR 2004
  documentation before splicing.
- FedInvest `eod_px` and the securities master for on-the-run status.

**Exact rule (H1, continuous to reach power).**
1. **Signal.** Each Friday after publication: z = log fails minus the mean of the trailing 52
   weekly values of log fails, divided by their sd.
   - Computed within each series break.
   - The first 52 weeks after the 2013-04 break use the level-spliced series. S-arm: drop those
     weeks.
2. **Weight.** w = -clip(z/2, -1, 1).
3. **Position.** Hold w units of an equal-risk basket of 2-, 5- and 10-year (on-the-run minus first
   off-the-run) yield spreads, DV01-neutral, USD 3k DV01 per leg.
   - A negative w means short the on-the-run against the old issue (a bet on compression).
4. **Trading.** Rebalance at Friday `eod_px` only when |Δw| >= 0.5. Cost is charged on the traded
   change. Financing at GC; the SOMA fee on shorts.

**Secondaries.**
- S1: event version: z >= 1.5, compress for 20 sessions, no stacking.
- S2: 10-year only.
- S3: fails to receive instead of fails to deliver.
- S4: the 30-year bucket.

**Counts checked.**
- Weekly observations: 169 (2010..2013-03, old series) + 405 (2013-04..2020, new series), so
  **about 455 development weeks** in 2010-2018.
- Weeks with z >= 1.5: 12 (old) and 47 (new, 2014-04..2020; 32 of them with z >= 2). They are
  clustered into roughly 25-35 episodes, which is why H1 is continuous rather than event-based.

**Closest tested.**
- OTRPRE-1: the on-the-run premium before auctions (the auction clock).
- CLOCKCASH-1: on-the-run minus off-the-run around clocks.
- FAILS-1 conditions on a non-calendar scarcity measure, so correlation with CLOCKWF-1 should be
  about 0.

**Gross against cost.**
- The 10-year on-the-run premium moves 1-3 bp over a month in scarce episodes.
- A cash pair round trip is several times the futures pair (desk cash buckets; not printed).
- The weekly turnover filter keeps trading to roughly one rebalance a month.

**Honest prior: 0.05.**
- Against:
  - The data arrive with a 9-day lag.
  - Aggregate fails do not say which issue failed.
  - Fails fell structurally after the 2009 fails charge, so the 2010-2018 variation is small.
  - Cash costs consumed 70% of the gross in CLOCKCASH-1.

---

### Card 4 · RESDRAIN-1: TGA plus ON RRP reserve drain, traded in fed funds futures

**Prior: 0.04.**

**Mechanism.**
- When the Fed's balance sheet is flat, a rise in the TGA or in ON RRP removes reserves
  one-for-one.
- As reserves approach scarcity, the effective fed funds rate drifts up inside the target range.
  This happened in 2018-2019 and peaked in September 2019. See:
  - Afonso et al. (2020), "The market events of mid-September 2019", FRBNY Staff Report 918
    (confirm).
  - Copeland, Duffie and Yang (2021), "Reserves were not so ample after all", FRBNY Staff Report 974
    / NBER w29090 (confirm).
- ZQ settles on the monthly average EFFR. If large drains are under-priced in the next contract
  month, a short pays.
- **The TGA has never been a signal input in this repo.** RRP was only a gate inside STIR-1.

**Data and public time.**
- `macro/dts_operating_cash.csv`. The Wednesday TGA close is public Thursday 16:00 ET (DTS, the next
  business day; confirm at https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/).
- `macro/rrp.csv` (https://fred.stlouisfed.org/series/RRPONTSYD), public the same day after the
  operation.
- ZQ from `features/v1/stir_strip`, 2010-06..2026 on disk.
- S2 uses tri-party rates from OFR (preliminary vintage, at its `available_at`).

**Exact rule (H1).**
1. **Signal.** Every Thursday after 16:00 ET: D = 4-week change of (TGA + ON RRP) at the Wednesday
   values, in USD bn. z = D minus the mean of D over the trailing 104 weeks, divided by its sd;
   at least 52 weeks required.
2. **Position**, from Friday's 15:00 mark:
   - z >= +1: short the second ZQ contract (m+1), USD 3k DV01.
   - z <= -1: long.
3. **Exit.** After 10 sessions. No stacking. Costs at tick-v1.

**Secondaries.**
- S1: SR3 front instead of ZQ (2018-05 on).
- S2: trade only when the OFR tri-party overnight rate is at least 5 bp above the bottom of the
  target range (a scarce-repo regime; target range from `nyfed_rates`).
- S3: drop weeks that contain the 15th of March, June, September or December, or a quarter-end. This
  removes the clock part and leaves the non-calendar drain.

**Window.**
- Development 2014-09..2020. The brief allows a later start, and RRP is regular only from 2013-09.
- Validation 2021-2022; recent 2023-2024.

**Counts checked.** 327 weekly observations in 2014-09..2020. z >= 1: 58 weeks (2014 2, 2015 12,
2016 10, 2017 4, 2018 2, 2019 10, 2020 18). z <= -1: 49 weeks.

**Closest tested.**
- STIR-1: SR1-ZQ spread around settlement, tax dates and RRP gates.
- LIBOIS-1: ED-ZQ stress as a ZN signal.
- TAXDAY-1: the tax-date clock in ZT.
- ZQ-1: ZQ carry.
- RESDRAIN-1 is the first card to use reserve-drain quantities to forecast the EFFR path.
- CLOCKWF-1 holds no ZQ, and S3 strips the calendar part, so expected correlation is low.

**Gross against cost.**
- ZQ's tick is 0.25-0.5 bp, depending on the contract month (confirm in CME's specifications).
  Gross must beat roughly that much EFFR drift per trade.
- In 2018-2019 EFFR moved 1-5 bp within months. In 2014-2017 it barely moved inside the range.

**Honest prior: 0.04.**
- Against:
  - In abundant reserves (most of the development window) the mechanism is off.
  - Large TGA swings are scheduled and visible in Treasury's quarterly financing estimates.

---

### Card 5 · DLEV-1: growth of primary-dealer repo financing and the Treasury risk premium

**Prior: 0.03.**

**Mechanism.**
- Intermediary balance-sheet growth lowers the price of risk: expanding dealer repo is followed by
  lower excess returns on risky assets and on Treasuries. See:
  - Adrian, Moench and Shin (2010), "Macro risk premium and intermediary balance sheet
    quantities", *IMF Economic Review* 58(1).
  - Adrian, Etula and Muir (2014), *JF* 69(6).
- FR 2004 gives this weekly. The literature uses quarterly Flow of Funds data.
- Set aside in b17 for a literature check; never tested.

**Data and public time.**
- FR 2004, public Thursday 16:15 ET, the next week.
- `PDSOOS-UTSETTOT` (securities lent, Treasury excluding TIPS, total) from 2013-04.
- Before that: `PDFSOUSTOC` + `PDFSOUSTT`. Confirm that the definitions match.

**Exact rule (H1).**
1. **Growth.** g = 13-week log growth, computed within each series break. Growth across the break
   week is dropped.
2. **Signal.** z = g against the trailing 104 weeks of g.
3. **Position.** ZN position -clip(z, -1, 1) x USD 3k DV01, in four overlapping weekly tranches,
   each held 4 weeks, entered at Friday's 15:00 mark.

**Secondaries.**
- S1: securities borrowed (reverse repo) instead.
- S2: net (lent minus borrowed).
- S3: ZB.

**Counts checked.** 169 weeks (2010..2013-03) + 405 weeks (2013-04..2020): **about 455 development
weeks** and 104 validation weeks.

**Closest tested.**
- FRINV-1 (dealer position skew) and SWSP-1 (inventory-conditioned swap spread). Both used
  positions, not financing.
- The slow-macro family: ECON-1, SUP-1, POL-1.
- Expected correlation with CLOCKWF-1 is about 0.

**Gross against cost.** Cost is negligible against 4-week ZN moves (sd about 25 bp). The problem is
power, not cost: the IC needed (0.05 or more on overlapping weekly data) is about what slow macro
cards here have never reached.

**Honest prior: 0.03.** It is listed because it is the last untouched FR 2004 block with a
published mechanism. It is likely another slow-macro failure.

---

## 3. Recommended order

1. OPCOVER-1 alone first. It has the most events and a forced-flow mechanism. Its builders need
   only `fed_tsy_ops.csv` and the futures panel.
2. SPTONE-1 next. Commit the lexicon first, then two builds.
3. FAILS-1 and RESDRAIN-1 as one cheap batch.
4. DLEV-1 last or never.

For the book: if OPCOVER-1 or SPTONE-1 passes, its correlation with CLOCKWF-1's 2013-2024 stream
must be reported. Both are designed to be about 0.

---

## Dropped (one line each)

- **DLRPOS-1** (weekly change in dealers' net coupon positions, absorption reversal): FRINV-1
  failed, and the 9-day publication lag leaves little reversal to trade.
- **AMBSCOVER-1** standalone: no direct Treasury link. It is kept only as OPCOVER-1 S5.
- **TAILJUMP-1** (daily rise in ES left-tail variation, then ZN long): TAIL-1, EVRP-1, VIXREV-1,
  FTQ-1 and FPUT-1 failed, and a daily 30-day LJV is not built (only monthly).
- **EPUD-1** (daily EPU spike): only 55 declustered z > 2 days in 2010-2018. A newspaper index lags
  the news it counts, and POL-1 failed.
- **DVP minus GCF repo spread** (an OFR specialness proxy): data start 2018-05, so there is no
  development window.
- **SOFR, TGCR or BGCR percentile dispersion and volume** (`nyfed_rates`): from 2018-04 only. Before
  2016, EFFR's intraday range at the ZLB carries no information.
- **Treasury buyback offer-to-cover** as its own card: 2024-05 on only, inside OPS-1's unrun
  footprint. It is OPCOVER-1 S6 later.
- **TGA spike events** (+USD 50bn in 5 days): 4-8 a year, about 59 in 2010-2018, mostly on
  tax-date clocks (overlap with CLOCKWF). RESDRAIN-1 uses the continuous version.
- **DTS public-debt cash issues and redemptions, then bills**: BILLSR3-1, CMB-1, BILLREOP-1 and
  QTRBILL-1 were cost-bound, and the categories were reclassified in 2022.
- **SOMA share of the CTD float, then the roll or basis**: SQZ-1 and DLVSTAT-1.
- **SOMA lending in the CTD or the on-the-run**: SOMA-1 and SECLEND-1.
- **Foreign official custody**: CUST-1 was tested twice.
- **MSPD and STRIPS supply**: SUP-1 and STRIPNET-1.
- **Foreign 10-year lead-lag**: INTL-1; the daily closes have timestamps that do not match ZN's
  marks.
- **ZN option OI or IV regimes**: PCR-1, OPX-1, EXLIQ-1, VRPZN-1, VOL-1, GAMMA-2.
- **Cleveland Fed nowcast revisions**: NOWCPI-1, -2 and -3.
- **CFTC legacy non-reportables**: the positioning panels (TFF-1, TFFAM-1, TFFSTIR-1, COI-1,
  CTACRD-1) found nothing.
- **EDGAR supply and par swaps**: ISSLOCK-1 and SWSP-1.

## Sources

Repo:
- `AGENTS.md`
- `research/book/AGG-WF-1.md`
- `research/signals/L0/batch_2026-12-09_b42_breadth.md` .. `b45_clockcash.md`
- `batch_2026-12-07_b15_slow.md`, `b16_sleeves.md`, `b17_sleeves.md`
- `batch_2026-12-08_b35_qe.md`
- `research/ideas/bigger_edge_2026-12-09.md`
- `research/ideas/round42_2026-12-09/`
- `research/signals/SPK-1/README.md`
- `research/trials.csv`
- `data/macro/SOURCES.txt`

Data publishers:
- OFR Short-term Funding Monitor: https://www.financialresearch.gov/short-term-funding-monitor/
- NY Fed markets data: https://markets.newyorkfed.org/
- Primary dealer statistics: https://www.newyorkfed.org/markets/counterparties/primary-dealers-statistics (confirm)
- Fiscal Data DTS: https://fiscaldata.treasury.gov/datasets/daily-treasury-statement/
- FRED RRPONTSYD: https://fred.stlouisfed.org/series/RRPONTSYD
- Fed speeches feed: https://www.federalreserve.gov/json/ne-speeches.json
- EPU: https://www.policyuncertainty.com/

Literature (as cited above; "confirm" where volume, pages or numbering were not checked):
- D'Amico and King (2013) *JFE* 108(2)
- Song and Zhu (2018) *JFE* 128 (confirm)
- Neuhierl and Weber (2019) *JME* 108 (confirm)
- Gardner, Scotti and Vega (2022) *J. Econometrics* (confirm)
- Apel and Blix Grimaldi (2012) Riksbank WP 261 (confirm)
- Fleming and Garbade (2005) FRBNY *Current Issues* 11(9) (confirm)
- Duffie (1996) *JF* 51(2)
- Afonso et al. (2020) FRBNY SR 918 (confirm)
- Copeland, Duffie and Yang (2021) FRBNY SR 974 (confirm)
- Adrian, Moench and Shin (2010) *IMF Economic Review* 58(1)
- Adrian, Etula and Muir (2014) *JF* 69(6)
