# Chart patterns as practitioners trade them: an algorithmic rule catalogue (2026-12-08)

Purpose. This file turns classic chart patterns into rules that code can detect and trade on a
causal stream of bars, with no look-ahead. It is a specification, written before any
pre-registration. No return was computed for it, and no data from the repo was looked at.

Scope. 24 entries (CP01-CP24), most with a mirror image, so about 40 named patterns. Each entry
gives: (1) detection, (2) the confirmation event and the bar on which it is known, (3) entry,
direction, stop, target and time stop, (4) the practitioner's published statistics, (5) the
parameters to fix in advance (one default, at most two alternatives), (6) look-ahead traps.
Section 3 adapts everything to US Treasury futures. Section 4 says how this differs from what the
repo already tested (waves 1-2 and TA-3). Section 5 lists the sources that were actually opened.

Companion file: `chart_patterns_review_2026-12-08.md` (the evidence review, written separately).
This file is the rule book; that file is the evidence.

Plain-language note on the statistics. Almost every published pattern statistic (Bulkowski)
comes from daily US stock charts, picked by eye after the fact, and measured from the breakout
to the "ultimate" high or low, which is only known in hindsight. These numbers are not trading
returns. They are useful only to rank patterns and to set expectations (for example, that most
breakouts are re-tested). Section 2.0 explains this once; each entry then just gives the numbers.

---

## 1. Common machinery (used by every pattern)

