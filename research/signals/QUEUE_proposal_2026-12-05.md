# Proposal: signals 30-34 (Claude scout, 2026-12-05 batch, written 2026-12-04)

A proposal for `QUEUE.md`. It has not been adopted. It was written without reading any return,
price, yield, volume, open-interest or signal-conditioned statistic. The data checks were limited
to these:
- directory listings under `data/` (root and year partitions of `data/norm/v1/<schema>/` and
  `data/features/v1/`, file names under `data/macro`, `data/supply`, `data/cftc`, `data/epu`);
- the request log `data/databento/manifest.jsonl` (datasets, schemas, symbols and date spans only);
- `configs/holdouts.toml` (window keys and prior-exposure comments), the header rows and event-type
  counts of `configs/events/*.csv`;
- the coverage table of `research/data_reports/zn_option_iv.md` (first definition date of each
  option family and two quoted expiry timestamps; no value was read).

Citations were checked on 2026-12-04, by reading the paper's text where possible. Anything not read
in the source is marked **unverified**. Numbers marked "own arithmetic" are rough sizing, not
results.

**Cost convention.** As in `QUEUE_proposal_2026-12-04.md` and `-04b.md`:
- about 0.05 bp of yield per order per USD 3k DV01 leg of Treasury futures (`desk-v1`, rounded
  public figure);
- about 0.1 bp per round trip per leg.

The desk table stays private. Verdicts are judged at USD 3k DV01 per order, with every leg at 3k.
`PROCESS.md` §3 makes `desk-v1` a floor for event-time trades (top-of-book depth falls to about a
quarter after a release). Where a card exits inside a release window, its arithmetic uses
**0.1-0.2 bp for that order** (own stress, not a desk figure). Overnight fills (card 32) are also
outside the hours the desk model was fitted on; that card states a stress too.

## What the choice follows

- **The target needs breadth from many observations.** The survivors are FOMC-1 H1 (long ZN around
  meetings), EOM-1 (long ZN/ZF, last 3 days), OFI-1b (intraday ZF flow fade) and AUC-1 (intraday
  auction pressure, watch). They combine to about USD 450-600 a day at a Sharpe near 1.1.
  2026-12-04 alone rejected TSM-1, HLW-1, ANN-1, FLY-1, INV-1, CYCLE-1, INTL-1 and XMOM-1, and
  every one of those was a weekly or monthly predictor. Monthly macro predictors have mostly failed
  after 2010 here; their development windows (about 100 months) cannot detect an annual Sharpe
  below about 0.5.
