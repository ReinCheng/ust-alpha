# CLOCKVOL-1 and CLOCKENS-1, screen P (b47p, Claude, run `claude-r0-20261210`)

Pre-registration: `research/signals/L0/batch_2026-12-10_b47_clockplus.md` (cards CLOCKVOL-1 and
CLOCKENS-1). Machine: the frozen `research/signals/L0/claude/b42_recon/clockwf1_frozen.py`, imported
unchanged by path; `run_b47p.py` checks its sha256 (`8a0b623d...`, the hash the batch names) before
it runs. Calendar, clocks, cells, windows, training statistic, eligibility, one cell per clock,
equal-risk sizing with one scale per test year, OPS-1 footprint, netted ledger and costs (desk-v1 at
USD 3k DV01 for Treasury legs, tick-v1 for the pack; never written) are the frozen ones. Walk-forward
test years 2013-2024; every input is cut at 2024-12-31 and any test year after 2024 is refused before
anything is read (the frozen refusal; this script has no post-pass flag). Aggregates only: no price
level, no trade ledger, no cost parameter.

## 1. Rulings (written before any return was computed)

General
- **P1 Baseline.** CLOCKWF-1 is reproduced in the same run with the frozen machine (automatic
  training lag, threshold 2.5). The pass thresholds use the reproduced Sharpes, not the rounded
  figures in the batch file: Sharpe >= baseline + 0.15 on 2019-2024 **and** >= baseline + 0.10 on
  2013-2018, **and** NW t of the daily net (lag 10, the frozen book convention) >= 2.5 on 2019-2024.
  "Both builds agree" is judged at intake against screen Q, not here.
- **P2 Statistics** are the frozen `period_stats`: daily net on every session (flat = 0), Sharpe x
  sqrt(252), NW t at lag 10 (automatic lag also recorded), a year is positive when its summed net
  is > 0. Only the full book (all 21 clocks) is judged.

CLOCKVOL-1
- **V1 Instrument daily change.** For each of the 12 instruments, the 15:00-to-15:00 change on
  session i is the instrument's long P&L from the previous mark to the mark of i, in bp per USD 3k
  DV01 unit: the frozen `Base.r` for outrights and the pack, and the leg-weighted sum (0.5 / -0.5)
  for the DV01-neutral pairs. It is defined on a session only when every leg has a mark there and a
  finite change. Gross of cost ("net change" read as the mark-to-mark change, as quoted for futures).
