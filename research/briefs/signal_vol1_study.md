ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line by
line, critiques each one, and you revise once. Work at your maximum rigour.

SIGNAL: VOL-1, option-implied yield skewness and the next month of ZN. The pre-registration is
attached (`research/signals/VOL-1/README.md`, with Amendment 1). Background (unverified, Gemini Deep
Research #15): `research/lit/gemini_app/options_2026-12-03.md`; Bauer and Chernov (Journal of Finance
2024) find option-implied yield skewness predicts lower Treasury excess returns over 1-3 months. H1:
ISK = -rr25 of the OZN expiry nearest 30 days (14-60), 5-day mean of rows available by 14:59 on the
month's last trading day, expanding z-score; z >= +0.84 short ZN, z <= -0.84 long ZN, else flat;
15:00 month-end to 15:00 next month-end. Implement the pre-registration exactly (skew measure,
availability timing, windows, costs, statistics, the 6-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/VOL-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else. Write EVERY file inside that folder: never the worktree root, never `/tmp`.
Never read `~/.config/`, `.env` files or anything outside this worktree except the data below. No
network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/VOL-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (everything after 2022-12-31 is physically
absent; do not try to obtain it). Read it with `ustalpha.studies.vol1`: `bars_1m(root)` for ZF and ZN
(front and second contract, all hours, `is_front`), `expiries()` and `constant_maturity()` (the ZN
option panel; read `research/data_reports/zn_option_iv.md` first; every row has `available_at` and
must only be used at or after it), `sessions()`, `manifest()`; `desk_cost.toml` in the extract
directory is the desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Run Python with
`.venv/bin/python <file>`.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  parameters, results at any other order size, a by-size view, a size cap or a max-P&L size. Each
  trade is two orders of USD 3k; overlapping trades are separate trades. The stress is one tick +
  USD 2.50 per contract per round trip.
- Statistics per trade (month); Newey-West lag max(floor(4(T/100)^(2/9)), 2); development and
  validation separately, never pooled. Any z-score, percentile or median uses only earlier months.
- Concentration lines beside every headline: best and worst day, mean without each, leave-one-out t
  range; by year. Holm one-sided for strategy cells; deflated Sharpe across all your trials.
- Causality self-check: corrupt every option row with available_at after each decision and every
  futures price after it, and show the signals and positions are unchanged. Returns never cross a
  contract roll.
- The repository is public: no raw prices in delivered files; daily tables carry dates, positions,
  signals and derived returns only.

DELIVER (all under `research/signals/VOL-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, trades, months, concentration, by year;
the 6 secondary tests with Holm p; correlation with EOM-1's month-end trade; kill_criteria;
n_variants_evaluated), `REPORT.md` ((a) what you did and every deviation; (b) results and your verdict
on each kill criterion; (c) comparison with Bauer and Chernov; (d) data problems in the option
panel; (e) what you would change; (f) a plain-language paragraph), and figures only if they explain
a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
