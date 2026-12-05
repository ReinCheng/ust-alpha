ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who study the SAME signal independently from the SAME brief and data. Claude compares the
studies line by line, critiques each one, and you may revise once. Work at your maximum rigour.

SIGNAL: SPK-1, Federal Reserve Board speeches and testimony outside FOMC blackout periods. The
pre-registration is attached (`research/signals/SPK-1/README.md`); read `research/signals/PROCESS.md`
too (sections 2b and 3 bind). Background: `research/ideas/screen_2026-12-05/SHORTLIST.md`, rows 2-4
and recommendation 1. Two primary hypotheses, judged separately. H1: for each Chair speech or
testimony outside the blackout that starts 08:00-14:45 New York (S = the release time on the text's
cover; rows timed by the site feed alone are listed, not traded), follow the sign of ZF's move from P(S) to P(S + 15) with one unit (USD 3k DV01), entered at
P(S + 16) and exited at P(S + 120). H2: long one unit of ZN from the 15:00 mark of the session before
to P(S + 30), on the same events. Implement the pre-registration exactly (item filters, the
release, minutes and auction exclusions with their windows, the same-day rule, the front contract of
the session of S, the price-at-a-clock rule and its 5-minute search, one bar of latency, durations,
the event-time cost multiplier on orders inside [S, S + 30], the stress, windows, statistics on the
event series, benchmark (b) on matched non-speech days, the diagnostics, the 6-test secondary
family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/SPK-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library
code, configs or anything else. Write EVERY file inside that folder: never the worktree root, never
`/tmp`. Never read `~/.config/`, `.env` files or anything outside this worktree except the data below.
No network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/SPK-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar, speech row and calendar row dated
from 2023-01-01 on is physically absent; do not try to obtain them). Read it with
`ustalpha.studies.spk1`: `bars_1m(root)` for ZT, ZF, ZN, ZB (front and second contract, ALL hours,
`is_front`; `ts` is the bar start in UTC; convert to New York time with DST), `rolls()`,
`instruments()`, `sessions()`, `speeches()` (one row per Board speech or testimony: `date`,
`time_et`, `ts_utc`, `time_source`, `time_flag`, `time_usable`, `role`, `kind`, `title`,
`in_blackout`, `fomc_statement_day`, `fomc_minutes_day`, `prerecorded`, ...; see the module
docstring), `board_calendar()` (2017-2022 rows), `manifest()`. Release calendars are in the repo:
`configs/events/us_bls_0830_2009_2026.csv`, `configs/events/us_1000_rule_releases.csv`,
`configs/calendars/treasury_auctions_notes_bonds.csv` (use only rows dated before 2023);
`desk_cost.toml` in the extract directory is the desk's execution-cost table
(`ustalpha.eval.desk_cost.load`). Run Python with `.venv/bin/python <file>` (or
`uv run --locked python`).

SHARED CONVENTIONS: `research/signals/PROCESS.md` section 2b (C1 coverage, ticks by id + symbol +
date, rolls) binds.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  parameters, results at any other order size, a by-size view, a size cap or a max-P&L size. An
  order at a clock inside [S, S + 30] pays four times the desk cost; a size w pays |w| times. The
  stress is one tick + USD 2.50 per contract per round trip, plus one extra tick per event-time order.
- Statistics on the event series; Newey-West lag max(floor(4(T/100)^(2/9)), 2); development and
  validation separately, never pooled. Any expanding statistic (secondary 5) uses only earlier
  events.
- Concentration beside every headline: best and worst event, mean without each, leave-one-year-out
  t range; by year and by Chair. Holm one-sided for the secondary family and for {H1, H2}; deflated
  Sharpe across all your trials.
- Causality self-check: corrupt every price after each event's exit and show signals, positions and
  entries are unchanged; corrupt every price after P(S + 15) and show the H1 signal is unchanged;
  shift every speech time by +60 minutes and show the event set changes only through the stated
  filters. Returns never cross a contract roll. No item drops silently (assert items = events +
  listed exclusions, with a reason per exclusion).
- The repository is public: no raw prices or volumes in delivered files; event tables carry dates,
  clock times, roles, directions, positions and derived returns only.
- Records: also write `research/signals/SPK-1/<you>/trials.jsonl`, one JSON object per evaluated
  variant and window: `candidate_id` (`SPK-1/H1/base`, `SPK-1/H2/base`, `SPK-1/S1/zn`,
  `SPK-1/S2/policy-titles`, `SPK-1/S3/testimony-210`, `SPK-1/S4/board-members`, `SPK-1/S5/scaled`,
  `SPK-1/S6/pre-drift`, `SPK-1/B/matched-days-h1`, `SPK-1/B/matched-days-h2`), `run_id`
  (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_event`, `nw_t`), `value`, `unit`,
  `n_obs`, `cost_id` (`desk-v1`), `code` (sha256 of your study.py), `status` (`ok` or `failed`),
  `note`.

DELIVER (all under `research/signals/SPK-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 and H2 per window with desk net, gross, stress, events, trades, concentration,
by year, by Chair, by kind, by time source; benchmark (b); the diagnostics; the 6 secondary tests
with Holm p; kill_criteria; n_variants_evaluated; the exclusion table), `trials.jsonl`, `REPORT.md`
((a) what you did and every deviation; (b) results and your verdict on each kill criterion;
(c) comparison with Swanson and Jayawickrema (2023) Tables 1-2 through diagnostic (i), and with
Bauer and Swanson (2022); (d) data problems (time sources, scheduling, speeches without text);
(e) what you would change in round 2; (f) a plain-language paragraph), and figures only if they
explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
