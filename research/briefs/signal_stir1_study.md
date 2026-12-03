ROLE: quantitative researcher. You are one of four researchers (Codex, Grok, Gemini, Claude) who
study the SAME signal independently from the SAME brief and data. Claude compares the four studies
line by line, critiques each one, and you revise once. Work at your maximum rigour: every number is
published on the desk's website with your name on it.

SIGNAL: STIR-1, the SOFR-EFFR funding basis in SR1-ZQ futures. The pre-registration is attached
(`research/signals/STIR-1/README.md`, including Amendments 1 and 2): it fixes three hypotheses, each with
its own kill criteria. The spread S(m) = 100 x (SR1 price - ZQ price) of the same contract month m,
in bp, prices the month's average EFFR minus average SOFR.
- H1: long S(m) (one SR1, one ZQ) at the settlement on the last trading day of month m-1, held to
  the final value. Does selling funding insurance earn a premium?
- H2: for months m whose last business-day fixing carries into month m+1 (k(m) >= 1 inherited
  days), short S(m+1) at the settlement five business days before month m's last business day;
  exit at the settlement of the second business day of month m+1.
- H3: short S(m) at the settlement five business days before 15 March, April, June, September and
  December (next business day if a holiday); exit at the settlement of the business day after.
Implement the pre-registration exactly: definitions, final values rebuilt from FRED fixings
(calendar-day average, non-business days take the previous business day's rate; business days =
SOFR publication dates) and checked against exchange finals where present (Amendment 1), costs,
windows (H1 by contract month; H2 and H3 by month of entry, an event whose exit falls after the
window belongs to the next window), statistics, power, the 17-test secondary family and kill
criteria. Your own ideas are welcome as clearly labelled EXPLORATORY variants; count and report
every variant you evaluate.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/STIR-1/<you>/` where <you> is codex, grok or gemini. Do not edit library code,
configs or anything else (out-of-scope edits are reverted). Write EVERY file, scratch probes
included, inside that folder: never the worktree root, never `/tmp`. Never read `~/.config/`, `.env`
files or anything outside this worktree except the data below. No network. One command per shell
call. INDEPENDENCE: do not read other researchers' folders under `research/signals/STIR-1/` or their
git history; your logs are checked. You may read the earlier studies (especially
`research/signals/ZQ-1/`, the closest design), their reviews and FINAL.md for conventions that
worked, and `research/lit/gemini_app/stir_basis_2026-12-02.md` (unverified background).

DATA: `USTALPHA_DATA_DIR` points at the study extract (every settlement after 2024-11-29 and every
final of a contract month after 2024-11 is physically absent; do not try to obtain it). Read it with
`ustalpha.studies.stir1`:
- `settle(root)`, root SR1 or ZQ: daily settlements of outright contracts (`symbol`,
  `instrument_id`, `expiration` = New York date of the last trading day, `tick` =
  `min_price_increment`, `trade_date`, `settle_px`, `open_interest`, `cleared_volume`, `is_final`
  for the exchange final settlement when present: 33 SR1 and 81 ZQ months). Use `expiration` to
  identify the contract month: CME reuses symbols across decades. SR1 starts 2018-04-27.
- `macro(series)`: `effr` and `sofr` (daily, percent; the value dated d is the rate for day d,
  published the next business day) and `rrp` (overnight reverse repo, USD billion), to 2024-11-29.
- `manifest()`.
Run Python with `.venv/bin/python <file>` (environment installed; no network). One SR1 or ZQ
contract = USD 41.67 per bp of rate; USD 3k DV01 per leg = 72 contracts.

CONVENTIONS (agreed in earlier reviews):
- Headline means per trade; development, validation separately, never pooled.
- Any cut point, median or gate uses only information available at entry (RRP of the previous
  business day; expanding windows).
- Costs per trade and per leg: one tick of that contract on the entry date + USD 2.50 per contract,
  whether the trade is held to settlement or closed; stress 1.5 ticks per leg.
- Count distinct cells for Holm (one-sided p for strategy cells whose sign the rule fixes,
  two-sided for contrasts) and the deflated Sharpe (Bailey and Lopez de Prado 2014 with the
  cross-sectional variance of the trial Sharpes).
- Concentration lines beside every headline: median, skewness, the worst and the best trade and the
  mean without each, and the leave-one-out range of t. H1 also without September 2019.
- Units in names: `_bp` bp of rate, `_usd`. USD figures at USD 3k DV01 per leg only.
- The repository is public: never write raw prices (settlement prices) into any delivered file;
  per-trade tables carry dates, contract months and derived spreads/returns only.

WHAT TO DELIVER (all under `research/signals/STIR-1/<you>/`):
1. `study.py`: one script that recomputes everything from the extract, deterministic, causal, with
   small pure functions, and a self-check (corrupt every settlement and fixing after each entry and
   show entries and positions are unchanged).
2. `results.json` with `h1`, `h2`, `h3` (per window: n_trades, mean_net_bp, mean_gross_bp,
   mean_cost_bp, median_net_bp, nw_t, nw_lag, hit_rate, skew, worst/best trade, mean without
   them, stress row, usd_per_trade at 3k per leg; by_year; kill_criteria each), `final_value_check`
   (rebuilt versus exchange finals, every difference > 0.5 bp listed), `secondary` (17 tests with
   holm_p), `n_variants_evaluated`, and every excluded trade with its reason.
3. `REPORT.md`: (a) what you did and every deviation with its reason; (b) primary results per
   window and your verdict on each kill criterion (H1, H2, H3); (c) the September 2019 month and the
   2018-2019 versus 2020-2022 split; (d) secondary family, multiple testing; (e) data problems found,
   with evidence; (f) what you would change and why; (g) a one-paragraph plain-language explanation
   for the website.
4. Figures (PNG) only if they explain a result: each H1 trade by contract month; cumulative net by
   window.

STANDARDS: `CONTRIBUTING.md` and `AGENTS.md` bind. Type hints, docstrings, no hidden state, no
full-sample normalisation, no lookahead. State uncertainty. If a number looks too good, find the
bug before reporting it. Finish with `make format && make check` passing; delete scratch files you
do not deliver.
