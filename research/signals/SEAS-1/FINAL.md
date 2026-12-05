# SEAS-1 · Final aggregation (Claude, 2026-12-01)

**Decision: H1 `rejected` (before the holdout); SEAS-1b `rejected` on the holdout.** Intraday
momentum into the 15:00 settlement is real before costs in 2010-2022 (ZN gross Sharpe about 1, the
11:00 placebo earns nothing), but the desk's execution cost leaves ZN with nothing (development net
t 0.42). The best follow-up, chosen independently by Claude and Grok (UB, sized by signal strength,
14:30 → 15:00), earned +0.065 bp a day in development (t 3.2) and +0.044 in validation, then
**lost 0.037 bp a day in the 2023-2026 holdout (t −1.76; −USD 111 a day at USD 3k DV01)**, with
2025 and 2026 clearly negative. Codex's exploratory five-minute TN rule (SEAS-1c) stayed positive
but small (+USD 34 a day, t 1.38).

Correction 2026-12-05 (results audit, finding C1): from 2026-12-03 this file showed a restatement of
the sized rows (each order charged the cost of a USD 3k order times its weight: SEAS-1b holdout
−0.034, t −1.62). The desk's cost per unit of DV01 rises with order size, so weight-2 orders
(USD 6k DV01) were under-charged, and the rule's orders were no longer priced as `HOLDOUT.md` fixed
before the run. The original single run (−0.037, t −1.76, as in `research/trials.csv`) is restored
as the result of record; the restatement is kept below, labelled. The verdict does not change.

## How we got here

1. Evidence: Baltussen, Da, Lammers and Martens (JFE 2021): the return from the previous close to
   30 minutes before the close predicts the last 30 minutes in 60+ futures, 1974-2020; government
   bond futures pooled: slope 1.90 (t 6.0), timing Sharpe 1.62 before costs. Mechanism: short-gamma
   hedgers and rebalancers trade with the day's move into the close.
2. Pre-registration (`README.md`) and holdout `[seas1]` (2023-01-01 .. 2026-11-20) before any
   return; the study extract physically removed the holdout.
3. Round 1: Codex, Grok and Claude (Gemini out of quota) reject H1; the review (`review_r1.md`)
   fixed conventions C1-C4 (previous close in today's contract, scheduled vs realized FOMC days,
   exact-minute marks, test counts).
4. Amendment 2 allowed one follow-up design (SEAS-1b) to use the holdout if development desk net
   t ≥ 2.5 and validation mean > 0. Round 2: Claude (16 declared variants), Grok (20) and Codex (16)
   all passed; Claude and Grok picked the same rule. `HOLDOUT.md` and `holdout_seas1.py` were
   committed (865e7ec) and the development check reproduced round 2 exactly before the one run.

## Results (yield bp per day at USD 3k DV01 per unit, desk cost; one tick + USD 2.50 as stress)

Sized rows are the single holdout run of 2026-12-01, the result of record: each order priced at
its own size, as `HOLDOUT.md` fixed before the run (see the correction below).

| rule | development 2010-2018 | validation 2019-2022 | **holdout 2023-2026** | holdout, one tick |
|---|---|---|---|---|
| H1: ZN, sign, 14:30 → 15:00 (registered) | +0.009 (t 0.42) | +0.015 (0.43) | +0.057 (1.81), context only | −0.146 (−4.6) |
| **SEAS-1b: UB, sign × min(\|z\|, 2), 14:30 → 15:00** | +0.065 (3.21) | +0.044 (1.05) | **−0.037 (−1.76)** | −0.112 (−5.2) |
| Codex pick: UB, sign, skip scheduled FOMC | +0.049 (2.84) | +0.038 (1.06) | −0.053 (−2.98) | −0.150 (−8.3) |
| SEAS-1b with one minute of latency | +0.067 (3.27) | +0.045 (1.06) | −0.036 (−1.72) | −0.111 (−5.2) |
| SEAS-1b positions, exit 14:55 | +0.016 (0.89) | −0.037 (−0.99) | −0.058 (−2.71) | −0.133 (−6.1) |
| SEAS-1b positions, 14:55 → 15:00 only | +0.009 (0.99) | +0.039 (1.40) | −0.019 (−1.88) | −0.094 (−8.9) |
| SEAS-1c: TN, 14:55 → 15:00, filtered (exploratory) | +0.023 (3.42) | +0.044 (3.62) | +0.011 (1.38) | −0.028 (−3.5) |
| Placebo: UB, sign, 11:00 → 11:30 | −0.029 (−1.60) | −0.061 (−1.83) | −0.076 (−2.78) | −0.176 (−6.4) |

- SEAS-1b by holdout year: 2023 +0.046, 2024 +0.030, 2025 −0.101, 2026 −0.134 bp a day. The
  median day is −0.021, the 5% winsorised mean −0.034 (t −2.8); no single day explains the loss.
- Restatement (2026-12-03, labelled, not the result of record): with each sized order charged the
  USD 3k cost times its weight, SEAS-1b reads +0.069 (t 3.37), +0.048 (t 1.15) and −0.034
  (t −1.62; −USD 102 a day); verdict the same. It under-charges orders above USD 3k DV01.
- H1 (ZN) was positive in the holdout (+USD 171 a day, t 1.81), but it had been rejected on
  development and the momentum's sign and size move between contracts and years: in 2023-2026 the
  10-year continued into the close while the Ultra bond reversed. That instability is the finding.

## What we learned

1. Intraday momentum into the close exists in Treasury futures before costs, but it is a Sharpe-1
   effect at best, unstable across contracts and years, and its sign reversed in the long end in
   2025-2026. Picking the best contract on 2010-2018 (UB) did not carry forward.
2. Much of the money in 2010-2022 sat in the last five minutes before the 15:00 settlement (about
   three quarters of the UB rule's development net here; 95% in Codex's version with a 14:29
   signal). Positions closed at 14:55 earned almost nothing. That points at settlement-window flow, a microstructure question
   for OFI-1, which has order flow and quotes.
3. The desk cost is decisive at this edge size: one tick of cost turns every variant deeply
   negative; even at the desk cost a gross edge of about 0.1 bp leaves 0.05.
4. For the owner's target (about USD 3k a day on USD 3k DV01) a once-a-day 30-minute trade is too
   slow: the best development rule made about USD 200 a day.

## Researchers

- **Codex**: 8,598 exploratory rules (all counted, deflated Sharpe), exact-minute and delayed-fill
  diagnostics, the settlement-minute decomposition, the five-minute TN rule (SEAS-1c).
- **Grok**: the 20-variant SEAS-1b family with deflated Sharpe inside it; the same pick as Claude.
- **Claude**: pre-registration, extract, review, the 16-variant family, the merge, the holdout run.
- **Gemini**: out of quota for this signal (Antigravity); the Gemini app ran literature searches.

Correction 2026-12-05 (results audit, finding M8): the commit hashes above were replaced with
the matching commits (same message and time) in the current history, after the 2026-12 history
rewrite: 6984150 → 865e7ec.
