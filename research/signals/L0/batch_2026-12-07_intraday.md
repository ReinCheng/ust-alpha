# L0 batch 11 (2026-12-07): intraday 2.0, new information and aggregation of weak edges

Owner, 2026-12-07: "we need intraday charts, a few minutes; brainstorm properly; we must find
something; use everything you know; then aggregate many good ones." This batch is written before any
conditional statistic of its cards is computed.

## What the earlier intraday work teaches (the design of this batch follows from it)

1. **Real gross edges exist, each below the cost.** Curve and fly reversion (CRV-1, +0.045 bp a trade
   gross, about half the two-leg cost); ZN's own five-minute reversal (XA-1, gross t 5.5, about half a
   round trip); the rest-of-day move into the 15:00 settlement (SEAS-1, gross Sharpe about 1 on ZN);
   fading strip-wide order flow (OFI-1b, development t 4.0); a 70-input forecast (INTRA-1, IC 0.02-0.024
   at 15-30 minutes). Each one alone loses after costs.
2. **Price-only chart rules have no gross edge at 5-60 minutes** (2,650 settings, waves 1-2; the
   owner's quiet-market momentum, batch 4, is negative before costs). The next minutes give back a bit:
   a trend visible on a one-minute chart is already priced.
3. **Several edges decayed after 2020** (GK-112C, ONI-1, SEAS-1b, OFI-1b after 2025, INTRA-1 holdout B
   IC 0.007). The market got faster; anything found in 2010-2018 must show it survives 2016-2018.
4. **Execution is worth about a quarter of the cost** (EXEC-1: imbalance-timed passive orders save
   0.026-0.030 bp an order on ZN).

So the batch has three kinds of card: **new information** that the earlier inputs did not carry
(listed curve spreads, volume, option gamma, the policy path in Eurodollar futures, chart images of the
whole strip), **cheaper expression** of edges known to exist (one listed-spread order instead of two
legs), and **aggregation** (one netted position from every weak edge, traded with a no-trade band and
passive execution).

## Rules for every screen (fixed now)

- Extract `data/studies/l0b11/` (development sessions 2010-06-07..2018-12-31 only;
  `scripts/l0_extract.py l0b11 --roots ZT ZF ZN TN ZB UB ES NQ CL GC 6E 6J GE NOB FYT BOB TUF TUT NON
  --all-contracts GE NOB FYT BOB TUF TUT NON`): 1-minute bars (front contract for the outrights and
  cross-asset roots; every listed instrument for Eurodollar futures and the inter-commodity spreads),
  `rolls.parquet`, `desk_cost.toml` (desk-v1 at USD 3k DV01 per order), plus `calendars/` (FOMC, BLS
  08:30 releases, coupon auctions to 2018), `tickflow_1m/` (the project's one-minute trade-flow
  features, 2010-2018) and `option_chain/root=ZN/` (the point-in-time OZN settlement chain, trade dates 2010-2018).
  TN rows before 2016-01-11 are an older contract: dropped.
- New York time; a bar is known at its close; fills at the close of the first minute after the
  deciding bar (one-minute delay); positions closed by 15:00 unless a card says otherwise; P&L in yield
  bp per USD 3k DV01 with the duration proxies of `src/ustalpha/ta/engine.py`.
- Costs: outrights at `desk-v1` per order at USD 3k DV01. Listed inter-commodity spreads (card ICS-1)
  at the new cost ID `ics-v1`: per order, half of one listed spread tick (the tick read from the price
  grid of each spread and date) plus USD 1.25 per leg contract, with the spread sized so its
  long-maturity leg carries USD 3k DV01; the two-leg `desk-v1` cost is reported beside it. Stress for
  every card: one tick of the traded instrument plus USD 2.50 per contract per round trip.
- **Pass to L1** (PROCESS section 1): H1 net NW t >= 2.0, the sign in at least 2 of 3 sub-periods
  (2010-12, 2013-15, 2016-18) **and positive in 2016-18**, mean gross >= 3x the desk round trip of the
  instrument traded, validation MDE at most the development mean. Everything reported per sub-period
  and per year, gross beside net, with PROCESS 2c concentration and the impulse path.
- Every evaluated variant goes to the screener's `trials.jsonl`; the H1 of each card is the decision,
  secondaries are reported with Holm inside the card.

## Card I1: CHART-2, the whole strip's one-minute chart read by a neural network

- **question:** does a convolutional network that reads the last 60 one-minute bars of ZT, ZF, ZN, ZB,
  ES and the Eurodollar reds (GE 5th-8th quarterly, averaged) **as one multi-channel image** predict
  ZN's next 30 minutes better than chance, and better than INTRA-1's tabular inputs (IC 0.02)? Jiang,
  Kelly and Xiu (JF 2023) on images; the new part is the cross-instrument picture (how the curve and
  equities moved together over the last hour), which no tabular rule of ours encoded as a shape.
- **images:** every 5 minutes 08:30-14:25 New York; one channel per instrument: OHLC bars 1 pixel
  each, scaled to the instrument's own 60-minute range, plus volume in the bottom fifth; 64 x 60 x 6.
- **label and model:** sign of ZN's return from the fill to +30 minutes (15 minutes reported). JKX's
  small CNN (or scikit-learn's MLPClassifier on the flattened image if PyTorch cannot run without
  changing the project's lock file; say which), walk-forward by year: train on all years before y,
  predict y for 2014..2018; 5 seeds averaged; early stopping on the last 20% of training years.
- **H1:** long or short 1 unit of ZN when the ensemble's |p - 0.5| exceeds its 90th percentile in the
  training years; hold 30 minutes; overlapping signals add 1/6 unit each (JKX portfolio form).
- **benchmark:** the same pipeline on INTRA-1-style tabular inputs from the same bars (returns over 5,
  15, 30, 60 minutes per instrument and relative volume): the image must add IC.
- **counterparty:** none specific (pattern learning). **regimes:** 2016-18 is the decay test.
- **power:** about 1,250 out-of-sample sessions x 72 decisions; the top-decile rule trades about 7 a
  day: thousands of trades, MDE about 0.05 bp a trade against a needed gross of about 0.2.

## Card I2: ICS-1, curve reversion traded as one listed spread order

- **question:** CRV-1 found real reversion of DV01-neutral curves after large 60-minute moves (+0.045
  bp gross) that two legs at desk cost could not pay. CME lists the same curves as single instruments
  (FYT = ZF/ZN, NOB = ZN/ZB, BOB = ZB/UB, TUF = ZT/ZF, TUT = ZT/ZN, NON = TN/ZN from 2016). Does the
  reversion, traded as one spread order, beat the `ics-v1` cost?
- **H1:** in FYT, NOB and BOB (the liquid three; one pooled rule, results also per spread): when the
  spread's 60-minute change (in yield bp of the curve, from the legs' duration proxies and the listed
  ratio) is beyond 2 rolling standard deviations (sd over the prior 20 sessions of 60-minute changes,
  same clock), fade it at the next minute's close; exit after 60 minutes or at 15:00. 09:00-14:55 only;
  no entries in the 10 minutes after an 08:30 release, a 10:00 release, 13:00 auctions or FOMC
  statements (those are information, not liquidity).
- **secondaries:** thresholds 1.5 and 2.5 sd; 30 and 120-minute holds; passive entry (a resting order
  at the touch, filled only if the next minute trades through it); the same rule legged at desk cost.
- **counterparty:** hedgers and index trackers who move one tenor first; curve arbitrageurs restore it
  within the hour; the listed spread lets us be that arbitrageur at one order.
- **power:** CRV-1 saw thousands of qualifying moves; MDE about 0.02 bp a trade.
- **data note:** the screener reads each spread's leg ratio from its symbol (for example `FYT 03-02`)
  and checks it against the outright prices (spread = ratio-weighted leg difference), reporting the
  tick grid by year. Spreads with too few trades in a minute are not traded that minute.

## Card I3: VOLREV-1, volume tells liquidity moves from information moves

- **question:** Campbell, Grossman and Wang (QJE 1993) and Llorente, Michaely, Saar and Wang (RFS
  2002): price moves on high volume tend to continue (information), moves on low volume tend to reverse
  (liquidity). Our reversal (XA-1) and momentum (batch 4) tests ignored volume. Does ZN's next 30
  minutes depend on the volume behind its last 15-minute move?
- **H1:** at each 15-minute bar close 09:00-14:30 outside event windows (as I2): if |15-minute return|
  > 1.5 rolling sd (same time of day, prior 20 sessions) and relative volume (bar volume / same-time
  median of the prior 20 sessions) < 0.8: fade for 30 minutes; if relative volume > 2.0: follow for 30
  minutes. One rule, two legs reported apart; ZN decides, ZF ZB UB replicate.
- **counterparty:** a liquidity-demanding trader who moves price without news pays the reversal to
  liquidity providers (us); an informed flow on volume keeps going.
- **power:** thousands of qualifying bars; MDE about 0.03 bp a trade.

## Card I4: GAMMA-2, option gamma decides whether intraday moves revert or run

- **question:** when option open interest near the money is large, hedgers of those options trade
  against intraday moves (if they are long gamma) or with them (if short); the effect concentrates on
  days with much near-the-money gamma. OPX-1 (pinning on expiry days) was rejected; this card asks the
  broader question on every day. Options are inputs only (the desk does not trade them).
- **gamma measure:** from the point-in-time OZN settlement chain of the PREVIOUS session (available
  before the open): the dollar gamma of open interest within +-1 point of the futures settlement,
  summed over calls and puts of the nearest two monthly expiries (Black-76 at each strike's settlement
  IV), divided by its rolling 60-session median: `G_t`. The sign of dealer positioning is unknown, so
  the screen lets the data say it: H1 is the interaction.
- **H1:** the XA-1 reversal rule (fade ZN's last 5-minute move when beyond 1.5 rolling sd, hold 15
  minutes, 09:00-14:30, outside event windows) traded only on days with `G_t` in its top tercile; the
  same rule on bottom-tercile days is the comparison (reported, and its sign is the "short gamma"
  reading).
- **counterparty:** option hedgers rebalancing deltas mechanically.
- **power:** about 700 top-tercile sessions, thousands of trades; MDE about 0.04 bp a trade.

## Card I5: STIRLEAD-1, the policy path moves first

- **question:** policy news (speeches, data surprises, Fed headlines) reprices the Eurodollar reds
  (quarterlies 5-8, the path one to two years out) before the 2-year and 5-year futures finish moving?
  XA-1 tested equity, oil, gold and currency leads; the STIR strip was never tested as a lead.
- **H1:** every minute 08:00-14:55 outside the first 3 minutes after scheduled events: if the reds'
  1-minute change (mean of GE 5-8, in bp) is beyond 2 rolling sd and ZF's same-minute change is less
  than half of the reds' change times the rolling 60-session beta of ZF on the reds, trade ZF toward
  the beta-implied move at the next minute's close; exit after 10 minutes. ZT and ZN reported.
- **counterparty:** slower bond-futures participants; high-frequency arbitrage should kill it, so a
  null is the prior. **power:** MDE about 0.02 bp a trade if hundreds of triggers a year.

## Card I6: AGG-1, one netted position from every weak edge (the owner's "aggregate many")

- **question:** each known gross edge is smaller than its cost. If their signals are summed into one
  target position in ZN (and one in ZF), traded only when the target moves by more than a no-trade
  band, with EXEC-1's imbalance-timed passive orders, do the edges add up to more than the cost?
- **components (frozen definitions from their pre-registrations, development code reused):**
  (a) XA-1's own-reversal signal on ZN 5-minute returns; (b) SEAS-1's rest-of-day move into the
  15:00 settlement (last 30 minutes); (c) OFI-1b's fade of extreme strip-wide flow (from
  `tickflow_1m`); (d) CRV-1's curve-fade signal mapped to the ZN leg; (e) I3's volume-conditioned
  signal. Each component is turned into an expected-return forecast in bp by its development
  regression slope estimated **walk-forward** (expanding, refitted each January on earlier years only),
  the forecasts are summed, and the target position is `w = clip(sum / (lambda x sigma^2), -3, 3)`
  units with sigma the rolling 30-minute sd; lambda fixed so that the median |w| is 1 in the training
  years.
