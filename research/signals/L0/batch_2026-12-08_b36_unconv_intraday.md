# L0 batch 36: intraday methods from public practitioner sources (pre-registration)

Written 2026-12-08 (pushed 23:17 New York, be2e02a) by Claude, before any return of these rules was computed.
The push time is in git. Why this batch: four scouts searched public, no-account practitioner channels
(video and podcast pages, open TradingView scripts, forums and newsletters, Chinese broker research);
see `research/ideas/unconventional_2026-12-08/` and its `SUMMARY.md`. The scouts computed no returns.
Their sources are context, not evidence: every claim in them is unverified, and nothing in a verdict
rests on them.

## Binding rules

Each card's rule is the section named below, frozen by the specifics written here, which win where
the two differ. Where both are silent, the screener writes numbered rulings in REPORT.md before any
return is computed.

| card | source section | data |
|---|---|---|
| TAILREV-1 | `chinese_sources.md` A1 | 1-minute bars |
| SMT-1 | `tradingview_scripts.md` section 1 | 5-minute bars from 1-minute |
| ONINV-1 | `tradingview_scripts.md` section 4 | 1-minute bars, settlements |
| SETLVL-1 | `video_podcast.md` V1 | 1-minute bars, settlements |
| OPENVOL-1 | `video_podcast.md` V3 | 1-minute bars |
| FVG-1 | `tradingview_scripts.md` section 2 | 3-minute bars from 1-minute, 1-second for limit fills |
| RELBRK-1 | PAT-2 screen E lead (`research/signals/PAT-2/claude_e/REPORT.md`) | 1-second and 1-minute bars |

### Frozen specifics

**TAILREV-1 (CICC tail-reversal persistence).**
- H1 (`TAILREV-1/H1/zn-open`):
  - Windows on ZN regular hours: A = 08:20-13:45, B = 13:45-14:10, C = 14:10-14:35 and
    D = 14:35-15:00, each the mean of 1-minute closes.
  - A day is bullish if B < A and D > C, and bearish in the mirror case.
  - Signal on day d: day d is bullish and at least 2 of d-1, d-2 and d-3 are bullish. Bearish
    is the mirror.
  - Enter long (short) at the 08:25 close of d+1 and exit at the last trade at or before
    15:00 of d+1.
  - Exclude FOMC statement days as day d, and early closes.
- S1 (`TAILREV-1/S1/zn-close`): enter at the last trade at or before 15:00 of day d and exit at
  15:00 of d+1.
- S2 (`TAILREV-1/S2/strip`): H1 on ZF, ZB and UB, pooled with ZN in one equal-DV01 daily P&L.

**SMT-1 (cross-contract swing divergence).**
- Swings: ATR-zigzag pivots on 5-minute bars, as in PAT-2's catalogue G1 with its default
  setting. A pivot is dated at its confirmation bar.
- H1 (`SMT-1/H1/zn-vs-zb`):
  - Trigger at the close of a 5-minute bar t: ZN closes above its last confirmed swing high.
  - Condition: ZB's highest high from the time of ZN's last swing high up to bar t stays below
    ZB's own last confirmed swing high. ZB has not confirmed, so this is a bearish divergence.
  - Enter short ZN at the next bar's open.
  - Stop: one tick above ZN's highest high since the trigger, measured at the trigger.
  - Exit at the stop, at the opposite confirmed ZN swing, or after 60 minutes, whichever comes
    first; flat by 14:55.
  - Lows are the mirror case.
  - Regular hours 08:20-14:55. Bars containing an 08:30 or 10:00 release, FOMC or an auction
    result are excluded as triggers.
- S1 (`SMT-1/S1/zn-vs-zf`): ZF as the correlate.
- S2 (`SMT-1/S2/curve`):
  - Same triggers as H1.
  - Trade a DV01-neutral ZN-ZB curve position toward re-convergence: sell ZN and buy ZB on a
    bearish ZN trigger.
  - Exit on the same clock as H1, without the price stop.

**ONINV-1 (one-sided overnight inventory).**
- Shares: over the Globex 1-minute bars from 18:00 to 08:19, the share of closes above the
  prior 15:00 settlement (a), and the volume-weighted share (b). Both are known at 08:19.
- H1 (`ONINV-1/H1/zn-0820`):
  - Short ZN at the 08:20 open if (a) = 1 or (b) >= 0.9. Long in the mirror case.
  - Exit when price touches the prior settlement, or at 11:00, whichever is first.
  - Days with an 08:30 release are included and reported apart.