- **So this batch moves back to books A-C, on mechanisms with an institutional clock.** Four of the
  five cards trade minutes to hours; one trades overnight. Each has hundreds of events or
  sessions in development, so a modest edge is detectable:
  - a **10:00 release clock** no study has used: the pre-release drift (#30);
  - the **Treasury option expiry clock** and dealer delta hedging (#31, and #34 on all days);
  - the **official purchase-operation clock**: Fed outright purchases 2010-2022 and Treasury
    buybacks since 2024 (#32);
  - the **overnight inventory clock**: dealers unwinding end-of-day order imbalances at the
    European open (#33).
- **Not repeated.** None of the 36 IDs in `registry.toml` and `in_study.toml` (or SUP-1, COI-1,
  VVR-1, TAIL-1, POL-1, EVP-1 from the earlier proposals), and none of the earlier reserve rows
  without a new reason. The nearest family links are named in each card: PRE-1 vs GK-112/ATT-1/ANN-1
  (08:30, a different clock), OPX-1/GAM-1 vs SEAS-1 (close momentum) and VOL-1/EVP-1 (option
  prices, not hedging flows), OPS-1 vs AUC-1/INV-1/SUP-1 (supply, opposite side), ONI-1 vs SEAS-2 H2
  and OFI-1b (price reversal and intraday flow, different conditioning and clock).
- **Power.** For event and daily cards the smallest detectable mean net effect at NW t = 1.5 is
  stated per event, from the stated noise and count (own arithmetic). Two cards (PRE-1, OPS-1) can
  detect the effect their literature implies; three (OPX-1, ONI-1, GAM-1) rest on evidence from
  other markets and are borderline, so they are L1.

## Ranking

| rank | ID | one-line rule | category › subcategory | book | level | data / extract |
|---|---|---|---|---|---|---|
| 30 | **PRE-1** | Before each 10:00 ET ISM, Conference Board and NAR release, follow the sign of ZN's 09:30-09:58 drift from 09:58 to 10:05 | Macro events › Pre-release drift (10:00) | A | **L2** (gate includes a post-2014 half) | held: ZN/ES 1-second and 1-minute bars 2010-2026; new: a 10:00 release calendar 2010-2026 from free archives |
| 31 | **OPX-1** | On Treasury option expiry days, from 10:00 to the 15:00 settlement, hold ZN toward the strike with the largest open interest of the expiring series | Volatility and options › Expiry pinning | A/B | **L1** | held: OZN, ZN1-ZN5, WY1-WY5, VY1-VY5 `statistics` and `definition` (2010-2026), ZN bars; new extract `opx1` (open interest by strike per expiry) |
| 32 | **OPS-1** | On each Fed purchase (or sale) operation day, hold the futures matched to the purchased sector against an unpurchased neighbour, DV01-neutral, from the prior 15:00 mark to the operation close | Supply and flows › Official purchase operations | B/C | **L1** | new free downloads: NY Fed Treasury operation results (2010-07 on), Fiscal Data buyback operations (2024-05 on); futures bars held |
| 33 | **ONI-1** | After an extreme end-of-day signed order imbalance in Treasury futures, take the opposite ZN position from 18:30 to 03:00 ET (through the European open) | Order flow › Overnight inventory reversal | C | **L1** | held: tick-rule flow `data/features/v1/tickflow_1m` (ZT-UB, 2010-2026), ZN 1-minute bars |
| 34 | **GAM-1** | When near-the-money option open-interest gamma on ZN is high, fade large 60-minute ZN moves for the next 60 minutes | Volatility and options › Dealer gamma regime | A | **L1** | the `opx1` open-interest panel (shared build), ZN bars |

**Why this order.** Each card was weighed on: evidence for Treasury futures, power, distinctness
from the survivors and the studies in flight, and time to first result.

- **PRE-1 is first.** It is the only card with peer-reviewed evidence measured in **10-year Treasury
  note futures** at this horizon (Kurov, Sancetta, Strasser and Wolfe, JFQA 2019; ECB WP 1901 text
  read). Five of the paper's seven strong-drift releases are 10:00 releases, a clock no study here
  has touched, so the whole 2010-2026 history of that footprint is unspent. About 500
  development events give the power to detect a mean of about 0.08 bp. The main risk is decay
  after the paper's 2008-2014 sample; the gate tests the post-2014 half directly.
- **OPX-1 is second.** A structural flow (dealers delta-hedging expiring options) with
  peer-reviewed pinning evidence in **S&P 500 futures options** (Golez and Jackwerth, JFE 2012) and
  stocks (Ni, Pearson and Poteshman, JFE 2005), and practitioner pin-risk notes for ZN. No study of
  Treasury futures pinning was found, so it is a transfer. Its holdout is unusually rich: daily
  Treasury weeklies since 2023-2025 give about 670 expiries in 2023-2026.
- **OPS-1 is third.** Peer-reviewed, Treasury-specific evidence (D'Amico and King, JFE 2013: about
  3.5 bp same-day decline in the purchased sector) and a 2026 NY Fed paper on 2020-2022 purchases.
  The design follows what that literature says the effect is: **relative** within the curve, not a
  level shift. Two weaknesses: QE ended in 2022, so the holdout uses Treasury buybacks (a smaller,
  different buyer); and futures see the purchased sector only through their cheapest-to-deliver.
- **ONI-1 is fourth.** Strong mechanism and peer-reviewed evidence (Boyarchenko, Larsen and
  Whelan, RFS 2023), but for **equity** futures, and a 2026 NY Fed blog post reports that the
  equity drift was flat in 2021-2025. It is cheap: every input is held.
- **GAM-1 is fifth.** It reuses OPX-1's panel and runs every day (high power), but it rests on an
  assumption no Treasury paper confirms: that dealers are net long gamma in ZN options. It is
  best read together with OPX-1 (pinning implies the same sign).

**Start order.** It differs from the rank:
1. **ONI-1 today**: the flow features, bars and roll table are held; the extract is a daily table.
2. **PRE-1 next**: a release calendar must be built first (about a day of Codex work from public
   archives), then the extract reuses the 1-second bars.
3. **OPX-1 and GAM-1 together**: one Codex build of open interest by strike and expiry from the
   held option `statistics`; check the Tuesday and Thursday families (definitions held, statistics
   roots not listed).
4. **OPS-1 last**: two free downloads (NY Fed operations, Fiscal Data buybacks) and a sector-to-
   future mapping table.

---

## Candidate cards (`PROCESS.md` section 1; written 2026-12-04, before any data was read)

Power is the smallest mean net effect that reaches NW t = 1.5 in development at the noise stated.
"Literature" is what the cited paper implies for our trade. All noise figures are own estimates of
typical 2010-2018 ZN yield volatility, not measurements.

**30 PRE-1, the pre-release drift before 10:00 ET releases (ZN, minutes).**
- Question:
  - **Hypothesis.** Before the 10:00 ET ISM Manufacturing, ISM Services (Non-Manufacturing),
    Conference Board Consumer Confidence, NAR Existing Home Sales and NAR Pending Home Sales
    releases, does the sign of ZN's drift over the last half hour predict the move from two minutes
    before to five minutes after the release, after the desk's cost, after 2010?
  - **Benchmarks.** (a) Zero. (b) The same rule at 10:00 on non-release days (same weekday mix),
    which separates informed drift from a time-of-day pattern. (c) The same rule on a 08:30 BLW
    release subset is **not** run (that family's holdout stays unspent).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b), or the post-paper
    half of development (2014-04..2018-12) has mean net ≤ 0.
  - **Decision.** A first 10:00-clock sleeve with about 60 independent trades a year and no fixed
    direction. A fail closes the "informed pre-release flow" family in Treasury futures.
- Sample:
  - Five releases a month, about 60 a year; development 2010-06..2018-12 has about 500 events after
    removing coincident days and FOMC days (own count; exact at extract).
  - Noise: the ZN yield change from 09:58 to 10:05 on a release day, sd about 1.2 bp (own estimate).
  - Minimum detectable mean: 1.5 × 1.2 / √500 ≈ **0.08 bp a trade**, an annual Sharpe of about 0.5
    at 60 trades.
  - Literature (own arithmetic): in 2008-2014 the drift is about half of the total adjustment for
    these releases. If the drift is 45% of the move and the rest follows, the correlation between
    the pre-window and the post-window move is about 0.4, a gross edge near 0.35 bp a trade. Even a
    third of that is detectable. Power is adequate; this is why the card is L2.
- Portfolio fit:
  - Minutes-long, direction set by the drift, so expected |ρ| < 0.05 with FOMC-1, EOM-1, OFI-1b and
    AUC-1. ISM Manufacturing falls on the first business day (outside EOM-1's last three days);
    Conference Board and Pending Home Sales can fall inside them, where EOM-1 is long; the sign is
    independent, so overlap adds variance, not direction.
  - Different clock from GK-112, ATT-1 and ANN-1 (08:30 BLW releases); different question from
    GK-112C (riding the first minute after the print, "dead at realistic fills" in DESK-1): here
    the position is opened **before** the release, at normal liquidity.
  - Common stress: none systematic; tail risk is a single large surprise against the drift.
- Level: **L2** on the fast track (Claude and Codex first; Grok and Antigravity from
  `pending_studies.toml`; the holdout runs after four studies). The extra gate on 2014-04..2018-12
  is part of development, decided before any data are read.
- **H1 rule:**
  - **Events.** Each scheduled 10:00 ET release of the five series above, 2010-06..2026-11. A day
    with more than one of them counts once. Days with an FOMC statement, and days where a 08:30
    BLW release (`configs/events/us_bls_0830_2009_2026.csv`) moved the market are **kept** (the
    paper's drift window starts at 09:30, after 08:30 trading has settled); days with a 09:45 or
    10:00 release outside the five (for example JOLTS, new home sales) are kept and flagged.
  - **Drift.** r_pre = 10⁴ × (P(09:58:00) − P(09:30:00)) / P(09:30:00) on the ZN front contract,
    from the last trade in each second (`ohlcv-1s`; roll per `PROCESS.md` §2b).
  - **Scale.** σ̃ = median |r_pre| over the previous 24 events (strictly earlier dates); z = r_pre/σ̃,
    clipped to [−2, 2]. The first 24 events are burn-in.
  - **Position.** w = clip(z/2, −1, 1) × USD 3k DV01 in ZN, opened at the first trade at or after
    09:58:00 and closed at the last trade at or before 10:05:00.
  - **Units.** P&L in yield bp (price bps / fixed duration, as CRV-1) × DV01, net.
  - **Cost.** `desk-v1` at entry; the exit order at the `desk-v1` value × 4 (event-time floor,
    `PROCESS.md` §3); stress `tick-v1`.
- Secondary (development only; every variant counted; Holm):
  1. Exit at 10:30 instead of 10:05 (reaction matured, exit cost back near normal).
  2. ES drift as the signal for ZN (s = −sign(r_pre,ES)): the paper finds the drift in both
     markets.
  3. Drift window 09:45-09:58 (shorter).
  4. ISM Manufacturing and ISM Services only (the two strongest in the paper's familywise test).
  5. ZF instead of ZN.
  6. Trade only when |z| ≥ 1.
- **Data:**
  - ZN, ZF, ES 1-second and 1-minute bars (`data/norm/v1/ohlcv-1s/root=ZN` 2010-2026;
    `ohlcv-1m/root={ZN,ZF,ES}` 2010-2026), rolls (`data/ref/v1/rolls_volume.parquet`).
  - New: a 10:00 release calendar 2010-2026 (`configs/events/us_1000_releases.csv`), built from
    free archives and fixed before any price is joined: ISM release calendars (Manufacturing on the
    first business day, Services on the third, with the exceptions ISM publishes); Conference Board
    (last Tuesday of the month, exceptions from its release archive); NAR Existing and Pending Home
    Sales from NAR's news archive, cross-checked against ALFRED vintage dates where the series is
    on FRED (**unverified** coverage). `us_events_2025_2026.csv` holds only JOLTS among 10:00
    releases, for 2025-2026.
  - New extract `pre1`: 09:25-10:35 ET 1-second bars of ZN, ZF and ES on release days and on a
    matched set of non-release days (benchmark b), with bars after 2022-12-31 removed.
- **Windows:**
  - Development 2010-06-07..2018-12-31 (2010-06..2014-03 is inside the paper's sample;
    2014-04..2018-12 is not), validation 2019-01-01..2022-12-31, holdout 2023-01-01..2026-11-20, by
    event date.
  - Family `macro_events.release_1000_predrift`; footprint ZN/ZF/ES 09:30-10:30 on 10:00 release
    days.
  - Prior exposure: SEAS-2 read every clock hour of every session to 2022 for an unconditional
    hour-of-day question (its holdout run, SEAS-2c, read only UB 18:00-00:00); the SEAS-1 holdout
    read 11:00-11:30 and 14:30-15:00 of 2023-2026; OFI-1's holdout read intraday ZF flow
    2023-01..2025-07; AUC-1 extracts read 09:45-16:30 on auction days. **No statistic conditioned
    on a 10:00 release was ever computed.** The 08:30 holdout 2024-01..2025-07 is not touched.
- **Evidence:**
  - Kurov, Sancetta, Strasser and Wolfe, "Price Drift Before U.S. Macroeconomic News: Private
    Information about Public Announcements?", *JFQA* 54(1), 2019, 449-479 (record verified:
    https://econpapers.repec.org/RePEc:cup:jfinqa:v:54:y:2019:i:01:p:449-479_00). Working-paper
    version read in full text: ECB Working Paper 1901, May 2016,
    https://ecb.europa.eu/pub/pdf/scpwps/ecbwp1901.lv.pdf (the file fetched; the ECB serves the
    English text under this name). From that text:
    - E-mini S&P 500 and **10-year Treasury note futures**, second by second, 2008-01..2014-03;
      30 announcements, 21 market-moving.
    - "Seven out of 21 market-moving announcements show evidence of substantial informed trading";
      prices start to move "about 30 minutes before the release time"; the drift is about half of
      the total adjustment (49% and 39% in the two markets).
    - "Five out of our seven drift announcements (CB Consumer Confidence Index, Existing Home
      Sales, ISM Manufacturing Index, ISM Non-Manufacturing Index and Pending Home Sales) are
      released at 10 a.m."
    - Under a familywise correction, ISM Manufacturing, ISM Non-Manufacturing and Pending Home
      Sales stay significant at 1%, Existing Home Sales at 5%.
    - Order imbalances (tick-rule signed volume) build up over the same 30 minutes.
  - The published abstract says "approximately 40%" of the adjustment (econpapers record; the
    published tables were **not read**).
  - The project's own literature map ranks this signal first for 5-30 minute futures
    (`research/lit/academic_evidence_map.md`, rank 1).
- **Edge vs cost (own arithmetic):**
  - Gross: correlation 0.4 × post-window sd 0.8 bp × average |w| about 0.7 ≈ 0.25-0.35 bp a trade
    if the 2008-2014 effect were intact; 0.1 bp at a third of it.
  - Cost: 0.05 bp entry + 0.05-0.2 bp exit (event floor) ≈ 0.1-0.25 bp a round trip. Edge/cost is
    about 1.5-3.5x at full effect: thin. Secondary 1 (exit at 10:30) cuts the exit cost to about
    0.05 bp at the price of more noise.
  - Money: at a net 0.15 bp a trade, USD 450 a trade × 60 a year ≈ USD 27k a year (about USD 110 a
    day) at USD 3k DV01, an annual Sharpe near 1.0 (0.15/1.2 × √60). It scales with size only as
    far as the 10:00 book is deep.
- **Risks:**
  - The drift may have been leakage that ended once the release procedures were publicised
    (2013-2016 press and the paper itself). The post-2014 gate tests exactly this.
  - Release-date errors in a hand-built calendar (a wrong date injects noise, not bias; the
    calendar is frozen before prices are joined).
  - Exit liquidity at 10:05 on a large surprise.
  - Development 2010-2014 is in the paper's sample.

**31 OPX-1, pinning of ZN to large open-interest strikes on option expiry days (ZN, hours).**
- Question:
  - **Hypothesis.** When ZN options expire, dealers who are long gamma at a strike with large open
    interest sell rallies and buy dips around it, pulling the futures toward that strike by the
    15:00 ET settlement (14:00 CT), against which expiring options are exercised. Does holding ZN
    toward the largest open-interest strike from 10:00 to the settlement earn money after costs?
  - **Benchmarks.** (a) Zero. (b) The same rule toward the nearest strike with **small** open
    interest (bottom third of the series), which separates hedging flow from round-number
    attraction. (c) The same rule on non-expiry days toward the same strike (where no option
    expires that day).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first option-flow sleeve on about 50-100 days a year (250 from 2025 on), with a
    direction set by the strike, not by rates. A fail also answers whether Treasury option open
    interest matters for intraday ZN (GAM-1 and OFI-1b conditioners).
- Sample:
  - Expiries: Friday weeklies from 2011-01 and monthly/quarterly OZN (about 50 Fridays a year);
    Wednesday weeklies from 2017-05; Monday from 2023-10; Tuesday and Thursday from 2025-06
    (`zn_option_iv.md` coverage table). Development 2011-01..2018-12: about 460 expiry days; about
    60% are expected inside the distance band below, about 280 trades (own estimate).
  - Noise: ZN 10:00-15:00 yield change, sd about 2.5 bp.
  - Minimum detectable mean: 1.5 × 2.5 / √280 ≈ **0.22 bp a trade**.
  - Literature (own arithmetic, transferred from S&P 500 futures): a pull of 10-20% of a typical
    0.15-point distance is about 0.2-0.45 bp of yield. Borderline: **L1**.
  - Holdout 2023-01..2026-11: about 670 expiry days (Monday to Friday families), the best-powered
    window of the three.
- Portfolio fit:
  - Direction set by strike location, unrelated to rates: expected |ρ| < 0.1 with FOMC-1 and AUC-1.
  - Monthly OZN expiries often fall inside EOM-1's last three days; measure ρ on those days.
  - OFI-1b fades extreme intraday flow in ZF; on expiry days both are mean-reverting: expected
    ρ 0.1-0.2 on expiry days only.
  - Shares its data and its sign assumption with GAM-1 (#34).
  - Common stress: event Fridays (payrolls with a Friday expiry): a large release overwhelms the
    pin. Those days are excluded from H1 (secondary 3 keeps them).
- Level: **L1** (Claude and Codex; holdout declared, not run). Raise to L2 if development passes
  and validation does not veto: the holdout's 670 events would then be decisive.
- **H1 rule:**
  - **Expiry set.** Every ZN option series (OZN serial/quarterly, ZN1-ZN5 Friday, WY Wednesday, VY
    Monday, GY/HY Tuesday/Thursday when present) on its last trading day, from the definitions'
    expiration fields. Days with a BLS 08:30 release or an FOMC statement are excluded. If two
    series expire on the same day, their open interest is pooled.
  - **Pin strike.** K* = the strike with the largest call-plus-put open interest of the expiring
    series, from the open-interest statistic for the previous session (published before 10:00 on
    expiry day; `available_at` checked), among strikes within ±1.0 point of the 09:59 futures
    price.
  - **Distance.** d = F(10:00) − K*, in points of the underlying futures. Trade only if
    1/32 ≤ |d| ≤ 3/8 point.
  - **Position.** −sign(d) × USD 3k DV01 of the futures underlying the series (the dated ZN
    contract named in the definition, which may not be the front), opened at the first trade at
    or after 10:00:00, closed at the close of the 14:59 New York bar (`PROCESS.md` §2b C1).
  - **Units.** P&L in yield bp × DV01, net. Cost `desk-v1`; stress `tick-v1`.
- Secondary (development only; every variant counted; Holm):
  1. Entry 12:00 instead of 10:00 (pinning concentrates late).
  2. Size by the expiring open interest within ±0.5 point relative to ZN's trailing 20-day volume
     (more open interest, more hedging).
  3. Event days included.
  4. Monthly/quarterly OZN expiries only (largest open interest).
  5. ZF on ZF option expiries (OZF, FY weeklies; definitions held).
  6. The strike of largest open-interest **change** over the last 5 sessions instead of the level.
- **Data:**
  - Option `statistics` (open interest, settlement) and `definition` for roots OZN, ZN1-ZN5,
    WY1-WY5, VY1-VY5 (`data/norm/v1/statistics/`, 2010-2026; root names only checked). Tuesday and
    Thursday (GY, HY) appear in definitions but not in the `statistics` root list: Codex checks
    coverage first; if missing, those families are dropped, not downloaded mid-study.
  - ZN 1-minute bars; ZF and OZF for secondary 5.
  - New extract `opx1`: per expiry day, strikes within ±1.5 points, open interest by side as of
    the previous session, the publication time, the underlying contract, and ZN bars
    09:55-15:05. Rows after 2022-12-31 removed. The same open-interest panel (all days) serves
    GAM-1.
  - **Expiry time to reconcile at extract.** A CME page quoted in a search result says expiring
    options "are marked against the underlying futures settlement price at 2:00 p.m. CT" (CME
    article on interest-rate option expirations; page not opened, the site timed out). The option
    data report quotes definition expirations of 19:00 UTC for a Wednesday weekly and 21:00 UTC for
    a Friday weekly. The extract records the definition field and the rule; H1 exits at the 15:00
    ET mark in both cases.
- **Windows:**
  - Development 2011-01-01..2018-12-31 (no weekly before 2011-01), validation
    2019-01-01..2022-12-31, holdout 2023-01-01..2026-11-20, by expiry date.
  - Family `options.expiry_pinning`; footprint ZN 10:00-15:00 on option expiry days and option open
    interest.
  - Prior exposure: VOL-1 read month-end option rows to 2022 (implied skew, not open interest);
    EVP-1 (proposed) would read weekly option settlements on event eves; SEAS-1's holdout read
    14:30-15:00 ZN prices of 2023-2026, which include expiry afternoons, for close momentum. No
    open-interest or strike-distance statistic was ever computed.
- **Evidence:**
  - Golez and Jackwerth, "Pinning in the S&P 500 futures", *JFE* 106(3), 2012, 566-585 (abstract
    and record read: https://ideas.repec.org/a/eee/jfinec/v106y2012i3p566-585.html). S&P 500
    futures are pulled toward at-the-money strikes on serial option expiration days, 1992-2009;
    the shift is worth "at least $115 million" of notional per expiration day; attributed to
    market makers' delta hedging and early exercise. Options on Treasury futures are also
    American-style.
  - Ni, Pearson and Poteshman, "Stock price clustering on option expiration dates", *JFE* 78(1),
    2005, 49-87 (abstract read: https://ideas.repec.org/a/eee/jfinec/v78y2005i1p49-87.html):
    closing prices of optioned stocks cluster at strikes on expiration dates.
  - Ni, Pearson, Poteshman and White, "Does Option Trading Have a Pervasive Impact on Underlying
    Stock Prices?", *RFS* 34(4), 2021, 1952-1986 (abstract read:
    https://ideas.repec.org/a/oup/rfinst/v34y2021i4p1952-1986..html): market-maker hedge
    rebalancing moves underlying prices, also outside expiration weeks.
  - Practitioner, not research: MNI notes on "10Y pin-risk" at named ZN strikes before quarterly
    expiries (search snippets, **unverified**):
    https://mnimarkets.com/articles/march25-options-expiration-details-10y-pin-risk-1740143882436 .
  - No study of pinning in Treasury futures was found.
- **Edge vs cost (own arithmetic):**
  - Gross 0.2-0.45 bp a trade (above); cost 0.1 bp a round trip: 2-4.5x.
  - Money: at a net 0.2 bp, USD 600 a trade × about 30 trades a year in 2011-2016 ≈ USD 18k a year;
    with Monday-Friday expiries (2025 on) about 150 trades a year ≈ USD 90k a year (about USD 350 a
    day) at USD 3k DV01.
- **Risks:**
  - The sign: if dealers are **short** gamma at large strikes (customers long options), prices are
    pushed away (Avellaneda-Lipkin's anti-pinning). H1 is one-sided; benchmark (b) and the sign of
    the result will tell.
  - Open interest is published once a day; intraday option trading on expiry day is unseen.
  - Weekly strike spacing changed (0.5 then 0.25 points), so the distance band covers different
    numbers of strikes over time.
  - Settlement-window crowding at 14:59-15:00.

**32 OPS-1, official purchase operations and the purchased sector (DV01-neutral futures pair).**
- Question:
  - **Hypothesis.** On days when the Fed buys (or, in 2011-2012, sells) Treasuries in a scheduled
    operation in one maturity sector, does that sector richen against an unpurchased neighbour
    from the previous afternoon to the operation close, as the local-supply literature finds, and
    is the move large enough for a DV01-neutral futures pair after costs?
  - **Benchmarks.** (a) Zero. (b) The same pair on matched non-operation days of the same
    programmes (same weekday, same sector pair), which removes a programme-wide curve drift.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A supply sleeve on the **demand** side (the opposite of AUC-1 and INV-1), ready
    for Treasury buybacks (about 50 operations a year since 2024-05) and for any future
    market-functioning purchases, whose flow effects were the largest (2020).
- Sample:
  - Development 2010-08..2018-12: QE2 (2010-11..2011-06), Treasury reinvestment purchases
    (2010-08 on), the Maturity Extension Program (2011-10..2012-12, purchases and sales) and QE3
    Treasury purchases (2013-01..2014-10). About 600-900 operations on about 500-700 days (own
    estimate from programme sizes; counted at extract). No operations 2014-11..2019-07.
  - Validation 2019..2022: reinvestment purchases from 2019-08, and the 2020-03..2022-03
    programme (several operations a day at its start).
  - Noise: a DV01-neutral two-future sector pair over about 20 hours, sd about 2 bp (own
    estimate).
  - Minimum detectable mean: 1.5 × 2 / √600 ≈ **0.12 bp a day**.
  - Literature: 3.5 bp same-day decline in the purchased sector's yields (2009 programme,
    security-level). Futures see the sector through one deliverable bond, and 2010-2014 operations
    were smaller relative to the market, so a tenth of it (0.35 bp) is a reasonable floor to test
    for: detectable. Kept at **L1** because the holdout buyer differs (see Windows).
- Portfolio fit:
  - DV01-neutral, sign set by purchase or sale: expected |ρ| < 0.1 with FOMC-1, EOM-1, OFI-1b.
  - Same supply family as AUC-1 (auction supply, intraday) and INV-1 (post-settlement inventory),
    on the opposite side and on different days; and as SUP-1 (stock of supply, monthly). Measure
    ρ with SUP-1's monthly position (both move with QE).
  - Common stress: March 2020, when purchases were largest and dislocations most violent.
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Operations.** Every outright Treasury coupon purchase or sale operation of the Desk
    (nominal only; TIPS and bills excluded), with date, scheduled window, maturity range and
    amount accepted, from the NY Fed's operation results. The schedule (date, window, sector) was
    published in advance, so the trade may be entered the session before.
  - **Sector to future.** Each operation's maturity range maps to the futures whose
    shortest-deliverable remaining maturity on that date lies inside it (ZT, ZF, ZN, TN from 2016,
    ZB, UB; Z3N and TWE excluded for liquidity). Operations that map to no future are skipped.
  - **Hedge leg.** The nearest future on the curve whose shortest-deliverable maturity lies outside
    every sector bought or sold that day; DV01-neutral (fixed durations as CRV-1). If none exists,
    the day is skipped.
  - **Position.** One unit = USD 3k DV01 long the purchased-sector future and USD 3k DV01 short the
    hedge (signs reversed for a sale), opened at the 15:00 mark of the session before the
    operation, closed at the close of the minute in which the operation window ends. Several
    operations on one day: one pair per mapped future, each at one unit.
  - **Units.** P&L in yield bp per leg × DV01, net of both legs' costs (`desk-v1`; stress
    `tick-v1`).
- Secondary (development only; every variant counted; Holm):
  1. Outright purchased-sector future (no hedge leg): the level effect, which SR 1183 finds small
     in QE periods.
  2. Entry at 08:45 ET on the day (no overnight).
  3. Post-operation leg only: the pair reversed from the operation close to 15:00 (does the price
     give back once the buyer is gone?).
  4. Size by amount accepted relative to the sector's outstanding (10-year equivalents).
  5. Agency MBS purchase operations (2010-2014 reinvestment and QE3; 2020-2022) mapped to ZN
     against ZF: MBS duration taken out of the market.
  6. Purchases only (MEP sales dropped).
- **Data:**
  - NY Fed historical Treasury operation results (transaction detail downloadable from
    2010-07-22): https://www.newyorkfed.org/markets/OMO_transaction_data (page found by search,
    not opened); Markets Data API for the same records (endpoint to confirm).
  - Treasury buyback operations, Fiscal Data "Treasury Securities Buybacks" (operations table,
    from 2000; program restarted 2024-05):
    https://fiscaldata.treasury.gov/datasets/treasury-securities-buybacks/ ; TreasuryDirect
    buyback query (CSV): https://treasurydirect.gov/auctions/announcements-data-results/buy-backs/buybacks-query
    (both found by search, not opened).
  - Futures bars held; CME contract specifications for deliverable maturity ranges; the futures
    `definition` schema (held) for listing dates.
  - New extract `ops1`: one row per operation (and per buyback), mapped legs, entry/exit marks;
    bars after 2022-12-31 removed except for the buyback holdout rows, which are removed too.
- **Windows:**
  - Development 2010-08-01..2018-12-31, validation 2019-01-01..2022-12-31.
  - Holdout **2024-05-01..2026-11-20, Treasury buyback operations** (liquidity-support and
    cash-management), same rule with the buyback's sector bucket and window. Declared now, before
    any buyback-day price is read. 2023-01..2024-04 has no coupon operations (QT) and is a gap.
  - Family `supply.official_purchase_operations`; footprint: sector-matched futures from the 15:00
    mark before an operation to its close.
  - Prior exposure: AUC-1b's holdout read UB on auction days 2024-08..2026-11 (some buybacks fall
    on auction days: report them separately); SEAS-1's holdout read 14:30-15:00 marks, which
    include H1's entry marks; INV-1 read post-settlement ZN marks to 2022. No operation- or
    buyback-conditioned statistic was ever computed.
- **Evidence:**
  - D'Amico and King, "Flow and stock effects of large-scale treasury purchases: Evidence on the
    importance of local supply", *JFE* 108(2), 2013, 425-448 (record and abstract verified:
    https://econpapers.repec.org/RePEc:eee:jfinec:v:108:y:2013:i:2:p:425-448 ; FEDS 2010-52 summary:
    https://www.federalreserve.gov/pubs/feds/2010/201052/201052abs.html). 2009 programme: "except
    at very long maturities, purchase operations caused an average decline in yields in the
    sector purchased of 3.5 basis points on the days when those operations occurred"; a stock
    effect of about 30 bp; yields respond most to purchases in their own sector (local supply).
    The regression design (level or relative to other sectors) was **not read**.
  - D'Amico, Gillet, Schulhofer-Wohl and Seida, "Open-Ended Treasury Purchases: From Market
    Functioning to Financial Easing", NY Fed Staff Report 1183, February 2026 (text read:
    https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1183.pdf). Operation-level
    flow effects 2020-03..2022-03: "flow effects mostly affect relative price deviations within a
    sector, smoothing bumps in the yield curve without necessarily shifting it down"; "much
    stronger in the MF [market-functioning] period than in the QE period"; "quite large in the 2-
    to 7-year sector". This is why H1 is a relative (pair) trade.
  - Han, Longstaff and Merrill, "The U.S. Treasury Buyback Auctions: The Cost of Retiring Illiquid
    Bonds", *JF* 62(6), 2007, 2673-2693 (record read:
    https://ideas.repec.org/a/bla/jfinan/v62y2007i6p2673-2693.html): the 2000-2002 buybacks
    retired USD 67.5 billion of off-the-run debt at a small market-impact cost.
  - Zhou, "Testing the Liquidity Support Effects of the U.S. Treasury Buyback Program", IMF WP
    2025/088 (search summary, **unverified**: https://www.imf.org/en/Publications/WP/Issues/2025/05/09/Testing-the-Liquidity-Support-Effects-of-the-U-S-566801):
    buybacks raise prices of listed and purchased securities; off-the-run spreads fall about
    1.9 bp after listing.
  - NY Fed TMPG slides on the buyback program (search snippet, **unverified**): 85 operations from
    2024-05 to 2025-09: https://www.newyorkfed.org/medialibrary/microsites/tmpg/files/ODM_Treasury_Buyback_1025.pdf .
- **Edge vs cost (own arithmetic):**
  - A full pair round trip costs 0.2 bp (two legs, two orders each).
  - At 0.35-0.5 bp of relative move: 1.75-2.5x, thin; at 1 bp (a third of the 2009 estimate): 5x.
  - Money: at a net 0.3 bp, USD 900 an operation day × about 120 days a year in QE years ≈ USD
    110k a year (about USD 430 a day); in buyback years about 50 days, about USD 180 a day; zero
    when no official buyer is active.
- **Risks:**
  - Futures track one deliverable bond; a purchase concentrated in on-the-runs may not touch it.
  - The hedge-leg choice is a design freedom: it is fixed above, before data.
  - Holdout buyer (Treasury buybacks of off-the-runs, USD 0.5-4 billion) is smaller than the Fed;
    a holdout fail may mean size, not mechanism.
  - Operation windows and schedules changed format several times; the extract records the
    published window, not a guessed one.
  - Few operations in 2014-11..2019-07: development effectively ends in 2014.

**33 ONI-1, end-of-day order imbalance and the overnight reversal (ZN, overnight).**
- Question:
  - **Hypothesis.** Dealers who absorb a large end-of-day order imbalance in Treasury futures carry
    the inventory overnight and unload it when liquidity returns at the Asian and European opens,
    at a price concession. After an extreme sell (buy) imbalance in the US afternoon, does ZN rise
    (fall) from the evening reopen to 03:00 ET, after costs?
  - **Benchmarks.** (a) Zero. (b) The same rule on the afternoon **price** move instead of signed
    flow (the SEAS-2 H2-style price reversal, already rejected in its own direction), which tests
    that flow adds information beyond price. (c) Always long overnight (the unconditional drift).
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first overnight sleeve, active about one session in five, sign-changing, on a
    clock no survivor uses.
- Sample:
  - About 2,100 development sessions; H1 trades only when |z| ≥ 1.28 (about 20%), so about 420
    trades.
  - Noise: ZN 18:30-03:00 ET yield change, sd about 2.3 bp (overnight is about a quarter of daily
    variance; own estimate).
  - Minimum detectable mean: 1.5 × 2.3 / √420 ≈ **0.17 bp a trade**.
  - Literature (own arithmetic by analogy): BLW's unconditional E-mini drift is 1.48 bp of return a
    day (3.7% a year) against a daily sd near 100 bp; the same risk-adjusted drift in ZN would be
    about 0.05 bp of yield, and on the 20% most imbalanced days perhaps three times that,
    0.15 bp. Borderline and transferred: **L1**.
- Portfolio fit:
  - Sign-changing and overnight: expected |ρ| < 0.1 with FOMC-1, EOM-1 (both hold through nights,
    but their direction is fixed); AUC-1 intraday, none.
  - OFI-1b also fades extreme flow (intraday, ZF, 10 minutes): extreme afternoons may trigger both.
    Expected daily ρ 0.1-0.2; measure.
  - Distinct from SEAS-2 H2 (fade the **overnight** move during the US day, rejected): different
    conditioning (signed flow), different direction in time (day into night), different
    mechanism (dealer inventory).
  - Common stress: risk-off evenings when the selling continues in Asia (2020-03, 2022).
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Imbalance.** RSV_t = Σ signed volume / Σ volume over 13:00-16:00 ET of session t, summed
    over ZT, ZF, ZN, ZB, UB in DV01 units, from the held tick-rule flow (`tickflow_1m`). OFI-1's
    construction, no new choice.
  - **Scale.** z_t = RSV_t / expanding sd of RSV (minimum 250 sessions).
  - **Position.** If |z_t| ≥ 1.28: −sign(z_t) × USD 3k DV01 in ZN, opened at the first trade at or
    after 18:30 ET (the evening session that starts after the 17:00-18:00 break, so no return
    spans the break; `AGENTS.md` rule 2), closed at the close of the 02:59 ET bar. Fridays: the
    Sunday evening reopen.
  - **Units.** P&L in yield bp × DV01, net. Decision cost `desk-v1`; **stress `tick-v1`** (overnight
    books are thinner than the desk model's fitting hours).
- Secondary (development only; every variant counted; Holm):
  1. Long-only after sell imbalance (BLW's asymmetry: selloffs reverse, rallies much less).
  2. 02:00-03:00 ET only (the European-open hour where BLW's drift sits).
  3. Exit at 08:00 ET.
  4. ZN-only imbalance instead of the strip.
  5. Imbalance window 14:00-15:00 (into the settlement).
  6. Continuous size clip(−z/2, −1, 1) on every session.
- **Data:**
  - `data/features/v1/tickflow_1m/root={ZT,ZF,ZN,ZB,UB}` (year partitions 2010-2026; OFI-1's
    tick-rule flow), ZN 1-minute bars, rolls. The OFI-1 extract (`data/studies/ofi1`) holds flow and
    bars to 2022 and can be reused if it covers the evening session; otherwise a new extract
    `oni1` (13:00-16:00 flow and 18:00-08:00 bars), rows after 2022-12-31 removed.
  - Nothing to buy.
- **Windows:**
  - Development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-11-20, by session.
  - Family `order_flow.overnight_inventory_reversal`; footprint ZN 18:30-03:00 ET and strip flow
    13:00-16:00 ET.
  - Prior exposure: OFI-1's holdout (2023-01..2025-07) read strip flow and ZF 10-minute returns in US
    hours (a different target); SEAS-2c's holdout read **UB 18:00-00:00** returns of 2023-2026
    (unconditional, a different contract and question); SEAS-1's holdout read 14:30-15:00. No
    overnight ZN return conditioned on flow was ever computed.
- **Evidence:**
  - Boyarchenko, Larsen and Whelan, "The Overnight Drift", *RFS* 36(9), 2023, 3502-3547 (record
    verified: https://econpapers.repec.org/RePEc:oup:rfinst:v:36:y:2023:i:9:p:3502-3547. ; NY Fed
    Staff Report 917 text read: https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf).
    US equity index futures earn large positive returns around the European open (02:00-03:00 ET),
    "averaging 3.7% on an annualized basis (1.48 basis points per day)"; "a strong relationship
    with order imbalances at the close of the preceding U.S. trading day"; "market selloffs
    generate robust positive overnight reversals, while reversals following market rallies are
    much more modest". **Equity only**: the text mentions Treasuries only for comparison of
    risk aversion.
  - Liberty Street Economics, "The Disappearing Overnight Drift" (2026-07; search summary,
    **unverified**): https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/ .
    Equity returns at the European open were flat in 2021-2025.
  - Mechanism: Grossman and Miller (1988) inventory risk, cited by BLW (not re-read here).
- **Edge vs cost (own arithmetic):**
  - Gross 0.1-0.3 bp a trade (above); cost 0.1 bp at `desk-v1`, perhaps 0.3 bp at the `tick-v1`
    stress overnight. Edge/cost 1-3x: thin.
  - Money: at a net 0.15 bp, USD 450 a trade × about 50 trades a year ≈ USD 22k a year (about USD
    90 a day) at USD 3k DV01; annual Sharpe about 0.5 (0.15/2.3 × √50).
- **Risks:**
  - A transfer from equities; Treasury dealers hedge overnight in cash and swaps, not only in
    futures.
  - The equity effect has disappeared in 2021-2025, the start of our holdout.
  - Tick-rule flow from 1-second bars mis-signs some volume (OFI-1's known limitation).
  - Overnight cost is not covered by the desk model.

**34 GAM-1, option open-interest gamma and intraday reversal in ZN (minutes to an hour).**
- Question:
  - **Hypothesis.** When ZN options with large open interest sit near the money and dealers hold
    them long, dealers' delta hedging leans against moves, so large 60-minute ZN moves partly
    reverse in the next 60 minutes. Does fading such moves on high-gamma days earn money after
    costs, and more than on low-gamma days?
  - **Benchmarks.** (a) Zero. (b) The identical rule on bottom-tercile gamma days. The **difference**
    (top minus bottom) is the identifying test.
  - **Falsifier.** Development top-tercile mean net ≤ 0, or NW t < 1.5, or the top-minus-bottom
    difference ≤ 0.
  - **Decision.** A daily intraday sleeve, and a conditioner the combination can use for OFI-1b
    and any intraday fade.
- Sample:
  - About 700 top-tercile days in development (2011-01..2018-12), about one qualifying trade a day.
  - Noise: ZN 60-minute yield change, sd about 1.3 bp.
  - Minimum detectable mean: 1.5 × 1.3 / √700 ≈ **0.07 bp a trade**.
  - Literature: no Treasury estimate. Unconditional short-horizon reversal in ZN was about half a
    round trip gross in XA-1 and CRV-1 (5-60 minutes), so the gamma state must roughly triple it.
    Power is fine; the prior is weak: **L1**.
- Portfolio fit:
  - Sign-changing, minutes: expected |ρ| < 0.05 with FOMC-1, EOM-1, AUC-1; with OFI-1b expected
    0.1-0.3 (both fade intraday moves). If both pass, GAM-1 becomes OFI-1b's conditioner rather than
    a second sleeve.
  - Same data and sign assumption as OPX-1: on expiry days the two trades overlap; GAM-1 excludes
    expiry afternoons after 10:00 to keep them apart.
  - Common stress: short-gamma episodes (large one-way moves) where the reversal fails.
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Gamma state.** Each morning, G_t = Σ over ZN option series expiring within 10 trading days,
    and strikes within ±1 point of the 08:00 futures price, of open interest (previous session) ×
    Black-76 gamma per contract at the previous session's settlement implied volatility (VOL-1's
    panel), × the futures DV01 conversion: USD of DV01 change per bp. Normalised by ZN's trailing
    20-day average daily DV01 volume. Terciles by an expanding window (minimum 250 days).
  - **Trigger.** On top-tercile days, at each full hour 10:00-14:00 ET: r60 = the ZN yield change
    over the past 60 minutes; if |r60| ≥ 2 × σ̃ (σ̃ = trailing 20-day median |r60| at that hour), take
    −sign(r60) × USD 3k DV01 for 60 minutes. One position at a time; the first trigger of the day
    only. Days with an 08:30 BLW release before 10:00, 10:00 releases (PRE-1's days) and FOMC days
    are excluded from 10:00-11:00 and 14:00-15:00 respectively.
  - **Units.** P&L in yield bp × DV01, net (`desk-v1`; stress `tick-v1`).
- Secondary (development only; every variant counted; Holm):
  1. All triggers of the day (not just the first).
  2. Threshold 1.5 σ̃.
  3. Gamma from all expiries (not only within 10 days).
  4. Bottom-tercile days traded in the **momentum** direction (short-gamma reading).
  5. ZF with ZF options.
- **Data:** the `opx1` open-interest panel extended to all days; the ZN option implied-volatility
  panel `data/features/v1/zn_option_iv` (held); ZN 1-minute bars. New extract `gam1`: the daily
  G_t table and ZN bars 09:00-15:05, rows after 2022-12-31 removed.
- **Windows:**
  - Development 2011-01-01..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-11-20.
  - Family `options.dealer_gamma_regime`; footprint ZN 10:00-15:00 conditioned on option open
    interest.
  - Prior exposure: XA-1, CRV-1 and SEAS-2 read ZN intraday returns to 2022 for unconditional
    reversal, lead-lag and hour questions (the reversal edge is known to be small: that knowledge
    shaped this card); SEAS-1's holdout read 14:30-15:00 of 2023-2026; OFI-1's holdout read ZF in
    2023-01..2025-07. No gamma-conditioned statistic was ever computed.
- **Evidence:**
  - Ni, Pearson, Poteshman and White, *RFS* 2021 (above): hedge rebalancing by option market makers
    changes underlying volatility and the probability of large moves, beyond expiration weeks.
  - Baltussen, Da, Lammers and Martens, "Hedging demand and market intraday momentum", *JFE*
    142(1), 2021 (cited for SEAS-1 in this repository): negative dealer gamma goes with intraday
    momentum in index futures. Whether their gamma measure covers bond futures was **not read**
    here.
  - Buis, Pieterse-Bloem, Verschoor and Zwinkels, "Gamma positioning and market quality", *JEDC*
    164, 2024, 104880 (abstract read: https://ideas.repec.org/a/eee/dyncon/v164y2024ics0165188924000721.html):
    a simulation; positive hedger gamma sustains liquidity in stress, negative gamma depletes it.
  - Catalogue entries CX-027 and CX-028 (`research/ideas/by_horizon/A_intraday_5_60m.md`) point the
    same way; both are graded speculative or transfer.
  - **No paper documents the sign of dealer positioning in Treasury options.**
- **Edge vs cost (own arithmetic):** cost 0.1 bp a trade; a pass needs about 0.17 bp gross
  (0.07 bp detectable net + cost). At a net 0.1 bp, USD 300 a trade × about 85 trades a year ≈ USD
  25k a year (about USD 100 a day) at USD 3k DV01.
- **Risks:**
  - The sign assumption (see above).
  - Open interest is one day stale; intraday option flow is unseen.
  - Close to the rejected reversal families (XA-1, CRV-1); the difference test (b) guards against
    re-finding the unconditional reversal.
  - Implied-volatility panel quality for weeklies before 2017.

---

## Considered and not proposed (reserves)

| idea | why not now |
|---|---|
| CTA / trend-follower rebalancing flows (front-run the implied change in trend positions) | No peer-reviewed study of predictable price pressure from trend-following flows was found; only preprints ("Is Trend Still Your Friend?", https://www.alphaxiv.org/abs/2607.01550.md ; "Trends and Reversion in Financial Markets", https://arxiv.org/abs/2501.16772 , both **unverified**). Bollen, Hutchinson and O'Brien (JFM 2021, via search) describe crowding, not price impact. TSM-1 (trend premium) was rejected. Revisit if a published flow study appears. |
| Risk-parity / vol-target deleveraging after volatility spikes | No paper with a predictable bond-futures price effect found. |
| Weekly CFTC hedging or speculative pressure (Kang, Rouwenhorst and Tang, *JF* 75(1), 2020: https://ideas.repec.org/a/bla/jfinan/v75y2020i1p377-417.html ; de Roon, Nijman and Veld, *JF* 55(3), 2000: https://ideas.repec.org/a/bla/jfinan/v55y2000i3p1437-1456.html) | A new peer-reviewed reason to the earlier reserve row, but a search summary of Fan, Fernandez-Perez, Fuertes and Miffre ("Speculative Pressure", JFM) says speculative pressure is **not** priced in fixed-income futures (**unverified**), and KRT is about commodities. Weekly (book D) and under-powered. |
| Dash for cash (Etula, Rinne, Suominen and Vaittinen, *RFS* 33(1), 2020: https://ideas.repec.org/a/oup/rfinst/v33y2020i1p75-111..html): yields elevated before month end, reversal from T−4 | The month-end family: DESK-1 searched month-end windows (734 designs, best cell ZF over the last five days), so T−8..T−4 development data are not fresh; the mechanism is tied to T+3 settlement, which became T+2 (2017) and T+1 (2024); Gemini rule 22 marks it "no" after the change (**unverified**). |
| Quarterly roll: predictable roll flows in calendar spreads (Bessembinder, Carrion, Tuttle and Venkataraman, *JFE* 2016, crude-oil ETF rolls: https://scholar.smu.edu/business_finance_research/126) | No Treasury evidence; Treasury roll flows are two-sided (asset managers long, basis funds short) and Gemini #8 reports no roll drift (**unverified**); about 34 independent rolls in development; no cost ID for spread orders. Kept for the basis book. |
| Foreign central-bank decision windows (ECB, BoE, BoJ) leading US yields | ECB WP 2482 (search summary) finds ECB information shocks move US yields on impact; no drift after the announcement was found. Brusa, Savor and Wilson (RFS 2020) find an announcement premium only for the Fed. |
| SR3 option-expiry pinning | Same mechanism as OPX-1; SR3 costs `tick-v1` (about 0.35-0.6 bp a round trip) against an expected pull below 0.3 bp. Becomes an OPX-1 follow-up only if OPX-1 passes. |
| Leveraged and inverse Treasury ETF closing rebalance (catalogue CL-001; Tuzun, FEDS 2013-48, **unverified** here) | Treasury LETF assets are small (own arithmetic: about USD 0.3 million of DV01 per 1% move at USD 5 billion of 3x assets); no free daily AUM history; the window (15:00-16:00) sits next to the spent SEAS-1/SEAS-2 footprints. |
| Treasury option order flow (put-call volume) predicting ZN | No Treasury study found (search); the equity evidence (Pan and Poteshman) uses signed opening volume we do not have. |
| JGB auction spillover in Asian hours (catalogue GK-286) | No peer-reviewed study; under yield-curve control (2016-2024) JGB auctions barely moved, so development cannot detect what the 2024-2025 anecdotes describe. |
| GK-112C at the desk cost, or a 10:00 post-release ride | DESK-1: "dead at realistic fills: the move is over before a passive order fills". PRE-1 enters before the release instead. |
| Fast trend (2-10 day lookbacks, catalogue GM-274) | Momentum family (TSM-1 rejected); the only support for short-horizon trend in large-tick contracts is a preprint (above). |
| Multi-day auction cycle (Lou, Yan and Zhang, RFS 2013) and mortgage-convexity amplification | Both declined in earlier proposals; no new reason found (auction family spent; MBS duration is paid data and mortgages were locked in through the holdout). |
| Treasury buybacks as a stand-alone study | Only about 2.5 years of operations (since 2024-05): used as OPS-1's holdout instead. |

## Suggested next steps (for Claude; none done here)

1. Declare the five windows in `configs/holdouts.toml` with the prior-exposure lines above, in
   particular OPS-1's holdout on **Treasury buybacks 2024-05-01..2026-11-20** (a different buyer:
   say so in the comment) and PRE-1's new family `macro_events.release_1000_predrift` (the 08:30
   holdout stays unspent).
2. Ask Codex for, in this order:
   - `oni1` (or confirm the OFI-1 extract covers 18:00-03:00 ET);
   - the 10:00 release calendar, frozen and committed before `pre1` joins any price;
   - one open-interest-by-strike panel from the held option `statistics` (all days), serving
     `opx1` and `gam1`; report Tuesday/Thursday weekly coverage and the expiry-time field;
   - the NY Fed operation and Fiscal Data buyback downloads and the sector-to-future map for
     `ops1`.
3. Before registering PRE-1, read the published JFQA tables (which seven announcements, the bond
   leg's drift share). Before registering OPS-1, read D'Amico and King's regression design (level
   or relative effect) and SR 1183's sector table. Before OPX-1, confirm the expiry-time rule in
   CME's rulebook (Chapter 19 and the weekly option chapters).
4. In COMBO-1, measure ONI-1 and GAM-1 against OFI-1b (all fade flow or moves), OPX-1 against
   EOM-1 on monthly-expiry days, and OPS-1 against SUP-1's position.
5. If OPX-1 or GAM-1 pass development, add a forward check from 2026-12 on the daily weeklies, which
   give the most events per month of any card here.
