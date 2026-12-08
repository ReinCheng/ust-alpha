# L0 batch 14 (2026-12-07): passive and faster execution for the two reversal near misses

Written before any return of these rules under the execution policies below is computed. Owner,
2026-12-07 evening: yes to a passive-execution retest of the two technical near misses. Owner
decisions the same evening also close G10 (US Treasuries only) and desk client flow (not available),
and confirm that the desk cost table is the only execution-cost data. So the levers left are better
execution of edges we already measured and slower UST books.

Two rules had a real gross edge that the one-minute fill delay and two crossing orders ate:

- **R05 (CCI fade), ZN 60-minute bars, all hours** (TA-SCAN wave 1, `batch_2026-12-07_ta.md`):
  0.80 trades a day, gross +0.151 bp a trade (2.77x the desk round trip), net t 1.60, positive in 3
  of 3 sub-periods. It was picked as the best-sampled near miss after the wave-1 results
  (Romano-Wolf p 1.0), so development is spent for it. Its validation window has never been read.
- **ZN's own five-minute reversal** (the zero-beta contrast of XA-1, `research/signals/XA-1/FINAL.md`):
  gross +0.026 bp a trade at five minutes, t 5.5 in development, about half the round trip. The
  GAMMA-2 and STIRLEAD-1 screens found the same thing: most of the reversal happens in the minute
  between the decision and a delayed fill. XA-1's validation window was read for the ES-led H1, and
  its zero-beta contrast was described as earning about the same as H1, so validation is partly
  seen for this rule.

## Data

- `data/norm/v1/ohlcv-1s` (one-second OHLCV of trades, 2010-2026) for fills, and the one-minute bars
  and calendars used by the original screens for signals (the TA engine, `src/ustalpha/ta/`, and the
  XA-1 study extract). The front contract each session is the one the original screen used. Both
  must name the same instrument in a session, otherwise the session is skipped and counted.
- Windows (`configs/holdouts.toml` conventions): development 2010-06-07..2018-12-31, validation
  2019-01-01..2022-12-31, holdout 2023-01-01 onward. **Nothing from 2023 or later is read.** The
  one-year tick tape (2025-12..2026-11, trades and top of book) lies inside the holdout. It is kept
  for a confirmation by Claude only if a card passes.
- New York time. Duration proxy ZN 6.3. P&L in yield bp per trade at USD 3k DV01 per order.

## Signals (unchanged from the original screens)

- **P1 R05-PAS.** CCI(20) on 60-minute ZN bars (all hours variant). Long when CCI crosses back above
  -100; short when it crosses back below +100; exit when CCI crosses 0. Common TA conventions:
  entries 08:20-14:30, everything flat by the 14:55 close, flips allowed
  (`research/lit/technical_analysis/catalogue.md`). The decision is at the bar close.
- **P2 REV5-PAS.** At every minute end 08:35-14:55 (skipping 13:59-14:30 on FOMC days), r = ZN's
  five-minute yield-bp return to the end of minute t. z = r divided by the standard deviation of r at
  the non-overlapping five-minute decision clocks of the previous 20 trading days (at least 10). When
  |z| >= 2, take position -sign(r) in price terms (fade the move), hold 5 minutes, one position at a
  time.

## Execution policies (fixed now)

Each order is USD 3k DV01. Prices are trade prices from one-second bars. "Cross" means filling at the
open of the next one-second bar with a trade, paying `desk-v1` at USD 3k DV01 per order (as in every
earlier screen). A "rest" order joins at the last trade price of the decision second and pays only the
exchange fee (USD 1.25 per contract per side, the `tick-v1` fee). It fills at its limit only if a later
one-second bar trades **at least one tick through** the limit within T seconds: low <= limit - 1 tick
to buy, high >= limit + 1 tick to sell. A touch at the limit never fills (no queue credit). An unfilled
order crosses at second T.

- **E0 (baseline, as originally screened):** cross at the first minute after the decision (one-minute
  delay). Recomputed here on the same sessions so every policy is compared on identical trades.
- **E1 (H1 policy): rest 30 s, then cross**, for both entry and exit orders. The order starts at
  the decision second, with no one-minute delay.
- **E2 immediate:** cross at the decision second + 1 s, with no one-minute delay.
- **Secondaries (Holm, 4 per card):** E1 with T = 10 s; E1 with T = 60 s; rest on entry only (exit
  crosses at once); E1 in the quiet variant (P1) or on the 08:35-11:00 clocks only (P2).

