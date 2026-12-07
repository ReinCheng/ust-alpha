ROLE: quantitative researcher. You are one of up to four researchers (Codex, Claude, later Grok and
Gemini) who implement the SAME pre-registered rule independently from the SAME brief and data. Claude
compares the implementations line by line. Work at your maximum rigour.

WHAT THIS ROUND IS (read twice): a CODE IDENTITY CHECK, not a study of the effect. EMR-1 was found by
search on the development and validation windows (about 25 looks, by the Fable review of XMOM-1), so
those windows are not evidence and there is NO gate on them. Your job is to implement the
pre-registration exactly, reproduce the numbers it quotes, and deliver a pure trade function that the
one holdout run will call on data you never see. Do NOT evaluate any rule, clock, contract, hold or
filter that the pre-registration does not name: every extra look adds to the trial count. If you think
a variant matters, write it in REPORT section (e) without computing it.

SIGNAL: EMR-1, the equity month-end reversal in Treasury futures. The pre-registration is attached
(`research/signals/EMR-1/README.md`); read `research/signals/PROCESS.md` too (sections 2b and 3 bind).
H1: on the month's last session E, at the index clock (15:00 New York for months to 2020-12, 16:00 from
2021-01), take a ZF position of USD 3k DV01 against the sign of the ES return of the month just ended
(ES marks five minutes before the clock: close of the 14:54 or 15:54 bar), entered at the open of ZF's
bar starting at the clock on E and closed at the open of the same bar on the next session E+1; gross in
yield bp with duration 4.1; two orders at the desk's cost. Implement definitions 1-10 of the
pre-registration exactly (clocks, marks without fallback, E and E+1 by mark availability, the ES chain
with the contract-change gap dropped, the contract = the exit session's front, costs and the stress).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/EMR-1/<you>/` where <you> is codex, claude, grok or gemini. Do not edit library code,
configs or anything else. Write EVERY file inside that folder: never the worktree root, never `/tmp`.
Never read `~/.config/`, `.env` files or anything outside this worktree except the data below. No
network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/EMR-1/`, their git history, `research/audit/fable_review_2026-12-05/` (Fable's review
and work folder) or the code under `research/signals/XMOM-1/` and `research/signals/REB-1/`. The
numbers you must match are in the pre-registration, section 8.

DATA: `USTALPHA_DATA_DIR` points at the study extract (sessions 2010-06-07..2023-03-17; every row from
2023-03-18 on is physically absent; do not try to obtain it). Read it with `ustalpha.studies.emr1`:
`bars_1m(root)` for ZF and ZN (front and second contract, 07:00-17:00 New York on weekdays,
`is_front`; `ts` is the bar start in UTC; convert to New York time with DST; `session_date` is the CME
session), `xbars_1m("ES")` (one ES contract a day, 07:00-16:00 New York; `session_date` is the New
York date), `rolls()`, `instruments()` (ticks by id, symbol and date), `sessions()`, `manifest()`;
`desk_cost.toml` in the extract directory holds the desk's cost per order at USD 3k DV01 for ZF and ZN
only (`ustalpha.eval.desk_cost.load(...)[root].order_cost_bp(3.0)`; it refuses any other size).
`quality.csv` is in the extract. Run Python with `.venv/bin/python <file>` (or `uv run --locked python`).

REQUIRED OUTPUT, in this order:
(a) **Fable replica R0** (15:00 clock in every month, ES 14:55 marks, ZF, gross): development
    (E 2010-07..2018-12) 102 trades, mean +1.683 bp, NW t 4.26; validation (E 2019-01..2023-02) 50
    trades, +1.268, t 1.16; on E 2011-06..2023-02 (141 trades): development 91, +1.722, t 4.09; pooled
    +1.561, t 3.29, s.d. 6.18. Match the month counts exactly, means within 0.01 bp, t within 0.02 (NW
    lag max(floor(4(T/100)^(2/9)), 2)). If anything differs, list the months that differ and why; do
    not tune your code toward the target except to follow the registration more exactly, and say which
    definition each fix follows.
(b) **H1 as registered** in development and validation: gross, desk net, `tick-v1` stress, all the
    statistics of pre-registration section 3, long and short trades, benchmark (b), by year; the 26
    validation months at 16:00 reported separately as a description; the count of months from 2021-01
    where the 14:55 and 15:55 ES marks give different signs.
(c) **S1-S3** and the **descriptions** (10:00 split, stock-bond correlation sign, quarter-end months)
    in both windows. No Holm verdicts, no deflated Sharpe: these windows were searched.
(d) **Checks.** Causality: corrupt every ES and ZF price after each trade's entry mark and show the
    positions and the trade set are unchanged; corrupt every price after each exit and show every P&L
    is unchanged. Exclusions: every calendar month of each window is traded or listed with its reason
    (no mark, x = 0, no entry mark in the exit session's front); list the months where E is not the
    month's last CME session and the `quality.csv` rows touching E or E+1. Returns never cross a roll.
(e) **The trade function.** `study.py` exposes a pure function
    `emr1_trades(rates: pd.DataFrame, es: pd.DataFrame, *, root: str, clock: str, es_mark: str,
    start: date, end: date) -> pd.DataFrame` that takes bars in the extract's format as arguments (no
    hidden I/O, no global state), with `clock` in {"registered", "15:00"} and `es_mark` in
    {"clock-5", "14:55"}, and returns one row per month end E in [start, end]: E, E+1, contract, clock,
    x, side, entry and exit time, gross bp, or the exclusion reason. The holdout run will call it on a
    full extract; write a small synthetic test of it in your folder (`test_study.py`, run with
    `uv run --locked pytest research/signals/EMR-1/<you>/test_study.py`).

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  value per order, results at any other size, a by-size view, a size cap or a max-P&L size. A trade
  pays two orders. The stress is one tick + USD 2.50 per contract per round trip.
- Development and validation separately, never pooled, except the 141-trade pooled replica line in (a).
- The repository is public: no raw prices or volumes in delivered files; trade tables carry dates,
  months, contracts, clocks, sides, the sign and size of x in percent, and derived returns only.
- Records: also write `research/signals/EMR-1/<you>/trials.jsonl`, one JSON object per evaluated
  candidate and window: `candidate_id` (`EMR-1/R0/fable-15h`, `EMR-1/H1/base`, `EMR-1/S1/clock-15h`,
  `EMR-1/S2/zn`, `EMR-1/S3/slope`, `EMR-1/B/const-short`), `run_id` (`<you>-r1-<yyyymmdd>`), `sample`,
  `metric` (`gross_bp_per_trade`, `net_bp_per_trade`, `nw_t`, `slope_bp_per_10pct`), `value`, `unit`,
  `n_obs`, `cost_id` (`desk-v1` or `none`), `code` (sha256 of your study.py), `status`, `note`.

DELIVER (all under `research/signals/EMR-1/<you>/`): `study.py` (deterministic, causal, typed),
`test_study.py`, `results.json` (sections (a)-(d) above, with the identity-check differences),
`trades.csv` (one row per calendar month of both windows: E, E+1, window, clock, contract, side, x in
percent, gross, cost, net, or the reason), `trials.jsonl`, `REPORT.md` ((a) what you did and every
reading of the registration you had to make; (b) the identity check, line by line; (c) H1, S1-S3 and the
descriptions, labelled "seen, not evidence"; (d) data problems; (e) anything in the registration you
think is wrong or ambiguous, without computing alternatives; (f) a plain-language paragraph). No
verdict on the signal. Figures only if they explain a code difference.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If your numbers differ from the targets, find the
reason before reporting. Finish with `make format && make check` passing; delete scratch files you do
not deliver.
