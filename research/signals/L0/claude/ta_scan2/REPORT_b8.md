# L0 batch 8: TA-SCAN wave 2, practitioner setups W01-W45 (Claude, agent C)

Run `claude-r0-20261207`, 2026-12-07. Pre-registration `research/signals/L0/batch_2026-12-07_ta2.md`; rules `research/lit/technical_analysis/grok/wave2.md`; code `src/ustalpha/ta/orders.py`, `src/ustalpha/ta/families_c/` and `run_scan2.py` (hash in `results_b8.json`). Extract `l0b7`, development sessions only (2010-06-07..2018-12-31; TN from 2016-01-11). Units: yield bp per trade or per day at USD 3k DV01 per order (`desk-v1`, two orders a trade). Family per contract: 45 rules x 2 variants = 90 settings; combined count with wave 1: 2,650 settings per contract.

## Readings fixed before any return was computed

Written on 2026-12-07 after the rules and their tests were finished and before this runner
computed any gross or net figure (only trade counts were looked at, to check that each rule
fires). They are a constant in `run_scan2.py` and are copied here unchanged.

### Engine (all rules)

1. **Clock.** Every rule decides on five-minute bars of its contract (W24 also on 30-minute bars)
   built from one-minute bars, all hours, front contract per session, never across a roll. A
   market order decided at the close of minute tau fills at the close of the minute starting at
   tau (batch 7). A stop order fills inside the first minute whose range reaches its level, at
   the **worse of the level and that minute's open**, plus one tick against the position (the
   pre-registration says "the stop price plus one tick"; a minute that opens through the level
   cannot fill at the level, so the open is used then). A stop is live from the minute after the
   one in which its level became known.
2. **Window.** An entry is taken only if it is decided on the session's own date between 08:20
   and 14:30 New York (for a stop: the start of its fill minute). W45 decides at 14:40 by its own
   clock and is exempt from the 14:30 cutoff (it cannot be tested otherwise). Everything is flat
   at 14:55 (as batch 7).
3. **Quiet variant = batch 7's engine.** Blocked windows [08:00, 09:00) and [09:30, 10:30) every
   day, [12:30, 13:30) on coupon-auction days, and from min(13:30, statement - 30 min) on FOMC
   days; an open position is closed at the start of each window. The batch-8 text says
   "09:55-10:05" but also "variants as wave 1", and wave 1 ran 09:30-10:30; the wave-1 engine is
   used unchanged (open doubt).
4. **Entries are events.** An entry outside the window or in a blocked window is dropped, not
   deferred; no trade is re-entered after a forced exit.
5. **Exits.** Protective stops and targets are checked on minutes starting at or after the entry
   fill; close-based exits on five-minute bars closing after the fill. A target is a one-minute
   touch of its level, exited by a market order (close of the next minute), so a stop touched in
   the same minute as the target is taken first. A market exit wins a tie with a stop that fills
   at the same time. "Stop at X" means a stop at the level; "beyond / above / below X" means one
   tick past it.
6. **Two-sided entries** (Stretch, W19, W17): the first stop to fill is the trade and, where the
   rule says so, the other becomes its protective stop; both reached in the same minute means no
   trade (the order inside the minute is unknown).
7. **Daily bars.** RTH bars 08:20-15:00 New York from one-minute bars, known after 15:00. Range-only
   statistics (NR4, NR7, Stretch, ten-day average range, IB width averages, 2BNR) use the root's
   front series across rolls; any comparison of price levels across sessions (inside day, hooks,
   80-20, Turtle Soup, Oops, smash day, Taylor, Camarilla, balance boxes, POCs, daily ADX/RSI)
   requires every session involved to be the same contract, else no trade.
8. **One trade per session per rule** unless the rule says otherwise. Re-entries: W14 (one, at the
   entry stop after a stop-out), W15 (one), W11 (at most two entries), W16, W34 and W37 (after
   each exit).
9. **Indicators.** W14 (ADX(14), EMA(20)) and W16 (stochastic 7/4/10) on all-hours five-minute bars
   of the contract segment, with a setup's cross, touch and fill in the same session. W44's daily
   ADX(12) / DI(28) and W15's daily RSI use only the contract's own RTH daily rows.

### Rule readings