- **H1:** trade ZN to `w` only when |w - current| > 1 unit; fills at the next minute's close at desk
  cost (decision) and with EXEC-1's P2 saving applied as a sensitivity (not decision). 08:30-15:00;
  flat by 15:00.
- **secondaries:** no-trade band 0.5 and 2 units; each component alone through the same machinery (so
  the gain from aggregation is measured, not assumed); ZF.
- **counterparty:** the components' own (liquidity provision, settlement hedging, curve arbitrage).
- **power:** walk-forward out-of-sample 2012-2018; thousands of position changes. The decay test is
  2016-18, as everywhere in this batch.
- **note on later windows:** the components' validation and holdout windows were read by their own
  studies, so an AGG-1 pass is confirmed on a **forward** window (from 2027), not on 2019-2026.

## Who screens what

| card | screener | output |
|---|---|---|
| I1 CHART-2 | Claude agent | `L0/claude/chart2/` |
| I2 ICS-1 | Codex (after TREND-1) | `L0/codex/ics1/` |
| I3 VOLREV-1, I4 GAMMA-2, I5 STIRLEAD-1 | Claude agent | `L0/claude/b11/` |
| I6 AGG-1 | Claude agent | `L0/claude/agg1/` |

A card that passes gets an independent second screen (Codex or Antigravity) from this text alone
before its L1 pre-registration. Evidence lanes: Grok (intraday Treasury futures evidence on listed
spreads, gamma, STIR leads and aggregation), Gemini Deep Research #39 (intraday edges that grew after
2020, and how fast traders aggregate weak signals).

