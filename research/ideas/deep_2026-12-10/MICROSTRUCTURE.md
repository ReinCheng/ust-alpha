# Microstructure lane feasibility (2026-12-10)

Research agent report, saved by Claude from the agent's final message (subagents cannot write .md files).
Predictive statistics use only the disclosed pilot month 2025-12-01..2025-12-31 (22 sessions), which is
excluded from any later test and recorded as an EXPOSURE line under `[shared_seal]` in
`configs/holdouts.toml` and as `MICRO-PILOT` in `research/trials.csv`. Costs are in ticks of public quoted
spread (tape replays), never desk figures.

**Verdict: the signals are real but the lane is dead as a sleeve.** Queue imbalance predicts the next 10-60 s
mid move strongly (IC 0.25-0.31), but the predicted move is only about 0.2-0.5 of a tick, while a taker round
trip costs 1 tick. Resting orders are adversely selected (EXEC-2), and the desk's algo already uses imbalance
for execution. Prior of net Sharpe >= 1.5 at USD 3k DV01 per order: about 3%.

## 1. What the tape holds

- Databento GLBX.MDP3, nanosecond `ts_event` / `ts_recv`. `bbo-1s` = end-of-second snapshots with last trade;
  `tbbo` = top of book before each trade; `trades` with aggressor side (B at the ask 99.8%, A at the bid 99.8%).
- `trades` and `tbbo`: 263 weekday sessions 2025-12-01..2026-12-04; `bbo-1s`: 318 UTC days. `mbo` raw only,
  2026-10-29..2026-12-04 (about 26 sessions), front two contracts of the Treasury roots. No `mbp-10`.
  `ohlcv-1s` 2010-06..2026-11 for all eight Treasury roots (trade bars only).
- ES, NQ, SR3, SR1, ZQ: trades only, no quotes. TWE quotes effectively absent.

| root | spread = 1 tick 08:30-15:00 (night) | median touch, lots | median orders at touch | trades a day |
|---|---|---|---|---|
| ZT | 99.6% (99.0%) | 3,335 | 132 | 37k |
| Z3N | 61.8% (50.7%) | 8.5 | 4.5 | 1.9k |
| ZF | 99.9% (99.6%) | 1,571 | 170 | 73k |
| ZN | 100.0% (100.0%) | 3,040 | 338 | 103k |
| TN | 99.3% (97.9%) | 847 | 99 | 42k |
| ZB | 99.9% (99.7%) | 887 | 131 | 42k |
| UB | 99.7% (98.8%) | 479 | 91 | 37k |

Every quote-based variable exists only after the 2025-01-01 seal; pre-seal data supports trade-sign signals
only via the tick rule (already mined: OFI-1, SWEEP-1, SEMI-1). A USD 3k DV01 order is 2-5% of the touch on
every root except Z3N.

Persistence (autocorrelation, no returns): queue imbalance ZN/ZF/ZT 0.79/0.76/0.88 at 1 s, 0.36/0.30/0.48 at
10 s, 0.08/0.05/0.12 at 60 s, about 0.01-0.03 at 300 s. OFI on 1-second snapshots about 0.

## 2. Buildable signals

OFI (approximate from 1-s snapshots; exact only from 5 weeks of `mbo`), queue imbalance (= microprice, since
the spread is pinned at one tick), trade-sign imbalance, cross-tenor lead-lag at >= 1 s (sub-second only
approximately), Treasury vs ES trade prices, SR3 trades leading Treasuries.

## 3. Power

ZN mid move sd 0.12 / 0.31 / 0.61 ticks at 1 / 10 / 60 s; the mid does not move in 98.6% / 91% / 71% of
windows. At most about 2,000 independent queue-imbalance forecasts a day. Minimum IC for net Sharpe 2 (trade
only the best bucket, round trip c ticks):