- **Adapted (intraday form, flat 14:55):** W02 (next open in the source), W12 (trailing stop),
  W21, W22, W25 (judged at the next open).
- **W01-W09.** Stretch = ten-session mean of min(high - open, open - low) of prior RTH bars;
  stops at the 08:20-08:25 bar's range +/- Stretch from 08:25. W02 uses the RTH open +/- 0.80 x
  the ten-session mean range, no stop.
- **W10.** The 08:20-08:25 bar opens within one tick of one extreme and its range >= Stretch; buy at
  its close if it opened at the low (sell at the high); exit three hours after the fill, at the
  opposite Stretch stop, or 14:55.
- **W11.** Retracement of the range since the W01 breakout; decided at a five-minute close whose
  bar reached 3/8 but not 5/8; stop one tick beyond 5/8; at most two entries, the second only
  after a new extreme.
- **W13 80-20, literal.** Setup fractions exactly as `wave2.md` writes them (bullish setup: open in
  the bottom 20% and close in the top 20% of the range; the next session trades below the setup
  low, then a buy stop at that low). This may reverse the book's labelling (open doubt); it is
  not changed.
- **W14 Holy Grail.** Target = highest high from the cross bar to the bar before the first EMA
  touch; protective stop = pullback low up to the fill; the entry stop rolls while consecutive
  bars keep touching the EMA and is cancelled at the first bar that does not.
- **W15.** LBR/RSI = Wilder RSI(3) of the one-day RTH close change, previous session; the
  08:20-09:20 hour sets the stops; one re-entry.
- **W17.** The three-session overlap midpoint is a protective stop only if it lies on the losing
  side of the entry level.
- **W21** needs a run of one to three down RTH sessions (close strictly below open; a run of four
  or more does not qualify) just before the buy day; **W22** trades on the second session after
  the buy day.
- **W23** probe stop one tick beyond the probe extreme; **W24** stop on a five-minute close back
  inside; **W25** acts on the first five-minute bar only; **W26** stop at the failed extreme (no
  tick); **W27** POC / midpoint target as written.
