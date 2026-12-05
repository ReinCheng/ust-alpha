ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: PRE-1, the ZN drift before 10:00 ET releases (ISM Manufacturing, ISM Services, Conference
Board Consumer Confidence). The pre-registration is attached (`research/signals/PRE-1/README.md`);
read `research/signals/PROCESS.md` too (sections 2b and 3 bind). Background:
`research/signals/QUEUE_proposal_2026-12-05.md` card 30. H1: on each release day (calendar rows with
rule_status "rule", one per day), r_pre = ZN front price change 09:30 -> 09:58 in price bp;
z = clip(r_pre / median |r_pre| of the previous 24 events, -2, 2); w = z/2 units of ZN (USD 3k DV01),
entered at 09:58:00 and exited at the last trade at or before 10:05:00; exit cost four times the
desk cost. Implement the pre-registration exactly (events, prices and fallbacks, costs and the
stress, statistics, the non-release benchmark, the diagnostic, the 6-test secondary family, kill
criteria including the post-2014 half).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/PRE-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/PRE-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar and event after 2022-12-31 is
physically absent; do not try to obtain it). Read it with `ustalpha.studies.pre1`: `bars_1s(root)` for
ZN and ZF (every 1-second bar of every contract whose start is in 09:25-10:34:59 New York on
weekdays; `ts_event` is the bar start in UTC; convert with DST), `bars_es_1m()` (ES 1-minute bars,
all contracts, same window; choose the ES front by that day's volume across 09:25-10:35 and say so),
`events()` (the rule calendar), `bars_1m(root)` (CARRY-1 1-minute bars with `is_front`, to choose
the ZN and ZF front of the session), `sessions()`, `manifest()`; `desk_cost.toml` in the extract
directory is the desk's execution-cost table (`ustalpha.eval.desk_cost.load`). The tables are
large: load only the columns you need. Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A change of |dw| units pays |dw| orders; a roll pays 2|w| orders. The stress is one tick + USD 2.50
  per contract per round trip.
- Statistics on the event series (one row per event); Newey-West lag max(floor(4(T/100)^(2/9)), 2);
  development and validation separately, never pooled. Any expanding statistic uses only earlier
  decisions.
- Concentration beside every headline: best and worst trade, mean without each, leave-one-year-out t
  range; by year. Holm one-sided for the secondary family; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after each decision's 15:00 mark, and every bar starting at or after
  09:58:00 for the signal, and show the signals and positions are unchanged. Returns never cross a contract roll.
  No event drops silently (assert events = scored + listed exclusions).
- The repository is public: no raw prices or volumes in delivered files; daily tables carry dates, positions,
  signal signs or z-scores, and derived returns only.
- Records: also write `research/signals/PRE-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`PRE-1/H1/base`, `PRE-1/S1/exit1030`, `PRE-1/S2/es-signal`, `PRE-1/S3/0945`,
  `PRE-1/S4/ism-only`, `PRE-1/S5/zf`, `PRE-1/S6/z-ge-1`, `PRE-1/B/non-release`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_event`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/PRE-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, events, trades, long/short shares,
concentration, by year; both benchmarks; the diagnostics; the 6 secondary tests with Holm p;
kill_criteria; n_variants_evaluated), `trials.jsonl`, `REPORT.md` ((a) what you did and every
deviation; (b) results and your verdict on each kill criterion; (c) comparison with Kurov, Sancetta, Strasser and Wolfe (2019); (d) data problems; (e) what you would change in round 2; (f) a plain-language
paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