- S1 (`ONINV-1/S1/zn-0835`): entry at the 08:35 close.
- S2 (`ONINV-1/S2/zf-zb`): H1 on ZF and ZB.

**SETLVL-1 (prior settlement as an overnight level).**
- Level S: the prior session's 15:00 settlement. Window: 18:00-08:19.
- H1, the magnet arm (`SETLVL-1/H1/zb-fade`), on ZB:
  - Trigger: the first 1-minute bar whose range comes within one tick of S, approaching from
    one side.
  - Fade at that bar's close. Stop 3 ticks beyond S, target 6 ticks, 60-minute time stop.
- S1, the break arm (`SETLVL-1/S1/zb-break`):
  - Trigger: after the first touch, the first close 3 ticks or more through S.
  - Follow it. Stop at S, target 6 ticks, 60-minute time stop.
- S2 (`SETLVL-1/S2/zn`): H1 and S1 on ZN.
- Diagnostic (reported only): the bounce rate at S against 20 random levels drawn from the same
  overnight price range, as PAT-2's L1.

**OPENVOL-1 (volume shock at a regional open).**
- Windows, each 15 minutes from its start: 18:00 (Globex reopen), 19:00 (Tokyo; 20:00 when
  New York is on standard time), 03:00 (London) and 08:20 (US).
- H1 (`OPENVOL-1/H1/zn-all`):
  - Signal: the window's volume is at or above the 90th percentile of the same window over the
    prior 60 sessions, and the window's price change is non-zero.
  - Enter at the window's close in the direction of the price change. Exit 60 minutes later.
  - Exclude 08:20 windows on days with an 08:30 release.
- S1 (`OPENVOL-1/S1/zn-overnight`): the 18:00, Tokyo and London windows only.
- S2 (`OPENVOL-1/S2/zf-zb`): H1 on ZF and ZB.

**FVG-1 (ICT silver-bullet fair value gap).**
- FVG on 3-minute bars:
  - Bullish if bar t's low is above bar t-2's high; bearish in the mirror case.
  - Size at least 0.15 x ATR(14).
- H1 (`FVG-1/H1/zn-1011`):
  - Take the last qualifying FVG that forms 10:00-11:00 on a day without a 10:00 release, in
    the "super-strict" sense: its box is not broken against it by 11:00, and the 11:00 close
    lies beyond the box's far edge.
  - From 11:00 to 12:00, rest a limit order at the box's near edge. The order is filled only if
    1-second bars trade through it by one tick.
  - Stop one tick beyond the box's far edge. Target the prior RTH session's high (low) for a
    long (short), or 14:55, whichever is first.
- S1 (`FVG-1/S1/zn-0304`): the London window, 03:00-04:00, with entry 04:00-05:00.
- S2 (`FVG-1/S2/zn-5m`): H1 on 5-minute bars.

**RELBRK-1 (release-minute break of a prior-session low).**
- H1 (`RELBRK-1/H1/zn-low`):
  - Trigger: on an 08:30 release day, ZN trades below the prior RTH session's low, or the prior
    Globex session's low, for the first time that day between 08:30:00 and 08:44:59.
  - Short at the last trade of the 1-second bar that ends one minute after the first trade
    through the level. Exit 60 minutes after entry.
- S1 (`RELBRK-1/S1/zn-low-15`): the same with a 15-minute hold.
- S2 (`RELBRK-1/S2/zn-high`): prior-session highs, long; the mirror case, which E did not see.
- S3 (`RELBRK-1/S3/zb-low`): H1 on ZB.
- This card is results-informed: screen E saw the effect in all three windows without latency or
  cost. Its development window is contaminated. It passes only on validation net > 0 with
  floored daily t >= 2.0 and recent net > 0, with latency and desk-v1 cost.

## Common rules

The common rules of batch 31 (`batch_2026-12-08_b31_clocks.md`) apply unchanged:
- seal 2025-01-01;
- futures windows (development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024),
  all read in one run and reported apart;
- desk-v1 at USD 3k DV01 per order, plus a one-tick-per-side stress;
- L0 gates on development, book admission on development and validation, recent net > 0;
- fewer than 100 development trades means underpowered;
- clock and P&L conventions.

In addition:
- **desk-v2.** desk-v2 is reported only (PROCESS.md). Its figure comes from the environment
  variable `UST_DESK_V2_BP` and is never written to a file.
- **Families.** Within a card, H1 is the primary hypothesis. Secondaries are reported, and a
  Holm adjustment is taken over the card's arms on development.
- **Stops and targets.** Stops and targets fill at the first 1-second bar that trades through
  them, at the level plus one tick of slippage for stops. Limits fill at the level only when
  traded through by one tick.

