ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line by
line, critiques each one, and you revise once. Work at your maximum rigour.

SIGNAL: REB-1, front-running 60/40 rebalancing in Treasury futures. The pre-registration is attached
(`research/signals/REB-1/README.md`, with Amendment 1). Source paper: Harvey, Mazzoleni and Melone,
"The Unintended Consequences of Rebalancing", NBER WP 33554 (https://doi.org/10.3386/w33554):
simulated 60/40 books in S&P 500 and 10-year note futures; the Threshold signal averages 26
rebalancing bands 0-2.5%; the Calendar signal rebalances at month end and predicts in the last week;
strategy weight w = average of (-Threshold/1.5%) and the modified Calendar sign. H1 (decides): ZN
position -sign(w_t) from the 15:00 New York price to the next session's 15:00 price, signal from
prices through the 14:58 bar. Implement the pre-registration exactly (definitions, costs, windows,
statistics, secondary family of 10, kill criteria). Your own ideas are welcome as clearly labelled
EXPLORATORY variants; count and report every variant you evaluate.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/REB-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else. Write EVERY file inside that folder: never the worktree root, never `/tmp`.
Never read `~/.config/`, `.env` files or anything outside this worktree except the data below. No
network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/REB-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar from 2023-03-18 on is physically
absent; do not try to obtain it). Read it with `ustalpha.studies.reb1`: `bars_1m(root)` for ZT ZF ZN
TN ZB UB (front and second contract, `is_front`), `xbars_1m("ES")` (the previous day's most traded
ES contract, 07:00-16:00 New York), `sessions()`, `manifest()`; `desk_cost.toml` in the extract
directory is the desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Run Python with
`.venv/bin/python <file>`.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  parameters, results at any other order size, a by-size view, a size cap or a max-P&L size. A flip
  from long to short is two orders of USD 3k (close, then open), never one order of 6k. The stress
  is one tick + USD 2.50 per contract per round trip.
- Daily series include flat days as zeros; Newey-West lag floor(4(T/100)^(2/9)); development and
  validation separately, never pooled.
- Concentration lines beside every headline: best and worst day, mean without each, leave-one-out t
  range; by year. Holm one-sided for strategy cells; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after the decision bar and show the position is
  unchanged. Returns never cross a contract roll.
- The repository is public: no raw prices in delivered files; daily tables carry dates, positions,
  signals and derived returns only.

DELIVER (all under `research/signals/REB-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, trades a year, concentration, by year;
the 10 secondary tests with Holm p; the reported-not-counted rows; H2 replication gross;
kill_criteria; n_variants_evaluated), `REPORT.md` ((a) what you did and every deviation; (b) results
and your verdict on each kill criterion; (c) comparison with the paper; (d) month-end overlap with
EOM-1; (e) data problems; (f) what you would change; (g) a plain-language paragraph), and figures
only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
