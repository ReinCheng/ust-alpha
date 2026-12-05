ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: MMOM-1, cross-tenor (maturity) momentum on a monthly DV01-neutral basket of ZT, ZF, ZN, ZB
and UB. The pre-registration is attached (`research/signals/MMOM-1/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind). Background:
`research/signals/QUEUE_proposal_2026-12-05b.md` card 36, and the rejected curve studies
`research/signals/HLW-1/`, `TSM-1/`, `FLY-1/` and `CARRY-1/` (their README and review only). H1 (Durham's
ranking): on the 10th grid session of each month (grid index ≥ 252), compute each root's raw (price)
excess return R_k = D_k × the chained yield-equivalent return over grid sessions i−252 to i−21
(months t−12..t−2, the latest month skipped; the sum of one-step price returns in price bps),
subtract the cross-sectional mean, set weights w_k = 2 s_k / Σ|s_j| (Σw = 0, Σ|w| = 2), hold w_k × USD 3k DV01 of
each root's front contract from that 15:00 C1 mark to the next decision's; gross P&L = Σ w_k × the
hold's yield-equivalent return in bp with fixed durations. Implement the pre-registration exactly
(the ZN session grid G, C1 marks and fallbacks, the chained index X_k with carried values at
unmarked sessions, the raw-return signal R_k = D_k × ΔX_k for H1 and the duration-adjusted one for
secondary 4, the roll mark and the one-contract-per-step rule, durations, decision sessions,
eligibility, turnover-based order counts with rolls, windows by exit session, costs and the stress,
statistics, benchmarks (a)-(e), the diagnostics, the 6-test secondary family, kill criteria 1-5 and
7). L1: do not attempt the holdout.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/MMOM-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/MMOM-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar, roll, curve and calendar row dated
2023-01-01 or later is physically absent; do not try to obtain them, and do not read holdout-dated
rows of the calendars under `configs/`). Read it with `ustalpha.studies.mmom1`: `bars_1m(root)` for
ZT, ZF, ZN, ZB, UB (front and second contract, ALL hours, `is_front`; `ts` is the bar start in UTC;
convert to New York time with DST), `rolls()`, `instruments()` (ticks, expirations), `fomc_dates()`
(statement and minutes dates before 2023, strings), `gsw()` (use `available_at`; the helpers in
`ustalpha.data.gsw` compute zero yields and carry), `effr()`, `sessions()`, `manifest()`;
`desk_cost.toml` in the extract directory holds the desk's cost per order at USD 3k DV01 for each
root only (`ustalpha.eval.desk_cost.load(...)[root].order_cost_bp(3.0)`; it refuses any other size).
`configs/data_quality.csv` is in your worktree. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds. Definition 3 of the pre-registration (the roll mark: the last grid session before
the front switch at which both contracts have a C1 mark; each one-step return in one contract) is
how 2b's roll rule applies here. A missing mark never drops a month or makes a signal undefined: the
index X_k is carried and the next marked step spans the gap inside one contract (the HLW-1 and
XMOM-1 reviews explain why a study that drops windows with a missing mark is not comparable).

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  value per order, results at any other order size, a by-size view, a size cap or a max-P&L size.
  Orders are fractions of a unit (|Δw|, or |w_old| + |w_new| on a sign flip, 2|w| at a roll), each
  at most USD 3k DV01, each charged at the root's 3k per-order cost times its fraction. The stress
  is one tick + USD 2.50 per contract per round trip, half per order, scaled the same way (ZT's
  point is worth USD 2,000, the others' USD 1,000).
- Statistics on the monthly series ordered by exit date; Newey-West lag
  max(floor(4(T/100)^(2/9)), 2); development and validation separately, never pooled. Holds belong
  to the window of their EXIT session; the hold decided in 2022-12 exits in the holdout and is not
  computed. Kill criteria 2 (H1 − static basket) and 3 (alpha against the equal-weight level basket)
  are gates, not robustness checks.
- Concentration beside every headline: best and worst month, mean without each, leave-one-year-out t
  range, skewness; by year. Holm one-sided for the secondary family; deflated Sharpe across all your
  trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark and show the weights of
  that decision are unchanged; corrupt every price of the most recent 21 grid sessions before each
  decision and show H1's weights are unchanged (the skipped month); shift every GSW row's
  `available_at` and EFFR date one day later and show benchmark (d) uses no value before it is
  usable. Returns never cross a contract roll. No month drops silently (assert decisions = scored
  holds + listed holds per window, with the reason for every listed one).
- The repository is public: no raw prices or volumes in delivered files; month tables carry dates,
  contracts, roll sessions, weights, scores (the relative score s is a derived return, allowed) and
  derived P&L only.
- Records: also write `research/signals/MMOM-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`MMOM-1/H1/base`, `MMOM-1/S1/lookback1`,
  `MMOM-1/S2/lookback6-1`, `MMOM-1/S3/no-ub`, `MMOM-1/S4/duration-adjusted-rank`, `MMOM-1/S5/ex-fomc`,
  `MMOM-1/S6/top-bottom`, `MMOM-1/B/static-basket`, `MMOM-1/B/equal-weight-level`,
  `MMOM-1/B/carry-basket`, `MMOM-1/B/hlw1`, `MMOM-1/B/carry1`, `MMOM-1/B/tsm1`,
  `MMOM-1/B/static-flattener`, `MMOM-1/B/static-fly`), `run_id` (`<you>-r1-<yyyymmdd>`), `sample`,
  `metric` (`net_bp_per_month`, `gross_bp_per_month`, `nw_t`), `value`, `unit`, `n_obs`, `cost_id`
  (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/MMOM-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, cost, stress, turnover, concentration, by year,
skewness, development 2011-2014 and 2015-2018; benchmarks (b)-(e) with H1 − (b) and its NW t, the
level-control regression (intercept, NW t, beta, R²), the carry-basket regression, the correlation
matrix with the prior curve rules; the diagnostics; the 6 secondary tests with Holm p (development)
and their validation numbers; kill_criteria with each verdict; n_variants_evaluated; the month
accounting table), `months.csv` (one row per decision: decision and exit sessions, window, eligible
roots, s_k and w_k per root, contracts and roll sessions, orders, gross, cost, net, stress net),
`trials.jsonl`, `REPORT.md` ((a) what you did and every deviation; (b) results and your verdict on
each kill criterion; (c) comparison with Durham (NY Fed SR 657, 2013; FAJ 2015), Martellini,
Rebonato and Maeso (JFI 2022) and Sihvonen (RF 2024), including which sign the futures curve shows
under the raw-return ranking (H1) and the duration-adjusted one (secondary 4);
(d) data problems; (e) what you would change in round 2; (f) a plain-language paragraph), and
figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
