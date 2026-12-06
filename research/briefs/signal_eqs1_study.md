ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: EQS-1, equity sell-offs and unpriced Fed easing, traded in STIR futures. The
pre-registration is attached (`research/signals/EQS-1/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind). Background:
`research/signals/QUEUE_proposal_2026-12-05b.md` card 39; Schmeling, Schrimpf and Steffensen
(BIS WP 996, https://www.bis.org/publ/work996.htm; JFE 2022); `research/signals/ZQ-1/FINAL.md`
(the rejected unconditional STIR premium, benchmark (b)'s neighbour).

H1: at each month-end decision session d_m (the last ES grid session of month m), compute r_m, the
ES return from d_{m−1} to d_m at 15:00 C1 marks, compounded from single-contract daily returns,
leaving out the two FOMC sessions of every statement (the session on or after the statement date
and the session before it). Gates: G2 (definition 5) turns the decision off when core CPI inflation
(reference month m − 2 or earlier, latest available) is above 3.0% and either rising over six
months or the Fed hiked in the last 183 days; G1 routes the contract: EFFR (last observation before
d_m) ≥ 1.00% → the GE/SR3 contract whose IMM named month is in m+9..m+11; below → m+21..m+23. GE for
decisions to 2022-03-31, SR3 after (same named month = same reference quarter). If G2 is on and
r_m < 0, open a long tranche of q = min(−r_m / 0.10, 1) / 3 units (1 unit = USD 3k DV01) at the 15:00
mark of d_m and close it at the 15:00 mark of d_{m+3}. P&L in bp of rate: q × 100 × (P_exit − P_entry).
Decision cost `tick-v1`; stress `tick-1.5`.

Implement the pre-registration exactly:
- the ES grid, C1 marks and fallbacks, single-contract daily returns and rolls (definitions 1-3);
- the FOMC-day exclusion (definition 4), with scheduled and unscheduled statements;
- the gates with their publication lags, from `effr()`, `core_cpi()` and `target_range()`
  (definition 5); the routing never turns a trade off;
- the contract map and splice (definition 7): use `eqs1.named_month`, `eqs1.expiry_month` and
  `eqs1.stir_root`, then resolve the definition in `instruments()` by root, expiry month, and a life
  covering d_m, matched on id, symbol and date together;
- the STIR mark hierarchy (definition 8): 14:59 bar close, last 14:00-14:58 bar close, CME
  settlement (flagged), none; count marks by source;
- the tranche P&L, the `tick-v1` cost per tranche with the tick of the entry definition
  (definition 10), and the stress;
- **the monthly book** (definitions 11-12): month-end marks of every open tranche's contract,
  non-overlapping calendar months, costs in the tranche's first book month; verify that the book
  sums to the tranche P&L exactly;
- windows by decision session (`manifest()["windows"]`), each window's book from its own tranches
  only, zeros included;
- the exclusion order of definition 13, with a reason per decision.

YOUR WORKSPACE: this directory is your own git worktree.
- Write ONLY under `research/signals/EQS-1/<you>/`, where <you> is codex, claude, grok or gemini.
- Do not edit library code, configs or anything else.
- Write EVERY file inside that folder: never the worktree root, never `/tmp`.
- Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
- No network. One command per shell call.
- INDEPENDENCE: do not read other researchers' folders under `research/signals/EQS-1/` or their git
  history.

DATA: `USTALPHA_DATA_DIR` points at the study extract. Every bar, settlement, roll, macro and
calendar row dated 2023-01-01 or later (or published then) is physically absent. Do not try to
obtain them, and do not read holdout-dated rows of the calendars under `configs/` or the macro
files under `data/`. Read the extract with `ustalpha.studies.eqs1`:
- `bars_1m(root)` for ES, ZT (front and second contract, `is_front`), GE, SR3 (every outright
  quarterly) and ZQ (every outright monthly). Only bars starting 14:00-14:59 New York are in the
  extract. `ts` is the bar start in UTC; convert to New York time with DST;
- `settlements(root)` for GE, SR3, ZQ; `rolls()` (ES, ZT); `instruments()` (ticks, expirations);
- `effr()`, `core_cpi()`, `fomc_events()`, `fomc_dates()`, `target_range()`, `manifest()`.

The extract's `quality.csv` lists vendor gaps (2014-10-03 has no mark) and the MDP 2 era flag for
2010-2015 bars. `desk_cost.toml` in the extract directory holds the desk's cost per order at USD 3k
DV01 for ZT only (secondary 5): `ustalpha.eval.desk_cost.load(...)["ZT"].order_cost_bp(3.0)`. It
refuses any other size; scale it by q. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b binds (C1 coverage, ticks by id +
symbol + date, rolls). A missing ES mark is spanned by the next return and never drops a decision
by itself; a missing STIR mark falls back per definition 8.

CONVENTIONS:
- Costs: GE, SR3 and ZQ are outside `desk-v1`; `tick-v1` decides. For secondary 5 (ZT) report
  desk-cost results ONLY at USD 3k DV01 per unit; never print or write the cost value per order,
  results at any other order size, a by-size view, a size cap or a max-P&L size.
- **Inference on the monthly book**, never on overlapping tranche returns: Newey-West lag
  max(floor(4(T/100)^(2/9)), 2) and the plain t. Development and validation separately, never
  pooled. Diagnostic 1's three non-overlapping subsamples and block bootstrap are required.
- Benchmark (b) per unit-month is a gate (kill 2), not a robustness check. The e ≥ 1.00 tranches
  are a cap (kill 4), reported for development and validation separately.
- Concentration beside every headline: best and worst tranche, the mean without each, the
  leave-one-year-out t range, the share from the three largest tranches; by year; the routed and
  four-quarters split; GE marks by source.
- Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check:
  - corrupt every price after each decision's 15:00 ES mark and show that r_m, the gates, the
    contract and q are unchanged;
  - corrupt every STIR price after each tranche's exit and show that its P&L is unchanged;
  - show that the gates use only EFFR dated before d_m, CPI reference months ≤ m − 2 and target
    changes effective on or before d_m.

  Returns never cross an ES or ZT roll. No decision drops silently: assert decisions = tranches +
  zeros + listed exclusions, and print the table by window and reason.
- The repository is public: no raw prices, settlements or volumes in delivered files. Tables carry
  dates, sessions, contracts, r_m, gate states, q, mark sources and derived rate changes and P&L
  only.
- Records: also write `research/signals/EQS-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window:
  - `candidate_id`: `EQS-1/H1/base`, `EQS-1/S1/zq5`, `EQS-1/S2/strict-floor`,
    `EQS-1/S3/hold1`, `EQS-1/S4/quintile`, `EQS-1/S5/zt`, `EQS-1/S6/full-month`,
    `EQS-1/B/unconditional`, `EQS-1/B/rally`, `EQS-1/B/symmetric`, and one `EQS-1/D/<name>` per
    diagnostic variant (settlement-marks, sr3-shadow, no-g2, g2-rising, g2-hiking, floor025,
    floor200, latency30, quarters2, quarters6, hold6);
  - `run_id` (`<you>-r1-<yyyymmdd>`), `sample`;
  - `metric` (`net_bp_per_book_month`, `gross_bp_per_book_month`, `nw_t`,
    `net_bp_per_unit_month`), `value`, `unit`, `n_obs`;
  - `cost_id` (`tick-v1`, or `desk-v1` for S5), `code` (sha256 of your study.py), `status` (`ok` or
    `failed`), `note`.

DELIVER (all under `research/signals/EQS-1/<you>/`):
- `study.py`: deterministic, causal, typed;
- `results.json`:
  - H1 per window: book net, gross, cost, stress, NW and plain t, per-unit-month net, tranche
    table summary, concentration, by year, the routed and four-quarters split, marks by source;
  - benchmarks (b), (c), (c') with H1 − (c) and its t;
  - the diagnostics, including diagnostic 1's slopes (bp per 1% of ES, by sign) with all three
    inference methods and the SR3 shadow;
  - the 6 secondary tests with Holm p;
  - `kill_criteria` with each verdict, `n_variants_evaluated`, the exclusion table;
- `events.csv`: one row per decision: date, window, gate states (e_m, π_k, hiking, rising), r_m,
  outcome or reason, contract, entry and exit sessions, mark sources, q, ΔR (bp), gross, cost, net;
- `book.csv`: one row per book month and window: open tranches, exposure, gross, cost, net;
- `trials.jsonl`;
- `REPORT.md`:
  - (a) what you did and every deviation;
  - (b) results and your verdict on each kill criterion;
  - (c) comparison with SSS Tables 4-5 (bp per 1% of S&P by sign, at their horizons) and with the
    power section's k;
  - (d) data problems (marks, the splice, LIBOR basis);
  - (e) what you would change in round 2;
  - (f) a plain-language paragraph;
- figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it (one 2020-like month can make a window). Finish with `make format && make check`
passing; delete scratch files you do not deliver.

AMENDMENT 1 (2026-12-05) of the pre-registration binds: April-2023 conversion contracts matched by symbol (diagnostics only); a trade without an entry mark is excluded and listed, never moved; report by decision year and exit year; D1 labelled by calendar month; Eurodollar ticks as delivered (0.0025) with 0.005 as a stress.
