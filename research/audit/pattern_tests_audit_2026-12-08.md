# Audit: how chart patterns and price-level rules were tested (2026-12-08)

Auditor: Claude (read-only). No new backtest was run. No data file was opened; only reports,
pre-registrations, trial logs (aggregates) and code were read. Nothing dated 2025 or later was read.

Purpose: list exactly how patterns and level rules were tested so far, and the gaps a fair new test
must close.

Sources read:

- `research/lit/technical_analysis/catalogue.md` (families S, K, P), `grok/wave2.md` (W01-W45).
- `research/signals/L0/batch_2026-12-07_ta.md` (wave 1), `_ta2.md` (wave 2), `_ta3.md` (daily,
  weekly, CHART-1), `_b14_passive.md` (passive retest).
- Wave 1 code and results: `src/ustalpha/ta/engine.py`, `families_b/patterns.py`, `candles.py`,
  `session.py`, `levels.py`; `L0/claude/ta_scan/` (INTERFACE.md, REPORT_b7.md, trials_b7_*.jsonl);
  `L0/codex/ta_scan/` (patterns.py, REPORT.md, trials.jsonl).
- Wave 2: `L0/claude/ta_scan2/REPORT_b8.md`; Codex wave 2 via the batch note only.
- Daily and weekly: `L0/agy/tad1/` (PHASE1.md, REPORT.md, settings.csv, results_by_setting.csv);
  `L0/claude/chart1/REPORT.md`.

Units below: yield bp per trade at USD 3k DV01, development sample 2010-06-07..2018-12-31 (TN from
2016). "Net" is after the desk cost (`desk-v1`, two orders a trade). Cost levels are not written.
t is the Newey-West t of the daily net series.

---

## 1. The common intraday test design (wave 1 and wave 2)

- **Bars.** 5, 15, 30 and 60 minutes, built from one-minute bars of the front contract, aligned to
  the hour. All hours (overnight included). Bars never span a session break. Indicators and pattern
  windows do carry across sessions and overnight, but never across a roll.
- **Contracts.** ZN decides. ZF, TN, ZB, UB are replication. No ZT, no cash, no curve spreads.
- **Trigger and fill.** A rule outputs a target position at each bar close. A change fills at the
  close of the next one-minute bar (one-minute delay), as a market order.
- **Window.** New entries only 08:20-14:30 New York. Flat by 14:55 every day. Intraday book only.
- **Variants.** "all" and "quiet" (no entries 08:00-09:00, 09:30-10:30, FOMC afternoons, auction
  windows; positions closed into those windows).
- **Size and cost.** One unit, USD 3k DV01. Desk cost, two orders per trade. No lower tier.
- **Statistics.** Per setting: trades, gross and net per trade, hit rate, daily net NW t (lag 5),
  three sub-periods, MDE.
- **Wave-1 quirk (state targets).** The target is a state, not an event. A position the rule still
  "wants" is re-opened after a forced exit or at the first open decision of the day. So a pattern
  found overnight, or before a quiet window, can be entered hours later at a stale price. This is
  why some quiet settings have *more* trades than the all-hours ones (for example ZN P01/60m: 1,596
  quiet vs 1,212 all; S01: 3,561 vs 2,134). Wave 2 fixed this ("entries are events").

## 2. Chart patterns P01-P06

### 2.1 Detection

| item | Claude build (decision) | Codex build (replication) |
|---|---|---|
| Method | Lo-Mamaysky-Wang (2000) kernel smoother on closes | same idea, own code |
| Window | rolling 38 bars (l 35 + d 3), ending at the current bar | rolling 38 bars |
| Bandwidth | leave-one-out CV on a 96-point log grid 0.25-40 bars, times 0.3 | CV on 40 points 0.1-37 bars plus a flat line, times 0.3 |
| Extrema | sign change of the kernel slope; raw extreme in +/-1 bar | same |
| Final extremum | must sit at window position 34, so detection is 3 bars after it | detection when the last turn is on the penultimate bar (about 1 bar after) |
| H&S (P01) | E3 above E1, E5; shoulders and troughs within 1.5% of their mean | same |
| Broadening (P02) | E1<E3<E5 tops, E2>E4 | same |
| Triangle (P03) | E1>E3>E5, E2<E4 (symmetric, contracting) | same |
| Rectangle (P04) | tops and bottoms each within 0.75%, tops above bottoms | same |
| Double (P05) | LMW Def. 5: first top more than 22 bars earlier, second top the highest since, within 1.5% | simpler: first and last of the five extrema more than 22 bars apart, last the more extreme |
| Flag (P06) | not LMW. 10-bar pole of at least 2 x ATR(14); 5-15 bar channel retracing at most 50%; falling bar range (OLS slope < 0); close beyond the channel | same, plus a counter-trend drift test |

