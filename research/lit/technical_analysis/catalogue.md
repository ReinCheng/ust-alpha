# Technical signal catalogue (TA-SCAN)

Every rule uses its textbook default parameters; none is tuned. Each rule maps the bars up to and
including the close of bar t to a target position in {-1, 0, +1} (one unit = USD 3k DV01). Common
conventions (all rules):

- **Bars**: built from one-minute bars of the front contract, session by session, never across a
  roll or a session break. Bar sizes B = 5, 15, 30, 60 minutes, aligned to the hour. Indicators
  carry across sessions within the same contract (a 20-bar average at 09:00 uses the previous
  session's bars) unless the rule is a session rule.
- **Fills**: a change of target decided at the close of bar t fills at the close of the first
  minute after bar t ends (one-minute delay). Desk cost per order at USD 3k DV01.
- **Trading window**: positions may be opened 08:20-14:30 New York and are closed by the 14:55
  close (the intraday book). Variant "quiet": no entries inside 08:00-09:00, 09:30-10:30, after
  13:30 on FOMC days, 12:30-13:30 on coupon auction days, and positions are closed before those
  windows (the owner's practice).
- **Exits**: as written per rule; every rule also exits at 14:55 and, in the quiet variant, before
  a release window. "Flip" means a reverse signal closes and reverses.

Notation: C, H, L, O, V are a bar's close, high, low, open and volume; SMA(n), EMA(n) over n bars;
ATR(n) Wilder's average true range.

## 1. Trend following

| ID | Rule (defaults) | Long / short | Exit |
|---|---|---|---|
| T01 | SMA(5) / SMA(20) cross | long when SMA5 > SMA20 | flip |
| T02 | SMA(10) / SMA(50) cross | same | flip |
| T03 | EMA(12) / EMA(26) cross | same | flip |
| T04 | MACD(12,26,9) line vs signal | long when MACD > signal | flip |
| T05 | MACD histogram zero cross with MACD > 0 (long) / < 0 (short) | trend-confirmed | histogram changes sign |
| T06 | Close vs SMA(20) | long above, short below | flip |
| T07 | Donchian(20) breakout (Turtle system 1) | long on C > 20-bar high | opposite 10-bar extreme |
| T08 | Donchian(55) breakout (Turtle system 2) | long on C > 55-bar high | opposite 20-bar extreme |
| T09 | Bollinger(20,2) breakout (momentum use) | long on C > upper band | C crosses SMA20 |
| T10 | Keltner(EMA20, 2 x ATR10) breakout | long on C > upper | C crosses EMA20 |
| T11 | ADX(14) > 25 with DI+ > DI- (long) / DI- > DI+ (short) | trend strength filter | ADX < 20 or DI cross |
| T12 | Parabolic SAR(0.02, 0.2) | long when price above SAR | SAR flip |
| T13 | Supertrend(10, 3) | direction of the band | flip |
| T14 | Ichimoku Tenkan(9) / Kijun(26) cross, only above (long) or below (short) the cloud | | opposite cross |
| T15 | Aroon(25) up/down cross with the leader above 70 | | opposite cross |
| T16 | Linear-regression slope over 20 bars, |t| > 2 | sign of slope | |t| < 1 |
| T17 | KAMA(10,2,30) direction (close above a rising KAMA) | | flip |
| T18 | Kaufman efficiency ratio(10) > 0.3, direction of the 10-bar change | | ER < 0.2 |
| T19 | Time-series momentum: sign of the 12-bar return | | flip each bar |
| T20 | Vortex(14) VI+ / VI- cross | | flip |
| T21 | TRIX(15) vs its 9-bar signal | | flip |
| T22 | Heikin-Ashi: three same-colour candles with no opposite wick | | first opposite candle |

## 2. Oscillators and mean reversion (fade unless stated)

| ID | Rule (defaults) | Entry | Exit |
|---|---|---|---|
| R01 | RSI(14) 30/70 | long when RSI crosses up through 30; short down through 70 | RSI crosses 50 |
| R02 | Connors RSI(2) 10/90 | long when RSI(2) < 10; short > 90 | C crosses SMA(5) |
| R03 | Stochastic(14,3,3) 20/80 | %K crosses %D up below 20 (long), down above 80 (short) | %K crosses 50 |
| R04 | Williams %R(14) -80/-20 | cross back above -80 (long), below -20 (short) | %R crosses -50 |
| R05 | CCI(20) +/-100 | cross back above -100 (long), below +100 (short) | CCI crosses 0 |
| R06 | Bollinger(20,2) touch | long on C < lower band; short on C > upper | C crosses SMA20 |
| R07 | z-score of C vs SMA(20) with sd(20), |z| > 2 | fade | |z| < 0.5 |
| R08 | Internal bar strength (C-L)/(H-L) < 0.2 long, > 0.8 short | fade | next bar |
| R09 | Money Flow Index(14) 20/80 | fade | MFI crosses 50 |
| R10 | Ultimate oscillator(7,14,28) 30/70 | fade | crosses 50 |
| R11 | RSI(14) divergence: price makes a 20-bar high while RSI is below its value at the previous 20-bar high (short; mirror long) | fade | 10 bars or RSI crosses 50 |
| R12 | MACD divergence, same construction with the MACD line | fade | 10 bars or MACD crosses signal |
| R13 | Momentum use of RSI(14): long when RSI > 70, short < 30 (the "RSI as trend" school) | follow | RSI back inside 50 |

## 3. Volatility and range

| ID | Rule (defaults) | Entry | Exit |
|---|---|---|---|
| V01 | Bollinger squeeze: bandwidth(20,2) at its lowest of 120 bars, then C breaks a band | direction of the break | C crosses SMA20 |
| V02 | NR7: bar with the narrowest range of 7; trade the break of its high or low on the next bar | break direction | 6 bars or opposite extreme |
| V03 | Inside bar: break of the mother bar's high or low | break direction | opposite extreme of the mother bar |
| V04 | Range expansion: bar range > 2 x ATR(14) | follow the bar direction | 4 bars |
| V05 | Range expansion, fade | opposite to the bar | 4 bars |
| V06 | ATR channel: C > previous C + 1.5 x ATR(14) | follow | C < EMA(10) |

## 4. Session levels and auction (session rules; levels from completed sessions only)

| ID | Rule | Entry | Exit |
|---|---|---|---|
| S01 | Opening-range breakout, range 08:20-08:50 (includes 08:30 data) | first close beyond the range after 08:50 | opposite side of the range or 14:55 |
| S02 | Opening-range breakout, range 10:30-11:00 (first quiet half-hour) | as S01 | as S01 |
| S03 | Initial balance (08:20-09:20) extension | first close beyond the IB | back inside the IB |
| S04 | Prior-session high/low breakout (RTH 08:20-15:00) | close beyond the prior high (long) or low (short) | back inside by 25% of prior range |
| S05 | Prior-session high/low rejection | after a print beyond the level, close back inside: fade | opposite level or 14:55 |
| S06 | Overnight (18:00-08:19) high/low breakout during RTH | break direction | back inside the overnight range |
| S07 | Floor pivots from the prior RTH session: fade at R1/S1 | short at R1 touch, long at S1 | pivot P |
| S08 | Floor pivots: breakout through R1/S1 | follow | back through P |
| S09 | Session VWAP from 08:20: long above VWAP, short below (trend use) | cross | opposite cross |
| S10 | Session VWAP +/-2 sd bands: fade a close outside the band | fade | VWAP |
| S11 | Round numbers (whole and half points of price): first touch, fade | fade | 8 ticks or 6 bars |
| S12 | Round numbers: close through by 2 ticks, follow | follow | back through |
| S13 | Market Profile 80% rule: open outside the prior session's 70% volume value area, then two bars inside it | toward the far side of the value area | far side reached or back outside |
| S14 | Value-area open-outside, no re-entry: follow the open's side | follow | back inside value area |
| S15 | Opening gap vs prior 15:00 settle-time close: fade the gap | fade | gap filled or 11:00 |
| S16 | Fibonacci: after a 60-bar swing of at least 2 x ATR(14), a pullback to 38.2-61.8% that closes back in the swing direction | follow the swing | swing extreme or 78.6% retracement |

## 5. Intraday momentum (published)

| ID | Rule | Entry | Exit |
|---|---|---|---|
| M01 | Gao, Han, Li and Zhou (2018): sign of the 08:20-08:50 return | at 14:25 | 14:55 |
| M02 | Baltussen et al. (2021): sign of the return from the prior 15:00 close-time to 14:25 | at 14:25 | 14:55 |
| M03 | M02 using 08:20 to 14:25 (RTH only) | at 14:25 | 14:55 |

(M01-M03 are single-bar-size rules; they are counted once each.)

## 6. Volume

| ID | Rule | Entry | Exit |
|---|---|---|---|
| U01 | On-balance volume vs its SMA(20) | long above, short below | flip |
| U02 | Volume spike: V > 3 x the median volume of the same bar time over 20 sessions, follow the bar | follow | 3 bars |
| U03 | Volume spike, fade | fade | 3 bars |
| U04 | Chaikin money flow(20) sign, |CMF| > 0.1 | follow | |CMF| < 0.05 |
| U05 | Accumulation/distribution line vs its EMA(10) | follow | flip |

## 7. Candlesticks (Nison definitions; trend context = C vs SMA(10) over the prior 5 bars)

| ID | Pattern | Direction | Exit |
|---|---|---|---|
| K01 | Bullish / bearish engulfing after a down / up context | reversal | 3 bars |
| K02 | Hammer / shooting star (lower / upper shadow >= 2 x body, opposite shadow <= 0.1 x range) | reversal | 3 bars |
| K03 | Doji (body <= 0.1 x range) after 5-bar move of >= 1.5 x ATR | reversal | 3 bars |
| K04 | Three white soldiers / three black crows | continuation | 3 bars |
| K05 | Morning / evening star | reversal | 3 bars |
| K06 | Piercing line / dark cloud cover | reversal | 3 bars |

## 8. Chart patterns (Lo, Mamaysky and Wang 2000 algorithm)

Kernel-smooth the closes over a rolling window of 38 bars (bandwidth by cross-validation scaled by
0.3, as LMW), find local extrema, and classify the last five extrema with LMW's definitions. Enter
at the first close after the pattern completes, exit after 6 bars or on the pattern's invalidation.

| ID | Pattern | Direction |
|---|---|---|
| P01 | Head and shoulders / inverse | reversal |
| P02 | Broadening top / bottom | reversal |
| P03 | Triangle top / bottom | breakout direction of the next close beyond the last extremum |
| P04 | Rectangle top / bottom | breakout direction |
| P05 | Double top / bottom | reversal |
| P06 | Bull / bear flag: a 10-bar move of >= 2 x ATR(14) followed by a 5-15 bar channel retracing <= 50% with falling range, then a close beyond the channel | continuation |

## 9. Multi-timeframe

| ID | Rule | Entry | Exit |
|---|---|---|---|
| X01 | 60-minute trend (C > SMA(20) on 60-minute bars) + 5-minute RSI(2) < 10 pullback | long in the uptrend (mirror short) | 5-minute C > SMA(5) |
| X02 | 60-minute trend + 15-minute Donchian(20) breakout in the same direction | follow | opposite 10-bar extreme |
| X03 | All three of SMA(20) on 5, 15 and 60-minute bars aligned | follow | any one disagrees |

(X01-X03 have fixed bar sizes; counted once each.)

## 10. Intermarket

| ID | Rule | Entry | Exit |
|---|---|---|---|
| I01 | ES leads: sign of ES's last 15-minute return when |z| > 2 (z vs 20-session sd of 15-minute returns), trade ZN in the direction implied by the trailing 20-session ZN-ES correlation of 15-minute returns, only when |corr| > 0.3 | as stated | 15 minutes |
| I02 | ES-ZN divergence: both 60-minute returns beyond 1 sd in the "risk-on/off" direction for ZN but ZN lags (ZN return smaller than beta x ES return by 1 sd): follow toward the beta-implied move | follow | 30 minutes |

## Count

Bar-size rules: T01-T22, R01-R13, V01-V06, U01-U05, K01-K06, P01-P06 (58 rules) x 4 bar sizes = 232;
session and fixed-size rules S01-S16, M01-M03, X01-X03, I01-I02 (24 rules, S rules evaluated on
5-minute bars only) = 24. Total 256 rule settings per contract and per filter variant (all hours,
quiet). Contracts: ZN (decision), ZF, TN (2016+), ZB, UB. Every setting is a trial.