## Who screens what

Two independent Claude background agents, each screening all seven cards, in worktrees under
the sibling `ust-alpha-studies/` folder:
- screen A: `research/signals/L0/claude/b36a/`, run id `claude-r0-20261208`;
- screen B: `research/signals/L0/claude/b36b/`, run id `claude-r1-20261208`.

Neither may read the other's folder.

## Results

Two independent Claude screens: A in `claude/b36a`, B in `claude/b36b`. Each cell gives events,
net bp per event at desk-v1, and floored daily t.

| card (H1) | screen | development | validation | recent |
|---|---|---|---|---|
| TAILREV-1 | A | 135, -0.31 (-0.99) | 87, -0.21 (-0.41) | 27, -1.99 (-1.74) |
| TAILREV-1 | B | 127, -0.38 (-1.22) | 81, -0.09 (-0.18) | 25, -1.98 (-1.61) |
| SMT-1 | A | 438, -0.30 (-7.37) | 171, -0.16 (-1.89) | 78, -0.33 (-3.19) |
| SMT-1 | B | 338, -0.34 (-7.84) | 139, -0.32 (-4.74) | 77, -0.33 (-3.45) |
| ONINV-1 | A | 1,069, -0.19 (-2.71) | 500, -0.35 (-2.41) | 273, -0.32 (-1.45) |
| ONINV-1 | B | 1,046, -0.19 (-2.71) | 491, -0.35 (-2.36) | 267, -0.35 (-1.53) |
| SETLVL-1 | A | 1,333, -0.05 (-3.81) | 631, -0.09 (-3.83) | 274, -0.09 (-2.42) |
| SETLVL-1 | B | 1,015, -0.05 (-3.07) | 475, -0.08 (-3.03) | 200, -0.09 (-1.76) |
| OPENVOL-1 | A | 829, -0.10 (-2.44) | 421, -0.17 (-2.82) | 204, -0.16 (-1.53) |
| OPENVOL-1 | B | 814, -0.09 (-2.02) | 430, -0.14 (-2.15) | 213, -0.07 (-0.57) |
| FVG-1 | A | 460, -0.38 (-7.56) | 217, -0.38 (-4.66) | 113, -0.57 (-6.25) |
| FVG-1 | B | 430, -0.40 (-8.34) | 205, -0.32 (-3.54) | 108, -0.65 (-7.95) |
| RELBRK-1 | A | 53, -0.55 (-1.68) | 31, +0.39 (0.74) | 28, +0.66 (1.02) |
| RELBRK-1 | B | 42, -0.47 (-1.29) | 28, +0.38 (0.65) | 19, +0.86 (0.97) |

**Decision (Claude, 2026-12-08): all seven cards are rejected, and none is a book candidate.**

- Every arm in both screens has a negative development net. Development gross is at or below one
  round trip everywhere.
  - Holm finds nothing on the winning side.
  - The one-tick stress loses everywhere.
  - Correlation with the EOM-1 proxy is |r| <= 0.09.
- SMT-1 and FVG-1 lose through their stops: over 80% of exits are stops. The practitioner
  framing, a tight structural stop with a distant target, pays the spread and slippage on most
  trades.
- **RELBRK-1** fails its own rule.
  - Validation and recent net are positive in both screens, but the validation floored t is
    0.65-0.74 against the required 2.0, at about 8 events a year.
  - The ZB arm (S3) is the best: validation +0.55 (t 1.42), recent +0.85 (t 1.27).
  - The PAT-2 lead does not survive latency and cost at a tradable size.
- **SETLVL-1 diagnostic** (both screens): the prior settlement does stop overnight price more
  often than random levels.
  - The excess first-touch hold rate on ZB is about +5 points in development and validation
    (t 3-5), and smaller in recent.
  - The fade's gross is still about -0.02 bp a trade. The level is real but too small to trade.
- **Pre-registration error.** The batch file reversed the Tokyo clock: 09:00 Tokyo is 19:00 New
  York on standard time and 20:00 on daylight time. Both screens followed the text as written and
  also reported the correct clock, which is no better (B: development -0.12 bp, t -2.94).
- **FVG-1 edge wording.** Both screens read "the 11:00 close beyond the box's far edge" as beyond
  the whole box, as in the source. The literal text would contradict the limit order at the near
  edge.
- **Calendars.** "08:30 release day" is the BLS calendar, plus all Thursdays in screen A. The repo
  has no Census or BEA 08:30 calendar.
- desk-v2 was not computed.