Daily and weekly (TAD-1, Antigravity) ran the Claude code unchanged on 38-session and 38-week
windows of a ratio-chained continuous series.

### 2.2 Could detection see the future?

- **No look-ahead found.** Every window ends at the decision bar. The kernel, the CV bandwidth and
  the extrema use only bars inside that window. The flag uses ATR at the pole end and the current
  close. Fills are one minute later. The daily adapter builds bars only from minutes up to the
  15:00 mark and has a causality test. The kernel's right-edge bias is a noise issue, not a leak.
- **But the smoother does little intraday.** The batch amendment says the CV bandwidth "often" sat
  at the grid floor on intraday bars. At the floor, the smoother passes the raw closes. Then the
  "extrema" are bar-to-bar turns, and five of them can sit within a few bars. So a "head and
  shoulders" can be a tiny zigzag of noise.
- **The tolerances do not bind intraday.** The 1.5% and 0.75% bands are price percentages taken
  from LMW's daily stock data. On ZN, 1.5% of price is many times a normal intraday range. The
  Claude code says so: "the orderings carry the definitions". So P01, P04 and P05 are mostly
  "any five alternating swings with the right order". There is no minimum pattern height, no
  minimum width and no ATR-scaled tolerance.
- **Result: the definitions are fragile.** The two builds' trade counts differ hugely for the same
  rule (ZN, all hours, 5-minute bars): P05 12,779 vs 806; P01 9,635 vs 4,241; P06 2,488 vs 363.
  Claude's P01 and P05 fire four to six times a day on 5-minute bars. That is not what a trader
  means by a head and shoulders or a double top.

### 2.3 Trigger, entry, exit

- **Trigger.** P01, P02, P05: the detection bar itself. No neckline break. No close below the
  trough between the two tops. P03, P04: the first close beyond the last extrema (triangle) or the
  box (rectangle) within 6 bars of detection (Codex: no expiry). P06: the breakout close.
- **Entry latency.** Claude: at least 3 bars after the final swing point, plus one minute. On 60m
  bars that is 3 hours or more. Codex: about 1 bar. Plus the stale re-entries noted in section 1.
- **Exit.** 6 bars, or a close beyond the invalidation level (head, E5, outer top, back inside the
  box or channel). No measured-move target. No ATR stop. No trailing stop.
- **The 14:55 flat cuts most 30m and 60m trades.** A 60m entry at 09:00 cannot hold 6 bars before
  14:55. So the pattern's own exit rarely decides on the slower bars.
- **Daily and weekly (TAD-1).** Decide at the 15:00 mark, fill one minute later. Hold 6 sessions or
  weeks (caps 20 sessions, 12 weeks). Same triggers and invalidations.

### 2.4 Results on ZN (Claude build, all-hours variant)

Gross / net per trade in bp; t = daily net NW t.

| pattern | 5m | 15m | 30m | 60m | daily (TAD-1) | weekly (TAD-1) |
|---|---|---|---|---|---|---|
| P01 H&S | 9,635 tr; -0.006 / -0.060; t -6.2 | 4,090; -0.009 / -0.063; -2.9 | 2,612; -0.061 / -0.115; -3.0 | 1,212; +0.033 / -0.022; -0.3 | 176; -0.43 / -0.48; -0.6 | 34; +0.94 / +0.87; +0.3 |
| P02 broadening | 885; -0.007 / -0.061; -1.9 | 588; +0.024 / -0.031; -0.5 | 489; +0.069 / +0.015; +0.2 | **262; +0.270 / +0.216; +1.8** | 31; +0.03 / -0.03; -0.0 | 11; -4.97 / -5.04; -0.9 |
| P03 triangle | 884; +0.040 / -0.015; -0.4 | 438; -0.082 / -0.137; -2.1 | 184; +0.071 / +0.017; +0.1 | 139; -0.547 / -0.601; -2.6 | 26; -1.98 / -2.04; -1.1 | 6; -4.16 / -4.21; -0.4 |
| P04 rectangle | 9,953; -0.004 / -0.058; -5.8 | 4,264; -0.017 / -0.071; -3.2 | 2,686; -0.004 / -0.058; -1.6 | 1,840; -0.036 / -0.091; -1.7 | 147; +0.29 / +0.23; +0.3 | 22; +3.75 / +3.67; +0.8 |
| P05 double | 12,779; -0.012 / -0.067; -7.3 | 5,426; -0.019 / -0.073; -4.0 | 3,650; +0.039 / -0.015; -0.5 | 1,873; +0.051 / -0.004; -0.1 | 173; +0.87 / +0.81; +1.1 | 16; +4.76 / +4.69; +0.9 |
| P06 flag | 2,488; -0.052 / -0.106; -4.7 | 1,096; -0.087 / -0.141; -3.0 | 527; -0.101 / -0.156; -1.9 | 337; -0.142 / -0.197; -1.5 | 44; -0.95 / -1.02; -0.5 | 11; -10.7 / -10.8; -1.1 |