Notation. Bars have open O, high H, low L, close C, volume V. Bar t is known at its close.
`A` is Wilder's ATR(14) on the same bar series, taken at bar t-1 when a decision is made at the
close of bar t (the repo's convention, `batch_2026-12-07_ta.md` Amendment 1). `tick` is the
contract's minimum outright tick (Section 3.1). `L` is a pattern's length in bars, from its first
pivot to its confirmation bar. `Ht` is the pattern's height (defined per pattern).

### G1. Swing points (pivots): the zigzag with an ATR threshold (default)

- Keep a running extreme. In an up leg, track the highest high since the last confirmed low.
- A swing high at that extreme is **confirmed** on the first bar whose low is at least
  `k_zz x A` below it. Mirror rule for swing lows.
- Each pivot carries two times: the bar where the extreme printed (`t_pivot`) and the bar
  where it was confirmed (`t_known`). **Code may use a pivot only at or after `t_known`.**
- Pivots alternate high, low, high. A higher high in an unconfirmed up leg replaces the
  running extreme; it never changes a pivot that is already confirmed.
- Extremes use bar highs and lows (practitioners draw patterns on highs and lows).
- Default `k_zz = 2.0`; alternatives 1.5 and 3.0.

Why: a zigzag's last leg is always provisional. TradingView's own help page says its latest
Zig Zag line "is not final" and can be redrawn (source S9). Back-tests that read the redrawn
history see pivots before they exist. The two-time rule above removes that.

Alternative swing finders (for robustness, not for selection):
- **N-bar fractal (Bulkowski's minor high/low).** A bar is a minor high if no higher high lies
  within 2 bars on each side (a 5-bar window); it is known 2 bars later. Bulkowski's own software
  waits 3 bars after a minor low before trusting it (his trendline study, S1-u). Default lag 2,
  alternative 3.
- **Kernel extrema (Lo, Mamaysky and Wang 2000).** Smooth closes in a trailing window of 38 bars
  with a Gaussian kernel; extrema where the slope of the smooth changes sign; take the actual
  price extreme within one bar. The last extremum must sit at least `d = 3` bars before the
  window's end (LMW's detection lag). LMW chose the bandwidth as 0.3 times the cross-validation
  bandwidth, after showing curves to analysts (S10). This is causal if the window ends at t.
  On intraday Treasury bars the repo found the CV bandwidth often hits the grid floor
  (`batch_2026-12-07_ta.md` Amendment 1). If used here, fix the bandwidth in bars instead
  (h = 1.5 bars default; alternatives 1.0 and 2.5) so no fit is needed.
- **Perceptually important points (PIPs).** In the trailing window [t-W+1, t], start with the two
  end points, then add, one at a time, the bar farthest from the line joining its neighbouring
  PIPs (vertical distance), until 7 PIPs exist (enough for head-and-shoulders: start, shoulder,
  armpit, head, armpit, shoulder, end). Fu, Chung, Luk and Ng (2007) compare Euclidean,
  perpendicular and vertical distances and rule-based versus template matching (S12, abstract
  only). Trap: the last PIP is the current bar, and the PIP set changes every bar. Require the
  last interior PIP to be followed by a move of `k_zz x A` away from it before use.

### G2. Lines (necklines, trendlines, boundaries)

- A line is drawn through two **confirmed** pivots. Its value at bar t is the straight-line
  extension to t.
- A pivot "touches" a line if it lies within `tau_touch x A` of it. Default `tau_touch = 0.25`;
  alternatives 0.15 and 0.5.
- "No white space" (Bulkowski: price must cross the pattern from side to side): every leg
  between touches must cover at least 60% of the distance between the two lines at that time.
  Default 0.6; alternatives 0.4 and none.
- During formation, at most one bar may close outside the boundary (a "poke"). Default 1;
  alternatives 0 and 2.

### G3. Confirmation (the breakout)

- Default: **the close of bar t is beyond the boundary by at least `b`**, with `b = 1 tick`.
  Known at the close of bar t.
- Alternatives: `b = 0.25 x A`; or two consecutive closes beyond (a time filter). Practitioners
  on stocks use a 3% price filter or a 3-day time filter (ChartSchool, S5-dt and S5-rect). A 3%
  filter has no meaning on a Treasury future (3% of a ZN price is several weeks of range), so it
  becomes an ATR or tick filter.
- A breakout seen only on a bar's high or low, with the close back inside, is **not** a
  confirmation. It is the setup for CP22 (failed breakout).

### G4. Volume

- Treasury futures volume has a strong time-of-day shape (thin overnight, spikes at 08:30).
  A plain N-bar average mixes those. Use relative volume:
  `RVOL_t = V_t / median(V at the same bar-of-day over the prior 20 sessions)`. The median must
  exclude today.
- Breakout-volume filter: `RVOL_t >= 1.5` on the confirmation bar. Alternatives 1.25 and 2.0.
  Bulkowski defines breakout volume against the prior three months on daily bars (S1-gl) and
  finds heavy breakout volume helps symmetrical triangles and falling wedges; ChartSchool asks
  for volume expansion on most breakouts, and calls it crucial for head-and-shoulders bottoms.
- Default: the filter is **off**, except where an entry marks it "on" because its sources insist
  (CP02, CP11, CP16, CP19). Both settings are reported.
- Volume-trend filter (pattern volume falling): OLS slope of RVOL over the pattern's bars < 0.
  Off by default; reported as an alternative.
- Roll weeks: volume splits across two contracts. Use the sum of both contracts' volume for RVOL,
  or switch the filter off from two sessions before the roll to one after.

### G5. Entry

- Default: decide at the close of bar t; fill at the close of the first one-minute bar after t
  (the repo's fill rule; about "next bar open" plus one minute of latency).
- Alternative 1: a stop order one tick beyond the boundary, filled on the first one-minute bar
  that trades through it, at the worse of the stop and that minute's open, plus one tick
  (the repo's wave-2 reading for stop fills). Wave 2 found stop entries cost about one tick each.
- Alternative 2 (throwback entry): after confirmation, wait up to `L/2` bars for price to return
  to the broken boundary; buy (sell) there with a limit order, filled only if price trades
  through the limit by one tick. Bulkowski reports throwbacks or pullbacks in about 55-72% of
  patterns (per-pattern numbers below) and says they hurt later performance.

### G6. Stop, target, time stop

- **Stop**: the pattern's structural level (named per entry) plus one tick. Stops run on
  one-minute bars and fill at the worse of the stop and the minute's open, plus one tick.
- **Risk cap**: if the structural stop is more than `3 x A` from the entry estimate (the
  confirmation close), skip the trade. Do not move the stop closer. Alternatives: cap 2 x A;
  no cap.
- **Target**: measured move `f x Ht` from the breakout level, as a resting limit; filled only if
  price trades through it by one tick. Default `f = 1.0` (the classic Edwards and Magee rule as
  ChartSchool states it). Alternative 1: `f` = Bulkowski's "percentage meeting price target" for
  that pattern (he multiplies the height by it; the number is fixed ex ante from his page).
  Alternative 2: no target (time stop only).
- **Time stop**: exit at the close of bar `t_confirm + L` (the pattern's own length).
  Minimum 6 bars, maximum 78 bars. Alternatives `L/2` and `2L`.
- **Session exits** (Section 3): every intraday-book position is flat at 14:55 New York, and in
  the quiet variant before each event window.

### G7. Expiry, invalidation and bookkeeping

- A pattern must confirm within `E = max(3, L/2)` bars of its last pivot's `t_known`.
  Alternatives `L` and "until invalidated".
- Before confirmation, a close beyond the pattern's invalidation level (named per entry, e.g.
  above the head of a head-and-shoulders top) voids it. A new pivot that changes the shape
  (e.g. a higher right shoulder) also voids it; the new pivot set is evaluated afresh.
- Pivots must be consecutive (no skipping pivots to make a shape fit).
- One pattern per pivot set; one trade per pattern; no re-entry on the same pattern.
- Precedence when one confirmation bar completes several shapes in the same direction: the one
  with more pivots wins (H&S > triple > double > swing break). Count the trade once.
- While a position is open in a pattern family on a contract, new signals in that family are
  ignored (default); alternative: an opposite confirmation closes and reverses.
- All pivots of a pattern must come from one contract. Pattern state resets at the roll.

### G8. Scale rule for durations

Practitioner durations are in days and weeks on daily charts. Here they are read as **bar
counts** on every bar size (5 trading days = 5 bars), the same scale-free reading the repo used
for TA-3. Defaults: minimum pattern length 10 bars, maximum 63 bars (Savin, Weller and
Zvingelis used a 63-day window from Bulkowski's average completion time; LMW used 38).
Alternatives: maximum 38 and 126.

---

## 2. The pattern entries

### 2.0 How to read the published statistics

Bulkowski's pages (thepatternsite.com) give, for bull markets on daily US stocks:
- **Rank**: overall performance rank among his patterns (1 is best).
- **Break-even failure rate**: share of patterns that do not move at least 5% after the
  breakout (S1-gl).
- **Average rise/decline**: from the open the day after the breakout to the "ultimate" high or
  low. The ultimate high is the highest peak before a 20% decline (S1-gl). This is a hindsight,
  stop-free, "perfect trade" measure.
- **Throwback/pullback rate**: share of breakouts that return to the breakout price within 30
  days.
- **Percentage meeting price target**: share that reach the full measured move.

A CMT Association article that relays Bulkowski's rectangle results (via Kirkpatrick and
Dahlquist) notes that the "viable" breakout is established after the fact (S13). So the
statistics exclude the false breakouts a causal rule must take. None of these numbers can be
carried to Treasury futures. They are listed because the task asks for them and because the
relative ordering (which patterns fail more, which re-test more) is a prior.

---

### CP01. Head-and-shoulders top (bearish reversal)

(1) Detection.
- Five consecutive confirmed pivots: LS (high), T1 (low), HD (high), T2 (low), RS (high).
- Head highest: HD > LS and HD > RS.
- Neckline: the line through T1 and T2. Head height `Ht = HD - neckline value at t_HD`.
- Size: `Ht >= 3 x A` (alternatives 2 and 4). This replaces Savin-Weller-Zvingelis's rule that
  the head stands at least 3% of price above the neckline (R8, S11), which no intraday Treasury
  pattern could meet.
- Shoulder height (SWZ R6, R7): the mean of the two shoulders' heights above the neckline lies
  between 0.25 and 0.70 of `Ht`.
- Shoulder symmetry in price: `|LS - RS| <= tau_s x Ht`, `tau_s = 0.3` (alternatives 0.2, 0.5).
  Bulkowski: shoulders peak near the same price. LMW used 1.5% of price; SWZ widened it to 4%.
- Neckline tilt: `|T1 - T2| <= tau_n x Ht`, `tau_n = 0.3` (alternatives 0.2, 0.5).
- Time symmetry (SWZ R9): each of the four gaps between pivot times is within 1.2 times the
  mean gap of that mean (so no gap is more than 2.2 times the mean).
- Length `t_RS - t_LS` between 10 and 63 bars.
- Prior trend (Bulkowski: price must have something to reverse): `LS - lowest low in the L bars
  before LS >= Ht`. On by default; alternative off.

(2) Confirmation. Boundary `B_t = max(neckline value at t, T2)`. This is Bulkowski's rule: a
close below an up-sloping neckline, or below the right armpit (T2) when the neckline slopes down
(S1-hst). Confirmed at the close of bar t when `C_t <= B_t - b`. Volume filter off (Bulkowski:
volume trends down through the pattern 61% of the time; ChartSchool: expansion on the break is
ideal, not required). Invalidation before confirmation: a close above HD.

(3) Trade. Short at G5. Stop: above RS plus one tick (our choice; alternative: above HD).
Target: breakout level minus `f x Ht` (ChartSchool: neckline-to-head distance projected from the
neckline). Time stop G6.

(4) Statistics. Bulkowski, bull market: rank 9 of 36; break-even failure 19%; average decline
16%; pullback rate 68%; 51% meet the target; over 2,800 patterns (S1-hst). Busted tops (price
falls no more than 10%, then closes above the head) gain 35% on average, single busts 67%
(S1-bhst). SWZ, S&P 500 and Russell 2000 stocks 1990-99, LMW with their modifications: little or
no profit as a stand-alone strategy, but risk-adjusted excess returns of 5-7% a year for a short
conditioned on the pattern (S11).

(5) Parameters. `k_zz` 2.0 (1.5, 3.0); `Ht/A` min 3 (2, 4); `tau_s` 0.3 (0.2, 0.5); `tau_n` 0.3
(0.2, 0.5); max length 63 (38, 126); stop at RS (HD); `f` 1.0 (0.51, none); prior-trend filter
on (off).

(6) Look-ahead traps.
- RS is known only when price has fallen `k_zz x A` from it. Before that, "the right shoulder"
  is a guess.
- LMW date the pattern at its last extremum and detect it d = 3 days later; any code that trades
  at the extremum's date looks ahead (S10).
- SWZ require a sixth extremum E6 (a minimum after the neckline cross) and measure returns three
  days after it. E6 is only known after the move. Their entry is late, not early, but copying
  "E6 exists" as a filter on the confirmation bar would look ahead (S11).
- Drawing the neckline through "the lows that make the best line" after the break.
- Using the bar's low to confirm and filling at the same bar's close.
- Bulkowski's numbers measure to the ultimate low (hindsight) and count only confirmed patterns.

### CP02. Inverse head-and-shoulders (head-and-shoulders bottom, bullish)

(1) Detection. Mirror of CP01: LS (low), P1 (high), HD (lowest low), P2 (high), RS (low). Same
tolerances, with heights measured below the neckline. Prior downtrend required.

(2) Confirmation. `B_t = min(neckline value at t, P2)`: a close above a down-sloping neckline, or
above the right armpit P2 when the neckline slopes up (S1-hsb). `C_t >= B_t + b`. **Volume
filter on** (RVOL >= 1.5 on the confirmation bar): ChartSchool says volume plays a crucial role
in bottoms and a breakout without expansion is suspect (S5-hsb). Alternative: off.

(3) Trade. Long. Stop below RS (alternative below HD). Target `B + f x Ht`. Time stop G6.

(4) Statistics. Bulkowski: rank 13 of 39; failure 11%; average rise 45%; throwback rate 65%;
71% meet the target; 3,197 patterns. Down-sloping necklines do marginally better; a left
shoulder valley higher than the right one does worse (S1-hsb).

(5) Parameters. As CP01, plus volume filter on (off; RVOL 1.25).

(6) Traps. As CP01. Also: RVOL must use only prior sessions' same-time volume.

### CP03. Double top (bearish reversal)

(1) Detection.
- Three consecutive confirmed pivots: P1 (high), V (low), P2 (high), with no higher high between.
- Depth `D = min(P1, P2) - V >= 3 x A` (alternatives 2, 4). Bulkowski asks for a valley about
  10% deep on stocks but says he often ignores it; ChartSchool asks for at least 10%.
- Equal tops: `|P1 - P2| <= tau_eq x D`, `tau_eq = 0.3` (alternatives 0.15, 0.5). This copies
  Bulkowski's ratio: tops usually within 3% against a 10% valley (S1-aadt).
- Separation `t_P2 - t_P1` between 10 and 63 bars. Bulkowski: most 2-6 weeks apart; ChartSchool:
  about a month; LMW: more than 22 days (alternative minimum 22).
- Prior uptrend into P1 of at least `D` (as CP01).
- `Ht = max(P1, P2) - V`.

(2) Confirmation. A close below the valley: `C_t <= V - b` (Bulkowski; ChartSchool). Invalidation:
a close above `max(P1, P2)` before confirmation. ChartSchool: wait for support to break with
volume expansion, and consider a 3% or 3-day filter (S5-dt). Volume filter off by default.

(3) Trade. Short. Stop: a tick above the highest peak (Bulkowski's own stop for this pattern,
with a volatility stop if that is too far; S1-aadt). Target `V - f x Ht` (ChartSchool and
Bulkowski). Time stop G6.

(4) Statistics. Bulkowski: Adam-and-Adam double tops rank 19 of 36, failure 25%, decline 15%,
pullback 64%, target 64%, 1,114 patterns; Eve-and-Eve rank 12 of 36, failure 20%, decline 16%,
pullback 65%, target 43%, 942 patterns (S1-aadt, S1-eedt). Twin peaks fail to close below the
valley about 60% of the time, so entering before confirmation loses more often than not.

(5) Parameters. `D/A` 3 (2, 4); `tau_eq` 0.3 (0.15, 0.5); min separation 10 (22); `f` 1.0 (0.43
to 0.64 by Adam/Eve type: use 0.5; none).

(6) Traps. V (the valley) is only the valley once P2 is confirmed. LMW's double top takes the
highest later maximum in the window (Definition 5, S10); that is causal only if the window ends at
the decision bar. Bulkowski's Adam/Eve split (narrow spike versus rounded top) is judged by eye;
it is not used here.

### CP04. Double bottom (bullish reversal)

(1)-(3) Mirror of CP03. Long on a close above the peak between the two lows; stop a tick below
the lowest low; target `peak + f x Ht`.

(4) Statistics. Bulkowski: Adam-and-Adam double bottoms rank 26 of 39, failure 16%, rise 39%,
throwback 67%, target 73%, 1,154 patterns; Eve-and-Eve rank 5 of 39, failure 12%, rise 50%,
throwback 65%, target 65%, 952 patterns. Buying before confirmation: 48% of the time price keeps
falling (S1-aadb, S1-eedb).

(5)-(6) As CP03. Optional Bulkowski variant (not default): a "shelf" on the right bottom as an
earlier entry; not used because "shelf" has no fixed definition.

### CP05. Triple top (bearish reversal)

(1) Detection. Five consecutive confirmed pivots P1 (high), V1, P2, V2, P3. All three peaks within
`tau_eq x D` of their mean, where `D = mean(peaks) - min(V1, V2) >= 3 x A`. Middle peak not more
than `tau_eq x D` above the others (otherwise it is CP01). Length 10-63 bars. Prior uptrend.

(2) Confirmation. A close below the lowest valley: `C_t <= min(V1, V2) - b` (Bulkowski, S1-tt).

(3) Trade. Short. Stop above the highest peak. Target `min(V1, V2) - f x (max peak - min valley)`.

(4) Statistics. Bulkowski: rank 24 of 36; failure 25%; decline 14%; pullback 66%; target 49%;
1,964 patterns. A last peak below the middle peak predicts a stronger decline (S1-tt).

(5) As CP03. (6) As CP03; the precedence rule (G7) decides between CP01, CP03 and CP05.

### CP06. Triple bottom (bullish reversal)

(1)-(3) Mirror of CP05. Bulkowski's earlier-entry variant (alternative entry): if the first rally
is higher than the second, draw a down-sloping line through the two peaks and buy a close above it.

(4) Statistics. Bulkowski: rank 12 of 39; failure 13%; rise 46%; throwback 65%; target 74%; more
than 2,500 patterns. A last valley above the second does better (S1-tb).

(5)-(6) As CP05.

### CP07. Ascending triangle (bullish bias, either breakout)

(1) Detection.
- From the last 5 to 9 consecutive confirmed pivots: at least 2 highs and at least 2 lows,
  with at least 5 touches in all (3 on one line, 2 on the other; Bulkowski).
- Flat top: every high within `tau_touch x A` of `R = max(highs)`.
- Rising bottom: the line through the first and last lows has positive slope; each low is
  higher than the one before; every low touches the line.
- White-space rule G2. Length 10-63 bars.
- `Ht = R - lowest low of the pattern` (Bulkowski's measure).
- Apex: where the two lines meet. The pattern is void if no breakout occurs before the apex.

(2) Confirmation. Up: `C_t >= R + b`. Down: `C_t <= lower line at t - b`. Both are traded by
default (the pattern does not choose the side; Bulkowski reports 63% upward). Alternative: up only.

(3) Trade. Up breakouts: stop below the last swing low inside the pattern (Bulkowski suggests any
of the minor lows on the rising side). Down breakouts: stop above `R` (Bulkowski). Target
`f x Ht` from the breakout level. Time stop G6.

(4) Statistics. Bulkowski, up/down breakouts: rank 16 of 39 / 30 of 36; failure 17% / 38%;
average 43% / 13%; throwback/pullback 64% / 63%; target 70% / 44%; over 1,400 patterns; volume
trends down at least 78% of the time; breakouts come about 64% of the way to the apex (S1-at).
ChartSchool: average length one to three months; volume expansion on the upside break preferred,
not required (S5-at).

(5) Parameters. `tau_touch` 0.25 (0.15, 0.5); min touches 5 (4, 6); directions both (up only);
volume filter off (RVOL 1.5); `f` 1.0 (0.70 up / 0.44 down; none).

(6) Traps. `R` is the maximum of highs so far; a bar that breaks `R` cannot also count as a
touch of `R`. The last low is often confirmed on the same bar as an upside break (the rally that
confirms the low is the breakout); that is allowed, but no pivot confirmed after t may be used.
Fitting lines to all highs and lows of the window by least squares, including the breakout bar,
looks ahead by one bar.

### CP08. Descending triangle (bearish bias, either breakout)

Mirror of CP07: flat bottom `S = min(lows)`, falling highs. `Ht = highest high - S`.

(4) Statistics. Bulkowski, up/down: rank 33 of 39 / 15 of 36; failure 22% / 23%; average 38% /
15%; throwback/pullback 60% / 58%; target 64% / 50%; over 1,300 patterns; upward 53% of the
time; volume recedes 78% of the time; median breakout 61-65% of the way to the apex (S1-dt).

(5)-(6) As CP07.

### CP09. Symmetrical triangle (neutral)

(1) Detection. At least 4 consecutive confirmed pivots (ChartSchool's minimum of four points),
5 touches by default. Highs strictly falling, lows strictly rising; upper slope < 0 < lower slope.
White-space rule. Length 15-63 bars (shorter than 15 bars is a pennant, CP12; ChartSchool and
Bulkowski use three weeks). `Ht` = the widest distance, first high minus first low.

(2) Confirmation. A close beyond either line by `b`. ChartSchool: the ideal break comes between
half and three quarters of the way to the apex; a break after the apex is weak (S5-st). Rule:
void at the apex. Alternative: void after 75% of the way.

(3) Trade. Either side. Stop at the last pivot on the opposite line. Target `f x Ht` from the
breakout point (ChartSchool's first method). Time stop G6.

(4) Statistics. Bulkowski, up/down: rank 36 of 39 / 34 of 36; failure 25% / 37%; average 34% /
12%; throwback/pullback 62% / 65%; target 58% / 36%; over 3,000 patterns; upward 60%; breakout 74%
of the way to the apex; heavy breakout volume (above the 30-day average) does better (S1-st).
ChartSchool cites Edwards and Magee: roughly 75% of symmetrical triangles are continuations.

(5) Parameters. Min pivots 4 (5, 6); void at apex (75%); volume filter off (RVOL 1.5).

(6) Traps. As CP07. LMW's triangle (TTOP/TBOT) is defined only by the order of five extrema; the
repo's P03 traded the first close beyond the last two extrema within 6 bars. Here the boundary is
the line extended to t, and the stop and target come from the pattern.

### CP10. Rectangle (trading-range breakout), tops and bottoms

(1) Detection.
- At least 2 highs and 2 lows among consecutive confirmed pivots; 5 touches by default.
- All highs within `tau_rect x Ht` of their mean; all lows likewise; `tau_rect = 0.15`
  (alternatives 0.1, 0.25). LMW use 0.75% of price, which never binds intraday.
- Lowest high above highest low (LMW). `Ht = mean(highs) - mean(lows) >= 3 x A`.
- Length 15-126 bars (ChartSchool: under three weeks is a flag; ideally three months).
- "Top" or "bottom" by the prior trend (up or down into the pattern).

(2) Confirmation. `C_t >= max(highs) + b` (long) or `C_t <= min(lows) - b` (short). ChartSchool:
on a closing basis; some traders add 3%, three-day or volume filters (S5-rect).

(3) Trade. Stop at the rectangle's midline (our choice; alternative: the far side, which the risk
cap will often veto). Target `f x Ht` from the broken side (Bulkowski adds it to the top line or
subtracts it from the bottom line). Time stop G6.

(4) Statistics. Bulkowski rectangle tops, up/down: rank 4 of 39 / 32 of 36; failure 15% / 34%;
average 51% / 13%; throwback/pullback 66% / 64%; target 78% / 54%; upward 63% (S1-rt). Rectangle
bottoms: rank 8 of 39 / 14 of 36; failure 15% / 24%; average 48% / 16%; throwback/pullback 64% /
66%; target 79% / 55%; upward 59% (S1-rb). A partial rise (a swing high that turns down before
reaching the top) predicts a downward breakout 75% of the time; a partial decline predicts an
upward breakout 77-79% of the time.

(5) Parameters. `tau_rect` 0.15 (0.1, 0.25); stop midline (far side); `f` 1.0 (0.78 / 0.54;
none). Alternative mode, reported separately: Bulkowski's "partial rise/decline" anticipation
(enter when the partial pivot is confirmed, stop beyond it, target the far boundary).

(6) Traps. As CP07. The range's edges are the extremes of confirmed pivots only; a range "high"
that is the running high of an unconfirmed leg is not a boundary yet.

### CP11. Flags, bull and bear (continuation)

(1) Detection.
- Pole: the last confirmed zigzag leg P0 -> P1 with `|P1 - P0| >= 4 x A` (alternatives 3, 6)
  lasting at most 15 bars. ChartSchool: a sharp move on heavy volume; Bulkowski: unusually steep.
- Flag: the bars after P1, 4 to 15 bars long (Bulkowski: under three weeks; ChartSchool: one to
  twelve weeks, ideally one to four).
- Fit lines to the flag's highs and to its lows (OLS on the bars). Parallel: slopes differ by at
  most 30% of the larger one, or both within `0.05 x A` per bar of zero. Slope flat or against
  the pole (a bull flag tilts down; Bulkowski finds a down-tilting flag after a rise does best).
- Retracement at most 50% of the pole (alternative 38%). Tight: no bar closes outside the lines
  (G2 poke rule) and flag height at most half the pole.
- `Ht` = pole length `|P1 - P0|`.

(2) Confirmation. Bull: a close above the upper flag line at t plus `b`. **Volume filter on**
(ChartSchool: heavy pole volume, contraction in the flag, expansion on the break). Alternative
confirmation (Bulkowski's newer rule for high-and-tight flags): a close above the flag's highest
high, which is usually the pole top P1; he says line breaks fail too often (S1-htf).
Invalidation: a close below the flag's low (bull).

(3) Trade. Follow the pole. Stop a tick beyond the flag's far extreme. Target: breakout level
plus `f x Ht` (ChartSchool: pole length applied to the break). Time stop: pole duration plus
flag duration (Bulkowski's half-staff observation: the move after a pennant takes about as long
as the move before it). Alternatives `L` and `2L`.

(4) Statistics. Bulkowski flags (measured on the short-term swing, so not ranked): failure 44% /
45% (up/down); average 9% / 8%; target 46% / 46%; upward 60%; volume trends down 74-77% (S1-fl).
High-and-tight flags (a rise of at least 90% in two months, then a pause): rank 30 of 39; failure
15%; rise 39%; throwback 67%; 82% meet a half-height target (S1-htf).

(5) Parameters. Pole `4 x A` (3, 6); flag 4-15 bars (4-10, 4-25); retrace 50% (38%);
confirmation line (flag high); volume on (off); `f` 1.0 (0.5; none).

(6) Traps. The pole's end P1 is confirmed only after the flag has already dropped `k_zz x A`; with
a deep flag that is fine, with a shallow flag P1 is never confirmed. So the pole end is taken as
the running extreme of the leg, frozen once the flag has lasted 4 bars without a new extreme.
That rule is causal; using the leg's final high, found later, is not. Fitting flag lines with the
breakout bar included looks ahead.

### CP12. Pennants (continuation)

(1) As CP11, but the consolidation is a small symmetrical triangle: upper slope < 0 < lower
slope, at least 4 pivots or, if pivots are too few at `k_zz`, lines fitted to bar highs and lows
with falling bar range. 4-15 bars.

(2)-(3) As CP11, continuation side only (alternative: both sides).

(4) Statistics. Bulkowski (short-term swing): failure 54% / 54%; average 7% / 6%; target 35% / 32%;
upward 57%; volume down 86% of the time; pennants that tilt with the trend do worse (S1-pn).

(5)-(6) As CP11.

### CP13. Rising wedge (bearish bias, either breakout)

(1) Detection. Both lines slope up and converge (lower slope > upper slope > 0). At least 5
touches (3 + 2). Length 15-126 bars (Bulkowski: at least three weeks, else a pennant; ChartSchool:
usually three to six months). White space and poke rules G2. `Ht` = highest peak - lowest valley.

(2) Confirmation. Down: a close below the lower line minus `b` (Bulkowski: downward 60%).
Alternative (ChartSchool): wait for a close below the previous reaction low. Up breakouts are also
confirmed on a close above the upper line (traded by default; alternative: down only).

(3) Trade. Down: stop above the last swing high in the wedge; target the lowest valley in the
pattern (Bulkowski's first target), alternative `f x Ht`. Up: stop below the last swing low;
target `f x Ht`.

(4) Statistics. Bulkowski, up/down: rank 32 of 39 / 36 of 36 (last); failure 19% / 51%; average
38% / 9%; throwback/pullback 72% / 72%; target 63% / 32% (S1-rw). The textbook bearish reading has
the weakest statistics of all his downward patterns.

(5) Parameters. Min length 15 (10, 25); confirmation line (reaction low); directions both (down).
(6) Traps. As CP07.

### CP14. Falling wedge (bullish bias, either breakout)

Mirror of CP13. Up target: the highest peak in the pattern (Bulkowski), alternative `f x Ht`.

(4) Statistics. Bulkowski, up/down: rank 31 of 39 / 27 of 36; failure 26% / 29%; average 38% /
14%; throwback/pullback 62% / 74%; target 62% / 29%; upward 68%; a gap on the breakout day and
heavy breakout volume help upward breakouts (S1-fw).

### CP15. Broadening formation (megaphone), tops and bottoms

(1) Detection. At least 5 consecutive confirmed pivots, highs rising and lows falling (LMW BTOP:
E1 < E3 < E5 and E2 > E4). Practitioner additions (Bulkowski): at least 5 touches, 3 on one line,
2 or more on the other; the middle touch of three must touch, not merely come close (this removes
channels with a spike at the end); white space filled. "Top" if the trend into it was up.
`Ht` = highest peak - lowest valley.

(2) Confirmation. Bulkowski: a breakout is a pierce of a line or a move beyond the pattern's top or
bottom. Because the lines diverge, the default is a close above the highest peak plus `b` (long)
or below the lowest valley minus `b` (short). Alternative: a close beyond the line at t.

(3) Trade. Follow the breakout. Stop: the opposite side's last pivot (the risk cap will veto many).
Target `f x Ht` from the broken extreme. Time stop G6. Alternative mode (reported separately, high
risk by Bulkowski's own words): intra-formation fade, buying when price turns up from the third
touch of the lower line and shorting the turn down from the upper line.

(4) Statistics. Bulkowski broadening tops, up/down: rank 22 of 39 / 28 of 36; failure 18% / 27%;
average 42% / 13%; throwback/pullback 67% / 67%; target 66% / 42%; upward 60% (S1-bt). Broadening
bottoms: rank 15 of 39 / 23 of 36; failure 16% / 26%; average 45% / 15%; throwback/pullback 69% /
62%; target 65% / 41% (S1-bb). ChartSchool: price pulls back into the range more than 60% of the
time after a breakout (S5-bro).

(5) Parameters. Confirmation at extreme (at line); mode breakout (intra-formation fade).

(6) Traps. As CP07. Note: the repo's P02 (LMW broadening, traded as a reversal) was ZN's best
wave-1 setting (t 1.84, Romano-Wolf p 0.999). That near miss must not be used to pick this entry
or its mode.

### CP16. Cup with handle (bullish continuation), and the inverted cup

(1) Detection.
- Left rim RL (confirmed high), cup bottom BT (confirmed low), right rim RR (confirmed high).
- Rims near equal: `|RR - RL| <= 0.3 x D`, with depth `D = min(RL, RR) - BT >= 3 x A`.
- Depth no more than half the advance into the cup (ChartSchool: ideally one third, up to one
  half, two thirds at most), the advance measured from the lowest low in the L bars before RL.
- Cup length 30-126 bars (ChartSchool: one to six months; Bulkowski: 7-65 weeks).
- U, not V: fit `C = a + b*s + c*s^2` to the closes from RL to RR; require `c > 0`, `R^2 >= 0.6`
  (alternatives 0.5, 0.75), and the vertex in the middle 60% of the cup.
- Handle: after RR, a pullback of at least 3 bars (Bulkowski: one week minimum; ChartSchool: one
  to four weeks) and at most a quarter of the cup's length, staying in the upper half of the cup
  (handle low >= BT + 0.5 x D, Bulkowski).

(2) Confirmation. A close above RR plus `b` (Bulkowski's standard buy). **Volume filter on**
(ChartSchool: a substantial increase in volume on the break). Alternative early entry (Bulkowski):
a close above a down-sloping line through the handle's highs.

(3) Trade. Long. Stop: the handle low (Bulkowski). Target `RR + f x (RR - BT)`. Time stop G6.

(4) Statistics. Bulkowski: rank 3 of 39; failure 5%; rise 54%; throwback 62%; target 61%; 913
patterns; handles shorter than the median 22 days do better (S1-cup). The inverted cup (bearish)
is the mirror; its Bulkowski page was not opened, so no statistics are given.

(5) Parameters. Depth max 0.5 of the advance (0.33, 0.67); `R^2` 0.6 (0.5, 0.75); handle
max length cup/4 (cup/2); volume on (off); `f` 1.0 (0.61; none).

(6) Traps. RR is known only after the handle has fallen `k_zz x A` from it. The quadratic fit must
use bars up to t only. Cups inside cups: take the most recent valid cup; do not search all rim
pairs back in time for the best fit.

### CP17. Rounding bottom and rounding top (saucers)

(1) Detection. Left lip LL (a confirmed high for a bottom), then a bowl to the current bar.
Fit a quadratic to the closes from LL to t-1: curvature of the right sign, `R^2 >= 0.7`
(alternatives 0.5, 0.8), vertex in the middle third of the span; not a V: at least 25% of the
bowl's bars close in the bottom quarter of its height. Bowl length 30-126 bars.
`Ht = LL - lowest low of the bowl`.

(2) Confirmation. Rounding bottom: a close above the left lip LL (Bulkowski; ChartSchool: above the
reaction high where the decline began). Rounding top (Bulkowski treats it as two-way): up on a
close above the highest high of the dome; down on a close below the lower of the two rims.

(3) Trade. Stop: below the last confirmed swing low in the right half (bottom). Target `f x Ht`
from the lip. Time stop G6.

(4) Statistics. Bulkowski rounding bottoms: rank 7 of 39; failure 4%; rise 48%; throwback 64%;
target 65%; 990 patterns; 67% act as continuations (S1-rbot). Rounding tops, up/down: rank 2 of 39
/ 3 of 36; failure 9% / 20%; average 55% / 17%; throwback/pullback 63% / 58%; target 58% / 14%
(S1-rtop). Both sources say these are months-long patterns, best seen on weekly or daily charts.
On intraday bars the same shape is a different object; treat it as a low prior.

(5) Parameters. `R^2` 0.7 (0.5, 0.8); length 30-126 (20-63, 63-252); `f` 1.0 (0.65; none).
(6) Traps. Fitting the curve with the breakout bar included; choosing the lip after the fact as
"the high that makes the best bowl". The lip must be a confirmed pivot, the most recent one that
satisfies the shape.

### CP18. Price channels, up and down: trendline and channel-line breaks

(1) Detection. Up channel: the main trendline through the last two rising confirmed swing lows,
with at least 3 lows touching it (Bulkowski's trendline study trades after the third touch); a
parallel channel line through the highest confirmed swing high since the first low (Bulkowski's
three-point channel), touched by at least 2 highs. Length 15-126 bars. Down channel: mirror.
Channel width `W` = vertical distance between the lines.

(2) Confirmation.
- Mode A (default, trend change): a close below the main trendline minus `b`. Bulkowski found the
  first close below the line a better exit than a delayed one; ChartSchool calls the break of the
  main trendline the signal of a trend change (S5-pc).
- Mode B (alternative, acceleration): a close above the channel line plus `b`. ChartSchool: such a
  break marks an acceleration of the advance.

(3) Trade. Mode A: short; stop above the last swing high; target `f x W` from the break
(Bulkowski's trendline measure rule uses the tallest distance between price and the line, times
0.63). Mode B: long; stop back inside the channel by `0.5 x W`; target `f x W`.

(4) Statistics. Bulkowski's trendline trade on stocks (buy at the open 4 days after the third touch
of an up trendline, sell the open after the first close below it): 3,172 trades, average +0.7%,
median -0.9%, 37% winners. Widely spaced touches (over the median 12 days) suggest a stronger move
after the break (S1-utl). This is one of the few Bulkowski numbers that is a mechanical trade.

(5) Parameters. Min touches 3 (2, 4); mode A (B); `f` 1.0 (0.63; none).
(6) Traps. A trendline "through the lows" drawn after the break fits the break. Bulkowski himself
waits three bars to accept a minor low; the zigzag rule does the same job. Do not refit the line
each bar through the two most favourable lows.

### CP19. Gaps adapted to futures: breakaway, runaway, exhaustion

Three gap measurements for Treasury futures (Section 3 explains why):
- **RTH gap**: on RTH-only bars, the first bar after 08:20 opens beyond the prior session's RTH
  range. A true gap (Bulkowski's definition: today's low above yesterday's high) means the first
  RTH bar's low > prior RTH high (gap up). The "open gap" is `O(08:20) - C(prior 15:00)`.
- **Globex reopen gap**: the Sunday 18:00 open against Friday's last trade, and the 18:00 reopen
  after the 17:00-18:00 halt. Real gaps on the continuous chart, usually small.
- **Intraday bar gap**: on 5-60 minute bars, a bar whose low is above the prior bar's high. In RTH
  these come mostly from 08:30 and 10:00 releases.

(1) Detection and typing, causal. The gap zone is between the prior bar's extreme and the gap
bar's extreme.
- Breakaway: the 20 bars before the gap form a range of height at most `3 x A`, and the gap
  carries price beyond that range. Volume filter **on** (Bulkowski: look for a high-volume gap).
- Runaway (measuring): the gap is in the direction of a trend already under way (close beyond
  the 20-bar Donchian channel within the last 10 bars, and a prior breakaway or swing break in
  the same direction), and there was no range before it.
- Exhaustion: the gap comes after an extended move (close at least `3 x A` beyond the 20-bar SMA,
  or a second gap in the same direction within 20 bars). It is traded only when it fails.
- Common/area gap: inside a range, none of the above. Not traded (Bulkowski: they close too
  quickly to matter).

(2) Confirmation and (3) trade.
- Breakaway and runaway: confirmed at the close of the gap bar if that close stays outside the
  gap zone. Follow the gap. Stop: a tick beyond the far edge of the gap (Bulkowski: a few cents
  below an up gap). Target: breakaway `f x range height`; runaway, Bulkowski's measuring rule
  (the gap's centre sits about halfway; project the distance from the last swing to the gap
  centre beyond the centre). Time stop G6 with `L` = 20 bars.
- Exhaustion: confirmed when price closes back across the gap's start (the prior bar's extreme)
  within 5 bars. Fade. Stop beyond the post-gap extreme. Target the last swing before the gap.

(4) Statistics. Bulkowski, share of gaps closed within a week (up / down gaps): area 85% / 90%;
breakaway 1% / 1%; continuation 8% / 15%; exhaustion 60% / 66%; over 1,100 samples. Median days to
close: area 3-4; breakaway 89 / 84; continuation 45 / 25; exhaustion 6 / 5. A gap on a chart
pattern's breakout day improves the pattern two times in three. He adds that by the time a gap is
properly identified, the move is nearly over (S1-gap).

(5) Parameters. Range height for breakaway `3 x A` (2, 4); exhaustion stretch `3 x A` (2, 4);
exhaustion fill window 5 bars (3, 10); volume on for breakaway (off).

(6) Traps. **Gap types are defined partly by what happens next** (an exhaustion gap is one not
followed by new highs; a breakaway gap starts a trend). Bulkowski's closing statistics are
therefore partly true by definition. Here the type is set by context before the gap, and the
exhaustion trade waits for the fill. Other traps: using the 15:00 settlement as "prior close"
when the settlement is published after the bar; mixing RTH and Globex closes; gaps across a roll
on a back-adjusted series (they are artefacts).

### CP20. Island reversal (top and bottom)

(1) Detection. Gap 1 in the trend's direction, then an island of 1 to 10 bars (alternatives 5, 20)
that never fills gap 1, then gap 2 in the opposite direction. The two gap zones must share at
least one tick of price (Bulkowski: the gaps share some or all of the same price). Prior trend into
the island. `Ht` = island high - island low.

(2) Confirmation. At the close of the bar that opens gap 2, if that close stays beyond the shared
gap zone. Bulkowski: volume high on the second gap (alternative filter RVOL >= 1.5).

(3) Trade. Island top: short; stop a tick above the island high; target island low minus `f x Ht`
(Bulkowski's measure). Mirror for bottoms. Time stop G6.

(4) Statistics. Bulkowski, island bottoms / tops: rank 38 of 39 / 31 of 36; failure 31% / 34%;
average 31% / 13%; throwback/pullback 54% / 55%; target 82% / 62%; over 2,000 patterns. He notes
that islands do not work well (S1-isl).

(5) Parameters. Island length 1-10 bars (1-5, 1-20); volume off (on).
(6) Traps. As CP19. On a nearly 24-hour market, islands exist mainly on RTH-session daily bars and
around 08:30 jumps on intraday bars; the quiet variant removes most of the latter.

### CP21. Key-level breakout (prior day, prior week, overnight, round numbers)

(1) Levels, all known before the session (or before the bar) and taken from **the traded
contract's own prices**, never from a back-adjusted series:
- prior RTH session high and low (repo S04);
- prior Globex day (18:00-17:00) high and low (new);
- prior week's RTH high and low (new);
- overnight high and low, 18:00-08:19 (repo S06);
- round numbers on a contract-scaled grid (new): ZT every 1/8 point (4/32), ZF every 1/4 point
  (8/32), ZN every 1/2 point (16/32), ZB and UB every full point (the handle). Alternatives:
  handles and half points for every contract (the repo's S11/S12 reading); quarter points for
  every contract.

(2) Confirmation. The first close beyond a fresh level by `b` in the session (one trade per level
per session). Not if the session opened beyond the level (that is a gap, CP19). Volume filter off
(alternative RVOL >= 1.5).

(3) Trade. Follow. Stop `1.0 x A` back through the level (alternatives `0.5 x A`; the last swing
pivot). Target `2R` (alternatives `1R`; none). Time stop 12 bars (6, 24).

(4) Statistics. No practitioner statistic for Treasury futures levels was found in the sources
opened. The evidence on round numbers and support/resistance in FX is in the companion review.

(5) Parameters. Level set (as listed); round grid scaled (handles+halves; quarters); `b` 1 tick
(0.25 A; two closes); stop 1.0 A (0.5 A; swing); target 2R (1R; none); time stop 12 (6, 24).

(6) Traps. Prior-session high/low must exclude the current session; weekly levels must use only
completed weeks; round numbers on a back-adjusted continuous price are not the numbers traders saw;
the overnight range ends at 08:19, so a break at 08:20 uses a level known at 08:20.

### CP22. Failed breakout (2B, look above and fail)

(1) Setup. A level from CP21, or a confirmed swing high or low at least 5 bars old (alternative
10). Price trades beyond it by at least one tick, but the excursion is small: at most `1.0 x A`
beyond the level (alternatives 0.5, 1.5). Sperandeo's 2B (quoted on Bulkowski's page): a new
high that fails to carry through and drops back below the old high (S1-2b).

(2) Confirmation. Within `K = 3` bars of the first poke (alternatives 1, 5), a close back inside
by `b`. Sperandeo's timing: on minor swings the failure usually comes within a day, on
intermediate swings within three to five days, at major turns within seven to ten. Volume
alternative (Sperandeo): normal or low volume on the poke (RVOL <= 1.0) and higher volume on the
reversal (RVOL >= 1.25).

(3) Trade. Fade. Stop a tick beyond the excursion's extreme. Target: the last opposite swing
pivot (e.g. the valley between the two peaks); alternative `2R`. Time stop 12 bars.

(4) Statistics. Bulkowski's 2B study, 468 stocks 2010-2019: for tops, a second peak slightly above
the first (up to 4% or more above) was followed by larger declines (16% when the second peak was 4%
or more higher, against a 7% median), but the 2B beat the stock's normal decline only 34% of the
time (42% when the first peak was below the second); 41,702 peaks. For bottoms, 14,890 cases, the
same direction of effect (S1-2b).

(5) Parameters. Excursion max 1.0 A (0.5, 1.5); `K` 3 (1, 5); level age 5 bars (10); target swing
(2R).

(6) Traps. The excursion's extreme is known only when the poke ends; the stop uses the extreme
reached by the confirmation bar, not a later one. Related rules already screened in the repo:
S05 (prior-session rejection), W12 Turtle Soup, W18 Oops, W22 Taylor sell-short day, W23 look
above and fail, W41 failed opening-range break. This entry generalises them to swing pivots and
to the new level set; the family test must count it with them.

### CP23. Peaks and valleys: swing-structure break (Dow theory; Sperandeo 1-2-3)

(1) Detection. From the zigzag: an uptrend state is two rising highs and two rising lows among the
last four confirmed pivots (higher high, higher low). Mirror for a downtrend.

(2) Confirmation.
- Default (reversal): in an uptrend state, a close below the last confirmed swing low minus `b`.
- Alternative (Sperandeo's 1-2-3, as Bulkowski describes it): (1) a close through the trendline
  drawn from the trend's extreme low to its extreme high, (2) a test of the recent high that fails
  to make real progress, (3) a close below the low between them. Confirmed at step 3.
- Continuation variant (reported separately): in an uptrend state, a close above the last swing
  high (a higher-high break; close to the repo's Donchian rules T07/T08).

(3) Trade. Follow the break. Stop above the last swing high. Target `f x (last swing high - last
swing low)` beyond the break. Time stop: twice the bars between the last two pivots (min 6).

(4) Statistics. Bulkowski on the 1-2-3 method: in 73% (74 of 101) of cases price later rose at
least 20% from the low, confirming a trend change (S1-123). The measure starts at the low, so it
is a hindsight count. No other statistic was found.

(5) Parameters. `k_zz` 2.0 (1.5, 3.0); mode reversal (1-2-3; continuation); `f` 1.0 (0.5; none).
(6) Traps. The "last swing low" is the last **confirmed** one at bar t. A swing low confirmed on the
same bar as the break cannot exist (the rally that would confirm it has not happened). Using the
final zigzag of the whole sample to label trend states is look-ahead.

### CP24. Busted patterns (trade the failure of CP01-CP10, CP13-CP15)

(1) Detection. A confirmed pattern from the list. After confirmation, price moves less than
`0.5 x Ht` in the breakout direction (Bulkowski uses less than 10% on stocks; S1-gl), then closes
beyond the opposite side of the pattern (e.g. above the head of an H&S top) within `L` bars.

(2) Confirmation. That close, plus `b`.

(3) Trade. The new direction. Stop: the post-breakout extreme. Target `f x Ht`. Time stop G6.

(4) Statistics. Bulkowski busted H&S tops: average gain 35% across all busts, 67% for single busts
(S1-bhst). His glossary defines busting and notes it can repeat (double and triple busts).

(5) Parameters. Maximum favourable move `0.5 x Ht` (0.25, 1.0).
(6) Traps. The original pattern's stop and the bust entry sit near the same level; if both rules
trade, they amount to a stop-and-reverse. Report CP24 inside the same family as its parent.

---

## 3. Adapting the catalogue to US Treasury futures

### 3.1 Contracts and ticks

Outright minimum ticks, from the repo's `ust-market-microstructure` script (`ust_micro.py`,
`SPECS`): ZT 1/8 of 1/32 (1/256 point); ZF 1/4 of 1/32 (1/128); ZN 1/2 of 1/32 (1/64); TN 1/2 of
1/32; ZB and UB 1/32. Every `b = 1 tick` filter, stop offset and target trade-through uses the
contract's own tick. Tick size in yield terms differs a lot across contracts (a ZT tick is a much
larger share of ZT's daily range than a UB tick is of UB's), so ATR-based thresholds, not tick
counts, carry the pattern geometry. Ticks are used only for the last-mile filters.

Why percent tolerances fail here. LMW's 1.5% band at a ZN price near 110 is about 1.6 points, more
than 100 ZN ticks, which is more than several days of range. On intraday bars it never binds, so the
repo's P01-P05 were defined by the order of the extrema alone (the code's own docstring says so).
This catalogue states every tolerance in ATR units or as a share of the pattern's height.

### 3.2 Sessions and bar construction

- Globex trades 18:00 to 17:00 New York, Sunday to Friday, with a 17:00-18:00 halt Monday to
  Thursday (repo `ust_micro.py`, `globex_state`). RTH here means 08:20-15:00 New York.
- Volume and range concentrate in RTH. Overnight bars are thin and small; they shrink ATR and
  create many tiny pivots.

| bar | session for pattern formation (default; alternative) | bars per day | max pattern 63 bars spans | book |
|---|---|---|---|---|
| 5 min | RTH only, bars anchored at 08:20 (all hours) | 80 | under one RTH session | intraday |
| 15 min | RTH only (all hours) | about 27 | about 2.4 RTH sessions | intraday |
| 30 min | RTH only (all hours) | about 13 | about 4.7 RTH sessions | intraday |
| 60 min | all hours, anchored at 18:00 (RTH only) | 23 | about 2.7 Globex days | intraday |
| 2 h | all hours, anchored at 18:00 | 11.5 | about 5.5 days | multi-session |
| 4 h | all hours, anchored at 18:00 | about 6 | about 11 days | multi-session |
| daily | Globex day, close at the 15:00 mark (as TA-3, batch 10) | 1 | about 3 months | multi-session |

- RTH-only series: the zigzag and ATR run across sessions on RTH bars only; the overnight is
  skipped, and the first RTH bar's gap is handled by CP19. Pivots from earlier sessions stay valid.
- The 08:20-anchored 5-minute grid puts 08:30 at a bar boundary (08:25-08:30 is pre-release;
  08:30-08:35 holds the release). The 15- and 30-minute grids anchored at 08:20 put the 08:30
  release inside the first bar (08:20-08:35, 08:20-08:50). Alternative anchoring for those: start
  the grid at 08:30 and treat 08:20-08:30 as a stub bar.
- **Trigger timeframe (alternative for 2 h, 4 h, daily).** Practitioners often draw on a slow chart
  and act on a faster one. Alternative: the pattern is formed on the slow bars, but confirmation is
  a 30-minute close beyond the boundary inside 08:20-14:30. Without it, 4-hour bars anchored at
  18:00 close at 10:00 and 14:00 only, both event times.

### 3.3 Trading windows and events

Defaults follow the owner's practice as registered in wave 1 ("quiet" variant), with "all" as the
alternative, so results stay comparable with waves 1-2.

- Entries only at decision times inside 08:20-14:30. Intraday book (5-60 min) flat at 14:55.
- Quiet variant: no entries 08:00-09:00 and 09:30-10:30 (08:30 and 10:00 releases); on FOMC days no
  entries from the earlier of 13:30 and 30 minutes before the statement, and flat by then (statement
  14:00, press conference 14:30); on coupon-auction days no entries 12:30-13:30 and flat into that
  window (results at 13:00). Intraday positions are closed before each window.
- Event bars inside a pattern: allowed by default (they are real prices). Alternative: void any
  pattern with a pivot on a bar that contains an event time (pivots made by releases).
- ATR after an event: the 08:30 bar's true range inflates ATR(14) for 14 bars. Alternative ATR: the
  median true range of the same bar-of-day over the prior 20 sessions (time-of-day ATR).
- Other skips: early-close and holiday sessions; Sunday-open bars as confirmation bars; from two
  sessions before the volume roll to the roll session (pattern state resets at the roll); the 15:00
  settlement minute as a confirmation bar for intraday bars.
- Multi-session book (2 h, 4 h, daily): no new entries inside event windows; positions are held
  through events by default (alternative: flat before NFP, CPI and FOMC statements).

### 3.4 Holding periods

| bar | time stop default (L bars, min 6) | typical holding | hard exit |
|---|---|---|---|
| 5 min | 30 min to about 5 h | 15 min to 2 h | 14:55, event windows |
| 15 min | 1.5 h to a session | 45 min to 4 h | 14:55, event windows |
| 30 min | 3 h to a session | 1.5 h to a session | 14:55, event windows |
| 60 min | 6 h to a session | 2 h to a session | 14:55, event windows |
| 2 h | 12 h to 5 days | a few sessions | time stop, 78-bar cap |
| 4 h | 1 to 13 days | one to several sessions | time stop, 78-bar cap |
| daily | 6 to 63 sessions, capped at 20 as in TA-3 | one to four weeks | time stop |

On 5-60 minute bars the 14:55 exit will cut most trades before the pattern's own time stop or
target. That is the intraday book's rule; it is reported, not tuned around.

### 3.5 What to register (suggestion for the pre-registration)

- Primary family: every CP entry with default parameters, on each bar size, both directions inside
  one setting, quiet and all variants. About 24 entries x 7 bar sizes x 2 variants = 336 settings
  per contract. ZN decides; ZF, ZT, ZB, UB (and TN) replicate. The repo's family tests (Romano-Wolf,
  SPA, BH) apply unchanged.
- Alternatives are a sensitivity report for any setting that passes, not a search space. If any
  alternative is used to decide, it is counted as a trial.
- Before any return: print detection counts per pattern and bar size (as Amendment 1 did for I02),
  and plot about 20 random detections per pattern for a visual check of the geometry (LMW checked
  their fits with professional analysts). Fix coding errors then, not after results.
- Report the combined trial count with waves 1-2 and TA-3.

---

## 4. Differences from what the repo already defined and tested

Sources: `catalogue.md` section 8 (P01-P06), section 4 (S01-S16), section 7 (K01-K06);
`batch_2026-12-07_ta.md`, `_ta2.md` (W01-W45 in `grok/wave2.md`), `_ta3.md` (TAD-1, CHART-1);
code `src/ustalpha/ta/families_b/patterns.py`.

| topic | what was tested | this catalogue |
|---|---|---|
| swing points | LMW kernel extrema of closes, 38-bar window, CV bandwidth x 0.3 (often at the grid floor intraday) | ATR zigzag on highs/lows with a pivot "known" time; fractal and fixed-bandwidth kernel as alternatives; PIPs as a further alternative |
| tolerances | LMW percent bands (1.5%, 0.75%), which never bind intraday; shapes defined by ordering only | ATR units and shares of pattern height; SWZ's shoulder-height and time-symmetry rules; minimum pattern size |
| confirmation | P01, P02, P05 entered at detection (3 bars after the last extremum) with no neckline or valley break; P03/P04 a close beyond the last extrema within 6 bars | the practitioner's confirmation: a close beyond the neckline, valley, line or extreme by `b`, with expiry and pre-confirmation invalidation |
| volume | not used in P01-P06 | relative volume by bar-of-day; on for inverse H&S, flags, cups, breakaway gaps; off elsewhere, with alternatives |
| exits | fixed 6-bar hold or invalidation | structural stop with a risk cap, measured-move target, time stop equal to the pattern length, session and event exits |
| entry | close of the first minute after the deciding bar | same default; stop-order and throwback-retest alternatives |
| flags (P06) | 10-bar close-to-close pole >= 2 ATR, 5-15 bar channel, falling range, close beyond the channel's extreme | zigzag pole >= 4 ATR in <= 15 bars, parallel lines, tilt, 50% retrace cap, line break (or pole-top break), pole-length target, volume on |
| triangles | one symmetric LMW triangle | ascending, descending and symmetrical separately, touch counts, white space, apex expiry |
| broadening (P02) | traded as a reversal at detection | traded on the breakout (practitioner default); the fade is a separate alternative |
| levels (S04-S06, S11, S12) | prior RTH high/low, overnight range, whole/half points for every contract | adds prior Globex-day and prior-week levels, a contract-scaled round-number grid, fresh-level and gap exclusions, ATR stops and R targets |
| failed breakouts (S05, W12, W18, W22, W23, W41) | specific setups | one general rule over levels and swing pivots, with excursion size and failure window |
| gaps (S15) | fade of the RTH open gap to the 15:00 close | typed gaps (breakaway, runaway, exhaustion) set by context before the gap; RTH, Globex-reopen and intraday-bar gaps; island reversals |
| new patterns | none | triple tops/bottoms, wedges, pennants, cup with handle, rounding tops/bottoms, channels, swing-structure breaks, busted patterns |
| bar sizes | 5-60 min (waves 1-2); daily and weekly (TA-3) | 5, 15, 30, 60 min, 2 h, 4 h, daily, with session choice per size |

Readings that stay the same: decision at a bar close, fill one minute later, desk cost, the 14:55
exit for the intraday book, the quiet/all variants, ZN as the decision contract, family-wise
testing.

---

## 5. Sources opened for this file

Only these were opened. Books by Edwards and Magee and by Murphy were **not** opened (no lawful free
copy was found); rules attributed to them here come through ChartSchool or LMW, which cite them.
CME Group's education and contract pages did not respond (timeouts and 403) and are not cited; tick
sizes and Globex hours come from the repo's own script.

Bulkowski, thepatternsite.com (bull-market statistics on daily US stocks):
- S1-hst head-and-shoulders tops: https://thepatternsite.com/hst.html
- S1-hsb head-and-shoulders bottoms: https://thepatternsite.com/hsb.html
- S1-bhst busted head-and-shoulders tops: https://thepatternsite.com/BustHST.html
- S1-aadt Adam & Adam double tops: https://thepatternsite.com/aadt.html
- S1-eedt Eve & Eve double tops: https://thepatternsite.com/eedt.html
- S1-aadb Adam & Adam double bottoms: https://thepatternsite.com/aadb.html
- S1-eedb Eve & Eve double bottoms: https://thepatternsite.com/eedb.html
- S1-tt triple tops: https://thepatternsite.com/tt.html
- S1-tb triple bottoms: https://thepatternsite.com/tb.html
- S1-at ascending triangles: https://thepatternsite.com/at.html
- S1-dt descending triangles: https://thepatternsite.com/dt.html
- S1-st symmetrical triangles: https://thepatternsite.com/st.html
- S1-rt rectangle tops: https://thepatternsite.com/recttops.html
- S1-rb rectangle bottoms: https://thepatternsite.com/rectbots.html
- S1-fl flags: https://thepatternsite.com/flags.html
- S1-pn pennants: https://thepatternsite.com/pennants.html
- S1-htf high and tight flags: https://thepatternsite.com/htf.html
- S1-rw rising wedges: https://thepatternsite.com/risewedge.html
- S1-fw falling wedges: https://thepatternsite.com/fallwedge.html
- S1-bt broadening tops: https://thepatternsite.com/bt.html
- S1-bb broadening bottoms: https://thepatternsite.com/broadb.html
- S1-cup cup with handle: https://thepatternsite.com/cup.html
- S1-rbot rounding bottoms: https://thepatternsite.com/roundb.html
- S1-rtop rounding tops: https://thepatternsite.com/roundingtop.html
- S1-gap gaps: https://thepatternsite.com/gaps.html
- S1-isl island reversals: https://thepatternsite.com/islandrev.html
- S1-2b the 2B pattern (with Sperandeo's description): https://thepatternsite.com/2B.html
- S1-123 1-2-3 trend change: https://thepatternsite.com/123tc.html
- S1-utl up trendlines (the mechanical trendline trade): https://thepatternsite.com/uptrendlines.html
- minor highs and lows: https://thepatternsite.com/minorhl.html
- throwbacks: https://thepatternsite.com/throwbacks.html; pullbacks: https://thepatternsite.com/pullbacks.html
- S1-gl glossary (failure rate, ultimate high/low, busted, breakout volume): https://thepatternsite.com/glossary.html

StockCharts ChartSchool (practitioner identification and confirmation rules; cites Edwards and Magee):
- S5-hst https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/head-and-shoulders-top
- S5-hsb https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/head-and-shoulders-bottom
- S5-dt https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/double-top-reversal
- S5-rect https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/rectangle
- S5-at https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/ascending-triangle
- S5-st https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/symmetrical-triangle
- S5-flag https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/flag-pennant
- S5-rw https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/rising-wedge
- S5-cup https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/cup-with-handle
- S5-rbot https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/rounding-bottom
- S5-bro https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/broadening-top-or-megaphone-top
- S5-pc https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/price-channel
- measured move: https://chartschool.stockcharts.com/table-of-contents/chart-analysis/chart-patterns/measured-move-bullish

Academic detection methods:
- S10 Lo, Mamaysky and Wang (2000), "Foundations of Technical Analysis", Journal of Finance 55,
  1705-1765; read in full for Sections I.C and II (bandwidth 0.3 x CV, windows l = 35 and d = 3,
  Definitions 1-5): https://www.cis.upenn.edu/~mkearns/teaching/cis700/lo.pdf
- S11 Savin, Weller and Zvingelis, "The Predictive Power of 'Head-and-Shoulders' Price Patterns in
  the U.S. Stock Market" (working paper of the 2007 Journal of Financial Econometrics article);
  restrictions R4a-R9, 63-day window, neckline crossing:
  https://www.biz.uiowa.edu/faculty/gsavin/papers/HSrevision_paw_10%2019%2006.pdf
- S12 Fu, Chung, Luk and Ng (2007), "Stock time series pattern matching: template-based vs.
  rule-based approaches", Engineering Applications of AI 20(3) (abstract only):
  https://repository.vtc.edu.hk/ive-it-sp/4
- Osler and Chang (1995), "Head and Shoulders: Not Just a Flaky Pattern", NY Fed Staff Report 4
  (abstract page only; an objective H&S algorithm on daily FX; findings not checked here):
  https://www.newyorkfed.org/research/staff_reports/sr4.html

Other:
- S9 TradingView Zig Zag help (pivot definition, the last line is provisional):
  https://www.tradingview.com/support/solutions/43000591664/
- S13 CMT Association, Technically Speaking, April 2011, G. Rahal, "Revising the Reward-Risk Ratio"
  (relays Bulkowski via Kirkpatrick and Dahlquist; "viable" breakouts established after the fact):
  https://cmtassociation.org/technically_speaking/technically-speaking-april-2011/
- Repo: `.claude/skills/ust-market-microstructure/scripts/ust_micro.py` (ticks, Globex hours);
  `research/lit/technical_analysis/catalogue.md`; `research/signals/L0/batch_2026-12-07_ta*.md`;
  `src/ustalpha/ta/families_b/patterns.py`.
