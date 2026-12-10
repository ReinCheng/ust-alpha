# L0 batch 49b screen G: REBALDR-1 (continuous 60/40 rebalancing position)

Build G (run id `claude-r0-20261210`) of card REBALDR-1 in
`research/signals/L0/batch_2026-12-10_b49b_rebaldr.md`, from the card text, the batch 31 common
rules and the code of screen E (`../b49e/run_b49e.py`, imported unchanged and pinned by sha256).
Code: `run_b49g.py`; tests: `test_run_b49g.py`. P&L in yield bp per unit of position (one unit =
USD 3k DV01); costs desk-v1 at USD 3k DV01 per order (`ustalpha.eval.desk_cost`, parameters never
shown).

## Data rulings (written before any result was computed)

- **D1** base: screen E's code is reused as is (sha256 pinned): master calendar = ZN 15:00 marks (E R1), ES and ZN 15:00-to-15:00 held-contract returns with a missing ES mark counting 0 (E R2), harness RISK-1 DV01 from the GSW curve cut at the data end (E R6, R19), stress ticks (E R7), floored t (E R9), Holm, the EOM-1 proxy (E R17) and the CLOCKWF-1 2019-2024 frozen book (E R18).
- **D2** tracker: w = 0.60 on the first session (2010-06-08); at each master session w_t = w_{t-1}(1 + R_ES) / (w_{t-1}(1 + R_ES) + (1 - w_{t-1})(1 + R_ZN)); the position uses the drifted w_t at that mark; after the mark of the last session of each month w resets to 0.60; there is no other reset (screen E's tracker with an infinite threshold).
- **D3** position: x_t = clip((w_t - 0.60) / 0.02, -1, +1) units on sessions ranked fourth-last of the month or earlier; x_t = 0 on the last three sessions of each month and on the last loaded session (no next mark: seal). S1: the same x_t (ES and ZN weights) traded in ZB. S2: no clip.
- **D4** P&L: x_t is held from the 15:00 mark of session t to the next 15:00 mark of the traded root; gross = x_t x (next mark - entry price) x 100 / DV01 of session t (price bp per yield bp), yield bp per unit. Entry price = the session's mark, or on a roll session the next contract's mark at that 15:00 (harness roll rule), so no holding spans two contracts. The holding is re-set to x_t units of USD 3k DV01 at each mark; the contract-count drift from DV01 changes is not charged.
- **D5** costs: a change of position of u units at a mark costs u orders of USD 3k DV01 at desk-v1 (one order = half the desk-v1 round trip at 3k), never printed. On a roll session the old contract is closed (|x_old| orders) and the new one opened (|x_t| orders). Stress: one tick plus USD 1.25 per contract per side per unit of change, converted with that session's DV01. Turnover = the sum of order units.
- **D6** gaps: if the traded root has no mark on a master session the position is carried (no trade) and its P&L runs to the root's next mark; a span that would join two contracts without a roll mark is booked 0 and counted.
- **D7** daily series: the gross is booked on the session where it is realized, the cost on the decision session; a window's series covers its master sessions (flat days count 0). Every window ends on a month end, so the position is flat at each window boundary (asserted).
- **D8** per-window statistics: active days (decision sessions with x != 0), mean |x| over all sessions, turnover (units; per year), position changes, gross and net bp per day (mean over all sessions), gross and net bp per unit of turnover (sum over sum), gross per round trip = 2 x gross per unit of turnover, gross / cost = sum gross over sum desk-v1 cost (= gross per round trip over the round trip), floored daily t of net (also gross and stress), annualised Sharpe, mean without the five best days, calendar-year shares of net, long and short days apart.
- **D9** L0 gates (development): floored t >= 2; net per day > 0 in at least 2 of 2010-12, 2013-15, 2016-18; gross >= 3x the round trip per unit of turnover (gross / cost >= 3); validation MDE = 2.0 x development daily sd of net / sqrt(4 x development sessions per year) <= development net per day; at least 100 active development days (the batch 31 100-trade floor read for a daily position).
- **D10** admission (batch 16) on the daily series: development and validation net per day > 0, development floored t >= 1, mean without the five best days > 0 in both, no calendar year above 40% of development net or 60% of validation net, daily correlation with the EOM-1 proxy < 0.3 on development + validation pooled; plus recent net > 0 (batch 31).
- **D11** card pass = H1 passes L0, admission, recent net > 0 and daily correlation with CLOCKWF-1's 2019-2024 full book (frozen machine, test years 2019-2024) < 0.3. Holm within the card across H1, S1, S2 per window (two-sided normal p of the floored t); a secondary never passes the card on its own. "Both builds agree" is judged at intake, not here.
- **D12** seal: every reader is cut at 2024-12-31 and the latest date loaded is recorded and checked. `--post-pass-read` (off by default, not run in this screen) loads to 2026-11-30 and reports 2025-01-01..2026-11-30 pooled and 2025 and 2026 apart (gate: pooled net > 0).

## Results (computed after the rulings above)

Code sha256 `bfb507c5e45fc306...` (screen E base `21f6e41bc4a51c4c...`); latest date loaded 2024-12-31. Per day = per master session (flat days count 0); P&L in yield bp per unit of position (1 unit = USD 3k DV01). Turnover in order units of USD 3k DV01. "gross / RT" = gross per round trip over the desk-v1 round trip (= total gross over total cost). "net, stress" = gross less one tick plus USD 1.25 per contract per side for each unit traded. Holm p: two-sided, across H1, S1, S2, per window.

| arm | window | active days | mean abs position | turnover / yr | gross bp/day | net bp/day | gross bp / unit turnover | net bp / unit turnover | gross per round trip bp | gross / RT | floored t | net, stress bp/day | Sharpe | Holm p |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 (ZN, clipped) | development | 1832 of 2142 | 0.255 | 23.5 | +0.049 | +0.046 | +0.52 | +0.49 | +1.04 | +19.1 | +1.03 | +0.028 | +0.35 | 0.911 |
| H1 (ZN, clipped) | validation | 855 of 999 | 0.299 | 28.3 | +0.057 | +0.054 | +0.50 | +0.48 | +1.01 | +18.5 | +0.61 | +0.033 | +0.31 | 1.000 |
| H1 (ZN, clipped) | recent | 427 of 499 | 0.213 | 20.8 | -0.024 | -0.026 | -0.28 | -0.31 | -0.57 | -10.4 | -0.26 | -0.046 | -0.18 | 1.000 |
| S1 (ZB) | development | 1832 of 2142 | 0.255 | 23.5 | +0.037 | +0.036 | +0.40 | +0.38 | +0.79 | +26.9 | +0.81 | +0.020 | +0.28 | 0.911 |
| S1 (ZB) | validation | 855 of 999 | 0.299 | 28.3 | +0.061 | +0.059 | +0.54 | +0.52 | +1.08 | +36.6 | +0.70 | +0.043 | +0.35 | 1.000 |
| S1 (ZB) | recent | 427 of 499 | 0.213 | 20.8 | +0.009 | +0.008 | +0.11 | +0.10 | +0.22 | +7.5 | +0.09 | -0.011 | +0.06 | 1.000 |
| S2 (ZN, unclipped) | development | 1832 of 2142 | 0.266 | 25.2 | +0.055 | +0.052 | +0.54 | +0.52 | +1.09 | +20.0 | +1.03 | +0.033 | +0.35 | 0.911 |
| S2 (ZN, unclipped) | validation | 855 of 999 | 0.318 | 31.1 | +0.053 | +0.050 | +0.42 | +0.40 | +0.85 | +15.6 | +0.36 | +0.026 | +0.18 | 1.000 |
| S2 (ZN, unclipped) | recent | 427 of 499 | 0.213 | 20.9 | -0.021 | -0.024 | -0.25 | -0.28 | -0.51 | -9.3 | -0.23 | -0.044 | -0.17 | 1.000 |

### Gates

| arm | dev sub-periods net bp/day (2010-12 / 2013-15 / 2016-18) | validation MDE vs dev net (bp/day) | L0 gates failed | batch 16 checks failed | recent net > 0 | corr EOM-1 proxy (dev+val) | corr CLOCKWF-1 2019-2024 | all gates |
|---|---|---|---|---|---|---|---|---|
| H1 | +0.128 / +0.067 / -0.044 | 0.132 vs +0.046 | t_ge_2, val_mde_le_dev_mean | val_ex_best5_gt_0, val_year_share_le_60 | False | +0.022 | +0.045 | False |
| S1 | +0.059 / +0.092 / -0.040 | 0.130 vs +0.036 | t_ge_2, val_mde_le_dev_mean | dev_t_ge_1, val_ex_best5_gt_0, dev_year_share_le_40, val_year_share_le_60 | True | +0.031 | +0.067 | False |
| S2 | +0.133 / +0.079 / -0.044 | 0.148 vs +0.052 | t_ge_2, val_mde_le_dev_mean | val_ex_best5_gt_0, val_year_share_le_60 | False | +0.015 | +0.043 | False |

### Net bp per day by calendar year (H1)

| 2010 | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| +0.170 | +0.129 | +0.103 | +0.129 | +0.034 | +0.036 | -0.125 | +0.047 | -0.055 | +0.008 | +0.238 | -0.005 | -0.024 | +0.042 | -0.093 |

### Long and short holdings (H1, gross bp per holding day)

| window | long days | long gross | short days | short gross |
|---|---|---|---|---|
| development | 1104 | +0.092 | 728 | +0.004 |
| validation | 583 | +0.057 | 272 | +0.087 |
| recent | 273 | -0.124 | 154 | +0.143 |

Data: 3640 master sessions, 3625 with an ES mark; no traded-root gaps and no carried sessions in any arm (D6). Mean |w - 0.60|: development 0.0065, validation 0.0079, recent 0.0052. Roll turnover is 0-4% of turnover (most rolls fall in the flat last three sessions of the month).

### Verdict of screen G

**REBALDR-1 fails at L0** (H1 decides; no arm is significant after Holm in any window).

- **H1 (ZN, clipped):** a position on 1832 of 2142 development sessions
  (mean |x| 0.25 units, about 24 units of turnover a
  year). Development net +0.046 bp a day, floored t 1.03, Sharpe
  0.35; validation +0.054 bp a day (t 0.61), but 2020
  alone is 109% of validation net and the mean without the five best days is
  negative; recent -0.026 bp a day (t -0.26). It fails the t gate, the
  validation MDE, two admission checks and recent net > 0.
- **Cost is not the problem:** gross is about 19x the desk-v1 cost per unit of
  turnover (gross 1.04 bp per round trip in development). Going continuous
  raised the sample (about 1,800 active development days against 60 REBALTH-1 trades) but diluted
  the edge: the t did not rise (about 1.0 in both).
- The sign is positive in 2010-12 and 2013-15 and negative in 2016-18, as for REBALTH-1; long
  holdings (equities outperformed) carry development, while in recent long holdings lost and short
  holdings gained.
- **S1 (ZB)** and **S2 (unclipped)** tell the same story (development t 0.81
  and 1.03; S1 is the only arm with recent net > 0, at t
  0.09). Neither may pass the card alone.
- Correlations are low (EOM-1 proxy +0.022, CLOCKWF-1 2019-2024 book
  +0.045), so it would not duplicate a sleeve, but that does not rescue the t.
- The post-pass read of 2025-2026 is not run: the card did not pass.