- **P02/60m/all was the best ZN setting of all 512 in both builds** (Claude t 1.84 on 262 trades;
  Codex t 2.01 on 166 trades, gross +0.399). It failed only the family test (Romano-Wolf p 0.999)
  and the MDE gate. It is not robust across contracts: Claude's gross is positive on ZF (+0.155)
  but negative on TN, ZB and UB (-0.08 to -0.16). Quiet variant: +0.056 gross, t 0.03.
- Pattern family gross on intraday bars sits within about +/-0.04 bp on every contract.
- Daily patterns: 6 of 12 ZN settings positive gross, family mean +0.04 bp. Weekly: 6 to 34 trades.

## 3. Candlesticks K01-K06

- **Definitions.** Nison. Trend context: close vs SMA(10) on each of the 5 bars before the pattern.
  "Long body" = above the mean of the prior 10 bodies (TA-Lib convention). Hammer shadow >= 2 x
  body, opposite shadow <= 0.1 x range. Doji body <= 0.1 x range after a 5-bar move >= 1.5 x ATR.
  Star and piercing/dark-cloud gaps kept strict.
- **Causality.** Context and body averages are lagged one bar. No leak found.
- **Trigger and entry.** The pattern bar's close; fill one minute later. No confirmation candle.
- **Exit.** 3 bars. No stop, no target.
- **Results (ZN, all hours).** K01-K04: 240-6,722 trades per setting, gross between -0.10 and
  +0.06, every net negative or flat (best K04/30m +0.001, t 0.02). K05 (stars): 16-61 trades.
  K06 (piercing): 0-9 trades. On a near-24-hour market the strict gaps almost never occur, so K05
  and K06 are untestable, not failed. Daily: 3-61 trades; weekly: 0-14.

## 4. Price-level rules

### 4.1 Wave 1 session levels S01-S16 (5-minute bars only)

