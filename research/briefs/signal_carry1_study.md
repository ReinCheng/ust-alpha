ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the studies line by
line, critiques each one, and you revise once. Work at your maximum rigour.

SIGNAL: CARRY-1, 2s10s Treasury futures curve carry. The pre-registration is attached
(`research/signals/CARRY-1/README.md`). Background: `research/lit/carry1_koijen_et_al_2018.md`
(Koijen, Moskowitz, Pedersen and Vrugt, JFE 2018) and the data report
`research/data_reports/gsw_curve.md`. H1: each week's last trading day at 15:00 New York, slope carry
C = carry(7.0y) - carry(1.9y) per unit DV01 over one month, from the latest usable GSW curve row
(available_at) and the latest usable EFFR as funding; C > 0 hold the flattener (long ZN DV01, short
ZT DV01), else the steepener; USD 3k DV01 per leg; trade only on sign changes. Implement the
pre-registration exactly (carry formula, availability timing, windows, costs, statistics, the static
steepener benchmark, the 6-test secondary family, kill criteria).

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/CARRY-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else. Write EVERY file inside that folder: never the worktree root, never `/tmp`.
Never read `~/.config/`, `.env` files or anything outside this worktree except the data below. No
network. One command per shell call. INDEPENDENCE: do not read other researchers' folders under
`research/signals/CARRY-1/` or their git history.

DATA: `USTALPHA_DATA_DIR` points at the study extract (every futures bar after 2022-12-31, every GSW
row available after 2022-12-31 and every EFFR value after 2022-12-31 are physically absent; do not try
to obtain them). Read it with `ustalpha.studies.carry1`: `bars_1m(root)` for ZT, ZF, ZN, ZB (front
and second contract, all hours, `is_front`; the old contract has NO bars on the day the front
switches, so roll on the session before the switch), `gsw()` (the parsed Fed GSW curve; use
`ustalpha.data.gsw.zero_yield` and `carry_rolldown_bp` or the formula in the pre-registration;
every row has `available_at` and must only be used at or after it), `effr()` (usable from the next
New York business day), `sessions()`, `manifest()`; `desk_cost.toml` in the extract directory is the
desk's execution-cost table (`ustalpha.eval.desk_cost.load`). Run Python with `.venv/bin/python
<file>` (or `uv run --locked python`).

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order and per leg. Never print or write
  the cost parameters, results at any other order size, a by-size view, a size cap or a max-P&L size.
  A sign change is two orders per leg; a roll is two orders per leg; a scaled position (secondary 6)
  pays |weight| x the 3k round trip per leg. The stress is one tick + USD 2.50 per contract per round
  trip per leg.
- Statistics per week; Newey-West lag max(floor(4(T/100)^(2/9)), 2); development and validation
  separately, never pooled. Any expanding statistic uses only earlier decisions.
- Concentration lines beside every headline: best and worst week, mean without each, leave-one-out t
  range; by year. Holm one-sided for strategy cells; deflated Sharpe across all your trials. Report H1
  against the static steepener (difference of weekly P&L, with its NW t).
- Causality self-check: corrupt every GSW row and EFFR value not usable at each decision and every
  futures price after it, and show the signals and positions are unchanged. Returns never cross a
  contract roll. Check that no week drops silently (assert weeks = trades + flat + listed exclusions).
- The repository is public: no raw prices, yields or curve values in delivered files; weekly tables
  carry dates, positions, signs or z-scores of the signal, and derived returns only.

DELIVER (all under `research/signals/CARRY-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window with desk net, gross, stress, weeks, sign changes, time in flattener,
concentration, by year; the benchmark; the 6 secondary tests with Holm p; kill_criteria;
n_variants_evaluated), `REPORT.md` ((a) what you did and every deviation; (b) results and your verdict
on each kill criterion; (c) comparison with Koijen et al.; (d) data problems; (e) what you would
change in round 2; (f) a plain-language paragraph), and figures only if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
