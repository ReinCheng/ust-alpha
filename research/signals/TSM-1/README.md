# TSM-1 · Front-end time-series momentum in Treasury futures: pre-registration

Written by Claude on 2026-12-04, before this project computed any ZT or ZF outright trend statistic
for this purpose. Changes after this point go under "Amendments" with a date and a reason; the
original text stays.

Category: Momentum › Policy-path trend (book D/E: weeks). Study level **L1** (`PROCESS.md` section 1;
candidate card 16 in `QUEUE.md`), run on the fast track (section 2a): Claude and Codex first,
Grok and Antigravity from `research/signals/pending_studies.toml` when their quota is free.

```
name / family / version: TSM-1 / momentum.tsmom_front_end / v1
lineage:        Sihvonen, "Yield Curve Momentum", Review of Finance 28(3), 2024, 805-830 (US 1-10y
                bonds, monthly 1971-2019: the past 1-month return predicts the next month; the
                effect falls with maturity; Sharpe above 0.8 at short maturities after positive
                months); Moskowitz, Ooi and Pedersen, JFE 2012; Cieslak, RFS 2018 (mechanism).
                Counter-evidence: Huang, Li, Wang and Zhou, JFE 2020. Proposal:
                research/signals/QUEUE_proposal_2026-12-03.md section 16.
mechanism:      The Fed moves gradually and investors under-forecast how far a cycle will go, so
                changes in the expected policy path are autocorrelated; the 2-year carries most of it.
question:       Does the sign of ZT's last 21-session return, held for a week, earn money after the
                desk's cost, out of sample, beyond simply being long ZT?
target:         H1 (decides). Weekly P&L in yield bp per USD 3k DV01, and USD.
inputs+latency: ZT and ZF 1-minute bars (15:00 New York marks, the close of the 14:59 bar);
                configs/calendars/fomc_dates.csv for a diagnostic only.
universe/time:  weeks 2010-06 .. 2026-11.
landing shape:  book D/E, one decision a week.
kill criteria:  section 7, fixed now.
```

## 1. Definitions