- **V2 Known at the entry mark.** The last change counted is the one ending at mark e, where
  e = the entry session for W1, W2 and W4 (each is entered at a 15:00 mark, and the change ending at
  that mark is known there), and e = the event session - 1 for W3 (entered one minute after the
  release, before that session's mark). v_t = sample sd (ddof 1) of the defined changes on the 63
  master sessions e-62..e, required to have at least 42 defined values; otherwise v_t is undefined.
- **V3 Reference and multiplier.** v_ref = the median of v_t over the cell's training events for
  the test year (the frozen training mask: valid events whose exit session is before 1 January of
  the test year) with defined v_t. Each test event's size is multiplied by m = min(v_ref / v_t, 2).
  No floor (the card gives only the cap). An event with undefined v_t or v_ref keeps m = 1 (count
  reported).
- **V4 Everything else is CLOCKWF-1's**: cells held each year, direction, weight r_Y / sd, test
  events and the OPS-1 exclusion. The scaled legs go through the frozen ledger, so orders are netted
  per contract and minute and charged at the scaled, netted size. Because m can reach 2, a clock may
  hold up to two USD 3k units at once; the frozen one-unit cap is not re-imposed (the card does not
  ask for it).

CLOCKENS-1
- **E1 Members.** 21 machines = training NW lag {0, 2, 4, automatic, 6, 8, 10} x training t
  threshold {2.0, 2.5, 3.0}. Each member is the frozen walk-forward with only those two constants
  changed: the frozen `select_year`, copied with the threshold as a parameter (at automatic lag and
  2.5 it is tested to match the frozen function). Fixed lags use the harness `newey_west_t`, the
  automatic lag `desk_cost.nw_t` (frozen `nw_t`). Each member keeps its own cells, weights and
  per-year scale r_Y ("at the frozen scale").
- **E2 Book.** Every member's event legs are taken at 1/21 of their size and put through one frozen
  ledger, so orders of the same contract at the same minute are netted across members before cost.
  The book's gross equals the average of the 21 members' gross books; its cost is at most their
  average cost.
- **E3 Members' own books** (each through its own ledger) are reported for information only.

## 2. Results (`results.json`, `trials.jsonl`; code sha256 `0b6e7d74...`)

The baseline reproduces exactly: CLOCKWF-1 2019-2024 Sharpe 1.0405 and 2013-2018 0.5792, the frozen
record. The ensemble member at the automatic lag and 2.5 also gives 1.0405 / 0.5792. Thresholds:
2019-2024 Sharpe >= 1.1905 and 2013-2018 Sharpe >= 0.6792, NW t >= 2.5 on 2019-2024.

| book | 2013-2018 Sharpe | NW t | years > 0 | 2019-2024 Sharpe | NW t | years > 0 | verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| CLOCKWF-1 (baseline) | 0.58 | 1.59 | 5/6 | 1.04 | 2.75 | 6/6 | - |
| CLOCKVOL-1 | 0.70 | 1.94 | 5/6 | 0.99 | 2.36 | 6/6 | **fail** (2019-2024 -0.05; t 2.36) |
| CLOCKENS-1 | 0.51 | 1.38 | 4/6 | 0.82 | 2.21 | 5/6 | **fail** (-0.22 and -0.07; t 2.21) |

NW t at lag 10 on the daily net (frozen book convention). Gross Sharpe 2013-2018 / 2019-2024:
CLOCKWF-1 0.79 / 1.15, CLOCKVOL-1 1.00 / 1.12, CLOCKENS-1 0.72 / 0.93.

CLOCKVOL-1
- It meets the 2013-2018 bar (+0.12 against +0.10) but loses 0.05 on 2019-2024, where it needed
  +0.15, and its t falls to 2.36. Fails.
- Multipliers over 1,606 test events: mean 0.97, median 0.92, 4.9% at the 2x cap, none undefined.
- Daily net correlation with CLOCKWF-1: 0.94 (2013-2018), 0.86 (2019-2024).
- By year, 2019-2024: 2019 1.25, 2020 3.03, 2021 0.35, 2022 0.77, 2023 0.80, 2024 1.05 (CLOCKWF-1:
  1.46, 2.62, 0.83, 0.69, 0.26, 0.78). Sizing up in calm spells helped 2023-2024 and cost 2019 and
  2021.

CLOCKENS-1
- It is below CLOCKWF-1 in both periods. Fails.
- The average is pulled down by the long-lag members. Member Sharpes on 2019-2024 range from 0.21
  (lag 10, t 3.0) to 1.04 (automatic lag, 2.5). Lags 0-6 give 0.72-1.04, lags 8-10 give 0.21-0.46.
  This repeats the RECON lag sweep: no member beats the frozen choice on 2019-2024.
- Netting across members barely changes cost: the unnetted average of the 21 books gives 0.50 / 0.82.
- Daily net correlation with CLOCKWF-1: 0.93 / 0.96. 2023 is negative (-0.07).

## 3. Reading

Neither change cuts the noise enough to beat the frozen book in both periods. The frozen CLOCKWF-1
(automatic lag, threshold 2.5, equal risk) remains the reported version on BOOK-3's forward ledger.
CLOCKVOL-1's 2013-2018 gain shows that vol sizing is not harmful. It is not a pass, and the rule
gives it no second try on these years. Screen Q (`claude-r1-20261210`) decides whether the builds
agree.
