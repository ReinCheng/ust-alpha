# GK-112 · Post-release first-minute reversal: pre-registration

Written by Claude on 2026-11-30, before any GK-112 result on the data below was computed. Changes
after this point are listed under "Amendments" with a date and a reason; the original text stays.

```
name / family / version: GK-112 / event_macro.release_reversal / v1
mechanism:      At scheduled 08:30 ET BLS releases, liquidity providers withdraw and the first trades
                hit a thin book, so the first-minute move overshoots; as depth returns part of it
                reverts (Fleming & Remolona 1999). Competing force: slow absorption (continuation).
target:         ZN front contract (primary); ZT, ZF, TN, ZB, UB (secondary). Return in price bps of
                the front contract, also in USD per contract; approximate yield bp = price bps /
                modified duration (fixed table below).
inputs+latency: ohlcv-1s and ohlcv-1m bars of the front contract (rates_1m panel, rolls by previous
                session volume), BLS release calendar (configs/events), bbo-1s for spreads
                (2025-11-28 onward). Decision at 08:31:00 ET + delta, delta = 1 s (primary).
universe/time:  08:30 ET BLS release days 2010-06-07 .. 2026-11-20 (Employment Situation, CPI, PPI,
                ECI, import/export prices); one event per morning; degraded days and the
                exchange-incident blacklist excluded.
landing shape:  standalone alpha (book A), also a conditioner for other event signals.
kill criteria:  see section 6, fixed now.
```

## 1. Definitions

All times America/New_York; all data from `ustalpha.data.store` (read-only).

1. **Event set E.** Dates in `load_events(["empsit","cpi","ppi","eci","ximpim"])` with release time
   08:30; dates with several releases count once (type label = the set of releases). Excluded:
   Databento `degraded` days, rows of `configs/data_quality.csv` with action `exclude`, days on
   which the front contract is in its roll session, and days with no trade in [08:29, 08:30).
2. **Pre-release price.** \(P_-\) = last trade price of the front contract strictly before 08:30:00
   (last 1-second bar close in [08:25:00, 08:30:00)).
3. **First-minute price.** \(P_1\) = last trade price in [08:30:00, 08:31:00).
4. **First-minute move.** \(r_1 = 10^4 (P_1 - P_-)/P_-\) (price bps).
5. **Scale.** \(\tilde\sigma_e\) = median of \(|r_1|\) over the previous 24 events in E (strictly
   earlier dates); \(z_1 = r_1/\tilde\sigma_e\), clipped to [-5, 5]. The first 24 events are burn-in.
6. **Signal.** Primary: \(s = -z_1\) (continuous; position proportional to the standardised move).
   Secondary: \(s = -\operatorname{sign}(z_1)\cdot 1[|z_1| \ge k]\), \(k \in \{0.5, 1, 2\}\).
7. **Entry.** \(P_{in}\) = first trade at or after 08:31:00 + delta (delta = 1 s primary; 5 s and
   60 s robustness), from 1-second bars.
8. **Exit.** \(P_{out}\) = last trade at or before 08:31:00 + delta + h, h = 30 min primary;
   5 and 15 min secondary. If a second scheduled release falls inside the holding window, exit
   1 s before it (none expected in this event set; checked).
9. **Gross P&L.** \(g = s \cdot 10^4 (P_{out}-P_{in})/P_{in}\) price bps per unit of signal.
10. **Costs.** Round trip \(c\) = spread at entry and exit + fees + slippage:
    spread = median quoted spread of the front contract at 08:31-09:01 on release days in
    2025-11-28..2026-11-20 (bbo-1s), in ticks, applied as a fixed tick cost to all years
    (conservative for the more liquid recent years, optimistic only if spreads were wider before);
    fees = USD 2.50 per contract round trip; slippage = 0 base, 0.5 x spread under the G4 stress.
    For the continuous signal, cost scales with |s|.
11. **Net P&L.** \(n = g - |s| \cdot c\).

Approximate modified durations for yield conversion (CTD-based, typical 2018-2026 values; used only
for reporting yield bp): ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5.

## 2. Windows (declared in `configs/holdouts.toml`)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2019-12-31 | all design work; secondary grid |
| validation | 2020-01-01 .. 2023-12-31 | confirm sign and size with the primary spec; no re-tuning |
| holdout | 2024-01-01 .. 2025-07-31 | run once by Claude after the aggregation |
| seen | 2025-08-01 .. 2026-11-20 | used in round 3 (and consumed by Signal_research): reported, never evidence |

## 3. Statistics

- Per event: \(n_e\). Report mean, median, hit rate, t-stat with Newey-West (lag 1 over events),
  annualised Sharpe = mean/sd x sqrt(events per year), worst decile.
- Predictive: Spearman IC between \(-z_1\) and the forward return \(10^4(P_{out}-P_{in})/P_{in}\);
  NW t on the event-level ranks; OLS slope of forward return on \(r_1\).
- By release type, by year, by volatility tercile (trailing 20-day realised 1-minute vol before
  the event), MDP 2 era (before 2015-11-20) vs MDP 3.

## 4. Placebos and falsification

1. Same clock (08:30 / 08:31) on non-release weekdays: effect should vanish.
2. Release days, random minute in 09:30-11:30 instead of 08:30: effect should vanish.
3. Sign flip and shuffled-event signal: zero by construction (pipeline check).
4. Delay decay: delta = 5 s and 60 s must keep at least 70% of the 1 s net mean (G2).

## 5. Multiple testing

Primary test: one (ZN, continuous signal, h = 30, delta = 1 s). Secondary family logged in
`research/trials.csv` with its size: 6 roots x 3 horizons x 4 signal forms x 3 deltas = 216 variants;
Holm within the family; deflated Sharpe for the best secondary variant.

## 6. Kill criteria (fixed now)

Reject GK-112 if any of these hold for the primary spec:
1. development: mean net P&L <= 0 or NW t < 2.5;
2. validation: mean net P&L <= 0 (sign reversal) or less than 1/3 of the development mean;
3. non-release-day placebo shows a same-sign effect with t >= 2;
4. delta = 60 s keeps < 50% of the delta = 1 s net mean;
5. holdout (run once): mean net P&L <= 0.

Pass to `research-pass` needs gates G0-G4 of the `ust-alpha-research` skill with these event-study
adaptations: G1 uses the event-level IC (NW t >= 3 on development + validation pooled); G3 needs
the same sign in at least 4 of 6 roots and in both MDP eras.

## 7. Studies

Four independent studies (Codex, Grok, Gemini, Claude) from the brief in
`research/briefs/signal_gk112_study.md`, then critique, one revision each, aggregation:
`research/signals/GK-112/<agent>/` and `review_r1.md`. The holdout is not given to any worker.

## Amendments

(none yet)

## Why GK-112 was the first signal (moved from `research/signals/PROCESS.md` on 2026-12-04)

The most testable idea held on 2026-11-30. 08:30 ET release times are fixed in advance, 1-minute bars
since 2010 give hundreds of events (NFP, CPI, PPI, retail sales, claims) instead of the 44 in the
round-3 quick test (30-minute reversal -3.7 pbps, t = -1.7), the design needs only data that is
knowable at decision time, and the 12-month quote archive calibrates costs.
