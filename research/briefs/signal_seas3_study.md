ROLE: quantitative researcher. You are one of two researchers (Codex and Claude; Grok and Gemini only
if the study is raised to L2) who study the SAME signal independently from the SAME brief and data.
Claude compares the studies line by line, critiques each one, and you may revise once. Work at your
maximum rigour.

SIGNAL: SEAS-3, the annual Treasury return cycle, traded in ZN. The pre-registration is attached
(`research/signals/SEAS-3/README.md`); read `research/signals/PROCESS.md` too (sections 2b and 3
bind). Background: `research/signals/QUEUE_proposal_2026-12-05b.md` card 38 and the L0 replication on
the GSW curve (`research/signals/SEAS-3/L0/README.md` and `REPORT.md`; do not rerun it). H1: in
September, October and November long USD 3k DV01 of ZN, in March, April and May short USD 3k DV01,
flat in other months; each month's hold runs from the C1 mark of the last grid session of the
previous month to the C1 mark of the fourth-to-last grid session of the month (the last three
sessions are flat); gross P&L = −s · Δy in yield bp with D_ZN = 6.3. Implement the pre-registration
exactly (the ZN session grid G, C1 marks and fallbacks, the hold dates, the contract-per-hold rule,
the exclusions with a reason per hold, durations, windows, costs and the stress, statistics on the
active-month series, benchmarks (a)-(d), the 5-test secondary family, kill criteria 1-4). Study level
L1: development (2010-06..2018-12) and validation (2019-2022) only; the holdout is the forward window
from 2026-12, which does not exist yet.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/SEAS-3/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/SEAS-3/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar, roll, session, curve and EFFR row
dated 2023-01-01 or later is physically absent; do not try to obtain them). Read it with
`ustalpha.studies.seas3`: `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, ALL hours,
`is_front`; `ts` is the bar start in UTC; convert to New York time with DST), `rolls()`,
`instruments()` (ticks, expirations), `sessions()`, `gsw()`, `effr()`, `manifest()`; `desk_cost.toml`
in the extract directory holds the desk's cost per order at USD 3k DV01 for each root only
(`ustalpha.eval.desk_cost.load(...)[root].order_cost_bp(3.0)`; it refuses any other size).
`configs/data_quality.csv` is in your worktree. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds; the pre-registration's definition 4 (one contract per hold: the front contract of
the exit session) is how 2b's roll rule applies here.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  value per order, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A hold pays two orders. The stress is one tick + USD 2.50 per contract per round trip.
- Statistics on the active-month series in date order; Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Also the annual contrast (sum of a year's
  active-month net) with its t over years: development has only about 8.5 annual cycles, so say how
  much the result rests on one or two years.
- Concentration beside every headline: best and worst month, mean without each, leave-one-year-out t
  range; by year; autumn and spring legs separately. Holm one-sided for the secondary family;
  deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each hold's exit and show positions, holds and
  the hold set are unchanged; show the positions depend only on the calendar and the session grid
  (no price enters the rule). Returns never cross a contract roll. No hold drops silently (assert
  scheduled active months = traded + listed exclusions, with the first reason per hold, and print
  the table by window and reason).
- The repository is public: no raw prices or volumes in delivered files; hold tables carry dates,
  months, contracts, sessions, positions and derived returns only.
- Records: also write `research/signals/SEAS-3/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`SEAS-3/H1/base`, `SEAS-3/S1/shift-earlier`,
  `SEAS-3/S2/month-end-in`, `SEAS-3/S3/zf`, `SEAS-3/S4/zb`, `SEAS-3/S5/autumn-only`,
  `SEAS-3/B/always-long`, `SEAS-3/B/placebo-3m`, `SEAS-3/B/every-month-long`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_active_month`,
  `gross_bp_per_active_month`, `nw_t`), `value`, `unit`, `n_obs`, `cost_id` (`desk-v1`), `code`
  (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/SEAS-3/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, cost, stress, holds by leg, concentration, by
year, the annual contrast; benchmarks (b)-(d); the 5 secondary tests with Holm p, in development and
validation; secondary 2's correlation with the signed month-end return of the same months;
kill_criteria with each verdict; n_variants_evaluated; the exclusion table), `holds.csv` (one row
per scheduled active month: month, window, leg, kept or reason, contract, entry and exit sessions,
gross, cost, net), `trials.jsonl`, `REPORT.md` ((a) what you did and every deviation; (b) results and
your verdict on each kill criterion; (c) comparison with Kamstra, Kramer and Levi (2015) and the L0
replication: which months carry the effect, and is the October peak / April trough visible; (d) data
problems; (e) what you would change in round 2; (f) a plain-language paragraph), and figures only if
they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