- **Levels.** Opening range 08:20-08:50 and 10:30-11:00; initial balance 08:20-09:20; prior RTH
  high/low; overnight high/low; floor pivots (P, R1, S1); session VWAP and +/-2 sd; whole and half
  points; Market Profile 70% value area (volume spread over each minute's range); opening gap vs
  the prior 15:00 close; Fibonacci 38.2-61.8% after a 60-bar swing of 2 x ATR.
- **Causality.** Levels from completed sessions, or from complete parts of today (the opening range
  after it ends, VWAP to the bar close). No leak found.
- **Trigger.** A strict close beyond a level (breakouts), or a bar touching a level (fades).
  Fades are still market orders at the next minute's close, not resting limits at the level.
- **Exit.** Rule-specific: back inside, the opposite level, pivot P, gap fill or 11:00, 8 ticks or
  6 bars (round numbers), swing extreme or 78.6% (Fibonacci). Targets are touches; stops are closes.
- **Results (ZN, all).** 667-19,318 trades per rule. Gross -0.13 to +0.08. Positive gross: S02
  +0.063, S05 +0.066, S07 +0.078, S15 +0.040, S09 +0.017, S10 +0.019, S11 +0.021. Best net t +0.41
  (S07). Many quiet settings show stale re-entries (section 1).

### 4.2 Wave 2 practitioner levels W01-W45 (5-minute decisions)

- Crabel opening range and contraction days, Raschke and Connors, Larry Williams, Taylor, Market
  Profile day types, anchored and session VWAP, London range, Camarilla, ADX gapper, bond intraday
  momentum. Includes failed-break setups at session levels: Turtle Soup (W12), Oops (W18),
  look-above-and-fail (W23), failed IB (W26), failed ORB (W41).
- **Entries.** Many are stop orders. A stop fills at the worse of the level and the minute's open,
  plus one tick against the position. That tick is several times the desk order cost. Market-order
  entries pay no such tick. So stop-entry rules carry a cost the other rules do not.
- **Exits.** Rule-specific stops and targets (W14 target, W30 one-IB-width target, W17 midpoint
  stop). One trade per session per rule unless stated. Overnight rules cut to the same day.
- **Results (ZN).** 90 settings; 0 to 5,984 trades. 44 of 90 have gross t <= -2, none >= +2.
  Stop-entry groups are gross negative (Crabel -0.18, Williams -0.22, Taylor -0.35). Market-order
  rules are gross about zero. Best: W09/all, 11 trades.

### 4.3 Daily and weekly levels (TAD-1)

- Prior week/month high-low breakouts and rejections, weekly and monthly pivots, month-to-date and
  year-to-date anchored VWAP, round numbers on raw front prices, weekly value area, weekend gap,
  Fibonacci, 52-week high/low. 27 settings.
- ZN: 4-669 trades per setting. Family mean gross -0.12 (daily) and -0.64 (weekly). Some large
  per-trade gross figures rest on 8-24 trades (S10_weekly, S16_weekly, S17_weekly).

## 5. Other lanes

- **CHART-1.** A CNN on 20-day chart images (Jiang, Kelly and Xiu 2023), pooled ZT-UB, walk-forward
  2014-2018. ZN IC -0.028, accuracy below the always-up rate. It learned reversal. 379 trades,
  gross +0.034, net t -0.04. Images included volume; nothing else conditioned.
- **b14 passive retest.** Only R05 (CCI fade) and the 5-minute reversal were retested. No pattern
  or level rule was. Resting orders were filled mainly when price traded through them. That
  adverse selection made both rules worse than crossing.

## 6. Family-wise correction

- Wave 1: Romano-Wolf stepdown over all 512 settings per contract (82 rules x bar sizes x 2
  variants), stationary bootstrap of sessions, mean block 5, 2,000 draws. Plus Hansen SPA and BH
  (q 10%). Patterns (48 settings per contract) shared one family with 464 unrelated rules.
- Wave 2: its own 90-setting family (same method). TAD-1: 148 settings, block 10.
- Nothing was rejected anywhere. Patterns never had their own pre-registered, small family.

## 7. Positive gross that costs removed, and power

Positive gross that the desk cost turned flat or negative (ZN unless named):

- Patterns: P01/60m (+0.033 -> -0.022), P05/60m (+0.051 -> -0.004), P05/30m (+0.039 -> -0.015),
  P03/5m (+0.040 -> -0.015), P02/15m (+0.024 -> -0.031); Codex P01/30m (+0.051 -> -0.004),
  P04/60m (+0.056 -> +0.001). Other contracts: ZB P04/15m and 30m (+0.033 -> about 0), UB
  P04/30m (+0.045 -> -0.003), UB P05/60m (+0.037 -> -0.011).
- Candles: K02/30m (+0.042 -> -0.013), K04/30m (+0.056 -> +0.001), K02/60m quiet (+0.054 -> 0.000).
- Levels: S02 (+0.063 -> +0.008), S05 (+0.066 -> +0.011), S07 (+0.078 -> +0.023), S15 (+0.040 ->
  -0.015), S11 quiet (+0.051 -> -0.003).
- None of these had a gross t near the family hurdle. All are below one desk round trip or about
  one. They are the cells a lower cost tier would change. They are not evidence of an edge.

Power:

- 5m and 15m patterns: thousands of trades. Power is fine; the gross is about zero.
- 60m patterns: 139-1,873 trades. P02/60m: 0.12 a day.
- Daily patterns: 26-176 trades, MDE about 0.6-1.0 bp a trade. Weekly: 6-34 trades. Too few.
- K05, K06 and some W rules: under 70 trades. Untestable.

## 8. Gaps versus how practitioners trade patterns

1. **No confirmation.** H&S and double tops were traded at detection, not on a neckline break
   (close through the line joining the troughs). Triangles and rectangles needed only one close
   beyond the last swing. No retest entry. No "close beyond by k x ATR" filter.
2. **No volume filter.** No pattern rule checks volume on the breakout or volume drying up inside
   the pattern. Volume appears only in U rules, VWAP and value-area rules, and CHART-1 images.
3. **No pattern-based targets or stops.** Exits were 6 bars or invalidation. No measured move
   (pattern height projected from the breakout). No stop under the right shoulder or the flag low
   sized to the pattern. No trailing stop. No reward-to-risk filter.
4. **No pattern scale.** No minimum height in ATR, no minimum width in bars, no symmetry check.
   LMW's percentage bands do not bind intraday, and the kernel often did not smooth. A fair test
   needs ATR-scaled tolerances and a zigzag or pivot rule with a minimum swing size.
5. **Patterns not covered.** Triple tops and bottoms. Ascending and descending triangles (only the
   symmetric contracting triangle). Wedges (rising, falling). Pennants (the flag has no converging
   lines). Cup and handle. Trend channels and trendline breaks. Price gaps and island reversals as
   patterns (only gap fades at the open and weekend). Failed pattern breakouts ("busted" H&S,
   failed flag). Failed breakouts were tested only at session levels (W12, W18, W23, W26, W41, S05).
6. **Missing bar sizes and the wrong book for them.** No 2-hour or 4-hour bars. Also, a 60m
   pattern with a 6-bar hold is cut by the 14:55 flat. 2h and 4h patterns need a book that holds
   overnight or for one to five days, with the overnight session in the bars. Daily and weekly
   were tested, but with few trades.
7. **No conditioning.** Not tried: a pattern that forms at a key level (prior-day high/low, round
   number, VWAP, value-area edge, weekly pivot); agreement with a higher timeframe (X01-X03 did
   this for trend rules only); trend vs range regime (beyond the candle SMA context and the flag
   pole); volatility regime (ATR percentile, MOVE); time of day; event days (only excluded by the
   quiet variant); direction split for intraday (long and short were not reported apart).
8. **No lower cost tier.** Every intraday screen used the desk cost only (plus a one-tick stress on
   daily). The tier at about one third of desk-v1 was never applied. Section 7 lists the cells it
   could move. b14 shows a cheaper fill must be modelled with its adverse selection, not assumed.
9. **Inconsistent execution between rule types.** Wave 2 stop entries paid an extra tick that
   market-order entries did not. Level fades were market orders after the bar, not limits at the
   level. A fair test needs one fill model for all rules, stated before results.
10. **Stale entries in wave 1.** State targets re-opened positions after forced exits and at the
    start of the window. A new test should treat entries as events with a maximum age.
11. **Patterns hidden in a large family.** 48 pattern settings sat inside 512. A new, separately
    pre-registered pattern family (small, with a fixed count) would have a fair hurdle. The count
    must still be reported next to the 2,650 earlier settings.
12. **Readings not pinned down.** Two builds of the same catalogue gave trade counts 2x-16x apart.
    The new specification must define pivots, tolerances, trigger and expiry tightly enough that
    two independent builds agree on trade counts first.
13. **Sample already seen.** Development 2010-2018 has been read for every default pattern. Any new
    definition is written after these results. A fair test should be pre-registered now and decided
    on validation 2019-2022, which these files show was not read for any pattern or level rule.
14. **Narrow instrument set.** Outright front futures only. Patterns on ZT, cash, or curve and
    basis spreads (for example NOB, 2s10s) were not tested.

## 9. What a fair new test must fix (checklist)

- Pivot or zigzag detection with an ATR minimum swing; ATR-scaled tolerances; minimum pattern size.
- Confirmation: neckline or boundary break on a close, with a fixed expiry; optional retest entry.
- Exits: measured-move target, pattern stop, time stop. All fixed before results.
- Volume rule on the breakout bar (vs same-time-of-day median), as a pre-registered variant.
- Add triple tops/bottoms, ascending/descending triangles, wedges, pennants, channels, cup and
  handle, gaps and islands, and failed-breakout reversals of each pattern.
- Bars: 15m, 30m, 60m, 2h, 4h, daily. A multi-day book for 2h and up.
- Conditioning sets fixed in advance: at-level, higher-timeframe agreement, trend/range, volatility.
- Costs: desk-v1 and the lower tier, side by side; one fill model for every rule.
- Entries as events with an age limit. Two independent builds that match trade counts first.
- Own family per pre-registration; Romano-Wolf and SPA inside it; total count reported.
- Report trade counts and MDE per setting; do not decide on settings below a minimum trade count.
- Decide on validation 2019-2022; holdout untouched.