1. **Daily mark.** The close of the 14:59 New York one-minute bar of the session's front contract
   (the extract's `is_front`). If that bar is missing, the last bar at or before 14:59 in the same
   session and contract; a session with no bar from 14:00 on has no mark and is listed.
2. **Daily return** in yield bp: `r_d = (P_d / P_{d-1} − 1) × 10⁴ / D`, D = 1.9 for ZT and 4.1 for
   ZF (the project's fixed duration proxies), computed in ONE contract: on the session the front
   switches, the return is measured in the contract held the day before (the old contract has no bars
   on the switch day, so the position rolls at 15:00 on the session before the switch, and that
   day's return uses the new contract from that roll mark onward). A return never spans two contracts.
3. **Signal.** `S_t = Σ r_d` over the 21 sessions ending at decision session t (sessions t−20..t,
   each a 15:00-to-15:00 return). Long-bond sign convention: S > 0 means ZT prices rose (yields fell).
4. **H1.** At 15:00 New York on the last trading session of each week: long ZT at USD 3k DV01 if
   S > 0, short if S < 0, flat if S = 0 or if fewer than 21 valid returns exist. Hold until the next
   decision. Trade only when the target changes.
5. **Weekly P&L** = position sign × the sum of the daily returns from the decision to the next one
   (yield bp per unit; × 3,000 × 1 bp = USD).
6. **Costs (decision, `desk-v1`).** The desk's all-in cost per order at USD 3k DV01: a reversal is
   two orders (close and open), an entry from flat or an exit to flat one, a roll two.
   **Stress (`tick-v1`):** one tick + USD 2.50 per contract per round trip.

## 2. Windows (`configs/holdouts.toml`, `[tsm1]`; by decision date)

| window | dates | use |
|---|---|---|
| development | 2010-06-07 .. 2018-12-31 | design (the first decision needs 21 returns) |
| validation | 2019-01-01 .. 2022-12-31 | confirm |
| holdout | 2023-01-01 .. 2026-11-20 | declared; not run at L1 |

The data are the CARRY-1 extract (`data/studies/carry1`, reader `ustalpha.studies.tsm1`): every
futures bar after 2022-12-31 is physically absent. A position open at the last validation decision
closes at its next 15:00 mark inside the extract (or is dropped and listed).

**Prior exposure, stated now.** (a) The CARRY-1 studies computed weekly 15:00 ZT and ZN returns in
development and validation, but only as legs of a DV01-neutral 2s10s position; no outright ZT trend
statistic. (b) The XMOM-1 studies computed a 12-month own-trend (TSMOM) rule on ZF month-ends in
development and validation, and Claude has seen that it beat the equity-conditioned rule; for that
reason no 12-month lookback is in this study's family. (c) No ZT or ZF trend statistic of 2023-2026
was ever computed; the CARRY-1 holdout on the same dates was never run.

## 3. Statistics

Per window: weeks, position changes, share of weeks long / short / flat, mean weekly gross and net
(bp), NW t (lag max(floor(4(T/100)^(2/9)), 2)), annualised Sharpe, hit rate, worst and best week and
the mean without each, the stress, USD per week and per day at USD 3k DV01; by year; long and short
weeks separately.

**Benchmark (reported, not a test).** Always long ZT (rolls only) over the same weeks; H1 minus the
benchmark with its NW t.

**Diagnostics (reported, not tests).** H1's net with weeks containing an FOMC statement removed
(`configs/calendars/fomc_dates.csv`), to separate the trend from the post-FOMC drift; the correlation
of H1's weekly net with the weekly change of ZT's yield proxy (−Σ r_d).

## 4. Power, written down now

About 440 development weeks. Annual Sharpe s gives t ≈ s × √8.5: t ≥ 1.5 needs s ≈ 0.5. The
literature suggests 0.3-0.8 at short maturities, i.e. t ≈ 0.9-2.3: the test can find an effect of the
paper's upper size and will miss one of its lower size. From 2010 to 2015 ZT was pinned near the
zero bound, so weekly moves were small against a fixed per-order cost.

## 5. Secondary family (development only; every variant counted; Holm)

1. ZF instead of ZT (D = 4.1).
2. Monthly decisions (last trading session of the month), the same 21-session signal (the paper's
   horizon).
3. Long only: long when S > 0, flat otherwise (the paper's asymmetry after positive months).
4. Lookback 63 sessions instead of 21.
5. Scaled: weight = S / (expanding standard deviation of S over earlier decisions), clipped at ±1;
   cost |Δweight| × the 3k order cost.

5 tests. Reported, not counted: the stress, by year, the benchmark, the diagnostics.

## 6. Expectations written down now

Development holds long zero-bound stretches (2010-2015) where ZT barely moves and the cost per
reversal is large against the move, then the 2016-2018 hiking cycle (a short trend). Validation holds
the 2019-2020 cuts (a long trend) and the 2022 hikes (a strong short trend), so validation is likely
to look better than development. The literature's US effect after 2010 is not known; a flat
development result is the likely outcome. A pass would give the library its first trend sleeve, short
in hiking years, and its correlation with FOMC-1 H1 decides its portfolio use.

## 7. Kill criteria (fixed now)

1. **Development:** mean weekly net ≤ 0 or NW t < 1.5 → reject.
2. **Validation:** mean weekly net ≤ 0 → reject.
3. **L1 → L2:** if 1-2 pass, Grok and Antigravity study it blind from the same brief, then round 2
   and one holdout run by Claude (mean weekly net ≤ 0 → reject; `validated` if NW t ≥ 1.0, else
   `watch`).

## 8. Process

`research/signals/PROCESS.md`: this file and `[tsm1]` before any study; Claude and Codex study it
alone from `research/briefs/signal_tsm1_study.md`; review; round 2 only if a rule passes
development; FINAL, `decision.json`, trials, registry, page.

## Amendments

### Amendment 1 (2026-12-06, at close; corrections and roster, no rule change)
From the Fable review (`research/audit/fable_review_2026-12-05/TSM-1.md`, PASS):
1. **Prior exposure (error 1).** Section 2 says no ZT or ZF trend statistic of 2023-2026 was ever
   computed. That is wrong: FOMC-1's holdout run of 2026-11-30 computed the sign of ZT's 20-session
   return before each of its 31 meetings of 2023-02..2026-10 and published ZN's window return by that
   sign (`research/signals/FOMC-1/holdout_fomc1.py`, `holdout_fomc1_events.csv`, column
   `zt_trend_up`; `holdout_fomc1.json`), and XMOM-1's validation, which computed a 12-month ZF trend
   rule, runs to 2023-03-17. The `[tsm1]` holdout is therefore partly exposed for the family
   `momentum.tsmom_front_end`, not clean. It was never run.
2. **Power note (error 2).** The "0.3-0.8" Sharpe in section 4 is not a strategy Sharpe: 0.82 is the
   Sharpe of holding the 2-year bond in months after a positive month (it contains the unconditional
   premium, 0.43). The paper's appendix implies about 0.39 for the long/short form at 2 years, below
   buy-and-hold, reports that the short side lowers the Sharpe at every maturity, and that the
   one-month effect fell after the financial crisis.
3. **Roster.** The Grok and Antigravity studies owed under the fast track were cancelled; TSM-1 closes
   on Claude's full study and Codex's study, which blanks the signal after unmarked sessions (52% of
   development weeks flat), plus the review's independent recomputation.
