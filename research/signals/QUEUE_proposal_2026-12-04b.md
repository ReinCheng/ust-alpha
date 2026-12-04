# Proposal: signals 25-29 (Claude scout, 2026-12-04, second batch)

A proposal for `QUEUE.md`. It has not been adopted. It was written without reading any return,
price or signal-conditioned statistic. The data checks were limited to these:
- directory listings under `data/` (including the root partitions of `data/norm/v1/<schema>/`);
- the `MANIFEST.json` of each study extract;
- the request log `data/databento/manifest.jsonl` (symbols and date spans only);
- `configs/holdouts.toml`, and the header rows of `configs/calendars/treasury_refunding.csv` and
  `configs/calendars/fomc_events.csv`;
- the coverage table of `research/data_reports/zn_option_iv.md` (first definition date of each
  weekly option family; no value was read).

Citations were checked on 2026-12-04, by reading the paper's text where possible. Anything not read
in the source is marked **unverified**. Numbers marked "own arithmetic" are rough sizing.

**Cost convention.** As in `QUEUE_proposal_2026-12-04.md`:
- about 0.05 bp of yield per order per USD 3k DV01 leg of Treasury futures;
- about 0.1 bp per round trip per leg.

The desk table stays private. Verdicts are judged at USD 3k DV01 per order, with every leg at 3k.
**There is no public or desk cost figure for options.** Card 25 therefore carries its own tick-based
arithmetic, marked as such, and needs a new cost ID before it can be registered.

## What the choice follows