## Results

### I6 AGG-1 (Claude agent, 2026-12-07): stops at L0

`L0/claude/agg1/REPORT.md`. Walk-forward out-of-sample 2012-2018, ZN band 1: gross +0.121 bp/day
(t 1.43), net -0.878 (t -9.72), 36.8 units traded a day, gross 0.12x cost; sub-periods net 2012
-1.20, 2013-15 -0.92, 2016-18 -0.73 (gross +0.23, t 1.99); every year negative. Components nearly
uncorrelated (|r| < 0.10); each alone is negative net (best OFI-1b -0.012, gross t 2.63). Bands 0.5
and 2 and ZF all negative. EXEC-1 passive saving as a sensitivity lifts net to +0.08 to +0.12 (t
below 1.5). Lesson: combination cannot rescue edges whose gross per trade is a tenth of one order's
cost; turnover comes from components switching on and off.

### I3 VOLREV-1, I4 GAMMA-2, I5 STIRLEAD-1 (Claude agent, 2026-12-07): all stop at L0

`L0/claude/b11/REPORT.md`. Development 2010-06..2018-12, desk-v1 at USD 3k DV01 per order.
- **VOLREV-1** H1 ZN: 2,623 trades, gross -0.031, net -0.085 bp a trade (t -4.05); every root and leg
  negative. Exploratory reading: the sign is reversed (moves on more than 3x volume reverse about 0.1
  bp in ZB/UB), still about one round trip.