- **W25 bar proxy** (the 14:30-15:00 bar's range does not overlap the 14:00-14:30 bar) is coded
  literally. On contiguous one-minute data adjacent half-hour bars almost always overlap, so the
  setup may never fire; it is then reported as a zero-trade setting, not repaired.
- **W31 naked POC.** `wave2.md`'s claim says the close back on the approach side is the reaction;
  its parenthetical says "short if the approach was from above". The claim is followed: approach
  from above and a close back above = long, from below = short (open doubt). The POC is naked if
  no minute printed it after yesterday's last RTH minute and before today's 08:20.
- **W32** anchors at the 08:30 bar on BLS 08:30 days (the extract's only 08:30 calendar) and at the
  14:00 bar on FOMC statement days (the literal 14:00, also before 2013 when some statements were
  at 12:30).
- **W33** two anchors (overnight high and low); the first signal of the session wins.
- **W34-W37** session VWAP and volume-weighted SD bands from 08:20; W35 targets are the literal
  asymmetric forms (long +1 sd, short -1 sd).
- **W38** London range = minutes from 08:00 London to 08:20 New York on the session date; exit
  11:30.
- **W42/W43** Camarilla from the previous RTH bar of the same contract (H3 = C + 1.1 x range / 4,
  H4 = C + 1.1 x range / 2, mirror; H5 = (H / L) x C, L5 = C - (H5 - C)).
- **W44** fades the gap back into the DI trend (the counted direction in `wave2.md`).
- **W45** sign of the 08:20-08:35 return (08:20 open to the close of the 08:34 minute), market
  order decided at the 14:40 close, flat 14:55; no filters.

## Results

**Decision: no ZN setting passes; TA-SCAN wave 2 stops at L0 (0 of 90 ZN settings rejected by Romano-Wolf at 5%).**

### Family tests per contract (90 settings each; combined count with wave 1: 2,650)

| contract | settings | RW rejections (5%) | BH q <= 0.10 | SPA p (best) | best setting by daily net t | passes all rules |
| --- | --- | --- | --- | --- | --- | --- |
| ZF | 90 | 0 | 0 | 0.778 | W42/quiet | 0 |
| ZN | 90 | 0 | 0 | 0.997 | W09/all | 0 |
| TN | 90 | 0 | 0 | 0.974 | W09/all | 0 |
| ZB | 90 | 0 | 0 | 1.000 | W08/quiet | 0 |
| UB | 90 | 0 | 0 | 0.856 | W06/quiet | 0 |

Zero-trade settings (kept in the family, untestable: no variance): ZF 3 (W10/quiet, W25/all, W25/quiet); ZN 3 (W10/quiet, W25/all, W25/quiet); TN 3 (W08/quiet, W10/quiet, W25/quiet); ZB 3 (W10/quiet, W25/all, W25/quiet); UB 3 (W10/quiet, W25/all, W25/quiet)

Leads (not rejected on ZN, RW-rejected on at least two other contracts): none.

### All 90 ZN settings by daily net t

Per-trade figures in bp; t = Newey-West (lag 5) t of the daily net series; sub-periods 2010-12, 2013-15, 2016-18.

| setting | trades | trades/day | gross/trade | net/trade | daily net t | sub-periods + | RW p | q | gross >= 3x RT | MDE <= mean |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W09/all | 11 | 0.005 | +0.499 | +0.445 | +0.81 | 3/3 | 1.000 | 1.000 | yes | no |
| W32/quiet | 64 | 0.029 | +0.129 | +0.074 | +0.42 | 2/3 | 1.000 | 1.000 | no | no |
| W42/quiet | 144 | 0.065 | +0.106 | +0.052 | +0.40 | 2/3 | 1.000 | 1.000 | no | no |
| W36/quiet | 57 | 0.026 | +0.067 | +0.013 | +0.30 | 1/3 | 1.000 | 1.000 | no | no |
| W44/all | 45 | 0.020 | +0.090 | +0.035 | +0.09 | 1/3 | 1.000 | 1.000 | no | no |
| W44/quiet | 9 | 0.004 | +0.072 | +0.018 | +0.03 | 1/3 | 1.000 | 1.000 | no | no |
| W32/all | 494 | 0.224 | +0.050 | -0.004 | -0.06 | 1/3 | 1.000 | 1.000 | no | no |
| W10/all | 366 | 0.166 | +0.043 | -0.011 | -0.09 | 1/3 | 1.000 | 1.000 | no | no |
| W33/quiet | 425 | 0.193 | +0.045 | -0.009 | -0.20 | 2/3 | 1.000 | 1.000 | no | no |
| W07/all | 95 | 0.043 | -0.020 | -0.074 | -0.23 | 2/3 | 1.000 | 1.000 | no | no |
| W24/quiet | 396 | 0.180 | +0.035 | -0.019 | -0.26 | 1/3 | 1.000 | 1.000 | no | no |
| W06/quiet | 42 | 0.019 | -0.045 | -0.100 | -0.48 | 1/3 | 1.000 | 1.000 | no | no |
| W06/all | 153 | 0.070 | -0.068 | -0.123 | -0.50 | 1/3 | 1.000 | 1.000 | no | no |
| W33/all | 2007 | 0.911 | +0.025 | -0.030 | -0.79 | 0/3 | 1.000 | 1.000 | no | no |
| W09/quiet | 6 | 0.003 | -0.243 | -0.297 | -0.80 | 0/3 | 1.000 | 1.000 | no | no |
| W08/quiet | 1 | 0.001 | -1.277 | -1.332 | -1.00 | 0/3 | 1.000 | 1.000 | no | no |
| W07/quiet | 27 | 0.012 | -0.162 | -0.216 | -1.01 | 0/3 | 1.000 | 1.000 | no | no |
| W28/all | 1400 | 0.636 | +0.011 | -0.043 | -1.15 | 1/3 | 1.000 | 1.000 | no | no |
| W24/all | 895 | 0.406 | -0.024 | -0.078 | -1.23 | 1/3 | 1.000 | 1.000 | no | no |
| W02/all (adapted) | 841 | 0.382 | -0.082 | -0.136 | -1.27 | 1/3 | 1.000 | 1.000 | no | no |
| W35/quiet | 220 | 0.100 | +0.016 | -0.039 | -1.31 | 1/3 | 1.000 | 1.000 | no | no |
| W04/quiet | 78 | 0.035 | -0.153 | -0.207 | -1.40 | 1/3 | 1.000 | 1.000 | no | no |
| W30/quiet | 710 | 0.322 | -0.021 | -0.075 | -1.41 | 0/3 | 1.000 | 1.000 | no | no |
| W05/quiet | 70 | 0.032 | -0.157 | -0.211 | -1.44 | 1/3 | 1.000 | 1.000 | no | no |
| W42/all | 807 | 0.366 | -0.068 | -0.123 | -1.53 | 0/3 | 1.000 | 1.000 | no | no |
| W04/all | 271 | 0.123 | -0.225 | -0.279 | -1.57 | 0/3 | 1.000 | 1.000 | no | no |
| W15/quiet | 130 | 0.059 | -0.144 | -0.198 | -1.59 | 0/3 | 1.000 | 1.000 | no | no |
| W05/all | 259 | 0.118 | -0.265 | -0.319 | -1.71 | 0/3 | 1.000 | 1.000 | no | no |
| W08/all | 4 | 0.002 | -3.165 | -3.219 | -1.92 | 0/3 | 1.000 | 1.000 | no | no |
| W43/quiet | 382 | 0.173 | -0.070 | -0.125 | -1.92 | 1/3 | 1.000 | 1.000 | no | no |
| W13/quiet | 30 | 0.014 | -0.326 | -0.381 | -1.96 | 0/3 | 1.000 | 1.000 | no | no |
| W28/quiet | 427 | 0.194 | -0.029 | -0.083 | -1.99 | 0/3 | 1.000 | 1.000 | no | no |
| W03/all | 469 | 0.213 | -0.222 | -0.276 | -2.05 | 0/3 | 1.000 | 1.000 | no | no |
| W34/all | 1091 | 0.495 | -0.066 | -0.121 | -2.13 | 0/3 | 1.000 | 1.000 | no | no |
| W12/quiet (adapted) | 33 | 0.015 | -0.560 | -0.614 | -2.19 | 1/3 | 1.000 | 1.000 | no | no |
| W40/quiet | 701 | 0.318 | -0.065 | -0.119 | -2.39 | 1/3 | 1.000 | 1.000 | no | no |
| W19/all | 1603 | 0.728 | -0.133 | -0.187 | -2.39 | 1/3 | 1.000 | 1.000 | no | no |
| W30/all | 2048 | 0.930 | -0.047 | -0.101 | -2.45 | 1/3 | 1.000 | 1.000 | no | no |
| W20/quiet | 90 | 0.041 | -0.404 | -0.458 | -2.47 | 0/3 | 1.000 | 1.000 | no | no |
| W21/quiet (adapted) | 126 | 0.057 | -0.281 | -0.336 | -2.48 | 1/3 | 1.000 | 1.000 | no | no |
| W13/all | 69 | 0.031 | -0.455 | -0.509 | -2.63 | 0/3 | 1.000 | 1.000 | no | no |
| W20/all | 400 | 0.182 | -0.352 | -0.406 | -2.64 | 0/3 | 1.000 | 1.000 | no | no |
| W18/quiet | 139 | 0.063 | -0.282 | -0.337 | -2.70 | 0/3 | 1.000 | 1.000 | no | no |
| W43/all | 1657 | 0.752 | -0.054 | -0.108 | -2.70 | 0/3 | 1.000 | 1.000 | no | no |
| W21/all (adapted) | 430 | 0.195 | -0.281 | -0.336 | -2.76 | 0/3 | 1.000 | 1.000 | no | no |
| W31/quiet | 45 | 0.020 | -0.257 | -0.311 | -2.79 | 0/3 | 1.000 | 1.000 | no | no |
| W38/quiet | 444 | 0.202 | -0.037 | -0.091 | -2.80 | 0/3 | 1.000 | 1.000 | no | no |
| W12/all (adapted) | 59 | 0.027 | -0.816 | -0.870 | -2.91 | 1/3 | 1.000 | 1.000 | no | no |
| W40/all | 1418 | 0.644 | -0.136 | -0.191 | -3.03 | 0/3 | 1.000 | 1.000 | no | no |
| W23/all | 880 | 0.400 | -0.192 | -0.246 | -3.06 | 0/3 | 1.000 | 1.000 | no | no |
| W45/all | 1958 | 0.889 | +0.011 | -0.044 | -3.16 | 0/3 | 1.000 | 1.000 | no | no |
| W17/all | 1120 | 0.509 | -0.211 | -0.266 | -3.23 | 0/3 | 1.000 | 1.000 | no | no |
| W38/all | 1899 | 0.862 | -0.053 | -0.107 | -3.26 | 0/3 | 1.000 | 1.000 | no | no |
| W45/quiet | 1898 | 0.862 | +0.013 | -0.042 | -3.37 | 0/3 | 1.000 | 1.000 | no | no |
| W03/quiet | 141 | 0.064 | -0.302 | -0.357 | -3.40 | 0/3 | 1.000 | 1.000 | no | no |
| W31/all | 119 | 0.054 | -0.227 | -0.281 | -3.45 | 0/3 | 1.000 | 1.000 | no | no |
| W15/all | 287 | 0.130 | -0.455 | -0.509 | -3.49 | 0/3 | 1.000 | 1.000 | no | no |
| W22/quiet (adapted) | 125 | 0.057 | -0.329 | -0.383 | -3.62 | 0/3 | 1.000 | 1.000 | no | no |
| W18/all | 553 | 0.251 | -0.381 | -0.435 | -3.82 | 0/3 | 1.000 | 1.000 | no | no |
| W23/quiet | 322 | 0.146 | -0.204 | -0.259 | -3.88 | 0/3 | 1.000 | 1.000 | no | no |
| W22/all (adapted) | 369 | 0.168 | -0.438 | -0.492 | -4.03 | 0/3 | 1.000 | 1.000 | no | no |
| W36/all | 205 | 0.093 | -0.084 | -0.138 | -4.07 | 0/3 | 1.000 | 1.000 | no | no |
| W02/quiet (adapted) | 419 | 0.190 | -0.310 | -0.365 | -4.47 | 0/3 | 1.000 | 1.000 | no | no |
| W01/all | 2073 | 0.941 | -0.249 | -0.303 | -4.49 | 0/3 | 1.000 | 1.000 | no | no |
| W26/quiet | 654 | 0.297 | -0.174 | -0.229 | -5.00 | 0/3 | 1.000 | 1.000 | no | no |
| W34/quiet | 815 | 0.370 | -0.105 | -0.160 | -5.34 | 0/3 | 1.000 | 1.000 | no | no |
| W01/quiet | 576 | 0.262 | -0.278 | -0.332 | -5.51 | 0/3 | 1.000 | 1.000 | no | no |
| W27/quiet | 188 | 0.085 | -0.177 | -0.231 | -5.54 | 0/3 | 1.000 | 1.000 | no | no |
| W11/quiet | 1155 | 0.524 | -0.131 | -0.185 | -5.63 | 0/3 | 1.000 | 1.000 | no | no |
| W19/quiet | 573 | 0.260 | -0.320 | -0.374 | -5.72 | 0/3 | 1.000 | 1.000 | no | no |
| W29/quiet | 362 | 0.164 | -0.217 | -0.272 | -6.08 | 0/3 | 1.000 | 1.000 | no | no |
| W11/all | 2019 | 0.917 | -0.178 | -0.232 | -6.19 | 0/3 | 1.000 | 1.000 | no | no |
| W17/quiet | 457 | 0.207 | -0.283 | -0.337 | -6.21 | 0/3 | 1.000 | 1.000 | no | no |
| W27/all | 469 | 0.213 | -0.160 | -0.214 | -6.24 | 0/3 | 1.000 | 1.000 | no | no |
| W35/all | 2183 | 0.991 | -0.024 | -0.078 | -6.30 | 0/3 | 1.000 | 1.000 | no | no |
| W29/all | 508 | 0.231 | -0.246 | -0.301 | -7.27 | 0/3 | 1.000 | 1.000 | no | no |
| W26/all | 1522 | 0.691 | -0.225 | -0.280 | -8.23 | 0/3 | 1.000 | 1.000 | no | no |
| W41/quiet | 761 | 0.346 | -0.148 | -0.202 | -9.24 | 0/3 | 1.000 | 1.000 | no | no |
| W39/quiet | 853 | 0.387 | -0.201 | -0.256 | -9.66 | 0/3 | 1.000 | 1.000 | no | no |
| W16/quiet | 3855 | 1.751 | -0.087 | -0.142 | -10.65 | 0/3 | 1.000 | 1.000 | no | no |
| W41/all | 1619 | 0.735 | -0.119 | -0.173 | -11.21 | 0/3 | 1.000 | 1.000 | no | no |
| W16/all | 5984 | 2.717 | -0.106 | -0.160 | -12.00 | 0/3 | 1.000 | 1.000 | no | no |
| W39/all | 1849 | 0.840 | -0.220 | -0.274 | -12.44 | 0/3 | 1.000 | 1.000 | no | no |
| W37/quiet | 2555 | 1.160 | -0.212 | -0.267 | -15.00 | 0/3 | 1.000 | 1.000 | no | no |
| W14/quiet | 1206 | 0.548 | -0.447 | -0.501 | -16.50 | 0/3 | 1.000 | 1.000 | no | no |
| W14/all | 2131 | 0.968 | -0.432 | -0.486 | -19.61 | 0/3 | 1.000 | 1.000 | no | no |
| W37/all | 5207 | 2.365 | -0.196 | -0.250 | -22.20 | 0/3 | 1.000 | 1.000 | no | no |
| W10/quiet | 0 | 0.000 | n/a | n/a | n/a | 0/3 | n/a | n/a | no | yes |
| W25/all (adapted) | 0 | 0.000 | n/a | n/a | n/a | 0/3 | n/a | n/a | no | yes |
| W25/quiet (adapted) | 0 | 0.000 | n/a | n/a | n/a | 0/3 | n/a | n/a | no | yes |

### Gross by rule group, all: trade-weighted mean gross per trade (bp)

| rule group | ZF | ZN | TN | ZB | UB |
| --- | --- | --- | --- | --- | --- |
| Crabel W01-W11 | -0.111 | -0.180 | -0.142 | -0.092 | +0.033 |
| Raschke/Connors W12-W17 | -0.142 | -0.207 | -0.127 | -0.145 | -0.038 |
| Williams W18-W20 | -0.127 | -0.221 | -0.192 | -0.197 | -0.041 |
| Taylor W21-W22 | -0.167 | -0.354 | -0.348 | -0.254 | -0.155 |
| Market Profile W23-W31 | -0.072 | -0.107 | -0.095 | -0.078 | -0.025 |
| VWAP W32-W37 | -0.070 | -0.097 | -0.091 | -0.074 | -0.048 |
| London/OR/Camarilla W38-W43 | -0.093 | -0.112 | -0.045 | -0.062 | -0.025 |
| ADX gapper W44 | -0.381 | +0.090 | +0.141 | -0.515 | -0.397 |
| Bond intraday momentum W45 | +0.002 | +0.011 | -0.004 | +0.006 | +0.012 |

### Gross by rule group, quiet: trade-weighted mean gross per trade (bp)

| rule group | ZF | ZN | TN | ZB | UB |
| --- | --- | --- | --- | --- | --- |
| Crabel W01-W11 | -0.162 | -0.205 | -0.099 | -0.103 | -0.003 |
| Raschke/Connors W12-W17 | -0.129 | -0.184 | -0.093 | -0.136 | -0.041 |
| Williams W18-W20 | -0.214 | -0.323 | -0.249 | -0.186 | -0.047 |
| Taylor W21-W22 | -0.249 | -0.305 | -0.443 | -0.303 | -0.143 |
| Market Profile W23-W31 | -0.034 | -0.102 | -0.035 | -0.073 | -0.040 |
| VWAP W32-W37 | -0.090 | -0.144 | -0.101 | -0.102 | -0.047 |
| London/OR/Camarilla W38-W43 | -0.053 | -0.109 | -0.061 | -0.069 | -0.030 |
| ADX gapper W44 | +0.003 | +0.072 | -0.304 | -0.561 | +0.312 |
| Bond intraday momentum W45 | +0.006 | +0.013 | +0.000 | +0.006 | +0.010 |

### Gross edge, all settings

Settings with mean gross per trade >= 3x the round trip: ZF 4/90, ZN 1/90, TN 6/90, ZB 3/90, UB 7/90. Settings with positive mean gross: ZF 16/90, ZN 15/90, TN 16/90, ZB 16/90, UB 30/90. Settings with daily gross NW t >= 2 (<= -2): ZF 1 (31), ZN 0 (44), TN 0 (28), ZB 0 (37), UB 0 (19).