- **Breadth, not size.** COMBO-1 shows a Sharpe of about 1 at every size. The survivors are FOMC-1
  H1, EOM-1, OFI-1b and AUC-1. In study: FLY-1 (curvature), INTL-1 and CYCLE-1 (duration value),
  INV-1 (dealer inventory), TAIL-1 (equity tail, waiting for its option panel). INTL-1 and CYCLE-1
  will both be long duration when US yields are high, so a third "yields are high, buy" sleeve adds
  little. Each card below brings a **return source or driver that no study has used**:
  - an option **variance premium** on event days, a short-volatility payoff rather than a direction
    (#25);
  - **policy uncertainty** from newspaper text, traded DV01-neutral (#26);
  - **commodity hedging demand** (open interest), which is short duration in inflationary booms,
    unlike INTL-1 and CYCLE-1 (#27);
  - **equity trading activity**, the volatility-to-volume ratio (#28);
  - **net-of-Fed duration supply**, traded DV01-neutral (#29). This card also covers the brief's
    bill-supply and QT ideas.
- **Books C/D/E only.** `CONCLUSIONS.md` §2: intraday A/B edges do not beat the desk cost without
  order-book data. #25 holds one day; the rest are monthly.
- **Two DV01-neutral, three sign-changing directional.** None is a fixed-long calendar sleeve.
- **Power.** Development is 2010-06..2018-12 (8.5 years). An annual Sharpe of about 0.51 is the
  smallest that reaches NW t = 1.5, whatever the frequency. Only #25 has a literature effect clearly
  above that, and only if the desk can trade the instrument. The other four are L1: their
  literature effects are at or below the floor, or their size is not reported in a text read here.
- **Not repeated:** none of the 27 excluded IDs. The nearest family links are named in each card:
  EVP-1 vs VOL-1 and ANN-1, POL-1 vs HLW-1 and CARRY-1, COI-1 vs CYCLE-1, VVR-1 vs TAIL-1 and
  XMOM-1, SUP-1 vs INV-1 and AUC-1.

## Ranking

| rank | ID | one-line rule | category › subcategory | book | level | data / extract |
|---|---|---|---|---|---|---|
| 25 | **EVP-1** | Sell a one-day ATM ZN weekly-option straddle at the settlement before each payroll Friday (and, from 2017-06, each Wednesday FOMC); hold to expiry | Volatility and options › Event variance premium | C | **L1, L2 if the desk trades ZN weekly options** | held: ZN weekly option settlements (`ust_weekly_opt`; Friday family from 2011-01, Wednesday from 2017-05) and the ZN option panel `data/features/v1/zn_option_iv`; new extract `evp1` |
| 26 | **POL-1** | Monthly DV01-neutral ZT-ZN position (long ZN, short ZT) sized by the z-score of news-based government-policy uncertainty | Macro and policy › Policy uncertainty | E | **L1** | new free download: Baker-Bloom-Davis categorical EPU (monthly); ZT/ZN from the CARRY-1 extract |
| 27 | **COI-1** | Short ZN when the 12-month growth of commodity futures open interest is high, long when it is low, monthly | Cross-asset › Commodity hedging demand | E | **L1** | held: CME `statistics` (open interest, settlements) for about 20 commodity roots 2010-2026; free CFTC COT history for the burn-in; ZN from the CARRY-1 extract |
| 28 | **VVR-1** | Long ZF when the equity-futures volatility-to-volume ratio rose over the past year, short when it fell; 12 overlapping monthly tranches | Cross-asset › Equity trading activity | E | **L1** (cheap check) | held: ES 1-minute bars (all expiries) 2010-2026; ZF from the CARRY-1 extract |
| 29 | **SUP-1** | Monthly DV01-neutral ZT-ZN position by the 12-month change in privately held (ex-SOMA) duration supply per GDP | Supply and flows › Duration supply | E | **L1** | new free build: Treasury MSPD by security, NY Fed SOMA holdings, US GDP; GSW (held) for durations; ZT/ZN from the CARRY-1 extract |

**Why this order.** Each card was weighed on four things:
1. distinctness from the survivors and the studies in flight;
2. evidence;
3. power;
4. time to first result.

- **EVP-1 is first.** It is the only card whose literature effect is clearly above the power floor.
  It is also the only one with a payoff unlike any sleeve we hold: it earns a variance premium,
  whichever way rates move.
  - The evidence is a peer-reviewed paper with an incremental payroll-day variance premium in ZN
    options at about t 4.3.
  - It would be L2, except that the desk's tradable list (`AGENTS.md`) names SOFR options but not
    Treasury options, and no option cost ID exists. Both must be settled first. If the answer is no,
    it is dropped, not moved to SR3 options: there is no evidence for SR3 event variance.
- **POL-1 is second.** It is DV01-neutral and sign-changing, with a driver no study touches (text
  measures of policy uncertainty), from a peer-reviewed paper and free data.
  - Its size is not known: the published tables were not read.
  - The published abstract says short and long risk premia move in opposite directions, but the
    2015 draft read here had both loadings positive. The H1 is built to hold under either reading
    (see the card).
- **COI-1 is third.** It is peer-reviewed (JFE 2012) and its size was read in the text. Its
  in-sample annual Sharpe of about 0.48 is just below the floor, and the sample ends in 2008.
  - It runs on data we hold.
  - It is the one directional card that would have been **short** into 2022, the year that hurts
    INTL-1 and CYCLE-1.
- **VVR-1 is fourth.** It is peer-reviewed (JFQA 2023), uses held data and is fast. Against it:
  - the paper's horizon is one year, with a univariate R² of 3-5%;
  - the paper uses stock-level CRSP volume, and ES futures are only a proxy.

  A pass would need an effect far above the paper's, so it is a cheap check of whether stock-level
  data are worth getting.
- **SUP-1 is fifth.** The supply evidence is strong at annual horizons (RFS 2014). But it needs a
  security-level build, and development holds only four or five supply regimes (QE2, the Twist,
  QE3, the 2015-2018 issuance rise, QT1). It is also the card most likely to share positions with
  POL-1 (2011-2013).

**Start order.** It differs from the rank:
1. COI-1 and VVR-1 can start today: all inputs are held. The extracts are a monthly table and the
   CARRY-1 bars.
2. POL-1 next: one small free download.
3. EVP-1 once the desk answers two questions: can it trade ZN weekly options, and what does an
   option order cost? The data are held, so the extract can be built meanwhile.
4. SUP-1 last: a security-level build from two free sources.

---

## Candidate cards (`PROCESS.md` section 1; written 2026-12-04, before any data was read)

Power is the smallest mean net effect that reaches t = 1.5 in development (2010-06..2018-12) at the
noise stated. "Literature" is what the cited paper implies for our trade.

**25 EVP-1, the event-day variance premium in ZN weekly options (short one-day straddle).**
- Question:
  - **Hypothesis.** Option buyers overpay for protection against payroll and FOMC moves (Wright).
    Does selling a one-day at-the-money ZN straddle on the eve of these events earn a net premium
    after 2011?
  - **Benchmarks.** (a) Zero. (b) The same sale on every non-event Thursday (Friday expiry), which
    isolates the ordinary daily variance premium.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first volatility sleeve, which earns whether rates rise or fall. It would also
    justify an options cost ID and desk access to Treasury options.
- Sample:
  - Development: about 90 payroll events with a Friday weekly expiring that day (2011-01..2018-12),
    plus about 12 Wednesday FOMC events (2017-06..2018-12). That is about 100 independent one-day
    trades.
  - Noise: a one-day short straddle on a payroll day has a P&L sd of about 0.6 times the day's
    move sd. That is about 4 bp of yield per straddle unit when the move sd is about 7 bp (own
    arithmetic).
  - Minimum detectable mean: about 0.6 bp of yield per event, an annual Sharpe of about 0.51.
  - Literature, own arithmetic from Wright's Table 5: the ZN payroll premium is 0.077 squared
    percentage points of price (s.e. 0.018). With a payroll-day move sd of about 0.45 points, that
    is a straddle edge of about 0.06 points of price, about 1 bp of yield, gross. That is detectable
    unless more than about 40% has decayed.
- Portfolio fit:
  - Short volatility; no fixed direction.
  - On FOMC Wednesdays it overlaps FOMC-1 H1's hold: a large rally makes FOMC-1 money and loses
    EVP-1 money, and a large selloff loses both. Measure the overlap; expected daily ρ is near 0.
  - Payroll days are ANN-1's and GK-112's days (both rejected; directional). No overlap with EOM-1,
    OFI-1b or AUC-1 days.
  - Common stress: shock days and regime breaks (March 2020, the 2022 CPI and FOMC surprises). A
    short-volatility sleeve has a negative skew, so the book must cap it (size it by premium
    received, not by DV01 alone).
- Level: **L1** now, with an L0 gate: the desk confirms it can trade ZN weekly options, and a cost
  ID `opt-tick-v1` is written into `PROCESS.md` §3. If both hold, **L2**: the power is adequate.
- **H1 rule:**
  - **Events.** BLS Employment Situation releases (`configs/events/us_bls_0830_2009_2026.csv`) on
    a day when a ZN Friday weekly expires. From 2017-06, also scheduled FOMC statements
    (`configs/calendars/fomc_events.csv`) on a Wednesday when a Wednesday weekly expires. November
    Thursday meetings are excluded, as in Wright.
  - **Entry.** At the settlement of the session before the event (Thursday or Tuesday): sell one
    call and one put of the expiring weekly at the strike nearest the front ZN futures settlement.
    The premium is the sum of the two option settlements. Only settlements with `available_at` at or
    before the decision cutoff are used. Events are skipped when the expiring series has no
    settlement at that strike, or a zero or stale flag.
  - **Size.** N = USD 3k / (ZN futures DV01 per contract) straddles, rounded to whole contracts.
    The rounding is reported.
  - **Exit.** Hold to expiry. The payoff is |F − K|, where F is the expiring futures fix. Weekly
    Treasury options expire at 14:00 Central, which is the 15:00 New York mark of `PROCESS.md` §2b
    C1. An exercised leg becomes a futures position, closed at that mark with one futures order.
  - **Units.** P&L in yield bp (price points / futures price change per bp) × DV01, net.
  - **Decision cost (proposed `opt-tick-v1`).** One option tick per option leg at entry, plus USD
    2.50 per contract per leg, plus 0.05 bp for the futures close of an exercised leg. **Stress:**
    two ticks per option leg.
- Secondary (development only; every variant counted; Holm):
  1. FOMC events only.
  2. Payroll events only.
  3. ZB (Wright finds most of the FOMC rise in 30-year implied variance is premium).
  4. ZF.
  5. A 25-delta strangle instead of the straddle.
  6. Trade only when the event's implied variance exceeds the previous four events' realized
     variance.
  7. CPI events with the weekly expiring that day (Monday/Wednesday/Friday families; fewer events
     before 2023).

  Reported, not counted: P&L by year; the five largest losses; the mean without them.
- **Data:**
  - ZN weekly option definitions, `ohlcv-1d` and `statistics` (`data/databento/E/ust_weekly_opt*`,
    2010-2026; symbols and spans only were checked). The Friday family (`ZN1`, `ZN2`, `ZN4`) is
    first defined 2011-01-23, the Wednesday family (`WY1`-`WY4`) 2017-05-21
    (`research/data_reports/zn_option_iv.md`).
  - The option panel builder's final-first settlement rule.
  - ZN 1-minute bars for the fix.
  - New extract `evp1`: per event, strike, two option settlements, flags, the futures fix, and
    futures DV01 per contract. Option rows and futures bars after 2022-12-31 are removed, with one
    exit fix kept for a 2022-12-30 event, as in VOL-1.
  - Settlement quality must be checked first: weekly settlements can be preliminary on Fridays;
    entry here is Thursday or Tuesday.
- **Windows:**
  - Development 2011-01-01..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-11-20, by event date.
  - Family `options.event_variance_premium`; footprint: ZN weekly option settlements on event eves,
    and ZN 15:00 marks on event days.
  - Prior exposure:
    - FOMC-1's holdout read ZN 15:00 prices around 2023-2026 meetings.
    - ANN-1's validation read payroll-day 15:00 closes to 2023-12; its declared 08:30 holdout
      2024-01..2025-07 is not run.
    - VOL-1 read month-end option rows to 2022 (skew, not event days).
    - The option data report shows constant-maturity implied volatilities on nine dates around three
      FOMC meetings, with no realized comparison.
    - No event-day option P&L or implied-versus-realized statistic was ever computed.
- **Evidence:**
  - Wright, "Event-day Options", NBER WP 28306, December 2020 (text read):
    https://www.nber.org/papers/w28306 . Published in the *Journal of Time Series Analysis* 46(6),
    2025, 1085-1097: record seen in search results, not opened
    (https://econpapers.repec.org/RePEc:bla:jtsera:v:46:y:2025:i:6:p:1085-1097). Main results:
    - Implied volatility of Wednesday and Friday weeklies on the eve of events, against other
      Tuesdays and Thursdays.
    - The variance premium is the coefficient on an event dummy in a regression of realized minus
      implied variance (from 5-minute squared returns), with autoregressive lags. Table 5 (s.e. in
      parentheses):

      | event | ZF | ZN | ZB |
      |---|---|---|---|
      | FOMC (2017-06..2020-08) | 0.019 (0.020) | 0.031 (0.015) | 0.116 (0.034) |
      | payroll (2011-01..2020-08) | 0.028 (0.010) | 0.077 (0.018) | 0.177 (0.046) |

    - The text says that for five- and ten-year futures on FOMC days, about half of the typical rise
      in implied variance is premium; for 30-year, most of it.
  - A Federal Reserve paper on the AEA 2024 program reports variance premia 44% larger for 5- and
    10-year Treasury options spanning FOMC releases (search snippet, **unverified**):
    https://aeaweb.org/conference/2024/program/paper/5DzTsH7f .
  - Gemini Deep Research #15 item 4 (`research/lit/gemini_app/options_2026-12-03.md`) mis-cites the
    figure as "48% of eve-of-FOMC implied variance". Read the paper, not the note.
- **Edge vs cost (own arithmetic; no public option cost exists):**
  - Gross edge about 1 bp of yield per straddle unit per payroll event, so about USD 3k per event at
    USD 3k DV01. That is 12-20 events a year: about USD 150-250 a day if all of it survives.
  - Cost: one ZN option tick (1/64 point) is about 0.22-0.25 bp of yield per contract at a futures
    DV01 of USD 63-70. Two legs at one tick each is about 0.5 bp, plus about 0.03 bp for exercised
    futures. Net about 0.5 bp per event, about 2x cost: thin.
  - Half-tick fills (a resting offer at the settlement) would make it about 4x. The cost question
    decides this card as much as the premium does.
- **Risks:**
  - Not on the desk's tradable list.
  - No cost model.
  - A short-volatility tail: one 2020-type day can take a year of premium.
  - Strike spacing (0.25 points from 2016, 0.50 before) leaves the "ATM" straddle up to 0.25
    points off the money.
  - Weekly settlement quality.
  - Only about 12 FOMC events in development.
  - The paper's sample is 2011-2020, so development is in-sample for it.

**26 POL-1, news-based policy uncertainty and the ZT-ZN curve (DV01-neutral, monthly).**
- Question:
  - **Hypothesis.** Does high government-policy uncertainty, measured from newspaper text, predict
    a higher return on the long end than on the front end, per unit of DV01, over the next month
    (Leippold and Matthys)?
  - **Benchmarks.** (a) Zero. (b) The static long-ZN/short-ZT position at the development-average
    |size| (the unconditional premium). (c) The same rule on the VIX, which tests "policy
    uncertainty, not risk in general": the paper controls for the VIX.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first uncertainty sleeve, DV01-neutral and calendar-free. A fail closes the
    "text uncertainty" family cheaply.
- Sample:
  - 102 monthly decisions. The index is persistent, so there are about 15-25 independent
    spells.
  - DV01-neutral ZT-ZN monthly noise is about 12 bp (own arithmetic). Minimum detectable mean
    about 1.8 bp a month at |w| = 1 (annual Sharpe about 0.51).
  - Literature: the size is not known here.
    - The 2015 draft (read) reports R² of about 3% at two years and 30% at ten years for
      government plus monetary policy uncertainty. These are one-year-horizon regressions,
      overlapping, in-sample.
    - The published coefficients were not read. Treat the size as unknown and the test as
      under-powered.
- Portfolio fit:
  - DV01-neutral, so expected |ρ| < 0.1 with FOMC-1, EOM-1, OFI-1b and AUC-1.
  - It is a slope position, like HLW-1 and CARRY-1 (both rejected, different signals). Measure
    position correlation with both, and with SUP-1 (#29).
  - Common stress: fiscal episodes where the long end sells off on supply fears while uncertainty
    is high. The 2023 term-premium rise and the 2025 tariff weeks are both after development.
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Index.** Government policy uncertainty, GPU_m, from the Baker-Bloom-Davis US categorical EPU
    series, weighted as in Leippold and Matthys:
    - 1/2 "fiscal policy";
    - 1/8 each "taxes", "government spending", "federal/state/local purchases disagreement" and
      "tax expirations".
  - **Timing.** At 15:00 New York on the last trading day of month t, use the latest month whose
    value was published at least 5 business days before t. The download date of every vintage is
    recorded; revisions are a stated risk.
  - **Signal.** z_t = (log GPU − expanding mean) / expanding sd, from 1985 (public, pre-window data).
  - **Position.** w_t = clip(z_t, −1, 1) units. One unit is long ZN at USD 3k DV01 and short ZT at
    USD 3k DV01, so high uncertainty means long the long end against the front.
  - **Why this sign holds under both readings.** The draft has government uncertainty loading most
    at the long end; the published abstract has short and long risk premia moving in opposite
    directions. Both imply long ZN against ZT when GPU is high. If the published tables reverse
    the long-end sign, the card is withdrawn before registration, not re-signed.
  - **Trading.** Trade only when |Δw| ≥ 0.25; hold to the next month-end.
  - **Units.** P&L in yield bp per leg × DV01, net of both legs' costs.
- Secondary (development only; every variant counted; Holm):
  1. Monetary policy uncertainty (1/2 "monetary policy", 1/2 "CPI disagreement").
  2. The overall news-based EPU, 30-day mean of the daily index, with weekly decisions.
  3. ZT outright, long when uncertainty is high: the paper says uncertainty predicts lower future
     short rates.
  4. ZN outright.
  5. ZF-ZB curve.
  6. A trailing 60-month z-score instead of the expanding one.
- **Data:**
  - New free download: [policyuncertainty.com](https://www.policyuncertainty.com/) US categorical
    and daily news EPU (not opened here; named in the paper as the source).
  - VIX for benchmark (c): FRED `VIXCLS` (free).
  - ZT and ZN: the CARRY-1 extract (bars to 2022-12; holdout bars removed).
- **Windows:**
  - Development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11, by month end.
  - Family `macro_policy.policy_uncertainty_curve`; footprint ZT and ZN month-end 15:00 marks.
  - Prior exposure:
    - EOM-1's holdout read month-end ZN prices.
    - HLW-1 and CARRY-1 read ZT-ZN curve marks before 2023 for other signals.
    - No uncertainty-conditioned statistic was ever computed.
  - Development (2010-2014) lies inside the paper's sample.
- **Evidence:**
  - Leippold and Matthys, "Economic Policy Uncertainty and the Yield Curve", *Review of Finance*
    26(4), 2022, 751-797, DOI 10.1093/rof/rfac031. Abstract read:
    https://econpapers.repec.org/RePEc:oup:revfin:v:26:y:2022:i:4:p:751-797.
    - Higher policy uncertainty goes with lower yields and higher yield volatility.
    - It predicts future short rates.
    - It has an "ambiguous effect on term premia".
    - It moves short- and long-maturity risk premia in opposite directions.
  - The 2015 draft (text read): https://www.frbsf.org/economic-research/files/S02_P1_Felix-Matthys.pdf .
    - Government uncertainty predicts bond excess returns, significant at medium and long
      maturities.
    - Monetary uncertainty is significant at all maturities only once CP, PCA and macro controls are
      added.
    - Both are one-year-horizon regressions.
  - **Unverified:** a search summary says the published version finds short (long) premia respond
    negatively (positively). The published tables were not read.
- **Edge vs cost (own arithmetic):**
  - At an annual Sharpe of 0.6, expect about 2.1 bp a month per unit, about USD 6k a month (about
    USD 300 a day).
  - A full unit change costs 2 legs × 2 orders × 0.05 bp = 0.2 bp. Turnover of about 0.2 units a
    month costs about 0.04 bp: about 50x.
- **Risks:**
  - Size unknown; the sign changed between draft and publication.
  - Index revisions (newspaper archives change).
  - The 2010-2015 zero lower bound pins ZT, so the trade is close to an outright ZN position in
    those years.
  - Under-powered.

**27 COI-1, commodity open-interest growth and next-month Treasury returns (ZN, monthly).**
- Question:
  - **Hypothesis.** Does fast growth in commodity futures open interest predict lower ZN returns
    next month (Hong and Yogo)? Rising open interest signals hedging demand ahead of stronger
    activity and inflation.
  - **Benchmarks.** (a) Always long ZN at the same average |size|. (b) The same rule on the 12-month
    commodity futures return, which tests open interest beyond prices (their Table 7, Columns
    3-4).
  - **Falsifier.** Development net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first cross-asset positioning sleeve, and the only directional card that is
    short in inflationary booms.
- Sample:
  - About 100 development months if the burn-in uses CFTC history; about 67 if it uses only our
    CME data (first z in 2013-06).
  - The predictor is a 12-month smoothed growth rate, so there are about 8-12 independent spells.
  - ZN monthly yield sd about 20 bp. Minimum detectable annual Sharpe about 0.51.
  - Literature: −0.32% a month of 10-year excess return per standard deviation, against a monthly
    sd of 2.31%. That is an IC of about 0.14, an annual Sharpe of about 0.48, in-sample 1966-2008
    (own arithmetic from their Tables 3 and 7). Below the floor before any decay.
- Portfolio fit:
  - Directional ZN with a slowly turning sign.
  - When short it opposes FOMC-1 and EOM-1, which are long; measure daily P&L ρ, expected −0.1 to
    0.1.
  - Likely **negative** position correlation with INTL-1 and CYCLE-1: they buy duration after
    yields rise, while this sells it as commodity hedging expands. If it works, it diversifies the
    duration-value pair.
  - Common stress: commodity-led inflation reversals, and the financialisation of commodity indices
    (index inflows raise open interest without a macro signal).
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Universe.** Four sectors, equally weighted, as in the paper:
    - energy: CL, HO, RB, NG;
    - metals: GC, SI, HG, PL, PA;
    - agriculture: ZC, ZS, ZW, KE, ZL, ZM, ZO;
    - livestock: LE, HE, GF.

    All roots appear in `data/norm/v1/statistics`; coverage per root is checked at extract time.
  - **Open interest.** Per root, total open interest across all expiries for the last session
    whose CME open-interest statistic was published before the decision (`store.stats_asof`).
  - **Growth.** Monthly growth per root. Per sector, the median across its roots: the paper's
    footnote-4 construction in contract counts, which they report is "very similar" to dollar open
    interest. Sector average, then a 12-month geometric average (g_t).
  - **Signal.** z_t = (g_t − expanding mean) / expanding sd. The burn-in uses CFTC legacy
    Commitments of Traders total open interest for the same markets from 1990 (free, weekly). The
    overlap 2010-2018 is reported as a consistency check.
  - **Position.** w_t = clip(−z_t, −1, 1) × USD 3k DV01 in ZN: short when open interest grows
    fast. Decided at 15:00 on the last trading day of the month and held one month.
  - **Trading.** Trade when |Δw| ≥ 0.25.
  - **Units.** P&L in yield bp × DV01, net.
- Secondary (development only; every variant counted; Holm):
  1. Treasury futures open interest (ZT, ZF, ZN, ZB, UB, DV01-weighted) instead of commodities.
     The paper's Table 9: −0.31, t −1.91, 1983-2008.
  2. ZT instead of ZN. The paper's Table 7 Panel B: open interest predicts a rising T-bill rate,
     t 3.34.
  3. Dollar open interest (settlement × multiplier × contracts).
  4. Open interest and 12-month commodity return together.
  5. ZF.
  6. The energy and metals sectors only.
- **Data:**
  - CME `statistics` (open interest and settlement) for the roots above: `data/databento/E/broad_fut`
    and `cross15_stats` (2010-06..2026-11; symbols and spans only were checked).
  - CFTC legacy COT history: https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm (free;
    not opened).
  - ZN bars: the CARRY-1 extract.
  - New extract `coi1`: a monthly table of sector growth rates. Commodity statistics after
    2022-12-31 are removed.
- **Windows:**
  - Development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11, by month end.
  - All after the paper's 1966-2008 sample.
  - Family `cross_asset.commodity_open_interest`; footprint ZN month-end 15:00 marks and commodity
    open interest.
  - Prior exposure: EOM-1's holdout read month-end ZN prices; XA-1 read CL, GC, 6E and 6J bars
    before 2023 for a 5-minute lead-lag. No open-interest statistic of any market was ever
    computed.
- **Evidence:**
  - Hong and Yogo, "What Does Futures Market Interest Tell Us about the Macroeconomy and Asset
    Prices?", *JFE* 105(3), 2012, 473-490. NBER WP 16712, revised June 2012, text read:
    https://www.nber.org/papers/w16712 ;
    https://econpapers.repec.org/RePEc:eee:jfinec:v:105:y:2012:i:3:p:473-490 .
  - Monthly, 1966:1-2008:12. Table 7 Panel A, 10-year excess return on lagged predictors
    (standardised coefficients):
    - with the short rate and yield spread, commodity market interest enters at −0.32 (t −3.11);
    - it drives out commodity returns and the Chicago Fed National Activity Index.
  - The t-statistics are heteroskedasticity-consistent, not HAC, on a 12-month smoothed predictor,
    so they overstate.
  - No sample after 2008 is reported.
- **Edge vs cost (own arithmetic):**
  - IC 0.14 × 20 bp gives about 2.8 bp a month at |z| = 1, gross, in-sample. Half of that is about
    USD 4.2k a month (about USD 200 a day) at USD 3k DV01.
  - At most one 0.1 bp round trip a month: 14-28x.
- **Risks:**
  - The sample ends in 2008. Commodity index investing grew after 2004, which may have changed what
    open interest measures.
  - In-sample HC t-statistics.
  - A persistent predictor (Stambaugh bias).
  - Uneven root coverage in 2010.
  - The CFTC/CME splice for the burn-in.

**28 VVR-1, the equity volatility-to-volume ratio and Treasury returns (ZF, 12 overlapping tranches).**
- Question:
  - **Hypothesis.** When equity volatility rises relative to trading volume (uninformed traders
    withdraw ahead of a macro regime shift), are bond risk premia higher over the following year
    (Schraeder, Sojli, Subrahmanyam and Tham)? Does it hold with ES futures as the equity proxy,
    after 2010?
  - **Benchmarks.** (a) Always long ZF. (b) The same rule on |ES return| alone, which tests whether
    volume adds anything.
  - **Falsifier.** Development net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** Whether stock-level equity volume data (the paper's construction) are worth
    acquiring for a better-powered test.
- Sample:
  - About 90 monthly decisions after a 13-month start (from 2011-07). The horizon is 12 months, so
    there are only about 7 independent annual observations.
  - Literature: univariate annual R² 0.03-0.05 for 2-5-year bonds (correlation about 0.2).
  - Our t at an unchanged effect is about 0.5. A pass would need an effect about 3x the paper's.
  - **Severely under-powered**: a cheap check, not a test.
- Portfolio fit:
  - Directional ZF with a slow sign.
  - Shares "equity risk → bonds" with TAIL-1 (option-implied tail) and XMOM-1 (equity trend). The
    measure differs: realized activity, not option prices or returns. Measure position correlation
    with both.
  - Expected daily ρ about 0.1 with FOMC-1 and EOM-1 when long.
  - Common stress: 2022, when the stock-bond correlation turned positive.
- Level: **L1** (Claude only is enough; Codex if development passes).
- **H1 rule:**
  - **Daily inputs.** For each session, r_d is the ES front-contract return from the 15:59 New York
    close of one session to the next. Dollar volume V_d sums all ES expiries (contracts × price ×
    50), plus MES at a tenth from its 2019 listing.
  - **Monthly ratio.** VVR_m = mean_d |r_d| / mean_d V_d.
  - **Signal.** S_t = log VVR_t − log VVR_{t−12}: the paper's yearly change in log VVR.
  - **Position.** Each month-end, open a tranche of (1/12) × sign(S_t) × USD 3k DV01 in ZF, held 12
    months (the paper's horizon). The net position is the sum of the live tranches, traded at 15:00
    on the last trading day.
  - **Units.** P&L in yield bp × DV01, net.
- Secondary (development only; every variant counted; Holm):
  1. The equal-weighted VVR of ES, NQ and YM (RTY from 2017).
  2. z-scored S (expanding sd, minimum 24 months) instead of the sign.
  3. A one-month hold instead of 12 tranches.
  4. ZN.
  5. ZT (the paper's effect is in 2-5-year bonds).
- **Data:**
  - ES, MES, NQ, YM 1-minute bars (`data/databento/A/cross`, `E/broad_fut`, 2010-06..2026-11;
    symbols and spans only were checked).
  - The REB-1 and XA-1 extracts hold ES front bars to 2023-03 and 2022-12, but not all expiries.
    New extract `vvr1`: a monthly VVR table to 2022-12.
  - ZF: the CARRY-1 extract.
- **Windows:**
  - Development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11. A tranche
    belongs to the window of its entry month.
  - Family `cross_asset.equity_volatility_volume`; footprint ZF month-end 15:00 marks and ES volume.
  - Prior exposure:
    - REB-1 and XA-1 read ES front bars before 2023; XMOM-1's holdout will read ES bars from
      2023-03.
    - No equity volume statistic was computed.
  - Development (to 2018) is inside the paper's 1964-2018 sample.
- **Evidence:**
  - Schraeder, Sojli, Subrahmanyam and Tham, "Equity Trading Activity and Treasury Bond Risk
    Premia", *JFQA* 58(2), 2023, 677-710, DOI 10.1017/S0022109022000497. Abstract read:
    https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/equity-trading-activity-and-treasury-bond-risk-premia/708F28C705BE034BB552C83CA21599F0 .
    Their claim: "VVR should positively predict bond excess returns", confirmed in and out of sample.
  - Internet appendix (text read):
    https://static.cambridge.org/content/id/urn:cambridge.org:id:article:S0022109022000497/resource/name/S0022109022000497sup001.pdf .
    - The predictor is the yearly change in log VVR (CRSP stocks, monthly averages); the target is
      12-month excess returns sampled monthly, NW 18 lags, 1964-2018.
    - Table IA.6, univariate: 2-year coefficient 0.743 (bootstrap p 0.01), 5-year 1.756 (p 0.03),
      R² 0.03-0.05.
    - Table IA.3, with CP and Ludvigson-Ng controls: 1985-2018 0.915 (bootstrap p 0.06), 2009-2018
      0.669 (p < 0.001).
  - The out-of-sample statistics were not read.
- **Edge vs cost (own arithmetic):**
  - At correlation 0.2 with annual returns and a ZF annual yield sd of about 60 bp, expect about
    12 bp a year at full size, gross: about USD 150 a day.
  - Twelve tranches turn over about 1/12 of full size a month: about 0.01 bp a month in cost,
    negligible. The question is existence, not cost.
- **Risks:**
  - ES futures volume is not stock-level volume: index futures and micro launches shift volume
    structurally.
  - The annual horizon in a short sample.
  - In-sample for development.
  - Under-powered by design.

**29 SUP-1, ex-Fed duration supply and the ZT-ZN curve (DV01-neutral, monthly).**
- Question:
  - **Hypothesis.** When the duration supply that private investors must hold rises (Treasury
    coupons outstanding net of the Fed's SOMA), do long-end returns, per DV01, beat the front end
    over the next month (Greenwood and Vayanos)? This brings QE, QT and issuance into one
    variable.
  - **Benchmarks.** (a) Zero. (b) The static long-ZN/short-ZT position. (c) The same rule on gross
    supply without the SOMA adjustment.
  - **Falsifier.** Development net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A supply sleeve on a horizon of months. It also says whether the Fed's balance
    sheet is worth tracking for the curve, which answers the brief's QT and bill-supply ideas with
    one test.
- Sample:
  - 102 monthly decisions, but only about 4-5 supply regimes in development: QE2, the Twist, QE3,
    the 2015-2018 issuance rise, QT1.
  - DV01-neutral noise about 12 bp a month. Minimum detectable annual Sharpe about 0.51.
  - Literature: one-year horizon, 1952-2007. A one-sd supply rise raises the expected one-year
    return on the long bond by 259 bp, in return units, not per DV01. The monthly, per-DV01 effect
    is not reported.
  - Under-powered.
- Portfolio fit:
  - DV01-neutral, so expected |ρ| < 0.1 with the survivors.
  - Likely positive position correlation with POL-1 (#26): fiscal uncertainty and issuance rose
    together in 2011-2013. If development position ρ > 0.5, merge them into one "fiscal" sleeve.
  - Same supply family as INV-1 (weekly dealer inventory, outright) and AUC-1 (intraday). Different
    horizon and footprint.
  - Common stress: QE announcements (a jump in SOMA) and debt-ceiling episodes (supply paused).
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Securities.** Each month-end, every marketable Treasury note and bond outstanding (Treasury
    Monthly Statement of the Public Debt, by CUSIP), minus SOMA par holdings of the same CUSIP (NY
    Fed weekly SOMA, latest date at or before month-end).
  - **Durations.** Each security's modified duration from its coupon, maturity and the GSW curve.
  - **Supply measure.** Ten-year equivalents = Σ par × duration / (10-year par duration), divided
    by the latest published US nominal GDP.
  - **Publication.** Each input enters only after its publication date (MSPD: about the fourth
    business day of the next month), so the decision at month t uses month t−1 supply.
  - **Signal.** X_t = the 12-month change in that ratio; z_t = X_t / expanding sd, from 2004 (public
    pre-window data).
  - **Position.** w_t = clip(z_t, −1, 1) units. One unit is long ZN at USD 3k DV01 and short ZT at
    USD 3k DV01: high recent supply growth means long the long end. Decided at 15:00 on the last
    trading day of the month and held one month.
  - **Trading.** Trade when |Δw| ≥ 0.25.
  - **Units.** P&L in yield bp per leg × DV01, net.
- Secondary (development only; every variant counted; Holm):
  1. ZN outright (the paper's own target).
  2. The level of the ratio against its expanding mean instead of the 12-month change.
  3. The bill share of privately held marketable debt as the signal: more bills, fewer coupons,
     lower long-end premium.
  4. The ZF-ZB curve.
  5. Gross supply (no SOMA adjustment).
- **Data:**
  - New free build, nothing to buy:
    - Treasury MSPD by security: https://fiscaldata.treasury.gov/datasets/monthly-statement-public-debt/
      (not opened);
    - NY Fed SOMA holdings: https://www.newyorkfed.org/markets/soma-holdings (not opened);
    - US nominal GDP (FRED `GDP`, ALFRED vintages);
    - GSW, held.
  - New extract `sup1`: the monthly ratio table to 2022-12, plus ZT and ZN from the CARRY-1 extract.
- **Windows:**
  - Development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11, by month end.
  - Family `supply.ex_fed_duration_supply`; footprint ZT and ZN month-end 15:00 marks.
  - Prior exposure:
    - Same marks as POL-1, HLW-1 and CARRY-1 before 2023.
    - INV-1 reads ZN marks after coupon settlements.
    - No supply-conditioned statistic was ever computed.
  - All windows are after the paper's 1952-2007 sample.
- **Evidence:**
  - Greenwood and Vayanos, "Bond Supply and Excess Bond Returns", *RFS* 27(3), 2014, 663-713.
    Author's copy, introduction and data sections read:
    https://personal.lse.ac.uk/vayanos/Papers/BSEBR_RFS14.pdf .
    - Maturity-weighted debt to GDP is positively related to yields and future returns, controlling
      for the one-year yield.
    - The effects are stronger for longer maturities and after arbitrageur losses.
    - A one-sd rise raises the long bond's expected one-year return by 259 bp.
    - Fed holdings are ignored in their sample, "4-7% of GDP" then. They are not small after 2010.
  - Supply surprises at quarterly refundings move the curve on impact:
    - Hartley and Rigon (Hoover, 2026; page summary read): 1 pp of GDP of unexpected ten-year
      equivalents raises the 10-year minus 3-month spread by 0.07-0.20 pp
      (https://www.hoover.org/research/does-government-debt-management-matter-high-frequency-identification-us-treasury-quarterly).
    - Phillot and Zubairy (KC Fed RWP 26-04; search snippet, **unverified**): a shift to longer
      issuance widens 2s10s by 1.7 bp on impact
      (https://www.kansascityfed.org/documents/15746/rwp26-04biphillotzubairy.pdf).
  - Both are impact effects, the reason the slower stock variable is used here.
- **Edge vs cost (own arithmetic):** as POL-1. About 2 bp a month per unit at an annual Sharpe of
  0.6 (about USD 300 a day); turnover costs about 0.04 bp a month, about 50x. The question is
  existence and power, not cost.
- **Risks:**
  - Very few regimes.
  - The predictor is near-deterministic from announced issuance and QE/QT paths, so the market may
    price it in advance.
  - SOMA reinvestment and buyback details.
  - Duration from GSW for every CUSIP: a build-error risk.
  - Overlap with POL-1.

---

## Considered and not proposed (reserves)

| idea | why not now |
|---|---|
| Quarter-end and year-end balance-sheet effects (not month-end) | Gemini catalogue #2 (**unverified**) puts the quarter-end premium below other month-ends (Hartley and Schwarz): an EOM-1 cut, not a new sleeve. The funding side (quarter-end SOFR turn, tax dates, month-end carry-over) is STIR-1 H1-H3. |
| Treasury refunding-statement days | The 2026 evidence (Hartley and Rigon, Hoover; Phillot and Zubairy, KC Fed) measures supply surprises at the announcement, against dealer expectations. That is an impact effect with no drift reported, so there is nothing to trade after the print. The pre-announcement window is REF-1. SUP-1 carries the slower supply question. |
| Futures relative value on "the same point" (TN vs ZN, ZB vs UB) | TN and ZN deliver different maturities (TN about 9.5-10 years, ZN about 6.5-10, CTD near the short end), so TN-ZN is a 7s10s slope, and ZB-UB a 20s30s slope: CARRY-1 and FLY-1 families. TN was listed only in 2016, so development holds about 3 years. |
| Weekday and weekend effects | SEAS-2 already covers the Sunday reopen and every clock hour (SEAS-2c failed its holdout). Gemini catalogue #28 (**unverified**) puts the Treasury day-of-week effect before 1982-84 only. |
| SOFR strip curvature | Already declined in `QUEUE_proposal_2026-12-04.md`: no published evidence, SR3 tick costs. |
| Option vol term structure or risk-reversal changes (VOL-1 data) | Skew is VOL-1 (rejected by three studies). The directional variance premium was VOL-1 secondary 6. Gemini #15 item 7 makes the implied-vol term structure a conditioner for carry, and CARRY-1 was rejected. EVP-1 uses the same panel for a different payoff. |
| Bill supply and TGA swings | Fed notes tie them to repo and SOFR (catalog GK-264, GK-408, GM-238): the funding book, which STIR-1 tested. For coupons the bill share is SUP-1 secondary 3. |
| Fed QT and QE announcements | About 2-4 events in development; Gemini catalogue #23 (**unverified**) finds no reliable fade. The stock effect is SUP-1. |
| Mortgage convexity proxies from yields alone | Declined in the previous proposal (it reduces to yields against their past). Hanson (2014) uses paid MBS duration. |
| Hong-Yogo Treasury futures open interest as its own sleeve | Same paper as COI-1 and weaker (t −1.91). After 2015, futures open interest largely reflects the cash-futures basis trade (Gemini #6 item 53, **unverified**), which muddies the macro reading. Kept as COI-1 secondary 1. |
| Equity realized jump risk (Wright and Zhou, *JBF* 33(12), 2009; FEDS 2007-22 read: https://www.federalreserve.gov/pubs/feds/2007/200722/index.html) | One-year horizon, built from 5-minute S&P 500 returns. It is significant only alongside forward rates (alone "not significantly so"). It is the realized twin of TAIL-1's option-implied tail, so it belongs in TAIL-1 as a secondary (ES bars are held). |
| Equity variance premium and bonds (Zhou, FEDS 2010-14, read: https://www.federalreserve.gov/econres/feds/variance-risk-premia-asset-predictability-puzzles-and-macroeconomic-uncertainty.htm) | The bond predictability is for 2-6-month bills at 1-5-month holds, with "virtually zero" power for one-year holds of longer bonds. Not a ZN or ZF trade. |
| Treasury illiquidity (Goyenko, Subrahmanyam and Ukhov, *JFQA* 46(1), 2011: https://ideas.repec.org/a/cup/jfinqa/v46y2011i01p111-139_00.html, abstract) | Only off-the-run illiquidity predicts returns; on-the-run does not. Futures illiquidity is an on-the-run measure, and we hold no off-the-run data. |
| Global bond-risk factor (Dahlquist and Hasseltoft, *JIE* 90(1), 2013: https://econpapers.repec.org/RePEc:eee:inecon:v:90:y:2013:i:1:p:17-32) | The global factor "tracks US risk premia", so for US returns it is mostly the US Cochrane-Piazzesi factor, which fails in real time (Gemini #6 item 42, **unverified**). Foreign yields are INTL-1's. |
| Curve concavity as a term-premium proxy (Campbell, Sunderam and Viceira, NBER w14701, abstract read: https://www.nber.org/papers/w14701) | A level trade on the fly is the Cochrane-Piazzesi tent in another form (same real-time failure). FLY-1 trades the fly itself. |
| Gold-to-platinum ratio (Huang and Kilic, *JFE* 132(3), 2019: https://ideas.repec.org/a/eee/jfinec/v132y2019i3p50-75.html) | Predicts stock returns. The bond version (Bouri et al.) is a working paper not read here. |
| FX safe-haven or carry signals for Treasuries | No peer-reviewed lagged-return evidence found; Gemini #6 item 32 (**unverified**) gives no lagged size. XA-1 rejected FX leads at minutes. |
| SR3 option event variance | No evidence for STIR options. It would need an options cost ID, as EVP-1 does. Revisit only if EVP-1 passes and Treasury options are not tradable. |

## Suggested next steps (for Claude; none done here)

1. Ask the desk two questions before EVP-1 can be registered: can it trade ZN weekly options, and
   what does an option order cost? Write `opt-tick-v1` (or a desk option ID) into `PROCESS.md` §3.
2. Read Leippold and Matthys's published tables (the sign and size of the long- and short-maturity
   loadings) before registering POL-1. Withdraw it if the long-end sign is negative.
3. Declare the five windows in `configs/holdouts.toml` with the prior-exposure lines above. EVP-1's
   family is `options.event_variance_premium`, so it does not spend the 08:30 holdout declared by
   GK-112, ATT-1 and ANN-1.
4. Ask Codex for three things:
   - the `coi1` monthly table (CME open interest plus the CFTC burn-in);
   - the `vvr1` monthly table;
   - the `evp1` event table.

   Then the POL-1 download, and last the `sup1` security-level build.
5. In COMBO-1:
   - measure EVP-1 against FOMC-1 on FOMC Wednesdays;
   - measure the position correlation of COI-1 with INTL-1 and CYCLE-1 (expected negative);
   - measure POL-1 against SUP-1 and HLW-1, and VVR-1 against TAIL-1 and XMOM-1.
6. Add Wright and Zhou's realized equity jump mean to TAIL-1's secondary family when TAIL-1 is
   registered (ES bars are held, so no option panel is needed for that cell).
