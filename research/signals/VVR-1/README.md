# VVR-1 · Equity volatility-to-volume ratio and Treasury returns (ZF, 12 tranches): pre-registration

Written by Claude on 2026-12-04, before any equity volume statistic was computed (only root names
and file spans were looked at). Changes after this point go under "Amendments" with a date and a
reason; the original text stays.

Category: Cross-asset › Equity trading activity (book E: a month, with 12-month tranches). Study
level **L1**, a cheap check by design (`PROCESS.md` section 1; candidate card 28 in
`QUEUE_proposal_2026-12-04b.md`), on the fast track (section 2a): Claude and Codex first, Grok and
Antigravity from `research/signals/pending_studies.toml`.

```
name / family / version: VVR-1 / cross_asset.equity_volatility_volume / v1
lineage:        Schraeder, Sojli, Subrahmanyam and Tham, "Equity Trading Activity and Treasury Bond
                Risk Premia", JFQA 58(2), 2023, 677-710: the yearly change in the log ratio of equity
                volatility to trading volume (CRSP stocks) predicts 12-month Treasury excess returns,
                1964-2018 (2-year 0.743, 5-year 1.756, bootstrap p 0.01 / 0.03, R-squared 0.03-0.05;
                with CP and Ludvigson-Ng controls 2009-2018: 0.669, p < 0.001).
mechanism:      When volatility rises relative to volume, uninformed traders have withdrawn ahead of a
                macro regime shift; investors demand a higher bond risk premium over the next year.
question:       With ES futures as the equity proxy, does a ZF position in the direction of the
                yearly change in log VVR, held in 12 monthly tranches, earn money after the desk's cost
                after 2010, and more than the same rule on equity volatility alone?
target:         H1 (decides). Monthly P&L in yield bp per USD 3k DV01, and USD.
inputs+latency: ES and MES 1-minute bars, all expiries (daily returns and dollar volume, known at each
                session's 16:00 New York close); ZT, ZF, ZN 1-minute bars (15:00 marks).
universe/time:  month ends 2010-06 .. 2026-10; first signal 2011-07.
landing shape:  book E, one decision a month.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Marks and returns**: `PROCESS.md` section 2b (C1) and TSM-1 section 1: 14:59 bar close of the
   front contract; single-contract returns in yield bp with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN); rolls
   at 15:00 on the session before the front switches.
2. **Daily inputs.** For each CME equity session d: r_d = the ES front-contract log return from the
   15:59 bar close of the previous session to that of d (front = the extract's volume-based front;
   never across a roll: on a roll day use the new front on both closes); V_d = dollar volume over the
   session (18:00 New York the evening before to 17:00), summed over all ES expiries (contracts ×
   front close × 50) plus MES (× 5) from its 2019 listing.
3. **Monthly ratio.** VVR_m = (mean over the month's sessions of |r_d|) / (mean of V_d), using only
   sessions closed before the decision (the decision is at 15:00 on the month's last session, so that
   session's close is not used: it falls into month m + 1).
4. **Signal.** S_t = log VVR_t − log VVR_{t−12} (the paper's yearly change), first available at the
   end of 2011-07 (2010-07 is the first full month).
5. **H1.** At each decision open a tranche of (1/12) × sign(S_t) units of ZF (one unit = USD 3k DV01;
   positive = long), held 12 months; the position is the sum of the live tranches, traded to target
   at 15:00 on the last trading session of the month.
6. **Windows of P&L.** Calendar months by the month the P&L is earned (a 2019 month includes tranches
   opened in 2018); the extract ends 2022-12-31, so tranches opened in 2022 are cut there.
7. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01; |Δw| orders at a
   trade, 2|w| at a roll. **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[vvr1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (first tranche 2011-07) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

Data: `data/studies/vvr1` (reader `ustalpha.studies.vvr1`, built by `scripts/study_extract_vvr1.py`):
the CARRY-1 extract copied unchanged plus a daily table per equity root (ES, MES, NQ, YM, and RTY if
held: session date, front close, front log return, dollar volume) to 2022-12-31. Development is
inside the paper's 1964-2018 sample; validation is after it.

**Prior exposure, stated now.** REB-1 and XA-1 read ES front bars before 2023; XMOM-1 used ES returns
before 2023-03 (its holdout reads ES from 2023-03); EOM-1's holdout read ZN month-end prices. No
equity volume statistic was ever computed.

## 3. Statistics

Per window: months, mean |w|, share long / short, mean monthly gross and net (bp per unit), NW t
(lag max(floor(4(T/100)^(2/9)), 2), and also lag 12 because tranches overlap), annualised Sharpe, hit
rate, best and worst month and the mean without each, leave-one-year-out t range, the stress, USD
per month at one unit; by year.

**Benchmarks (reported, not tests).** (a) Always long ZF at one unit. (b) The same rule on the yearly
change of log mean |r_d| alone (volatility without volume); H1 minus (b) with its NW t.
**Diagnostics:** the correlation of the H1 position with XMOM-1's 12-month ES sign; the share of
months where the volatility and the volume parts of S_t move the same way.

## 4. Power, written down now

About 90 monthly decisions, but a 12-month horizon gives only about 7 independent years. At the
paper's R-squared (correlation about 0.2 with annual returns) the expected t is about 0.5: a pass
needs an effect about three times the paper's. This is a cheap check of existence, not a test with
power; a rejection does not refute the paper.

## 5. Secondary family (development only; every variant counted; Holm)

1. The equal-weighted VVR of ES, NQ and YM (RTY from 2017 if held).
2. z-scored S_t (expanding standard deviation, at least 24 months) instead of its sign, w per tranche
   = clip(z, −1, 1) / 12.
3. A one-month hold: w = sign(S_t), no tranches.
4. ZN instead of ZF.
5. ZT instead of ZF (the paper's effect is in 2-5-year bonds).

5 tests. Reported, not counted: the stress, by year, the benchmarks, the diagnostics.

## 6. Expectations written down now

ES futures volume shifted with the MES launch (2019) and the growth of options and ETFs, so the
ratio has structural breaks unrelated to macro. VVR rose in 2011, 2015-2016, 2018 and 2020 (volatility
spikes) and fell in calm years; H1 would be long ZF after the spikes, which were followed by falling
yields in 2011-2012, 2016 and 2019-2020, but not in 2022. A development pass is possible because the
spikes line up with rallies; a fail is the most likely outcome given power.

## 7. Kill criteria (fixed now)

1. **Development:** mean monthly net ≤ 0 or NW t < 1.5 (the lag-12 t also ≥ 1.0) → reject.
2. **Validation:** mean monthly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then one
   holdout run by Claude (mean net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else `watch`). If TAIL-1
   also passes and their positions correlate above 0.5, they are merged.

## 8. Process

`research/signals/PROCESS.md` (fast track, section 2a; conventions, section 2b): this file and
`[vvr1]` before any study; Codex builds the extract (`research/briefs/coi1_vvr1_data_codex.md`);
Claude and Codex study it alone from `research/briefs/signal_vvr1_study.md`; review; FINAL,
`decision.json`, trials, registry, page.

## Amendments
