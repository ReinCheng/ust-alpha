# Proposal: signals 15-19 (Claude scout, 2026-12-03)

A proposal for `QUEUE.md`, not yet adopted. It was written without reading any return, price or
signal-conditioned statistic. The only data checks were directory names and year partitions under
`data/`. Every citation below was checked by web search on 2026-12-03; anything that could not be
confirmed is marked **unverified**. Numbers marked "own arithmetic" are rough estimates for sizing
only.

## What the choice follows

- **Selection rules 1-5** (`QUEUE.md`), and the lesson in `CONCLUSIONS.md`. Intraday edges of
  0.01-0.1 bp do not survive the desk cost. Monthly and per-meeting trades are too sparse. The target
  (annual Sharpe 2-3, about USD 3k a day on USD 3k DV01) needs several sleeves with Sharpe near 0.5-1
  and low correlation to each other.
- **Medium frequency**: rebalanced or triggered between once a day and once a week. Each trade is held
  long enough that the expected move is at least 3x the round trip (about 0.1 bp of yield for ZN at
  the desk cost; stress about 1.4 price bp).
- **Not repeated:** GK-112, AUC-1, EOM-1, FOMC-1, ZQ-1, SEAS-1, SEAS-2, OFI-1, CRV-1, XA-1, REF-1,
  STIR-1, ATT-1, REB-1 and VOL-1.
- **Correlation with what we hold:** every proposal is either DV01-neutral (curve) or flips its sign
  with the signal. None is a fixed long on calendar days, except #19, where that exposure is named as a
  risk.

## Ranking

| rank | ID | one-line rule | category | book | trades | expected edge vs round trip |
|---|---|---|---|---|---|---|
| 15 | **CARRY-1** | Hold DV01-neutral 2s10s and 5s30s curve positions in the direction of their carry plus roll-down; rebalance weekly | Rate risk premia › Curve carry | D/E | weekly rebalance | about 10x (own arithmetic) |
| 16 | **TSM-1** | Front-end time-series momentum: the sign of the last 1-month excess return of ZT/ZF (and the SR3/Eurodollar strip) sets the position; rebalance weekly | Momentum › Policy-path trend | D/E, STIR | weekly rebalance | about 10-20x |
| 17 | **HLW-1** (= GK-401) | After a large 2-day 2-year yield impulse, fade the long end's overreaction with a DV01-neutral ZT-ZN (or ZT-ZB) curve position for 20-60 sessions | Curve and relative value › Short-rate pass-through | D | about 25-50 events a year | about 5-10x, noisy |
| 18 | **XMOM-1** | Cross-asset signal: a strong trailing ES return points to a short ZN position and a weak one to a long ZN position, vol-scaled; rebalance weekly | Cross-asset › Equity-to-bond | D/E | weekly rebalance | about 10x, low breadth |
| 19 | **ANN-1** | Macro-announcement premium: long ZN from the close before each NFP/CPI/PPI release to the close on release day, skipping FOMC and month-end days | Macro events › Announcement premium | C | about 36 a year | about 4x |

The ranking weighs, in order: evidence and mechanism, low correlation with duration beta, month-end
and FOMC, testability on data we hold, and edge per trade against cost. CARRY-1 and TSM-1 are the
strongest published premia that fit the desk. HLW-1 has a QJE mechanism but fewer events. XMOM-1 is
well published, but its signal moves slowly (12-month lookback), which gives it little breadth.
ANN-1 is the only proposal that uses the unused 08:30 holdout, but its evidence is the oldest and
its holdout has little power.

Books C, D and E only: the record so far gives no reason to expect a new intraday (A/B) signal to beat
the cost without order-book data (OFI-1F, forward).

---

## 15. CARRY-1: Treasury curve carry (DV01-neutral slope)

