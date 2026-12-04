ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: INV-1, dealer inventory compensation the week after coupon settlement. The pre-registration
is attached (`research/signals/INV-1/README.md`); read `research/signals/PROCESS.md` too (sections 2b
and 3 bind). Background: `research/signals/QUEUE_proposal_2026-12-04.md` card 23 (Fleming, Nguyen and
Rosenberg, JFE 2024). H1: at the 15:00 mark of each fixed-coupon note and bond settlement date, go
long ZN sized by the primary-dealer allotment settling that day relative to its expanding median
(at most USD 3k DV01), and hold five sessions, never into EOM-1's month-end window. Implement the
pre-registration exactly (auction filter, clusters, inventory, size, entry and exit, overlap rules,
windows, costs, statistics, the placebo benchmark, the 6-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/INV-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/INV-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.inv1` (the CARRY-1
extract): `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, all hours, `is_front`; the
old contract has NO bars on the day the front switches; roll at 15:00 on the session before the switch), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's
execution-cost table (`ustalpha.eval.desk_cost.load`). Auctions:
`configs/calendars/treasury_auctions_notes_bonds.csv` (public; use only auctions with `auction_date`
before each settlement); FOMC statement dates: `configs/calendars/fomc_dates.csv` (secondary 6). Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  parameters, results at any other order size, a by-size view, a size cap or a max-P&L size. Two
  orders per hold, each charged the 3k per-order cost scaled by the held size w. The stress is one tick + USD 2.50 per contract per round trip.
- Statistics per hold (NW across holds in date order); Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst hold, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each entry's 15:00 mark and every auction row with
  `auction_date` on or after the settlement, and show the clusters, sizes and positions are
  unchanged. Returns never cross a contract roll. No cluster drops silently (assert clusters =
  traded + warm-up + skipped for overlap + too short + listed data drops).
- The repository is public: no raw prices in delivered files; hold tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/INV-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`INV-1/H1/base`, `INV-1/S1/totalaccepted`, `INV-1/S2/tenormatched`,
  `INV-1/S3/hold3`, `INV-1/S4/midmonth`, `INV-1/S5/monthend`, `INV-1/S6/exfomc`, `INV-1/B/placebo`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_hold`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/INV-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, clusters and holds by type, mean w,
concentration, by year; the placebo and difference; the 6 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Fleming, Nguyen and Rosenberg
(state the units of their coefficient if you can read them from the paper's tables; do not guess); (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