- **GAMMA-2** H1 top tercile: 6,066 trades, gross +0.013, net -0.041 (t -5.02). Gamma does not
  condition the reversal (top minus bottom -0.003, t -0.23). The reversal is real (all days gross t
  3.1) but 0.3 of the round trip, and most of it happens in the fill minute. Chain is 2-5 days old at
  decision time in this extract (timestamping).
- **STIRLEAD-1** H1 ZF: 13,029 trades, gross +0.010 (t 2.0), net -0.030 (t -5.98); ZT gross t 4.4
  but 0.4 of the round trip; gross fades by 2016-18. The reds do lead, but the catch-up is inside the
  first minute (fill-minute move +0.014 to +0.046), before a delayed order fills.

### I2 ICS-1 (Codex, 2026-12-07): stops at L0

`L0/codex/ics1/REPORT.md`. Pooled FYT/NOB/BOB H1: 1,891 fills, gross +0.0096 bp a trade (t 0.65),
net -0.201 (daily NW t -11.4); every sub-period and year negative net. **The premise failed twice:**
the gross reversion seen in CRV-1 is near zero once the listed spread itself is traded (only 37% of
submitted orders find a print of two packs), and the listed round trip (`ics-v1`, mean 0.211 bp) is
*more* expensive than the two outright legs at desk cost (0.089 bp), because the listed spread tick is
coarse against the curve's DV01. Per spread: BOB has the largest gross (+0.085, t 2.5, 128 trades) but
0.6x its round trip. The legged version at desk cost (S4): gross +0.032 (t 2.7), net -0.056 (t -4.9).
2016-18 gross +0.044 (t 2.4), net -0.179. Passive entry proxy loses (adverse selection: gross -0.11).
Listed spread tape is thin: 77-99% of minutes have no trade in the selected front.

### I1 CHART-2 (Claude agent, 2026-12-07): stops at L0

`L0/claude/chart2/REPORT.md`. CNN on 60-minute six-instrument images, walk-forward 2014-2018 (91,263
decisions): pooled IC 0.016 at 30 minutes (tabular benchmark 0.012), 0.010 at 15 (benchmark 0.020).
H1: 10,303 trades, gross +0.004 bp a trade (0.08x the round trip), net -0.050 (daily t -4.58),
negative in every sub-period. Both models mostly learned the one-hour reversal already known from
XA-1; nothing moves after entry.

Lesson for the intraday line: every gross edge found at minute scale is used up within about a minute.
It is an execution input (timing orders we already want), not a stand-alone sleeve.
