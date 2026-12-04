# Proposal: signals 20-24 (Claude scout, 2026-12-04)

A proposal for `QUEUE.md`. It has not been adopted. It was written without reading any return,
price or signal-conditioned statistic. The data checks were limited to these:
- directory listings under `data/`;
- the `MANIFEST.json` of each study extract;
- the request log `data/databento/manifest.jsonl` (symbols and date spans only);
- the header row of `configs/calendars/treasury_auctions_notes_bonds.csv`.

Citations were checked on 2026-12-04, by reading the paper's text where possible. Anything not read
in the source is marked **unverified**. Numbers marked "own arithmetic" are rough sizing.

**Cost convention.** Costs use the rounded public figure of the 2026-12-03 proposal:
- about 0.05 bp of yield per order per USD 3k DV01 leg;
- about 0.1 bp per round trip per leg.

The desk table itself stays private. Verdicts are judged at USD 3k DV01 per order, with every leg
at 3k. A butterfly's belly at USD 6k counts as two legs, as in CRV-1.

## What the choice follows

- **The target needs breadth, not another variant.** The survivors are:
  - FOMC-1 H1 (long ZN around meetings);
  - EOM-1 (long ZN/ZF, last 3 days of the month);
  - OFI-1b (intraday ZF flow fade);
  - AUC-1 (intraday auction pressure).

  Two of the four are long-duration bets on calendar days. COMBO-1 found about 1.57 effective bets
  across six contracts (`research/lit/gemini_app/combining_2026-12-03.md`). That argues against
  more fixed-long ZN/ZF calendar sleeves. Each proposal below is one of three kinds:
  - DV01- and slope-neutral (#20);
  - sign-changing, with a driver no sleeve uses: foreign rates (#21), equity tail risk (#22) or
    trend inflation (#24);
  - active only on days disjoint from EOM-1 (#23).
- **Books C/D/E only.** `CONCLUSIONS.md` §2 and the Findings page say intraday A/B edges do not
  beat the desk cost without order-book data.
- **Power.** Every card's development window is 2010-06..2018-12 (8.5 years). In that window an
  annual Sharpe of about 0.51 is the smallest that reaches NW t = 1.5, whatever the frequency.
  Weekly or monthly decisions cannot shrink it, because power comes from years when signals are
  persistent. A card is L2 only if the literature's effect is clearly above 0.51.
- **Not repeated:** none of the 22 excluded IDs, and no trivial variant of them. The nearest family
  links are named in each card: FLY-1 vs CRV-1, INV-1 vs AUC-1, TAIL-1 vs XMOM-1.

## Ranking

| rank | ID | one-line rule | category › subcategory | book | level | data / extract |
|---|---|---|---|---|---|---|
| 20 | **FLY-1** | Weekly level- and slope-neutral 2s5s10s futures butterfly (ZT-ZF-ZN), long or short the belly by a value + carry composite | Curve and relative value › Curvature | D/E | **L2** | held: the CARRY-1 extract (ZT ZF ZN ZB bars, GSW, EFFR) |
| 21 | **INTL-1** | A wide US-minus-foreign 10-year yield spread (GDP-weighted Bund/JGB/Gilt) means long ZN for the next week, sized by a real-time forecast | Cross-market rates › Global yield spillover | D | **L1** | new free extract: Bundesbank, BoE and MOF Japan 10-year yields, GDP weights; GSW and ZN held |
| 22 | **TAIL-1** | High S&P 500 option-implied left-tail jump volatility at month end means long ZN for the next month | Cross-asset › Equity tail risk | E | **L1** | new extract: reduced ES option panel from held Databento settlements (2010-2026); ZN/ZF bars held |
| 23 | **INV-1** | Long ZN for the 5 sessions after each coupon settlement, sized by the primary-dealer allotment just settled (dealer inventory compensation) | Supply and flows › Dealer inventory | C/D | **L1** | held: auction calendar (`primary_dealer_accepted`, `issue_date`); FOMC-1 or AUC-1 extract for 15:00 marks |
| 24 | **CYCLE-1** | Monthly ZF position by the Cieslak-Povala cycle: the 5-year yield minus trend inflation | Rate risk premia › Duration value | E | **L1** | held GSW + free core CPI (FRED); CARRY-1 extract for ZF/ZN |

**Why this order.** Each card was weighed on four things:
1. distinctness from the four survivors;
2. evidence;
3. power;
4. time to first result.

- **FLY-1 is first.** It is the only proposal that is neutral to both level and slope by
  construction, so its correlation with FOMC-1, EOM-1, CARRY-1, HLW-1 and TSM-1 should be near zero.
  It runs on an extract we already hold. Its literature effect is above our detection floor:
  - butterfly multi-style Sharpe 1.16 (t 5.3) across countries;
  - yield-curve arbitrage Sharpe 0.52-0.76 net of costs in swaps.

  That makes it the one card fit for L2.
- **INTL-1 is second.** It brings a driver no study has touched (foreign yields), from a
  peer-reviewed paper (JFQA 2023), with free data. Two things keep it at L1:
  - its predictor is very persistent (weekly AR 0.989);
  - the paper's own t of −2.54 over 20 years scales to about 1.65 in our 8.5 years.
- **TAIL-1 is third.** It is a different driver again: equity crash risk, with out-of-sample
  evidence 2007-2018. Two things count against it:
  - it is a working paper, not a journal article;
  - it needs an ES option panel built first.
- **INV-1 is fourth.** It is the fastest to start: all data are in hand, and it trades only on days
  disjoint from EOM-1. Against it:
  - its authors report that the compensation has declined since the crisis;
  - it sits next to the auction family.
- **CYCLE-1 is fifth.** It is peer-reviewed (RFS 2015), but monthly and under-powered. It is also
  likely to share positions with INTL-1: both are long when US yields are high against an anchor.
  If both pass, they become one "duration value" sleeve.

**Start order.** It differs from the rank:
1. FLY-1 and INV-1 can start today, on held extracts.
2. INTL-1 next: a small download.
3. CYCLE-1 after it: a tiny download.
4. TAIL-1 waits for its option panel.

---

## Candidate cards (`PROCESS.md` section 1; written 2026-12-04, before any data was read)

Power is the smallest mean net effect that reaches t = 1.5 in development (2010-06..2018-12) at the
noise stated. "Literature" is what the cited paper implies for our trade.

**20 FLY-1, level- and slope-neutral futures butterfly, value + carry (ZT-ZF-ZN, weekly).**
- Question:
  - **Hypothesis.** Does a 2s5s10s butterfly in futures earn a positive net return after 2010? The
    butterfly is DV01-neutral, positioned each week by the curvature value and carry of Brooks and
    Moskowitz.
  - **Benchmarks.** (a) Zero. (b) The static fly: long belly at the development-average size, which
    isolates any unconditional curvature premium.
  - **Falsifier.** Development mean net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first curvature sleeve, with near-zero correlation to every duration and slope
    sleeve. It also answers whether curve RV pays at a horizon of weeks after CRV-1 failed at
    minutes.
- Sample:
  - 440 weekly decisions, with holds of weeks to months.
  - The composite signal persists for months, so there are about 40-60 independent position spells.
  - About 102 monthly P&L observations.
  - Minimum detectable annual Sharpe: about 0.51 (t = 1.5 over 8.5 years). Literature: 0.77 for
    value, 1.15 for carry and 1.16 for multi-style (cross-country). Detectable unless it has
    decayed by more than half.
- Portfolio fit:
  - DV01-neutral, and slope-neutral up to the 1:2:1 weighting.
  - Expected |ρ| < 0.1 with FOMC-1, EOM-1, OFI-1b and AUC-1.
  - Two links to measure first: (i) month-end index-extension buying (EOM-1) may move the belly;
    (ii) 5-year auction days cheapen the belly (AUC-1).
  - No overlap in mechanism with CARRY-1 or HLW-1 (slope) or TSM-1 (level).
  - Common stress: March 2020, when the belly dislocated, and the 2022 path repricing, when the belly
    carried the policy-path risk.
- Level: **L2**, on the fast track. Claude and Codex go first; Grok and Antigravity follow from
  `pending_studies.toml`. The holdout runs only after four studies.
- **H1 rule:**
  - **Decision clock.** 15:00 New York on the last trading day of each week.
  - **Legs.** ZT, ZF and ZN front contracts, rolled on the CARRY-1 roll dates. Fixed CTD-maturity
    proxies and durations as in the CARRY-1 extract.
  - **Fly yield.** F_t = 2·y(m_ZF) − y(m_ZT) − y(m_ZN), from GSW zero-coupon yields at those
    maturities, using the latest GSW date published before the decision (CARRY-1's
    publication-lag rule).
  - **Value.** V_t = F_t − mean(F) over the trailing 260 weeks (minimum 104).
  - **Carry.** C_t = the fly's one-month carry plus roll-down on the GSW curve: each leg's yield
    plus roll-down to m − 1/12, minus EFFR, weighted 1:2:1 by DV01.
  - **Signal.** Each part becomes a z-score over its expanding standard deviation (minimum 104
    weeks), and S_t = (z_V + z_C)/2.
  - **Position.** w_t = clip(S_t, −1, 1) units. One unit is long the ZF belly at USD 6k DV01 and
    short ZT and ZN at USD 3k each. A high fly yield means a cheap belly, so the position is long
    the belly.
  - **Trading.** Trade only when |Δw| ≥ 0.25. Hold to the next decision.
  - **Units.** P&L in yield bp per leg (price bps / fixed duration) times DV01, net of every leg's
    cost.
- Secondary (development only; every variant counted; Holm):
  1. Value only.
  2. Carry only.
  3. ZF-ZN-ZB fly (belly ZN).
  4. PCA weights (level- and slope-neutral, from the trailing 52-week covariance of weekly
     yield-equivalent changes).
  5. Monthly decisions.
  6. Value measured from the futures fly's cumulative yield-equivalent return index rather than GSW
     (avoids Svensson smoothing).
  7. Exchange ICS spreads as the legs (if the desk cost table covers them).

  Momentum is reported but not tested: Brooks and Moskowitz find none for flies.
- **Data:** the CARRY-1 extract (`data/studies/carry1/`: ZT, ZF, ZN, ZB 1-minute bars 2010-06..2022-12,
  GSW, EFFR) serves development and validation as it is. Reader `ustalpha.studies.carry1`, as TSM-1
  and HLW-1 do. The holdout needs the 2023-01..2026-11 bars, removed from the extract.
- **Windows:**
  - Development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31, holdout
    2023-01-01..2026-11-20.
  - Family `curve.curvature_value_carry`; footprint ZT, ZF, ZN 15:00 marks and GSW.
  - Prior exposure: CRV-1 declared the same window and never ran it. CARRY-1 and HLW-1 will read
    ZT/ZF/ZN marks of 2023-2026 for slope questions. No curvature or butterfly statistic of any
    year was computed beyond CRV-1's 60-minute intraday fades (2010-2022).
- **Evidence:**
  - Brooks and Moskowitz, "Yield Curve Premia" (AQR/Yale working paper, July 2017 draft, read):
    https://conference.nber.org/conf_papers/f96333/f96333.pdf . Real-time butterfly strategies
    across countries, Table IX Panel C:

    | style | Sharpe | t |
    |---|---|---|
    | value | 0.77 | 3.5 |
    | carry | 1.15 | 5.3 |
    | multi-style | 1.16 | 5.3 |
    | momentum | 0.04 | — |

    Correlation with the market is 0.06-0.13. The text reads: "Value and carry exhibit
    significantly positive return premia that are not spanned by the PC factors". Cross-country,
    not US-only.
  - Duarte, Longstaff and Yu, "Risk and Return in Fixed-Income Arbitrage: Nickels in Front of a
    Steamroller?", *RFS* 20(3), 2007, 769-811 (read):
    https://ideas.repec.org/a/oup/rfinst/v20y2007i3p769-811..html ; draft
    https://escholarship.org/uc/item/6zx6m7fp . The strategy: butterflies against a two-factor
    affine fit of the swap curve, entry at a 5 or 10 bp deviation, held up to 12 months or until
    convergence, with transaction costs, 1988-2004. All eight variants are significant: monthly
    excess returns 0.4-0.6%, Sharpe 0.52-0.76, alphas 0.36-0.82% a month.
- **Edge vs cost (own arithmetic):**
  - A 2s5s10s-type futures fly moves about 2-3 bp a week.
  - At an annual Sharpe of 0.6 and an average |w| of 0.7, expect about 0.2 bp a week. That is about
    USD 600 a week, roughly USD 120 a day at one unit.
  - A full unit round trip is 2 orders × 4 leg-units × 0.05 bp, about 0.4 bp (USD 1.2k).
  - Positions last about 10 weeks, so the edge per round trip is about 2 bp: about 5x.
  - Turnover of about 0.1 unit a week costs roughly 15-20% of gross.
  - Size can scale under the 2026-12-04 risk budget.
- **Risks:**
  - Read as a CRV-1 variant. It is not: the horizon, mechanism (slow arbitrage capital, not intraday
    liquidity) and signal (value and carry, not a 60-minute move) all differ. The review should say
    so explicitly.
  - Three legs at desk cost.
  - The belly is where policy-path news lands: FOMC and CPI days move the fly.
  - The futures' CTD maturities do not match GSW points exactly.
  - Cross-country and swap evidence may be weaker for US futures after 2010.
  - Curvature can trend for months in a hiking cycle (2022).

**21 INTL-1, US-foreign 10-year spread and next-week US yields (ZN, weekly).**
- Question:
  - **Hypothesis.** Does a wide spread between the US 10-year yield and the GDP-weighted
    German/Japanese/UK 10-year yield predict a fall in the US 10-year over the next week, after
    2010 and in futures (Kim and Ochoa)?
  - **Benchmarks.** (a) Always long ZN at the same average |size|, the unconditional duration
    premium. (b) Zero.
  - **Falsifier.** Development net ≤ 0, or NW t < 1.5, or no gain over (a).
  - **Decision.** A first cross-market rates sleeve with a driver no study uses. It also decides
    whether Eurex or ICE data (Bund/Gilt futures) are worth buying for a tradable spread later.
- Sample:
  - 440 weekly decisions.
  - The predictor is very persistent (weekly AR(1) 0.989 in the paper, half-life about 63 weeks),
    so development holds about 7 independent spread cycles.
  - Paper: univariate β = −1.67 bp per 100 bp of spread, NW(52) t −2.54, R² 0.55%, 1,043 weeks.
    Scaled to our 440 weeks, the expected t is about 1.65 if the effect is unchanged.
  - Minimum detectable weekly IC: 0.072, an annual Sharpe of about 0.51. Implied by the paper: IC
    about 0.074, annual about 0.53 gross, in-sample. Borderline.
- Portfolio fit:
  - Directional ZN with a sign that turns slowly. On FOMC-1 and EOM-1 days it shares their
    long-duration risk whenever it is long. Expected daily P&L ρ about 0.1-0.2 with each, about 0
    with OFI-1b and AUC-1.
  - Possible overlap with CYCLE-1 (#24) and TSM-1; measure it.
  - Common stress: 2022, when US yields rose faster than foreign ones, so the model may be long into
    a selloff.
- Level: **L1** (Claude and Codex; holdout declared, not run). Raise it to L2 only if development
  t ≥ 1.5 and validation does not veto.
- **H1 rule:**
  - **Spread.** At 15:00 New York on the last trading day of each week:
    S_t = y_US(10y zero, GSW, latest published date) − Σ_c w_c,t · y_c(10y), for c = Germany, Japan,
    UK.
  - **Foreign yields.** Each value is dated at least one business day before t, so it was public.
  - **Weights.** Nominal GDP in USD, two quarters back, as in the paper.
  - **Forecast.** f_t = α̂ + β̂ S_t, from an expanding OLS of weekly GSW 10-year zero changes on S.
    The burn-in runs from 2000-01 to 2010-05, the pre-window public data the paper also used; it
    re-estimates each week.
  - **Position.** w_t = clip(−f_t / σ̂_f, −1, 1) × USD 3k DV01 in ZN, long when a decline is
    forecast. σ̂_f is the expanding standard deviation of f.
  - **Trading.** Trade when |Δw| ≥ 0.25. Hold to the next Friday's 15:00 settlement.
  - **Units.** P&L in yield bp (price bps / duration) × DV01, net.
  - **Lag check.** The GSW lag of about a week is harmless at AR 0.989. The extract also records the
    same-day spread, as a check only.
- Secondary (development only; every variant counted; Holm):
  1. Trailing 156-week z-score of S instead of the regression, which is robust to secular drift.
  2. Kim and Ochoa's overnight-variance interaction (their Table 6). The variance is an EWMA of the
     weekly sum of ZN 17:00-08:00 yield-equivalent changes, half-life 25 weeks, computable from our
     1-minute bars.
  3. ZF instead of ZN.
  4. The paper's controls added: GSW forward spread, Moody's Aaa minus Treasury (FRED `DAAA`),
     near-term forward spread.
  5. Curve version: a DV01-neutral ZT-ZN flattener when S is wide. The paper finds the spread
     predicts distant forwards more than near ones.
  6. Equal country weights (the paper's Table A.2).

  Diagnostic, not counted: the weekly ZN change split into 08:30/10:00/14:00 event windows and the
  rest. The paper finds all predictability outside announcement windows.
- **Data:** new extract `intl1`:
  - [Bundesbank daily term structure](https://bundesbank.de/en/statistics/money-and-capital-markets/interest-rates-and-yields/daily-term-structure-on-listed-federal-securities-651570),
    10-year zero (series key R10XX), CSV;
  - [Bank of England daily nominal spot curve archive](https://www.bankofengland.co.uk/statistics/yield-curves);
  - [MOF Japan JGB yields since 1974](https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm)
    (`jgbcme_all.csv`), a par yield, so the zero mismatch at 10 years is stated;
  - quarterly nominal GDP in USD (FRED/OECD; series IDs fixed at extract time);
  - GSW (held: `data/curves/feds200628.csv`);
  - ZN bars (CARRY-1 extract to 2022-12; holdout bars removed).

  All free. Publication times are recorded so that every value is point-in-time.
- **Windows:**
  - Development 2010-06-07..2018-12-31. This is inside the paper's 2000-2019 sample, so it is not
    out-of-sample for the paper.
  - Validation 2019-01-01..2022-12-31 (2019 also in-sample).
  - Holdout 2023-01-01..2026-11-20, declared, not run.
  - Family `cross_market.us_foreign_spread`; footprint ZN 15:00 weekly marks.
  - Prior exposure: EOM-1, FOMC-1 and SEAS-1 holdouts read some 2023-2026 ZN 15:00 prices. No
    foreign-yield-conditioned statistic was ever computed.
- **Evidence:**
  - Kim and Ochoa, "International Yield Spillovers", FEDS 2021-001, published in *JFQA* 2023 (FEDS
    text read): https://www.federalreserve.gov/econres/feds/files/2021001pap.pdf ;
    https://www.cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/international-yield-spillovers/4770A84FF0F8E4AC20D32BE15E21C4B7 .
  - Weekly 2000-01..2019-12, Table 4:

    | specification | β (bp per 100 bp of spread) | t | R² |
    |---|---|---|---|
    | univariate | −1.67 | −2.54 | 0.55% |
    | with controls | −3.70 | −3.56 | 1.53% |
    | outside announcements, with controls | −3.50 | −4.24 | — |

  - Around announcements the spread predicts nothing (−0.04, t −0.16).
  - With the overnight-variance interaction (Table 6): −1.73 (t −1.96).
  - A one-standard-deviation spread (50 bp) maps to about 36 bp of US 10-year decline over a year.
  - Bootstrap p = 0.011 against the null of no incremental predictive power.
  - Grok's earlier check (`research/lit/gemini_app/verified_leads_2026-12-01.md` §5) agrees, and
    corrects Gemini's mis-stated version.
- **Edge vs cost (own arithmetic):**
  - A one-standard-deviation spread predicts about 0.83 bp a week. At USD 3k DV01 that is about
    USD 2.5k a week (about USD 500 a day) in-sample, or about USD 250 a day if half survives.
  - Turnover of 0.15 of size a week costs about 0.015 bp a week, against 0.4-0.8 bp of edge: about
    30-50x.
- **Risks:**
  - A persistent predictor with an in-sample constant (Stambaugh bias). The 2000-2019 secular fall
    in foreign yields may manufacture the effect.
  - Japan's yield-curve control (2016-2024) and negative Bund yields, while foreign yields were
    pinned.
  - The 2022 inflation shock (US-specific widening).
  - The JGB yield is par, not zero.
  - Only about 7 independent cycles in development.

**22 TAIL-1, equity left-tail risk and next-month Treasury returns (ZN, monthly).**
- Question:
  - **Hypothesis.** Does a high S&P 500 option-implied left-tail jump volatility at month end
    predict a higher ZN return over the next month, after 2010 and in futures (Rubin and Ruzzi)?
  - **Benchmarks.** (a) Always long ZN. (b) The same rule on the 30-day ATM implied volatility,
    which tests "tail, not volatility": the paper says the non-tail part of the VIX adds nothing.
  - **Falsifier.** Development net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A first options-implied cross-asset sleeve, driven by risk sentiment. It also
    decides whether an ES option panel is worth keeping.
- Sample:
  - About 90 non-overlapping development months after a 12-month burn-in (2011-06..2018-12).
  - ZN monthly yield sd about 20 bp.
  - Minimum detectable monthly IC: about 0.16, an annual Sharpe of about 0.55.
  - Literature: correlation with next-month returns about 0.2 (annual about 0.69, in-sample through
    2018, 2008 included). Under-powered once decay is allowed for.
- Portfolio fit:
  - Directional, long when tail risk is high.
  - Overlaps EOM-1 and FOMC-1 days whenever long: expected ρ about 0.1-0.2 with each, about 0 with
    OFI-1b and AUC-1.
  - Shares the "weak equities, long bonds" theme with XMOM-1 (12-month equity momentum, not a
    survivor); the signals differ (option-implied tail vs trailing return), so measure the overlap.
  - Common stress: 2022, when tail risk was high and bonds sold off. The stock-bond correlation had
    turned positive.
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Measure.** At the 15:00 New York settlement on the last trading day of each month, compute
    the left jump tail variation LJV_t of Bollerslev, Todorov and Xu (2015), as in Rubin and Ruzzi.
  - **Options used.** ES put settlements with 8-45 calendar days to expiry (quarterly, serial and
    end-of-month/weekly series). Strikes below F·exp(−3·σ_ATM·√τ), where F is the matching ES
    future. Interpolated to 30 days.
  - **Signal.** z_t = (LJV_t − expanding mean) / expanding sd, minimum 12 months.
  - **Position.** w_t = clip(z_t, −1, 1) × USD 3k DV01 in ZN, long when tail risk is high, held to
    the next month-end settlement.
  - **Units.** P&L in yield bp × DV01, net.
- Secondary (development only; every variant counted; Holm):
  1. ZF instead of ZN.
  2. Hold from the first trading day to the 4th-last trading day, avoiding EOM-1's window.
  3. A 25-delta ES put skew instead of LJV, which is simpler to compute.
  4. Raw LJV against its development median (sign only).
  5. Conditioned on the trailing 63-day ES-ZN return correlation being negative (the safe-haven
     regime).
- **Data:**
  - ES options: Databento GLBX `ohlcv-1d`, `statistics` and `definition`, already downloaded
    (`data/databento/E/cross_opt_main` 2010-2013 and `cross_opt_main_split` 2013-2026). Only symbols
    and spans were checked; nothing was read.
  - ES futures bars (held).
  - ZN and ZF bars (held).
  - New extract `tail1`: a reduced monthly ES option panel (the LJV inputs, ATM IV, skew), built
    like Codex's ZN option panel (`data/features/v1/zn_option_iv/`). Option rows and futures bars
    after 2022-12-31 are removed, keeping one exit price, as in VOL-1.
  - The quality of settlements for deep out-of-the-money puts must be checked first: stale and
    zero-bid settlements.
- **Windows:**
  - Development 2010-06..2018-12, by month end. This is inside the paper's 1996-2018 sample and its
    2007-07..2018-12 out-of-sample window.
  - Validation 2019-01..2022-12, after the paper's sample.
  - Holdout 2023-01..2026-10 month ends, declared, not run.
  - Family `cross_asset.equity_tail_risk`; footprint ZN month-end 15:00 marks and ES options.
  - Prior exposure:
    - EOM-1's holdout read ZN month-end 15:00 prices 2022-07..2026-10.
    - VOL-1 declared the same month-end window for a ZN-option question.
    - XMOM-1's holdout will read ES bars from 2023-03.
    - ES options were never read, and no tail-conditioned statistic was ever computed.
- **Evidence:**
  - Rubin and Ruzzi, "Equity Tail Risk in the Treasury Bond Market", arXiv 2007.05933 / Bank of Italy
    Temi di discussione 1311 (2020), a working paper (ar5iv text read):
    https://arxiv.org/abs/2007.05933 ; https://ideas.repec.org/p/bdi/wptemi/td_1311_20.html .
  - Monthly, 1996-01..2018-12. LJV from 8-45-day S&P 500 puts. The sign is positive at every
    maturity from 1 to 10 years.
  - A one-standard-deviation rise in LJV raises expected annualized excess returns by about 0.5% (1
    year) to 6.2% (10 years).
  - Significant with NW and Bauer-Hamilton bootstrap p-values. It survives the first 3 or 5 PCs and
    the Cochrane-Piazzesi and Cieslak-Povala factors.
  - Out-of-sample 2007-07..2018-12, rolling and expanding: Campbell-Thompson R²OS of 1.6-4.3%
    against the expectations hypothesis. Significant above 2 years; Clark-West p < 0.10 from 5
    years. Certainty-equivalent gains of about 80-360 bp a year against a 5-PC benchmark; none
    against a 3-PC benchmark.
  - No post-2008 split is reported.
  - The measure: Bollerslev, Todorov and Xu, "Tail Risk Premia and Return Predictability", *JFE*
    118(1), 2015, 113-134: https://ideas.repec.org/a/eee/jfinec/v118y2015i1p113-134.html .
- **Edge vs cost (own arithmetic):**
  - IC 0.2 × 20 bp gives about 4 bp a month at |z| = 1, gross. Half that is about USD 6k a month at
    USD 3k DV01, roughly USD 285 a day.
  - At most one 0.1 bp round trip a month: 20-40x.
- **Risks:**
  - A working paper, not a journal article.
  - The published effect may lean on 2008.
  - After 2021 the stock-bond correlation turned positive, so "tail risk high" may now mean "bonds
    sell off" (Hu, Jin and Pan; see verified_leads §3).
  - Settlement quality of deep out-of-the-money ES options.
  - Build effort before any result.
  - Under-powered.

**23 INV-1, dealer inventory compensation the week after coupon settlement (ZN, about twice a month).**
- Question:
  - **Hypothesis.** Do primary dealers who absorb coupon supply at settlement earn compensation
    through price appreciation over the following week (Fleming, Nguyen and Rosenberg)? Does this
    survive in futures after 2010, on days outside month-end and auction days?
  - **Benchmarks.** (a) The same 5-session long ZN on non-settlement weeks, a calendar placebo. (b)
    Zero.
  - **Falsifier.** Development net ≤ 0, or NW t < 1.5, or no gain over (a).
  - **Decision.** A supply sleeve on days disjoint from EOM-1. If it fails, a fair "the supply family
    is exhausted beyond AUC-1".
- Sample:
  - About 24 settlement clusters a year (mid-month and month-end), so about 200 non-overlapping
    5-session holds in development.
  - ZN weekly yield sd about 9 bp.
  - Minimum detectable mean: about 0.95 bp an event, an annual Sharpe of about 0.52.
  - Literature: see Evidence. The units of the paper's coefficient must be checked before a size
    can be implied.
- Portfolio fit:
  - Long ZN in the 5 sessions after the 15th and after the month-end settlement.
  - The month-end hold starts at the month-end 15:00 settlement, exactly when EOM-1 exits, so the
    two never hold the same day.
  - The mid-month hold (about the 16th to the 22nd) is far from EOM-1. Some weeks contain FOMC
    meetings: report them separately.
  - Few auctions fall in the hold weeks: the 20-year and TIPS in the third week, an occasional
    early 3-year. Expected ρ with AUC-1 about 0.
  - Same mechanism family as Lou, Yan and Zhang's multi-day auction cycle, but a different footprint
    from AUC-1's intraday auction-day trades.
- Level: **L1** (Claude only is enough; Codex if development passes). A cheap check.
- **H1 rule:**
  - **Settlement cluster.** For each coupon settlement date s (nominal fixed-coupon notes and bonds,
    `issue_date` in the auction calendar), the cluster is all auctions settling on s.
  - **Inventory.** I_s = Σ `primary_dealer_accepted` × the tenor's fixed duration, in 10-year DV01
    equivalents. It is known after each auction's results, before s.
  - **Entry.** The 15:00 settlement on s, or on the trading day before s if s is not a CME trading
    day.
  - **Size.** w = clip(I_s / expanding median of I, 0, 1.5) / 1.5 × USD 3k DV01 long ZN. The
    expanding median uses at least 24 clusters.
  - **Exit.** The 15:00 settlement 5 trading days later, truncated before the first of the month's
    last 3 trading days.
  - **Units.** P&L in yield bp × DV01, net.
- Secondary (development only; every variant counted; Holm):
  1. Total accepted (issuance) instead of dealer allotment: the paper's issuance-driven component.
  2. Tenor-matched futures (ZT for 2/3-year, ZF for 5-year, ZN for 7/10-year, UB for 20/30-year),
     each sized by its own tenor's allotment.
  3. A hold of 3 sessions.
  4. Mid-month clusters only.
  5. Month-end clusters only.
  6. Excluding hold weeks with an FOMC statement.
- **Data:**
  - `configs/calendars/treasury_auctions_notes_bonds.csv` (Treasury FiscalData: `issue_date`,
    `offering_amt`, `total_accepted`, `primary_dealer_accepted`), held.
  - ZN 15:00 marks. The FOMC-1 extract (11:00-17:00, to 2022-12) covers development and validation;
    the AUC-1 extract (09:45-16:30, to 2024-07) is an alternative.
  - Nothing to buy. FNR's weekly dealer positions (NY Fed, free) are not needed for H1.
- **Windows:**
  - Development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11, by settlement
    date. L1: declared, not run.
  - Family `supply.dealer_inventory_compensation`; footprint ZN 15:00 marks on settlement +0..+5
    sessions.
  - Prior exposure:
    - AUC-1's holdout (2024-08..2026-11) read intraday prices on auction days.
    - EOM-1's holdout read month-end 15:00 prices, which are the month-end entries here.
    - No post-settlement statistic was ever computed.
- **Evidence:**
  - Fleming, Nguyen and Rosenberg, "How Do Treasury Dealers Manage Their Positions?", *JFE* 158,
    2024, NY Fed SR 299 revised March 2024 (text read):
    https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr299.pdf ;
    https://ideas.repec.org/a/eee/jfinec/v158y2024ics0304405x24001089.html .
  - Weekly 1990-2020. The issuance-driven inventory change is 0.165 × coupon issuance. Its lag
    predicts next-week excess returns positively and significantly for every security.
  - The text reads: "a 3.23 bps increase in the 10-year note's excess return the following week"
    per USD 1bn of issuance-driven inventory.
  - Compensation has declined post-crisis, as investment funds took more of each auction.
  - **Unverified:** whether 3.23 is per USD 1bn of par or of a duration-weighted position. Taken as
    par, a typical settlement week would imply an implausibly large return. Read their Table 7
    before pre-registering.
  - Gemini catalogue #5 (unverified) says multi-day auction-cycle gains in futures fall to t −0.4..1.3
    outside month-end.
- **Edge vs cost (own arithmetic):** one 0.1 bp round trip per event. Any edge above about 0.3 bp an
  event clears 3x. The question is whether the edge exists after 2010, not cost.
- **Risks:**
  - The authors' own post-crisis decline.
  - Proximity to the auction family (AUC-1). The review must confirm this is a different question
    (next-week inventory compensation), not a re-test.
  - Month-end leakage through the entry price.
  - The unit ambiguity above.

**24 CYCLE-1, the Cieslak-Povala cycle factor and next-month returns (ZF, monthly).**
- Question:
  - **Hypothesis.** Do yields high relative to trend inflation (Cieslak and Povala's cycle) predict
    a higher next-month ZF return after 2010?
  - **Benchmarks.** (a) Always long ZF. (b) A level-only rule: the 5-year yield minus its expanding
    mean, which tests whether the trend-inflation anchor adds anything.
  - **Falsifier.** Development net ≤ 0, or NW t < 1.5, or no gain over (b).
  - **Decision.** A duration-value sleeve, the counterweight to TSM-1's momentum.
- Sample:
  - About 100 development months, non-overlapping.
  - Minimum detectable annual Sharpe: about 0.51.
  - Literature: annual-horizon R² up to about 50% in-sample and about 30% out-of-sample, figures
    from a working-paper draft (**unverified** for the published version). The 1-month-horizon
    effect is much smaller and not stated. Post-2010 is not reported.
- Portfolio fit:
  - Directional, with a sign that turns slowly.
  - Likely positive position correlation with INTL-1: both are long when US yields are high
    relative to an anchor. If development position ρ > 0.5, merge the two into one duration-value
    sleeve rather than count two.
  - Negative with TSM-1 (value against momentum), useful for the book. About 0.1-0.2 with FOMC-1
    and EOM-1, about 0 with OFI-1b and AUC-1.
  - Common stress: 2022. Trend inflation moves slowly, so the cycle was strongly positive and the
    rule was long into the selloff.
- Level: **L1** (Claude and Codex; holdout declared, not run).
- **H1 rule:**
  - **Trend inflation.** τ_t = the discounted moving average of year-on-year core CPI inflation, with
    ν = 0.9868 and 120 months (the paper's specification). Only CPI prints published before the
    decision are used.
  - **Cycle.** c_t = y_t(5y GSW zero) − (â + b̂ τ_t), from an expanding regression on GSW and CPI
    data since 1971. That public pre-window data needs no window.
  - **Signal and position.** z_t = c_t / expanding sd. w_t = clip(z_t, −1, 1) × USD 3k DV01 in ZF,
    long when yields are above trend.
  - **Timing.** Decided at the 15:00 settlement on the last trading day of the month, held one month.
- Secondary (development only; every variant counted; Holm):
  1. The paper's full cf: cycles at 1-10 years, projected on average excess returns, estimated in
     real time.
  2. ZN instead of ZF.
  3. Holding from the first trading day to the 4th-last trading day, avoiding EOM-1.
  4. ν = 0.98.
- **Data:**
  - GSW, held (`data/curves/feds200628.csv`, since 1961).
  - Core CPI (FRED `CPILFESL`; ALFRED vintages if seasonal-factor revisions matter), free and new:
    a one-file addition to an extract.
  - ZF and ZN bars: the CARRY-1 extract.
- **Windows:**
  - Development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11 by month end.
  - Family `risk_premia.duration_value_cycle`; footprint ZF month-end 15:00 marks.
  - Prior exposure: EOM-1's holdout read month-end prices. XMOM-1 computed a 12-month ZF trend
    before 2023-03. No cycle or value statistic was computed.
- **Evidence:**
  - Cieslak and Povala, "Expected Returns in Treasury Bonds", *RFS* 28(10), 2015, 2859-2901 (record
    verified; full text not read here): https://ideas.repec.org/a/oup/rfinst/v28y2015i10p2859-2901..html .
    The abstract says the factor forecasts excess returns in and out of sample and subsumes the
    Cochrane-Piazzesi factor.
  - Brooks and Moskowitz (above): level value, measured as a yield against an expected-inflation
    anchor, has a Sharpe of 0.65 (t 3.0) across countries.
  - Rubin and Ruzzi (#22) find equity tail risk significant after controlling for this factor, so
    the two are not the same signal.
- **Edge vs cost (own arithmetic):** at IC 0.15 with a ZF monthly yield sd of about 18 bp, expect
  about 2.7 bp a month at |z| = 1, gross. One 0.1 bp round trip a month: about 25x.
- **Risks:**
  - The evidence is about annual horizons in 1971-2011.
  - At the zero lower bound (2010-2015) the 5-year cycle is compressed.
  - The trend-inflation anchor lagged in 2021-2023.
  - Choices of the persistence parameter.
  - Overlap with INTL-1.

---

## Considered and not proposed (reserves)

| idea | why not now |
|---|---|
| Macro momentum (Brooks, "A Half Century of Macro Momentum", AQR 2017, read: https://www.aqr.com/insights/research/white-papers/a-half-century-of-macro-momentum) | Government-bond macro momentum earned an anemic −0.9% a year in 2010-2016 (Exhibit 3). Two of its four themes are XMOM-1 (1-year equity return) and close to TSM-1 (1-year change in the 2-year yield). |
| Primary-dealer weekly positions beyond issuance (FNR, above) | Non-issuance flow moves prices only in the same week (β4 not significant), so there is nothing to trade the week after. |
| CFTC positioning (TFF asset managers and leveraged funds) | No peer-reviewed return-predictability result was found. Fed notes describe correlation only (https://www.federalreserve.gov/econres/notes/feds-notes/why-do-mutual-funds-invest-in-treasury-futures-20240510.html). Gemini catalogue #53 (unverified) says basis trades make the two classes mirror each other (R² 0.92). |
| Pre-FOMC day −1 drift with macro attention (Pan and Peng) | A conditional cut of FOMC-1 H1's own window, and FOMC-1's holdout is spent. |
| Post-FOMC announcement drift (Brooks, Katz and Lustig) | Gemini (unverified) says the sign flipped 2010-2021. If so it is HLW-1's reversal. FOMC family. |
| "Fed put" in STIR (Cieslak and Vissing-Jorgensen, *RFS* 34(9), 2021, https://www.nber.org/papers/w26894) | It shows stock declines predict cuts, not that futures under-price them. Policy rates were pinned at zero in 2010-2015, our development years. |
| Mortgage convexity (Hanson, *JFE* 2014; Malkhozov et al., *RFS* 2016) | MBS duration is paid data. A PMMS-based proxy reduces to "yields above their recent past", the same direction as INTL-1 and CYCLE-1. It is kept as INTL-1 secondary 4's control family instead. |
| STIR curve or butterfly RV (SR3 strip) | No published evidence for the futures strip. Its cost is tick-v1, with SR3 ticks of 0.25-0.5 bp a leg (STIR-1's lesson). |
| US-foreign spread with Bund/Gilt futures as a traded pair | The cleaner trade, but it needs Eurex/ICE history we do not hold. INTL-1 decides whether to buy it. |

## Suggested next steps (for Claude; none done here)

1. Read Fleming, Nguyen and Rosenberg's Table 7 (units of the 3.23 bp) before registering INV-1.
   Read Cieslak and Povala's published tables before CYCLE-1.
2. Declare the five windows in `configs/holdouts.toml` with the prior-exposure lines above. FLY-1
   reuses CRV-1's never-run window; INTL-1, TAIL-1, INV-1 and CYCLE-1 hold L1 declarations only.
3. Ask Codex for the `intl1` download (three central-bank files and GDP) and the ES option panel for
   TAIL-1. Ask the desk whether ICS spreads (TUT, FYT, NOB) are covered by `desk-v1` for FLY-1
   secondary 7.
4. In COMBO-1, measure FLY-1's correlation with EOM-1 on month-end days and with AUC-1 on 5-year
   auction days. Measure INTL-1 against CYCLE-1 and TAIL-1 against XMOM-1 by development position
   correlation.