| horizon | frictionless | c = 1 | c = 0.5 | c = 0.25 | c = 0.1 |
|---|---|---|---|---|---|
| 1 s | 0.0008 | impossible | 1.13 | 0.57 | 0.23 |
| 10 s | 0.003 | 0.90 | 0.47 | 0.25 | 0.11 |
| 60 s | 0.006 | 0.51 | 0.28 | 0.16 | 0.08 |
| 300 s | 0.014 | 0.30 | 0.17 | 0.11 | 0.06 |

Breadth is never the constraint; cost is. Public-tape replays on ZN: crossing at once costs 1 tick a round
trip, imbalance-gated about 0.8 tick; passive fills lose about three quarters of a tick to adverse selection.

## 4. Pilot (December 2025 only; disclosed and excluded)

| ZN (ZF) | h | IC no delay | IC 1 s delay | move top 10% / 1%, no delay (ticks) | 1 s delay |
|---|---|---|---|---|---|
| queue imbalance | 1 s | 0.18 (0.19) | 0.12 | 0.07 / 0.19 | 0.04 / 0.06 |
| | 10 s | 0.31 (0.31) | 0.25 | 0.24 / 0.38 | 0.18 / 0.19 |
| | 60 s | 0.29 (0.27) | 0.25 | 0.37 / 0.44 | 0.30 / 0.25 |
| trade-sign imbalance, last 1 s | 10 s | 0.04 | 0.03 | 0.03 | 0.03 |
| OFI, last 10 s | 10 / 60 s | -0.02 / -0.04 | similar | < 0.1 | - |
| own mid change, last 10 s | 10 s | -0.15 | -0.12 | 0.15 | 0.12 |
| ZF -> ZN | 10 s | 0.002 | - | 0.005 | - |
| ZN -> ZF | 10 s | 0.011-0.021 | 0.010-0.017 | 0.03 | 0.03 |
| ES -> ZN | 1-60 s | -0.01 to -0.02 | about -0.01 | 0.02-0.03 | 0.01-0.02 |

- Sub-second lead-lag is mostly staleness (vanishes with 100 ms delay).
- A combined least-squares forecast, fitted and scored on the same month (an in-sample upper bound), reaches IC
  about 0.32 at 10 s, but its top 0.1% bucket moves only 0.66 tick at 60 s with no delay (0.40 with 1 s
  delay); it never forecasts a full tick.
- The own-mid reversal is the mid snapping back after brief two-tick spreads; no traded price earns it.
- A taker trading the top imbalance decile at 60 s loses about 0.7 tick a trade.

## 5. An honest study design, only if the owner wants it

Open the tape as its own family (`microstructure.book_state_forecast`) with windows: pilot Dec 2025
(excluded); development 2026-01-02..06-30; internal holdout 2026-07-01..11-30 (already reused by EXEC-1 for
imbalance -> ZN, so it may test only the net money of a frozen never-computed rule); forward 2027-03-01..08-31
(the only clean test; needs the weekly top-up including `mbo`). Gate 0: the top bucket's move after 5 ms /
50 ms / 1 s latency must be at least 1.25x the policy's round trip; a taker failing at 50 ms is closed for good.
Passive routes only after a queue model is validated against `mbo`. Production would need co-location, an MDP
3.0 feed handler and iLink order entry. The desk's algo already uses imbalance, so trading with it costs more
than the desk average (EXEC-1 review: the timing saving falls 38-72% when the signal agrees with the
imbalance). Natural home: the execution layer (EXEC-1b), not a sleeve.

## 6. Prior

About 3% (range 1-5%) for a sleeve with net Sharpe >= 1.5 at USD 3k DV01 per order. It would rise to perhaps
10-15% only if the desk can execute signal-direction orders at a small fraction of a tick, missed and chased
fills included: an owner question (EXEC-2), not a tape question.

**Recommendation:** do not open the lane as a sleeve; at most a narrow EXEC-1b execution-overlay study once
forward `mbo` exists.