The fill rule is deliberately conservative: no half-spread credit and no queue credit. A resting
order that fills does so because the price moved through it, so adverse selection is in the P&L by
construction. The reported passive fill rate should therefore sit below EXEC-1's 21% (8% without
trade-through fills).

## Decision

- **P1 R05-PAS** (development already spent): decided on **validation 2019-2022 under E1**. Pass if:
  - the daily net Newey-West t (lag 5) is >= 2.0, positive in at least 3 of the 4 years;
  - the mean gross per trade is >= 3x the mean paid cost per round trip;
  - the result holds at stress cost (aggressive legs one tick plus USD 2.50; passive legs the fee
    plus half a tick).

  Development under E1 is reported beside it, not used.
- **P2 REV5-PAS:** decided on **development under E1** with the usual L0 rules:
  - net t >= 2.0;
  - same sign in 2 of 3 sub-periods and positive in 2016-18;
  - gross >= 3x the paid round trip;
  - validation MDE <= the development mean.

  If it passes, validation 2019-2022 under E1 must also show net t >= 1.5 and a positive mean. That
  bar is lower because validation is partly seen.
- **Holm over the two H1s** (two tests). Secondaries carry Holm inside each card and do not decide.
- A card that passes goes to an independent second screen, then to a holdout run by Claude on
  2023-2026. That run includes a tick-level replay on the 2025-12..2026-11 tape with the EXEC-1 engine
  (`research/signals/EXEC-1/`).

## Report (every policy, every card)

- Trades and trades a day.
- Passive fill share by order side, entry and exit.
- Mean seconds to fill.
- Gross and net per trade, and daily net with t; stress net.
- Mean paid cost per round trip against E0's.
- By year and by sub-period; long and short apart.
- Adverse selection: the P&L of passively filled trades against the same trades under E2.
- Concentration (PROCESS 2c), skipped sessions by reason, and a causality check (corrupt every
  one-second bar after the fill second and show that decisions and fills are unchanged).

Trials go to `trials.jsonl`: ids like `R05PAS-1/H1/E1`, `REV5PAS-1/S1/E1T10`, sample `development` or
`validation`, cost_id `desk-v1`.

## Who screens what

| cards | screener | output |
|---|---|---|
| P1 R05-PAS, P2 REV5-PAS | Claude agent (Opus), own worktree | `L0/claude/b14/` |

Codex and Antigravity are building the notebook backlog. A card that passes gets its second screen
from one of them, from this text alone.

## Results

Claude agent screen (`L0/claude/b14/REPORT.md`, run `claude-r0-20261207`, 359 trial rows).
**Both cards fail; Holm p 1.00 for each H1.**

| card | decided on | E0 (1-min delay) | E1 rest 30 s (H1) | E2 immediate | verdict |
|---|---|---|---|---|---|
| P1 R05-PAS | validation 2019-22 | net −0.105, t −1.13 | net −0.206, t −2.20 | net −0.099, t −1.06 | fail (every rule) |
| P2 REV5-PAS | development | net −0.047, t −8.84 | net −0.131, t −19.3 | net −0.033, t −6.22 | fail; validation not read |

Net is bp per trade; t is the daily-series Newey-West t.

- **Passive makes both worse.** A resting order fills only after the price trades through it, so the
  fills are the trades that were going wrong. Passive-entry markouts are about −0.10 to −0.12 bp at
  10-60 s, against about 0 for crossed entries. The fee saving against `desk-v1` is about 0.011 bp per
  leg, and one ZN tick is about 0.2 bp of yield.
- **R05's development edge does not carry out of sample under any execution.** Its validation gross
  is −0.05 bp under E0 and E2, negative in all four years. In development it sat in a few large long
  trades (without the best 1% of trades, t 0.37).
- **Crossing at once (E2) helps the five-minute reversal a little but not enough.** Gross rises from
  +0.007 to +0.021, which is 0.39x the round trip.
- **The fill-rule caveat cuts in the screen's favour.** The passive fill share (39-64%) is far above
  EXEC-1's because one-second OHLC cannot tell a marketable limit from a resting one. That flatters
  E1's cost, and E1 still loses.
- **What this closes.** Under this desk's cost, execution cannot rescue the technical near misses. The
  TA lane (wave 1, wave 2, TA-3 daily, CHART-1/2, TREND-1, TAD-1 and this retest) is closed for
  standalone sleeves.
