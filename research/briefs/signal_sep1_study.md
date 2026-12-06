ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: SEP-1 (H1) and DOT-1 (H2), STIR futures around the FOMC's dot plot, judged separately. The
pre-registration is attached (`research/signals/SEP-1/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind). Background:
`research/signals/QUEUE_proposal_2026-12-05c.md` cards 40 and 46; D'Amico, King and Torralba (NY Fed
SR 1204, https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1204.pdf);
Engstrom (FEDS 2026-026, https://www.federalreserve.gov/econres/feds/files/2026026pap.pdf);
`research/signals/ZQ-1/FINAL.md` (benchmark (d)'s neighbour).

H1: for each SEP release τ (`sep_medians()`), take the sessions of `sep1.sep_events` on the ZT session
grid (`rolls()`): pre = T−1, entry = T+1, exit = the session before the next release's statement
session. The contract is the quarterly STIR named December of y0+1 (`sep1.target_contract`: GE for
entries to 2022-03-31, SR3 after). m(s) = r_c(s) − b(s) − e(s): the C1-mark rate of that contract
minus the root basis b (60-settlement-day mean of the basis contract `sep1.basis_named_month` minus
the mean of the two ZQ months `sep1.basis_zq_months`, dates ending the session before the mark) and
minus e (same-date mean of EFFR minus the target midpoint, `sep1.target_midpoint_pct`). Gap
G = 100 × (next-year dot − m(entry)) bp; w = `sep1.gap_weight(G)` units of USD 3k DV01, **w > 0 =
short futures**; gross g = w × 100 × (P_entry − P_exit). H2: at D = `dot_decision` (T+30 sessions,
skipped if fewer than 10 remain), g2 = 100 × (m(D) − the same dot); w2 = clip(g2 / 25, −1, 1),
short futures when positive; exit as H1. Decision cost `tick-v1`; stress `tick-1.5`.

Implement the pre-registration exactly:
- the event sessions (definition 2) with `sep1.sep_events`; the dots with `sep1.dot_pct` and
  `sep1.stale_dot_pct` (definition 3);
- the contract map and the basis (definition 4): resolve every contract in `instruments()` by root,
  named month, expiry month (`eqs1.expiry_month` conventions, used by `sep1.target_contract`) and a
  life covering the session, matched on id, symbol and date together; ZQ by calendar month; the
  40-of-60-dates rule;
- the C1 mark hierarchy (definition 1): 14:59 bar close, last 14:00-14:58 bar close, CME settlement
  (flagged), none; count marks by source;
- the signals (definitions 5-6), including the survey-free surprise S at the pre session (b and e
  ending at T−2), the revision R and the reaction Δ;
- costs with the tick of the entry definition (definition 7), and the stress;
- windows by release date (`manifest()["windows"]`); every event is traded, zero or listed.

YOUR WORKSPACE: this directory is your own git worktree.
- Write ONLY under `research/signals/SEP-1/<you>/`, where <you> is codex, claude, grok or gemini.
- Do not edit library code, configs or anything else.
- Write EVERY file inside that folder: never the worktree root, never `/tmp`.
- Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
- No network. One command per shell call.
- INDEPENDENCE: do not read other researchers' folders under `research/signals/SEP-1/` or their git
  history.

DATA: `USTALPHA_DATA_DIR` points at the study extract. Every bar, settlement, macro and calendar row
dated 2023-01-01 or later is physically absent. Do not try to obtain them, and do not read
holdout-dated rows of `configs/calendars/sep_medians.csv` or the macro files under `data/`. Read the
extract with `ustalpha.studies.sep1`:
- `bars_1m(root)` for ZT (front and second, `is_front`), GE, SR3 (every outright quarterly) and ZQ
  (every outright monthly). Only bars starting 14:00-14:59 New York are in the extract. `ts` is the
  bar start in UTC; convert to New York time with DST;
- `settlements(root)` for GE, SR3, ZQ; `rolls()` (ZT; also the session grid); `instruments()`;
- `effr()`, `target_range()`, `fomc_events()`, `fomc_dates()`, `sep_medians()`, `manifest()`.

The extract's `quality.csv` lists vendor gaps (2014-10-03 has no mark) and the MDP 2 era flag for
2010-2015 bars. `desk_cost.toml` in the extract directory holds the desk's cost per order at USD 3k
DV01 for ZT only (secondary S4): `ustalpha.eval.desk_cost.load(...)["ZT"].order_cost_bp(3.0)`. It
refuses any other size; scale it by |w|. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b binds (C1 coverage, ticks by id +
symbol + date, rolls for ZT). A missing STIR mark falls back per definition 1; an exit without a
mark moves to the next session with one, listed.

CONVENTIONS:
- Costs: GE, SR3 and ZQ are outside `desk-v1`; `tick-v1` decides. For S4 (ZT) report desk-cost
  results ONLY at USD 3k DV01 per unit; never print or write the cost value per order, results at
  any other order size, a by-size view, a size cap or a max-P&L size.
- Inference per event (holds never overlap): NW lag max(floor(4(n/100)^(2/9)), 2) and the plain t;
  development and validation separately, never pooled.
- Benchmark (b) is a gate for H1 and for H2 (kill 2), with |w| matched to the rule's mean |w| in
  the window. Benchmark (c) and the regime split are caps for H1 (kill 4).
- Concentration beside every headline: best and worst event, the mean without each, the
  leave-one-year-out t range, by year and regime; the 2019-12 hold separately in validation.
- Holm one-sided over the six secondaries; deflated Sharpe across all your trials.
- Causality self-check:
  - corrupt every price and settlement after each entry mark (H1) and each decision mark (H2) and
    show that G, S, b, e, w and w2 are unchanged;
  - corrupt every price after each exit and show that the event's P&L is unchanged;
  - show that b and e use only dates before the mark's session, and that the dot used was
    released on or before the statement session.
- No event drops silently: assert events = traded + zero + listed exclusions, by window and reason.
- The repository is public: no raw prices, settlements or volumes in delivered files. Tables carry
  dates, sessions, contracts, dots, G, S, R, Δ, b and e in bp, w, mark sources, derived rate changes
  and P&L only.
- Records: also write `research/signals/SEP-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window:
  - `candidate_id`: `SEP-1/H1/base`, `SEP-1/H2/dot1`, `SEP-1/S1/current-year-zq`,
    `SEP-1/S2/hold20`, `SEP-1/S3/surprise`, `SEP-1/S4/zt`, `SEP-1/S5/dot1-t20`,
    `SEP-1/S6/dot1-threshold15`, `SEP-1/B/reaction`, `SEP-1/B/trend6w`, `SEP-1/B/stale-dots`,
    `SEP-1/B/standing-short`, and one `SEP-1/D/<name>` per diagnostic variant (cycle-book,
    no-basis, basis-only, effr-only, settlement-marks, hold40, dot1-t40);
  - `run_id` (`<you>-r1-<yyyymmdd>`), `sample`;
  - `metric` (`net_bp_per_event`, `gross_bp_per_event`, `nw_t`, `net_bp_per_unit`), `value`,
    `unit`, `n_obs`;
  - `cost_id` (`tick-v1`, or `desk-v1` for S4), `code` (sha256 of your study.py), `status` (`ok` or
    `failed`), `note`.

DELIVER (all under `research/signals/SEP-1/<you>/`):
- `study.py`: deterministic, causal, typed;
- `results.json`:
  - H1 and H2 per window: net, gross, cost, stress, NW and plain t, per-unit net, hit rate,
    concentration, by year and regime, marks by source, mean |w|;
  - the benchmarks with H − benchmark and its t;
  - the diagnostics, including the day-0 pass-through on S (compare SR 1204's 0.34 and 0.26) and
    the error-correction slope on G (compare Γ2 0.27 and 0.13);
  - the six secondary tests with Holm p;
  - `kill_criteria` with each verdict for H1 and H2, `n_variants_evaluated`, the exclusion table;
- `events.csv`: one row per release and window: dates (τ, pre, entry, D, exit), contract, dot,
  stale dot, G, S, R, Δ, b, e (bp), w, w2, mark sources, H1 and H2 rate change, gross, cost, net;
- `trials.jsonl`;
- `REPORT.md`:
  - (a) what you did and every deviation;
  - (b) results and your verdict on each kill criterion, H1 and H2 separately;
  - (c) comparison with SR 1204 (Figures 1 and 3) and Engstrom (Tables 9-10), and with the power
    section;
  - (d) data problems (marks, the basis, the GE-SR3 splice, the zero-lower-bound dots);
  - (e) what you would change in round 2;
  - (f) a plain-language paragraph;
- figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it (one 2020-like hold can make a window). Finish with `make format && make check`
passing; delete scratch files you do not deliver.
