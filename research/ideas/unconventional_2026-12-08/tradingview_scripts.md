# Open-source TradingView (and similar) scripts for Treasury futures: a scout list (2026-12-08)

Written by a Claude research scout on 2026-12-08. No returns were computed. Every statement about a
script comes from its public page, and the URL is given next to it. Author claims are quoted as
claims and are unverified.

## How this was done, and its limits

- About 35 public pages were read (TradingView script pages and tag listings, one LuxAlgo library
  page, one FMZ mirror page), plus web searches. There were no logins, no protected or invite-only
  code, no consent clicks and no bulk scraping. Two sites refused automated reads: NexusFi returned
  403, and quantifiedstrategies.com showed a bot check. Both were left alone.
- **TradingView renders Pine source in the browser.** The fetched HTML of script pages did not contain
  the code; one raw page was checked to confirm this. Every rule below therefore comes from the
  author's published description, which for open-source scripts is meant to match the code. Where
  the description leaves something out (a lookback, a threshold, which bar fires), this file says
  so. Those gaps must be filled by pre-registration, not by searching.
- **Like counts on TradingView pages come through unlabelled.** A page shows two or three numbers
  (likely boosts, comments and views). They are reported as "page shows N (unlabelled)".
- **Repo checks.** Each script was compared with `research/trials.csv`,
  `research/lit/technical_analysis/catalogue.md` (TA wave 1, IDs T/R/V/S/M/U/K/P/X/I),
  `research/lit/technical_analysis/grok/wave2.md` (wave 2, W01-W45),
  `research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md` (CP01-CP24) and
  `research/signals/PAT-2/README.md`. Repo-wide greps were also run for FVG, SMT, inventory, delta,
  COT index, Lorentzian/kNN and VSA.
- **Data we hold** (from `data/norm/v1/`): CME 1-minute and 1-second OHLCV for ZT, ZF, ZN, TN, ZB, UB,
  Z3N, TWE, ES, NQ, GC, HG, CL, 6E, 6J, SR3, GE, ZQ and others. Also daily OHLCV and settlement
  statistics (settlement, open interest), with trades and tbbo for some roots. No NYSE TICK or ADD
  breadth series was found among the roots. Legacy COT and TFF are already in use (CTACRD-1, TFF-1).

## Summary table