- **Rule (H1).** Every Friday at 15:00 ET, compute each slope's carry: the yield spread plus the
  roll-down over one week. The slopes are 2s10s (ZT vs ZN) and 5s30s (ZF vs ZB/UB), each DV01-neutral.
  Hold each slope in the direction of its carry, sized by carry divided by trailing volatility.
  Rebalance only when the target changes by more than a no-trade band. **H2** (secondary): add 1-month
  slope momentum (Brooks and Moskowitz's carry plus momentum).
- **Mechanism.** Carry is the return earned if the curve does not move. A steep curve pays term
  premium plus roll-down, and slow-moving capital leaves it only partly arbitraged.
- **Evidence.**
  - Koijen, Moskowitz, Pedersen and Vrugt, "Carry", *JFE* 127(2), 2018, 197-225 (verified):
    https://econpapers.repec.org/RePEc:eee:jfinec:v:127:y:2018:i:2:p:197-225 ; accepted manuscript
    https://research-api.cbs.dk/ws/files/57294842/lasse_heje_pedersen_et_al_carry_acceptedmanuscript.pdf .
    Reported Sharpe ratios: carry across US Treasury maturities 0.68 (CRSP 1-10y, duration-scaled,
    1971-08..2012-09), global 10y-2y slope carry 1.03, global level carry 0.52 (Table "Carry1M",
    read from the manuscript). Unusually, US-maturity carry hedges the other carry trades in liquidity
    and volatility shocks.
  - Brooks and Moskowitz, "Yield Curve Premia" (AQR working paper, 2017; verified as an NBER
    conference draft): https://conference.nber.org/conf_papers/f96333/f96333.pdf . Value, momentum
    and carry premia stay significant for level, slope and butterfly portfolios after controlling for
    the yield curve's principal components.
  - Gemini breadth #20 and catalogue #40/#43 point the same way (unverified figures).
- **Data.** We hold:
  - futures 1-minute bars `data/norm/v1/ohlcv-1m/root={ZT,ZF,ZN,TN,ZB,UB}` (2010-2026);
  - settlements `data/ref/v1/daily_stats/root=*`;
  - rolls `data/ref/v1/rolls_volume.parquet`;
  - deferred contracts `data/databento/D/ust_front2` (raw) and `data/norm/v1/definition`;
  - SOFR `data/macro/sofr.csv`.

  We do not hold a fitted yield curve to compute carry. The fix is the Federal Reserve's free daily
  nominal curve (https://www.federalreserve.gov/data/yield-curve-tables/feds200628_1.html, latest
  row 2026-11-27, about a week behind; GSW parameters). Use it point-in-time, with a one-week
  publication lag. Futures DV01 uses the same fixed per-contract convention as CRV-1 (no CTD data).
- **Holdout.** Development 2010-06..2018-12, validation 2019-01..2022-12, holdout 2023-01-01..
  2026-11-20 (weekly, about 200 weeks). CRV-1 declared the same window but never ran it (rejected),
  so no curve statistic of 2023-2026 has been computed. Not blind to: the SEAS-1, EOM-1 and FOMC-1
  holdout runs read some 2023-2026 single-contract prices.
- **Edge vs cost (own arithmetic).** A DV01-neutral 2s10s moves about 30 bp a year. At Sharpe 0.4
  that is about 12 bp a year, roughly 0.25 bp a week. Average holding is many weeks with a turnover of
  10-20% a week. Two legs at about 0.05 bp per order means each full round trip (0.2 bp) faces about
  2 bp of expected move: roughly 10x. At USD 3k DV01 per leg that is about USD 150 a day per slope.
- **Overlap.** By construction it has almost no duration beta and no calendar timing. It is the slow
  version of CRV-1's curve (which faded 60-minute moves); its sign rule is unrelated. HLW-1 (#17) can
  hold the same flattener at the same time, so the correlation must be measured in COMBO-1.
- **Risks.**
  - Curve inversions (2022-2024) flip carry, so the holdout is a hard regime.
  - Carry crashes happen in easing shocks.
  - US-only evidence is thinner than the global evidence.
  - Futures carry includes the CTD and delivery option; without CTD data that is an approximation.

## 16. TSM-1: front-end time-series momentum (policy-path trend)

- **Rule (H1).** Every Friday, set the sign of the position from the excess return of ZT (and ZF) over
  the last 21 sessions. Sizing is DV01, vol-scaled, rebalanced weekly. **H2:** the same rule on the
  SR3 strip 4-8 quarters out (Eurodollar GE before 2018-2022, spliced), which still moves when ZT is
  pinned at the zero bound.
- **Mechanism.** The Fed moves gradually and investors under-forecast how far it will go (Cieslak), so
  changes in the expected policy path are autocorrelated. The effect is strongest at short maturities.
  It is related to, but not the same as, post-FOMC drift.
- **Evidence.**
  - Sihvonen, "Yield Curve Momentum", *Review of Finance* 28(3), 2024, 805-830 (verified):
    https://econpapers.repec.org/RePEc:oup:revfin:v:28:y:2024:i:3:p:805-830. ; 2021 draft read
    (AEA 2022 programme). US 1-10y bonds, monthly 1971-08..2019-12. The past 1-month return predicts
    the next month (lookbacks of 3-12 months are not significant). Momentum coefficients fall with
    maturity. Sharpe exceeds 0.8 for short maturities after positive months. Fed target changes
    explain 31% of the effect at 2 years and 17% at 5 years, and the effect stays significant in
    months without a rate change.
  - Moskowitz, Ooi and Pedersen, "Time Series Momentum", *JFE* 104(2), 2012, 228-250 (verified):
    https://econpapers.repec.org/RePEc:eee:jfinec:v:104:y:2012:i:2:p:228-250 .
  - Hurst, Ooi and Pedersen, "A Century of Evidence on Trend-Following Investing" (2017; verified by
    search, profitable for fixed-income futures since 1985): https://fairmodel.econ.yale.edu/ec439/hurst.pdf .
  - Cieslak, "Short-Rate Expectations and Unexpected Returns in Treasury Bonds", *RFS* 31(9), 2018,
    3265-3306 (verified; mechanism): https://ideas.repec.org/a/oup/rfinst/v31y2018i9p3265-3306..html .
  - Counter-evidence: Huang, Li, Wang and Zhou, "Time Series Momentum: Is It There?", *JFE* 135(3),
    2020, 774-794 (verified): https://econpapers.repec.org/RePEc:eee:jfinec:v:135:y:2020:i:3:p:774-794 .
    Pooled TSMOM t-statistics fail a bootstrap, and the profit matches a sample-mean rule. Idea
    GK-417 adds: no long-end momentum beyond 20 days.
- **Data.** We hold ZT/ZF 1-minute bars and settlements (`data/norm/v1/ohlcv-1m/root={ZT,ZF}`
  2010-2026, `data/ref/v1/daily_stats`). Also held: GE `root=GE` 2010-2023, SR3 `root=SR3` 2018-2026,
  ZQ `root=ZQ` 2010-2026, and the FOMC calendar `configs/calendars/fomc_dates.csv`. Nothing to buy.
- **Holdout.** Development 2010-06..2018-12, validation 2019-01..2022-12, holdout 2023-01-01..
  2026-11-20. No momentum statistic of these years has been computed. The ZQ-1 holdout was never run
  (rejected). The STIR-1 holdout (SR1-ZQ spread, 2024-12..2026-10) is a different instrument pair.
  Report the holdout with and without FOMC-window days (whose ZN prices FOMC-1's holdout read).
- **Edge vs cost (own arithmetic).** The 2-year yield moved about 15 bp a year at the zero bound and
  50+ bp since 2022. Signs persist for about 4-8 weeks. At Sharpe 0.3-0.5 the expected move per
  holding is about 1-3 bp against a 0.1 bp round trip: 10-20x. ZLB years earn little, so the SR3/GE
  variant matters for the development sample.
- **Overlap.** It is directional, but its sign changes (short through 2022), so it is not a fixed
  duration bet. It is partly linked to FOMC drift (Sihvonen), so its correlation with FOMC-1 H1 must
  be measured. It is not ZQ-1's static premium.
- **Risks.**
  - Momentum crashes at policy turning points (2019, 2024 cuts).
  - The Huang et al. critique.
  - Sihvonen finds the effect asymmetric (mostly after positive months), so part of it may be the
    unconditional bond premium.
  - Splicing GE to SR3.

## 17. HLW-1 (idea GK-401): fade the long end's overreaction to short-rate impulses

- **Rule (H1).** When the 2-session change in the ZT-implied 2-year yield exceeds its trailing 90th
  percentile in absolute value, enter at session t+1's 15:00 close a DV01-neutral curve position
  against the long end's move. After a 2-year rise: long ZN (or ZB), short ZT. Hold 20 sessions
  (variants 10 and 60, declared in advance). Skip impulses inside FOMC windows (FOMC-1 territory and a
  used holdout).
- **Mechanism.** Short-rate moves shift demand for long bonds through mortgage refinancing, investors
  who extrapolate and reach-for-yield buyers, and arbitrage capital responds slowly. Long rates
  therefore overreact at high frequency, and the link weakens at 6-12 month horizons.
- **Evidence.** Hanson, Lucca and Wright, "Rate-Amplifying Demand and the Excess Sensitivity of
  Long-Term Rates", *QJE* 136(3), 2021, 1719-1781 (verified):
  https://econpapers.repec.org/RePEc:oup:qjecon:v:136:y:2021:i:3:p:1719-1781. ; NY Fed SR 810:
  https://www.newyorkfed.org/research/staff_reports/sr810 . High-frequency sensitivity has grown since
  2000. The exact reversal speed in days was not confirmed from the abstract; the paper describes
  slow, partial arbitrage over months. Related mechanism: Hanson, "Mortgage Convexity", *JFE* 113(2),
  2014 (verified): https://ideas.repec.org/a/eee/jfinec/v113y2014i2p270-299.html .
- **Data.** ZT, ZN and ZB bars and settlements (`data/norm/v1/ohlcv-1m`, `data/ref/v1/daily_stats`,
  2010-2026) and `configs/calendars/fomc_dates.csv`. All held.
- **Holdout.** Development 2010-06..2018-12, validation 2019-01..2022-12, holdout 2023-01-01..
  2026-11-20, by impulse date (about 100 holdout impulses at 25 a year). No curve-conditioned
  statistic of these years exists.
- **Edge vs cost (own arithmetic).** A 90th-percentile 2-day 2-year move is about 8-12 bp. If the
  long-end excess response (about 0.3-0.5 of that) halves over the hold, the expected curve move is
  about 1-2 bp against 0.2 bp for two legs: 5-10x. Holding-period noise is large (the 2s10s moves
  about 8 bp a month), so per-event t is small and power comes from the number of events.
- **Overlap.** It is curve, DV01-neutral and outside FOMC windows. It can line up with CARRY-1's
  flattener, and it is the opposite of momentum in curve space (TSM-1 is about the level).
- **Risks.**
  - The paper's horizon (months) is longer than a weekly sleeve.
  - Mortgage refinancing demand was dormant in 2023-2026 at high mortgage rates, which weakens the
    channel in the holdout.
  - The 90th-percentile threshold is a choice. Declare it, and count every variant.

## 18. XMOM-1: equity-to-bond cross-asset momentum

- **Rule (H1).** Every Friday, compute ES's trailing 12-month excess return (and 1-month as a
  declared variant). Hold ZN short if it is positive and long if it is negative, vol-scaled DV01,
  rebalanced weekly. **H2:** add ZN's own 12-month momentum and test whether the cross-asset part adds
  to it (PSV's main claim).
- **Mechanism.** Slow-moving capital across asset classes. Strong equity markets coincide with
  outflows from bonds and rising rate expectations that bond prices absorb slowly. Past equity returns
  therefore predict bond returns with a negative sign, and past bond returns predict equities with a
  positive sign.
- **Evidence.**
  - Pitkäjärvi, Suominen and Vaittinen, "Cross-Asset Signals and Time Series Momentum", *JFE* 136(1),
    2020, 63-85 (verified): https://research.vu.nl/en/publications/cross-asset-signals-and-time-series-momentum/ .
    It covers 20 countries. The cross-asset portfolio has a Sharpe about 45% above standard TSMOM, and
    TSMOM's alpha is insignificant once it is controlled for. **Unverified:** the US-only bond-leg
    figure and the exact lookback (summaries point to 12 months). Read the paper before
    pre-registering.
  - Gemini catalogue #29 (same paper) and #60 (Zhang 2026, equity crash risk predicting Treasuries;
    **unverified**).
- **Data.** We hold ES 1-minute bars and settlements `data/norm/v1/ohlcv-1m/root=ES` and
  `data/ref/v1/daily_stats/root=ES` (2010-2026), plus ZN (as above). Nothing to buy.
- **Holdout.** Development 2010-06..2018-12, validation 2019-01..2023-03-17, holdout
  2023-03-20..2026-11-20. This is REB-1's declared window: REB-1 was rejected before running it, and
  ES bars from 2023-03-18 on were never read. Using it for XMOM-1 means any later REB-1 follow-up
  needs a forward window; record that in `configs/holdouts.toml`.
- **Edge vs cost (own arithmetic).** A 12-month signal flips a few times a year. ZN moves about
  8 bp a week. At Sharpe 0.3 that is about 0.35 bp a week, or several bp per holding against a 0.1 bp
  round trip: about 10x. Breadth is low (few independent signals in 3.7 years), so the holdout t
  expected even if the effect is real is under 1.
- **Overlap.**
  - REB-1 links the same pair with the opposite sign at a 1-day horizon (rebalancing buys bonds after
    equity gains), so the two can be complementary.
  - XA-1 was intraday lead-lag, with no overlap.
  - Correlated with TSM-1 when equity and bond trends line up.
- **Risks.**
  - The stock-bond correlation turned positive after 2022 (Gemini catalogue #30, Hu, Jin and Pan
    2025, **unverified**), which can change the sign of the channel exactly in the holdout.
  - The US is one of 20 countries in the paper.
  - The slow signal gives few independent trades.

## 19. ANN-1: the macro-announcement premium on release days

- **Rule (H1).** Long ZN from the 15:00 settlement on the session before each Employment Situation,
  CPI or PPI release (08:30 ET) to the 15:00 settlement on release day. Skip days that are FOMC-window
  or last-3-trading-day-of-month days, so it stays separate from FOMC-1 and EOM-1. **H2:** the same in
  ZF and ZB (the premium should rise with maturity). **H3:** split by release type.
- **Mechanism.** Scheduled releases resolve macro risk. Investors demand a premium to hold duration
  through them, and the premium rises with maturity.
- **Evidence.**
  - Savor and Wilson, "How Much Do Investors Care About Macroeconomic Risk? Evidence from Scheduled
    Economic Announcements", *JFQA* 48(2), 2013, 343-375 (verified):
    https://ideas.repec.org/a/cup/jfinqa/v48y2013i02p343-375_00.html ; draft read
    https://faculty.wharton.upenn.edu/wp-content/uploads/2012/04/Draft20111128p_edited.pdf .
    Announcement minus non-announcement daily excess returns (CPI/PPI, employment, FOMC; Treasuries
    1961-2009): 5y +2.6 return bp (t 2.57), 10y +3.4 (t 2.23), 20y +4.1 (t 2.04), 30y +4.5 (t 2.02);
    1-year -0.5. Non-announcement days earn about 0.
  - Jones, Lamont and Lumsdaine, "Macroeconomic News and Bond Market Volatility", *JFE* 47(3), 1998,
    315-337 (verified): https://econpapers.repec.org/RePEc:eee:jfinec:v:47:y:1998:i:3:p:315-337 .
    PPI and employment, 1979-1995.
  - Ai, Bansal and Guo, NBER w31923 (2023; verified) review the literature and report a strong
    equity premium in 2020-2023: https://www.nber.org/papers/w31923 . No post-2010 Treasury estimate
    was found. Gemini catalogue #17 marks the bond premium "not surviving after 2015"
    (**unverified**).
- **Data.** Held: ZN/ZF/ZB settlements and bars as above, and the release calendar
  `configs/events/us_bls_0830_2009_2026.csv` (203 each of NFP, CPI and PPI) plus
  `configs/calendars/fomc_dates.csv`.
- **Holdout.** **The unused 08:30 holdout, 2024-01-01..2025-07-31** (declared for GK-112 and reused
  by ATT-1; both were rejected before running it). Development 2010-06..2018-12, validation
  2019-01..2023-12; 2025-08..2026-11 is a buffer (quick tests). Not blind to: GK-112's extract
  removed only 08:25-09:05. Other holdout runs read some close prices of those days (SEAS-1
  14:30-15:00, EOM-1 and FOMC-1 on their days). No release-day mean was ever computed on the window.
- **Edge vs cost.** 3.4 return bp on a 10-year bond is about 0.4 bp of yield, about 4x the 0.1 bp
  round trip (ZN's lower duration gives a similar yield number). About 36 trades a year, so roughly
  weekly. Own arithmetic: at USD 3k DV01 that is about USD 1.2k a trade and about USD 170 a day if
  the full-sample premium survived.
- **Overlap.** It takes duration-long exposure on about 15% of days (correlated with duration beta on
  those days). It uses the same event days as GK-112 and ATT-1, but asks about the close-to-close mean,
  not the direction of the reaction. FOMC and month-end days are excluded.
- **Risks.**
  - The evidence is 1961-2009. Post-2010 Treasury evidence is missing, and decay is likely (the
    lesson of every replicated effect so far).
  - The holdout has about 50 events with about 7 bp daily sd, so the expected t is about 0.3 even if
    the effect is real. A pass needs a large effect, and a fail is weak evidence.
  - It is a fixed long on event days: large losses in hiking years (2022).

---

## Considered and not proposed (reserves)

| idea | why not now |
|---|---|
| Primary-dealer inventory compensation (Fleming, Nguyen and Rosenberg, NY Fed SR 299, revised 2024, verified: https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr299.pdf). Issuance-driven inventory predicts next-week returns (+3.23 bp on the 10-year per USD 1bn) | Driven by auctions, so it overlaps the used AUC-1 holdout family. The paper itself reports declining compensation after the crisis. Weekly NY Fed position data (free) are not held. |
| Mortgage convexity / MBS duration (Hanson 2014 JFE, verified above; Malkhozov, Mueller, Vedolin and Venter, *RFS* 29(5), 2016, verified: https://researchonline.lse.ac.uk/id/eprint/64915) | Needs MBS duration (paid index data). A FRED mortgage-rate proxy is weak. Better used as a conditioner for HLW-1. |
| Multi-day PCA-residual butterflies (Brooks and Moskowitz; Gemini breadth #5) | Three legs at desk cost; CRV-1's lesson; edge 0.09-0.25 bp (unverified) is below 3x. |
| US-foreign 10-year spread reversion (Kim and Ochoa, FEDS 2021-001; unverified here) | Needs Bund/Gilt/JGB data that we do not hold (no Eurex). |
| Weekly variance premium (Gemini breadth #4) | VOL-1 territory, and Treasury options are not a desk instrument (`AGENTS.md`). |

## Suggested next steps (for Claude, not done here)

1. Read PSV 2020 (bond leg, lookback) and HLW 2021 (reversal horizon) in full before
   pre-registering XMOM-1 and HLW-1.
2. Download the Federal Reserve daily yield curve (free) for CARRY-1 and record its publication lag.
3. Declare the five windows in `configs/holdouts.toml` before any extract. In particular, give
   REB-1's 2023-03-20..2026-11-20 window to XMOM-1 explicitly, and the 08:30 window to ANN-1.
