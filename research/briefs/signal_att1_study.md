ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line by
line, critiques each one, and you revise once. Work at your maximum rigour.

SIGNAL: ATT-1, pre-release attention and the days after BLS 08:30 releases. The pre-registration is
attached (`research/signals/ATT-1/README.md`). Background (unverified, from Gemini Deep Research #14):
`research/lit/gemini_app/attention_2026-12-03.md`; Kroner (FEDS 2025-022) finds high pre-release
attention -> overreaction then reversal over days 2-8 and low attention -> drift; Benamar, Foucault
and Vega (RFS 2021) find no multi-day reversal after payrolls. H1: high attention (pre-release ZN
volume ratio >= expanding 70th percentile) and a large 08:30-08:35 reaction -> fade in ZN from 15:00
T+1 to 15:00 T+5. H2: low attention (<= 30th percentile) and a large reaction -> follow from 08:45 T
to 15:00 T+5. Implement the pre-registration exactly (events, attention, reaction, windows, costs,
statistics, the 12-test secondary family, kill criteria). Your own ideas are welcome as clearly labelled
EXPLORATORY variants; count and report every variant you evaluate.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/ATT-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else. Write EVERY file inside that folder: never the worktree root, never `/tmp`.
Never read `~/.config/`, `.env` files or anything outside this worktree except the data below. No
network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/ATT-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every bar from 2024-01-01 on is physically
absent; do not try to obtain it). Read it with `ustalpha.studies.att1`: `bars_1m(root)` for ZT ZF ZN
TN ZB UB (front and second contract, all hours, `is_front`), `events()` (the BLS 08:30 calendar),
`sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the desk's execution-cost
table (`ustalpha.eval.desk_cost.load`). Run Python with
`.venv/bin/python <file>`.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order. Never print or write the cost
  parameters, results at any other order size, a by-size view, a size cap or a max-P&L size. Each
  trade is two orders of USD 3k; overlapping trades are separate trades. The stress is one tick +
  USD 2.50 per contract per round trip.
- Statistics per trade (event); Newey-West lag max(floor(4(T/100)^(2/9)), 4); development and
  validation separately, never pooled. Any percentile or median uses only earlier events.
- Concentration lines beside every headline: best and worst day, mean without each, leave-one-out t
  range; by year. Holm one-sided for strategy cells; deflated Sharpe across all your trials.
- Causality self-check: corrupt every price after 08:35 on event days and show that attention,
  reaction and positions are unchanged. Returns never cross a contract roll.
- The repository is public: no raw prices in delivered files; daily tables carry dates, positions,
  signals and derived returns only.

DELIVER (all under `research/signals/ATT-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 and H2 per window with desk net, gross, stress, trades, concentration, by year,
by regime; the 12 secondary tests with Holm p; CPI and payrolls separately; kill_criteria;
n_variants_evaluated), `REPORT.md` ((a) what you did and every deviation; (b) results and your verdict
on each kill criterion; (c) comparison with Kroner and with Benamar, Foucault and Vega; (d) the regime
split; (e) data problems; (f) what you would change; (g) a plain-language paragraph), and figures
only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