| # | Script (author) | Type | Treasury-specific? | Novelty vs repo |
|---|---|---|---|---|
| 1 | Cross-contract SMT divergence ([Core Convexity SMT](https://www.tradingview.com/script/Qzj8k9eW-Core-Convexity-SMT-Divergences/), [SMT 3-Way](https://www.tradingview.com/script/Q322Hy2o-SMT-Divergence-3-Way-Key-Levels-Killzones-Structure/)) applied to ZN vs ZF/ZB | indicator | pairing suggested for ZN/ZB by [MetroTrade](https://www.metrotrade.com/smt-trading-futures/) | **new** |
| 2 | ICT Silver Bullet [LuxAlgo] | indicator | no | **new** (FVG never tested) |
| 3 | Sweep + FVG Reversal [Strategy] (DoruGavrila) | strategy skeleton | no | **partly new** (variant of CP22/CP23 plus a new FVG element) |
| 4 | Overnight inventory (sl-wk) + Tatanka AMT Toolkit ON-inventory/TRAP | indicator | CME futures | **variant** of S15/S06 with a new conditioner |
| 5 | 8 Day Extended Runs / 8 Day Run Momentum (Marcn5_) | strategy | **yes, ZN1!** | **new exact rule**; family tested (W14, X01, TREND-1) |
| 6 | 4H HOD/LOD Checkpoint Analysis (lucymatos) | stats indicator | no (NQ) | **new framing**; direction content unproven |
| 7 | Inversion Fair Value Gaps [iFVG] (Zeiierman) | indicator | no | new (FVG family), underspecified |
| 8 | Open Drive (Marcn5_) | strategy | no | variant of S01/W01/W19 |
| 9 | Intermarket Flow Oscillator (fdx101) | indicator, ES/ZN default | yes (ES vs ZN) | variant of I02/XMOM-1/THR-2 |
| 10 | Daily Range Exhaustion - ADR Probability Map (AlgoForex_Officiel) | context | no | variant of V05/W27 |
| 11 | ml_vsa VSA library (Market_Logic_India) | library | no | variant of U02/U03/VOLREV-1/W37 |
| 12 | Machine Learning: Lorentzian Classification (jdehorty) | indicator | no | variant of INTRA-1/DAILYML-1 |
| 13 | COT Index (Dixon_Chai), Williams-style | indicator | covers financial futures | variant of CTACRD-1/TFF-1 |
| 14 | CM_Williams_Vix_Fix (ChrisMoody) and variants | indicator | no | variant of R06/R07 |
| 15 | NDOG/NWOG (fadi; OpenGaps library) | indicator | no | NWOG = GAP-1 tested; NDOG small variant |
| 16 | intraday_bonds (taylor_o) | stats display | **yes** (ZT/ZF/ZN/ZB) | display only; conditioner at most |
| 17 | Yield-curve regime scripts (2s10s Bull/Bear; Yield Curve Regime) | display | yes | variant of SLOPEMOM-1/EVCRV-1; conditioner |
| 18 | [KF] Multi-Duration Rate Expectations | display | yes (ZQ/ZT/ZN) | no rule; STIR work covers it |
| 19 | Seasonality: U.S. Treasuries (invincible3) | display | yes | no rule; SEAS-1..3 and calendar trials |
| 20 | Settlement-level scripts; TICK-extreme scripts; RVOL-at-time; ES-vs-ZB correlation | levels/display | mixed | already tested (S04/S05, PAT-2 L, OFI-1b, U02, SBREG-1, I01) |

The rest of the file covers each script, most promising first.

---

## 1. Cross-contract SMT divergence, applied to the Treasury strip (new)

**Sources.**
- "[Core Convexity] SMT Divergences", author monsterousfeline639, dated 16 July with the year not
  shown; open-source; the page shows 33 and 830 (unlabelled).
  <https://www.tradingview.com/script/Qzj8k9eW-Core-Convexity-SMT-Divergences/>
- "SMT Divergence 3-Way + Key Levels, Killzones & Structure", author Salah9314; description dated
  19 September, release notes 10 and 21 October; open-source; the page shows 98 and 1,633
  (unlabelled).
  <https://www.tradingview.com/script/Q322Hy2o-SMT-Divergence-3-Way-Key-Levels-Killzones-Structure/>
- MetroTrade's broker blog names ZN vs ZB as an SMT pair ("divergence in the yield curve"). It gives
  an example of ZN making a higher high while ZB fails to follow. It calls SMT a confirmation tool
  rather than a standalone signal: <https://www.metrotrade.com/smt-trading-futures/>

**What the code computes (per the descriptions).**
- Core Convexity compares the chart's root with correlated roots (NQ vs ES and YM by default, with a
  custom mode). A bearish SMT is when the primary fails to make a higher high while a correlate does.
  A bullish SMT is the mirror at lows. It scans immediate pivots and structural swings over up to
  450-500 bars. With real-time detection off, signals confirm on the candle close. Pivot lengths are
  not stated.
- The 3-Way script uses three-candle fractals "confirmed by closes back through" the level, with an
  N-of-M confirmation. It covers internal, external, previous day/week/month and session-extreme
  divergences, plus a correlation readout that mutes SMT when correlation is low. It runs on index
  futures only, and SMT is switched off on other symbols.

**Candidate rule for us (to pre-register).**
- Instruments: ZN as the traded leg, with ZF and ZB (or UB) as correlates. Front contracts,
  same-contract bars, no roll crossing.
- Bars: 5 minutes. Swing highs and lows come from the repo's ATR-zigzag pivots (catalogue G1). A
  pivot is dated at its confirmation bar, never at the extreme.
- Signal, known at the close of bar t. ZN closes above its last confirmed swing high, while ZB's
  high over the same span (from the time of ZN's prior swing high to bar t) stays below ZB's
  corresponding swing high. That is a bearish SMT, so short ZN. Mirror for lows. Variants: either
  correlate diverges, or both diverge.
- Exit: stop beyond the new ZN extreme plus one tick. Target the opposite confirmed swing, or a
  60-minute time stop; flat at 14:55. Quiet-window rule as in the TA catalogue.
- A second, cleaner hypothesis: the divergence is a curve move. Trade it as a DV01-neutral ZN-ZB (or
  ZF-ZN) curve position toward re-convergence. That isolates the curve bet from duration.

**Look-ahead traps.** Pine pivots (`ta.pivothigh(left,right)`) are known only `right` bars after
the extreme. Many SMT scripts draw the line back at the extreme, which looks prescient on a chart.
A "provisional divergence" option exists in the 3-Way script, which shows intrabar values can
change.

**Author claims.** None quantified. Core Convexity frames SMT as institutional accumulation or
distribution. 3-Way says SMT between decoupled instruments is "meaningless".

**Data.** Yes: 1-minute ZF/ZN/ZB/UB 2010-2024.

**Closest repo tests.** Cross-tenor agreement and lead-lag (REL-1 "all four tenors agree",
STIRLEAD-1, OFI-1b strip score). Curve mean reversion (FLYPCA-1, HLW-1, EVCRV-1). Single-contract
swing breaks and failed breakouts (CP22, CP23). A grep for SMT, "non-confirmation" and
"cross-contract divergence" found no Treasury study.

**Novelty: new.** No repo test conditions on one contract making a swing extreme that a neighbour
fails to confirm.

---

## 2. ICT Silver Bullet [LuxAlgo] (new: fair value gaps were never tested)

**Source.** "ICT Silver Bullet [LuxAlgo]", published 4 July 2023, updated 6 July 2023; open-source.
<https://www.tradingview.com/script/fq4wSUev/>

**What it computes (per the description).**
- Three one-hour windows, New York time: 03:00-04:00, 10:00-11:00 and 14:00-15:00.
- It records fair value gaps (FVGs) that form inside a window. An FVG that is not retraced by the
  window's end is hidden.
- Four modes: all FVGs; trend-aligned FVGs only (trend from a zigzag with a swing-length input);
  "strict", where the window-end close must be beyond the FVG's near edge; and "super-strict", where
  in addition the box must not be broken the other way and the close must be beyond the far edge.
  The page says super-strict is closest to ICT's lectures.
- Target lines (support or resistance from the previous session, either any session or the same
  type) are drawn **only after the window ends**. In strict modes they must sit at least a "Minimum
  Trade Framework" beyond the FVG edge: 40 ticks for index futures, 15 pips for FX. Otherwise they
  must sit beyond the session high or low.
- The page recommends timeframes below 15 minutes, and its examples use 3-minute bars.

**FVG definition.** The LuxAlgo page gives none. The standard three-candle definition, as stated in
the Sweep+FVG script (#3), is: bearish FVG when bar t's high is below bar t-2's low; bullish FVG
when bar t's low is above bar t-2's high.

**Candidate rule for ZN.**
- 3-minute and 5-minute bars, 10:00-11:00 ET window (super-strict).
- At 11:00, take the last qualifying bullish FVG (gap at least k × ATR(14), with k = 0.15 copied
  from #3) whose box was not broken downward and where the 11:00 close is above the box top. From
  11:00 to 12:00, rest a buy limit at the box top. Stop one tick below the box bottom. Target the
  nearest previous-session or overnight high above. Flat at 14:55. Mirror for shorts.
- Also run the 14:00-15:00 window: it overlaps FOMC 14:00 and the 15:00 settlement, so exclude FOMC
  days. 03:00-04:00 is London.

**Look-ahead trap.** Lines and FVG survival are decided only at the window end. Historical charts
look cleaner than real time, as the page's own mechanics imply. Entry must come after 11:00.

**Claims.** None quantified. The page calls the "Minimum Trade Framework" a best-case move, not a
result.

**Data.** Yes: 1-minute bars make 3-minute bars. One-second bars allow exact limit-touch checks.

**Repo.** No FVG test exists. The only mention is a raw Grok idea in `ideas/raw/grok_r3.md` (an
early GK-166 entry, "liquidity sweep plus an inverse fair-value gap"), which was not carried into
the catalogue. 10:00 ET is a data-release minute (ISM and others) and lies inside the owner's quiet
window of 09:30-10:30. The 10-11 window needs a release-day split.

**Novelty: new.** Its prior plausibility is low, but it is one of the most widely used retail
futures concepts, which is the owner's "patterns many traders use" argument.

---

## 3. Sweep + FVG Reversal [Strategy] (DoruGavrila): the best-specified SMC composite

**Source.** Author DoruGavrila, dated 2 November with the year not shown; open-source; the page shows
3,103 and 7,426 (unlabelled). <https://www.tradingview.com/script/hLeJU01Q/>

**What it computes (bearish side; the bullish side is the mirror).**
1. Context: swing points are confirmed with 3 bars on each side, and the latest swing low is above
   the prior one (an uptrend).
2. "Sweep": a bullish candle **closes** above the last swing high, with a body of at least
   0.8 × ATR(14).
3. A bearish FVG (bar high below the low of two bars earlier) of at least 0.15 × ATR appears within
   10 bars of the sweep. Only the most recent gap is kept.
4. Structure break: within 10 bars, a bearish candle with a body of at least 0.8 × ATR closes below
   the higher low, with the FVG already present. Otherwise the setup lapses. An opposite sweep
   cancels it.
5. An entry window of 20 bars, capped at the FVG bottom. The author recommends "once per bar close"
   alerts.

**Entry, stop, target: not implemented.** The author lists a limit at the FVG bottom, middle or top;
a stop above the sweep high; and a target of a fixed R multiple or the prior swing low. The page
says the script "is not yet a backtestable strategy" and has no invalidation logic.

**Candidate rule for ZN.** 5-minute and 15-minute bars. Pre-register one entry (FVG midpoint limit),
stop at the sweep high plus one tick, target at 2R or the prior swing low (report both), and a time
stop of 20 bars or 14:55. Pivots are dated at confirmation (3 bars late).

**Claims.** None. The author presents it as something to test.

**Data.** Yes.

**Repo.** CP22 (failed breakout, 2B), CP23 (swing-structure break, 1-2-3) and W12 Turtle Soup were
all rejected in PAT-2 and wave 2. The FVG requirement and the body ≥ 0.8 ATR displacement filters
are new.

**Novelty: partly new** (an FVG-filtered variant of CP22/CP23).

---

## 4. Overnight inventory: sl-wk's "Overnight inventory" and the Tatanka AMT Toolkit TRAP (variant with a new conditioner)

**Sources.**
- "Overnight inventory", author sl-wk, first published 9 June 2022, updated 27 July 2022;
  open-source; the page shows 2,192 (unlabelled).
  <https://in.tradingview.com/script/KyU8kIBI-Overnight-inventory>
- "Tatanka AMT Toolkit: Auction Market Structure", author TatankaTrading, published 2 October,
  release v1.2.4 on 16 November (year not shown); MPL 2.0; the page shows 175 and 2,423
  (unlabelled).
  <https://www.tradingview.com/script/DooQdrxQ-Tatanka-AMT-Toolkit-Auction-Market-Structure/>

**What they compute.**
- sl-wk: since July 2022, overnight inventory is the **volume traded above versus below a reference
  close** (previously a range measure). It is shown as net long or short. Overnight range and
  overnight volume are shown in standard deviations against a 20-day lookback. The reference close,
  session times and thresholds are not given on the page. It is calibrated for US index futures.
- Tatanka: overnight inventory is the **share of overnight bars that traded above or below the
  prior settlement**. If the whole overnight session sat on one side, the settlement line is marked
  a **TRAP**. The toolkit also has an 80% rule (confirmed after 60 minutes inside value), a
  late-spike base (the last 30 minutes of RTH), naked POCs and single prints.

**Candidate rule for ZN (Dalton's "inventory correction" reading; neither page states it, so this
reading is ours).**
- At 08:20 ET, compute two numbers over the Globex bars 18:00 to 08:19: (a) the share of 1-minute
  closes above the prior 15:00 settlement; (b) the volume-weighted share. Both are known at 08:19.
- If (a) = 100% (TRAP long) or (b) ≥ 0.9, short ZN, targeting the prior settlement. Exit on touch,
  or at 11:00 (S15's clock), or at 14:55. Mirror for shorts.
- Entry at 08:20, or at 08:35 after the release minute (two separate trials). Split by 08:30 release
  days.

**Data.** Yes: 1-minute volume and daily settlements.

**Repo.** S15 (fade the opening gap against the prior 15:00 close, to 11:00), S06 (overnight range
breakout), GAP-1 (weekend gap), W38 (London range), S13/S14 (80% rule and value-area open). All
were rejected. No test conditions on how one-sided the overnight trade was.

**Novelty: variant** of S15 with a new state variable. It is cheap to add.

---

## 5. 8 Day Extended Runs (Marcn5_), Treasury-specific (new exact rule; family tested)

**Sources.**
- "8 Day Extended Runs", author Marcn5_, published 1 October 2021; open-source; strategy; the page
  shows 1,293 and 5,132 (unlabelled). The only script on TradingView's ZN1! tag page:
  <https://www.tradingview.com/script/gl17fzdf-8-Day-Extended-Runs/> and
  <https://www.tradingview.com/scripts/zn1!>
- Same author, "8 Day Run - Momentum Strategy", 6 March 2023, open-source, daily:
  <https://www.tradingview.com/script/fXvKVs5J-8-Day-Run-Momentum-Strategy>
- A mirror on FMZ credits "© Marcuscor" and describes the 2021 logic:
  <https://fmz.com/strategy/435852>
- A related reading with 7 bars, "Linda Raschke 5 SMA Reversal [LuciTech]" (TradesLuci):
  <https://www.tradingview.com/script/dyiN5wv3-Linda-Raschke-5-SMA-Reversal-LuciTech/>

**What it computes (descriptions only; the readings conflict).**
- 2021 (ZN-specific): "inspired by Linda Bradford Raschke", "suited to the US T-note (ZN1!)", a
  "t-test value of 4.06". The 5-day SMA is the trend tool, and large outlier moves are said to occur
  in the trend's direction about 9-10 times a year. The exit is "sell 10 days after entry". The
  entry is not stated on the TradingView page. The FMZ mirror describes a run of more than 8 days on
  one side of the SMA, then entry on the turn after the first pullback, held 10 days.
- 2023 version: after 8 or more consecutive closes on one side of SMA(5), enter on the first close
  back through the SMA. The description is self-contradictory about direction: it says "short on
  first close above after a run below", which is a fade, and "long when price closes below after a
  run above". Exit on the first close back through the SMA.
- LuciTech: after 7 or more closes above SMA(5), buy the first close below it (labelled a
  "reversal into dynamic support"); mirror for shorts.
- A web search found no primary Raschke source for "8 closes above the 5-day SMA". Treat it as
  community lore.

**Candidate rules (both, pre-registered).** Daily ZN on 15:00 settlements, actual front contract,
no roll inside the hold.
- (H1, trend pullback) After ≥ 8 consecutive settlements above SMA5(settle), the first settlement
  below SMA5 triggers a long at that 15:00 mark (or the next session's 08:20 open). Hold 10
  sessions. Mirror for shorts.
- (H2, exhaustion fade) The same trigger traded the other way.
- The signal is known at settlement. TradingView's ZN1! daily bar uses the last trade unless the
  settlement-as-close option is set, and its continuous series may be back-adjusted. Our test uses
  actual settlements.

**Claim.** t = 4.06 (2021 page). The sample, costs and definition are not given. It is unverified.

**Data.** Yes: daily settlements 2010-2024 (ZT/ZF/ZN/ZB/UB for breadth).

**Repo.** W14 Holy Grail (ADX plus a 20-EMA pullback), X01 (60-minute trend plus a 5-minute RSI(2)
pullback), T06 (close vs SMA20), TREND-1, TSM-1 and CTA-1 at daily horizons. Grep found no "8
consecutive closes / SMA(5)" rule.

**Novelty: new exact rule.** It is in a heavily tested family, and roughly 9-10 events a year gives
low power (about 140 events in 2010-2024 on ZN). Pool the five contracts.

---

## 6. 4H HOD/LOD Checkpoint Analysis (lucymatos): conditional "extreme already in" statistics (new framing)

**Source.** Published 29 December 2025; open-source; the page shows 6,931 and 10,366 (unlabelled).
<https://www.tradingview.com/script/bI3ER6u1-4H-HOD-LOD-Checkpoint-Analysis/>

**What it computes.** Six 4-hour candles from 18:00 ET (18, 22, 02, 06, 10, 14). At each checkpoint
(22:00, 02:00, 06:00, 10:00, 14:00) it records three things for the high and for the low:
"eliminations" (how many earlier 4H highs have been exceeded by a later candle), whether the
sequence was sequential or skipped, and whether the previous candle survived. It then shows the
historical frequency that the day's high (or low) is "already in", with n. The table is built on NQ
1-minute bars from 2013 to 2025 (3,136+ days). The author warns that other instruments give wrong
numbers.

**Claims (NQ, author's).** At 10:00 with 0 eliminations: HOD in 68.9% (n=582), LOD in 73.6%
(n=785). With 3 eliminations, about 30-35%. Rules of thumb: above 75% "suggests fading the
extreme"; below 45% suggests continuation. The author claims "zero forward-looking bias".

**Candidate rule for ZN.** Rebuild the state table on ZN 2010-2018 (development only). At the 10:00
and 14:00 checkpoints, if P(HOD in | state) ≥ 0.75, short ZN on the first 5-minute close at least
X ticks below the day's high, with a stop above the HOD and an exit at 14:55. Mirror for the low. The
probabilities must be estimated on past data only, with a walk-forward table.

**Caveat.** "The high is already in" does not imply a negative drift. A late-session base rate near
70-95% is mostly a geometry fact. The test must be against the unconditional return from the same
clock.

**Data.** Yes.

**Repo.** Wave 2 records Perfiltrade's ZN location facts (where 24-hour highs form) as a fact, not a
rule. No conditional-extreme test exists.

**Novelty: new framing.** Low prior.

---

## 7. Inversion Fair Value Gaps [iFVG] (Zeiierman) (new, FVG family, underspecified)

**Source.** Author Zeiierman, dated 13 July with the year not shown; open-source; the page shows
9,064 and 10,233 (unlabelled).
<https://www.tradingview.com/script/WXQ2HbrS-Inversion-Fair-Value-Gaps-iFVG-Zeiierman/>

**What it computes.** It keeps three-candle FVGs with an ATR-adjusted minimum size, with optional
fractal and ATR filters. A gap is "broken" when price closes fully through it. If an opposite FVG
then forms within a "pairing window" of bars, the overlap becomes an iFVG (support after a broken
bearish gap, resistance after a broken bullish gap). Mitigation is at 50% or a full fill. The page
gives no default pairing window, no expiry length and no signal bar. The suggested use is to wait
for a retest of the iFVG and then confirmation.

**Candidate.** It is the same family as #2 and #3. Only worth a test if #2 or #3 shows any
diagnostic effect.

**Novelty: new,** but underspecified. Register defaults from the code if the owner reads it in a
browser.

---

## 8. Open Drive (Marcn5_) (variant of S01/W01/W19)

**Source.** Published 4 January 2023; open-source strategy; the page shows 295 and 9,844
(unlabelled). <https://in.tradingview.com/script/nyTw4KmR-Open-Drive>

**What it computes.** On 30-minute bars, after a strong move from the cash open: if price breaks the
prior 5-bar high or low by an amount equal to the prior 5-bar range, enter in that direction. Exit
after 3 bars (90 minutes). The times given are 07:00/08:00 and 13:00/14:30, with no time zone; the
rule is aimed at index futures. The author calls the entries and exits "quite naive".

**ZN rule.** The 08:20-08:50 bar (which contains 08:30 data) closes beyond the 5-bar range of the
prior 30-minute bars by at least that range. Follow it from 08:51 to 10:20.

**Repo.** S01 (08:20-08:50 opening-range breakout), W01 Stretch, W19 volatility breakout, REL-1 and
V04 range expansion. All were rejected.

**Novelty: variant.** Low priority.

---

## 9. Intermarket Flow Oscillator (fdx101): default pair ES vs ZN (variant)

**Source.** Dated 24 May with the year not shown; open-source; the page shows 25 and 770
(unlabelled). <https://www.tradingview.com/script/lFFmfacz-Intermarket-Flow-Oscillator/>

**What it computes.** A rolling z-score of log(ES/ZN), smoothed with Ehlers' 2-pole SuperSmoother.
"Velocity" is the first difference. Above zero is risk-on, below is risk-off. An "apex" triangle
prints at ±1.5 sd when velocity flips. The z window, smoother period and exact flip rule are not on
the page.

**Claims.** "Pinpoints high-probability exhaustion reversals". Marketing language with no backtest.

**ZN rule.** 60-minute bars. When z ≥ +1.5 and velocity turns negative at bar close, go long ZN
(risk-on exhausted). Mirror for shorts. Hold 1 session. A daily version: hold 5 sessions.

**Repo.** I02 (ES-ZN divergence), XMOM-1, EMR-1, THR-1/2 (60/40 rebalancing drift), FTQ-1. All were
rejected.

**Novelty: variant.**

---

## 10-20. Lower priority: variants, already-tested ideas and display-only tools

**10. Daily Range Exhaustion - ADR Probability Map** (AlgoForex_Officiel, dated 31 July with the
year not shown, open-source).
<https://www.tradingview.com/script/rH2pZylf-Daily-Range-Exhaustion-ADR-Probability-Map/>
- It shows today's range as a percentage of ADR(5/10/20) and the historical share of days above
  100/125/150%. The page says plainly that there are "no entry or exit signals".
- Possible rule: after 10:30, when ZN's RTH range is at least 125% of ADR(20), fade a new 5-minute
  extreme to 14:55.
- Repo: V05 (bar-range expansion fade), W27 (wide-IB fade), W19. A **variant**. A day-level
  conditioner at most.

**11. ml_vsa library** (Market_Logic_India, MPL 2.0, dated 24 August, updated 29 November).
<https://www.tradingview.com/script/HXOgXfMr-ml-vsa/>
- Qualitative definitions: Upthrust is a new pivot high on high volume closing near the low.
  Shakeout is the mirror. Stopping Volume is a wide down bar on very high volume closing off the
  low. Climax is volume at or above the 90th percentile on a wide bar. Thresholds are percentiles
  over a user window (example 50).
- The author says it does not repaint when gated on bar close, and says the outputs are "OHLCV-based
  proxies".
- Repo: U02/U03 volume spikes, VOLREV-1 (fade if relative volume < 0.8, follow if > 2), W37, K02
  hammer, and OFI-1b for real signed volume. A **variant**.

**12. Machine Learning: Lorentzian Classification** (jdehorty, 23 January 2023; open-source; the page
shows 38.1K, 816 and 1,285,892, unlabelled).
<https://www.tradingview.com/script/WhBzgfDu-Machine-Learning-Lorentzian-Classification/>
- Approximate nearest neighbours with Lorentzian distance on 2-5 features (RSI, WT, CCI, ADX), 8
  neighbours and 2,000 bars back. Volatility and regime filters are on by default; the ADX filter is
  off.
- The label horizon is not on the page. The author says it does not repaint after bar close. Default
  trade statistics assume mid-bar entries, which is optimistic.
- Repo: INTRA-1 (walk-forward HistGB with about 70 inputs, holdout run), DAILYML-1. A **variant**.
  Not worth a slot.

**13. COT Index** (Dixon_Chai, 30 June 2024, v2.0 on 9 December 2025, open-source).
<https://www.tradingview.com/script/FDi7l1v6-COT-Index>
- Williams min-max index of commercials' net position over 3 years (1-year and 6-month options),
  from legacy reports. Above 80 is bullish, below 20 bearish. Weekly charts only, and "not a timing
  tool".
- A related open-source script uses Briese's 5/95 thresholds: "Williams x Briese Hybrid CoT Index"
  (our fetch of its page returned 404; seen only in search results):
  <https://www.tradingview.com/script/ztTU7B7o-Williams-x-Briese-Hybrid-CoT-Index>
- Repo: CTACRD-1 (legacy non-commercial net share, code 043602), TFF-1, TFFAM-1, TFFSTIR-1. All were
  rejected. A **variant**. Commercials are close to the mirror image of non-commercials. Tuesday
  positions are released Friday, and a test must use the release date.

**14. CM_Williams_Vix_Fix** (ChrisMoody, 24 July 2014; open-source; the page shows 66.6K, 420 and
1,413,888, unlabelled).
<https://www.tradingview.com/script/og7JPrRA-CM-Williams-Vix-Fix-Finds-Market-Bottoms/>
- The page text omits the formula. A variant's search snippet gives a 22-period lookback, a 2-sd
  Bollinger band and an 85th-percentile filter:
  <https://in.tradingview.com/script/cceZWx97-Williams-VIX-For-Bottoms-DCD>
- A drawdown-from-recent-high oscillator. Repo: R06/R07/R04 oscillator fades, CVX-1. A **variant**.

**15. ICT NWOG/NDOG (fadi) and the OpenGaps library.**
<https://in.tradingview.com/script/XY0niHGg-ICT-NWOG-NDOG-Source-Code-fadi> and
<https://www.tradingview.com/script/ETDTQW1i-OpenGaps/>
- NWOG is the Friday close to Sunday open gap; NDOG is the 17:00 close to the next open. The
  "consequent encroachment" is the 50% midpoint, tracked to first touch and fill (OpenGaps, MPL 2.0,
  adapted from fadi's script).
- Repo: GAP-1 (fade the weekend reopening gap) is the NWOG test. NDOG on ZN is the 17:00-18:00
  maintenance-break gap, usually a tick or two. It is a **small variant** and unlikely to clear
  costs.

**16. intraday_bonds** (taylor_o, 4 April 2022; open-source; the page shows 86 and 3,266,
unlabelled). <https://www.tradingview.com/script/ILfrvuHD-intraday-bonds/>
- Tables for ZT/ZF/ZN/ZB: previous-hour realised volatility (annualised), its z-score over all
  history, the N-sd one-hour move in ticks, the previous hour's true range, and correlations of
  5-minute absolute returns.
- No rule. Display only. It could be a volatility conditioner, which VMDUR-1, RPV-1 and LIQ-1 already
  cover.

**17. Yield-curve regime scripts.**
- "2s10s Bull/Bear Steepener/Flattener (Intraday bars)" (ramialam95, 25 November 2025): a one-line
  description, with US02Y/US10Y as inputs.
  <https://cn.tradingview.com/script/VA2fOY4k-2s10s-Bull-Bear-Steepener-Flattener-Intraday-bars>
- "Yield Curve Regime (Pro Edition)" (SmartMoneyHour-GMB-Quant): six regimes from the sign of the
  curve change and the direction of each leg, a 50-bar z strength score, and 3-horizon confluence.
  The author states it is "not a buy/sell system".
  <https://www.tradingview.com/script/FsCkxqrz/>
- Repo: SLOPEMOM-1, SLOPEPOOL-1, EVCRV-1 and FOMCCRV-1. Conditioner only.

**18. [KF] Multi-Duration Rate Expectations** (Kanefire, 2 November 2025, open-source).
<https://www.tradingview.com/script/RmsHoja0-KF-Multi-Duration-Rate-Expectations-Indicator>
- ZQ implied rate = 100 − price. ZT/ZN use an unstated "self-calibrating sensitivity model". It
  compares front and next contracts. No rule. The page says divergences "often precede" repricing,
  with no backtest.
- Repo: ZQ-1, SEP-1 and the STIR batches cover this properly. **Skip.**

**19. Seasonality: U.S. Treasuries** (invincible3; open-source).
<https://www.tradingview.com/script/hUOjSQrZ-Seasonality-U-S-Treasuries-invincible3/>
- Daily 365-day seasonal curves for ZN (1983-2020), ZF (1989-2020) and ZB (1978-2020). No rule.
- Repo: SEAS-1..3 and many calendar trials (EOM, TAXDAY, COUPON15, HOL). **Already covered.**

**20. Already tested, listed for completeness.**
- Settlement-level scripts:
  [Settlement price](https://in.tradingview.com/script/LuYMi8j8-Settlement-price),
  [Futures Daily Settlement Prices](https://www.tradingview.com/script/llUOV2ng-Futures-Daily-Settlement-Prices),
  [Futures Settlement NeoButane](https://in.tradingview.com/script/11kS0veG-Futures-Settlement-NeoButane).
  They plot prior settlements as levels. Already tested: S04/S05, PAT-2 part L and SETREV-1.
- NYSE TICK ±1000 extreme fades:
  [TICK Indicator with Extreme Alerts](https://www.tradingview.com/script/f3expU8V/),
  [Stable MES Fakeout Alert](https://in.tradingview.com/script/O6Ax2DUI-Stable-MES-Fakeout-Alert).
  The Treasury analogue (signed volume across the five contracts, fade an extreme strip score) is
  exactly OFI-1b. We hold no NYSE TICK series.
- Time-of-day relative volume, e.g.
  [Session Relative Volume](https://www.tradingview.com/script/PCijdZHs-Session-Relative-Volume/).
  Already in U02 and VOLREV-1.
- [ES1! vs ZB1! Exponentially Weighted Correlation](https://in.tradingview.com/script/cY4OqrDU-ES1-vs-ZB1-Exponentially-Weighted-Correlation)
  (coffee-man, 13 April 2025): EW correlation with length 60 and alpha 0.1. Already in I01 and
  SBREG-1.
- Dalton open types: [LuxAlgo Open Types](https://www.luxalgo.com/library/indicator/open-types.md)
  is on LuxAlgo's Vela platform (25 March 2026), not TradingView, and publishes no thresholds (only
  "x ADR" settings). It is not mechanical as published. The family is W26, W29, S13 and S14.
- SMC structure and sweep tools (BOS/CHoCH, liquidity sweeps) are CP22, CP23 and W12, all rejected
  in PAT-2 and wave 2.

---

## Practical notes for whoever registers these

1. **Pivot dating.** SMC/ICT and SMT scripts draw swing points at the extreme. Use the catalogue's
   G1 rule: a pivot exists only from its confirmation bar. This is the most common source of
   look-ahead in these scripts.
2. **Window-end decisions.** Silver Bullet strict modes and iFVG decide validity after the window
   or pairing period. Entry may only follow that decision.
3. **`request.security` and HTF levels.** Previous-day, week and month levels and 4H checkpoints
   must come from completed periods only, i.e. TradingView's `lookahead_off` with `[1]` offsets. Our
   bar builder must match.
4. **Release clocks.** ICT windows (10:00, 14:00) and the open drive (08:20-08:50) collide with
   10:00 releases, FOMC 14:00 and the 08:30 data. Report release-day and quiet-day splits, under the
   owner's quiet-window convention.
5. **No script gives a cost-aware or out-of-sample result.** The only numeric claim on a Treasury
   script is the ZN "t-test 4.06", with no definition.
