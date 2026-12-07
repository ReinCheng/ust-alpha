ROLE: quantitative researcher. You are one of two researchers (Claude and Codex) who study the SAME
signal independently from the SAME brief and data; Grok and Antigravity red-team afterwards. Claude
compares the studies line by line. Work at your maximum rigour.

SIGNAL: TREND-1, daily multi-speed trend following in ZN (decision) and TN (UXY). The
pre-registration is `research/signals/TREND-1/README.md`; read it and `research/signals/PROCESS.md`
(sections 2b and 2c bind). Implement the pre-registration exactly: marks, single-contract returns and
rolls, the EWMA volatility, the four EWMAC speeds with development-only scalars, the 1.2 multiplier,
caps, volatility-scaled position with the 0.5-unit buffer, the one-minute fill clock, costs, windows,
statistics, benchmarks, the six-test secondary family with Holm, and the kill criteria.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/TREND-1/<you>/` where <you> is codex or claude. Do not edit library code, configs
or anything else. Never read `~/.config/`, `.env` files or anything outside this worktree except the
data below. No network. INDEPENDENCE: do not read the other researcher's folder or git history.

DATA: `USTALPHA_DATA_DIR` points at the extract `data/studies/trend1` (every bar on or after
2023-01-01 is physically absent; do not try to obtain it). Read it with `ustalpha.studies.trend1`:
`bars_1m(root)` for ZT ZF ZN TN ZB UB (EVERY listed contract, all hours, columns ts, session_date,
instrument_id, symbol, OHLCV) and ES (front only); `rolls()` gives each root's front and second
contract per session (by volume). Positions are held in the front contract and roll at 15:00 on the
session before `front_id` changes, so a return is always measured in one contract (PROCESS 2b).
`desk_cost.toml` in the extract is the desk cost per order at USD 3k DV01 (`ustalpha.eval.desk_cost`).
TN rows before 2016-01-11 are a different, older contract: drop them (TN starts 2016-01-11). Look up
ticks by instrument id, symbol and date together. Run Python with `uv run --locked python`.

CONVENTIONS:
- Desk cost: report desk-cost results ONLY at USD 3k DV01 per order; |change in units| x the 3k
  order cost; a roll trades 2|w| units. Never print or write the cost parameters, results at other
  sizes, a by-size view or a size cap. Stress: one tick + USD 2.50 per contract per round trip.
- Statistics per session; NW lag 10 for daily series (also report lag 20 beside it); development
  and validation separately, never pooled (except the concentration criterion 4, which reads both).
  Scalars k_fs and sigma_ref are fitted on development sessions only and written to results.json.
- Causality self-check: corrupt every price after each session's 15:00 fill and show forecasts and
  positions up to that fill are unchanged. No session drops silently.
- The repository is public: no raw prices in delivered files; tables carry dates, forecasts,
  positions and derived returns only.
- Records: `research/signals/TREND-1/<you>/trials.jsonl`, one JSON object per variant and window:
  `candidate_id` (`TREND-1/H1/zn`, `TREND-1/S1/tn`, `TREND-1/S2/ewmac8_32` ... `ewmac64_256`,
  `TREND-1/S3/donchian20_10`, `TREND-1/S3/donchian55_20`, `TREND-1/S4/longonly`,
  `TREND-1/S5/<root>` and `TREND-1/S5/equal_risk`, `TREND-1/S6/confirm5`, `TREND-1/B/always_long`),
  `run_id` (`<you>-r1-<yyyymmdd>`), `sample`, `metric` (`net_bp_per_day`, `gross_bp_per_day`,
  `nw_t`, `sharpe`), `value`, `unit`, `n_obs`, `cost_id` (`desk-v1`), `code` (sha256 of study.py),
  `status`, `note`.

DELIVER (all under `research/signals/TREND-1/<you>/`): `study.py` (deterministic, causal, typed),
`results.json` (H1 per window: net, gross, stress, NW t, Sharpe, turnover, long/short/flat shares,
max drawdown, concentration, by year, alpha vs always-long; the benchmark; the 2c tables; the
secondary family with Holm p; each kill criterion with its value and verdict; n_variants_evaluated),
`trials.jsonl`, `REPORT.md` ((a) what you did and every deviation; (b) results and your verdict on
each kill criterion; (c) comparison with Moskowitz-Ooi-Pedersen and Hurst-Ooi-Pedersen; (d) data
problems; (e) what you would change in round 2; (f) a plain-language paragraph), and at most two
figures (equity curve by window; the impulse path) if they explain a result.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. If a number looks too good, find the bug before
reporting it. Finish with `make format && make check` passing; delete scratch files you do not deliver.
