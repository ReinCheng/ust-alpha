ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: OPX-1, pinning of ZN to the largest open-interest strike of the expiring option series on
option expiry days. The pre-registration is attached (`research/signals/OPX-1/README.md`); read
`research/signals/PROCESS.md` too (sections 2b and 3 bind). Background:
`research/signals/QUEUE_proposal_2026-12-05.md` card 31, `research/lit/gemini_app/options_flows_2026-12-05.md`
(no Treasury evidence; the sign may be negative) and `research/data_reports/zn_option_oi.md` (the
open-interest panel). H1: on each ZN option expiry day without a BLS 08:30 release, FOMC statement
or early close, take the expiring series' call-plus-put open interest by strike for the previous
futures session (first-received value, `available_at` <= 10:00 ET of the expiry day); K* = the
largest among strikes within 1.0 point of the underlying's 09:59 close and 1.5 points of its
previous settlement; if 1/32 <= |P(09:59) - K*| <= 3/8 point, hold -sign(P(09:59) - K*) x USD 3k DV01
of the series' own underlying contract from the open of the 10:00 bar to the close of the 14:59 bar.
Implement the pre-registration exactly (series and groups, exclusions with reasons, underlying
choice, open-interest timing and unknown strikes, K* ties, decision and fill prices and fallbacks,
returns, costs with the doubled exit and the stress, windows, statistics, benchmarks (b) and (c),
the diagnostics including the month-end split and the sign test, the 6-test secondary family, kill
criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/OPX-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/OPX-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar, open-interest row and calendar row
dated, received or expiring on or after 2023-01-01 is physically absent; do not try to obtain them).
Read it with `ustalpha.studies.opx1`: `option_oi(family)` for ZN and ZF (expiring series only, trade
dates in the 14 days before expiry, never the expiry date; `open_interest` with `available_at`,
`open_interest_last` with `last_changed_at`, `futures_session`, `future_settle_px`), `expiries()`
(every series: use it to tell expiry days from non-expiry days), `underlying_1m(family)` (each
series' own underlying contract, 09:00-15:30 New York, expiry session and 16 days after; select by
`underlying_id` and `underlying` together), `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second
contract, ALL hours, `is_front`; for volumes and checks), `rolls()`, `instruments()` (ticks),
`sessions()`, `bls_0830()`, `fomc_events()`, `fomc_dates()`, `auctions()`, `manifest()`. `ts` is the
bar start in UTC; convert to New York time with DST. `desk_cost.toml` in the extract directory is the
desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Run Python with `.venv/bin/python
<file>` (or `uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds; here the contract is the series' underlying, never switched within a trade.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A trade pays one entry order and an exit at two times the desk cost; a size w scales both by |w|.
  The stress is one tick + USD 2.50 per contract per round trip plus one extra tick on the exit.
- Statistics on the series of traded expiry days in date order (one trade a day at most), and on
  the daily series of eligible days (zero when flat) for H1 - (b); Newey-West lag
  max(floor(4(T/100)^(2/9)), 2); development and validation separately, never pooled. Any
  expanding statistic (secondary 2, diagnostic 6 terciles) uses only earlier expiries.
- Concentration beside every headline: best and worst trade, mean without each, leave-one-year-out t
  range; by year; by group (standard, Friday, Monday-Thursday).
- Causality self-check: (1) corrupt every price after 10:00 of each expiry day and show K*, the
  band decision and the side are unchanged; (2) corrupt every open-interest row with `available_at`
  after 10:00 of its expiry day and show H1 is unchanged; (3) corrupt every row with trade date on
  or after the expiry date (none should exist) and every row older than the previous session and
  show H1 is unchanged (only secondary 6 reads older rows). Returns never cross a contract change.
  No expiry drops silently (assert expiry days = traded + listed exclusions, with a reason each).
- The repository is public: no raw prices, volumes or open-interest values per strike in delivered
  files; daily tables carry dates, series, groups, sides, distances in points rounded to 1/64,
  positions and derived returns only.
- Records: also write `research/signals/OPX-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`OPX-1/H1/base`, `OPX-1/S1/entry1200`, `OPX-1/S2/oi-size`,
  `OPX-1/S3/events-in`, `OPX-1/S4/standard-only`, `OPX-1/S5/zf`, `OPX-1/S6/oi-change`,
  `OPX-1/B/small-oi-strike`, `OPX-1/C/non-expiry-days`), `run_id` (`<you>-r1-<yyyymmdd>`),
  `sample`, `metric` (`net_bp_per_trade`, `net_bp_per_day`, `nw_t`), `value`, `unit`, `n_obs`,
  `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`), `note`.

DELIVER (all under `research/signals/OPX-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, eligible days, trades, share long,
concentration, by year, by group, long and short; benchmarks (b) and (c) and H1 - (b); the
diagnostics (contrary-instruction split, month-end split with long and short, sign test, minutes
and auction days, revisions, truncated candidate sets, dominance subset, OI-share terciles); the 6
secondary tests with Holm p; kill_criteria; n_variants_evaluated; the exclusion table), `trials.jsonl`,
`REPORT.md` ((a) what you did and every deviation; (b) results and your verdict on each kill
criterion; (c) comparison with Ni, Pearson and Poteshman (2005), Golez and Jackwerth (2012) and
Gemini Deep Research #18; (d) data problems; (e) what you would change in round 2; (f) a
plain-language paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
