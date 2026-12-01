ROLE: quantitative researcher, desk-cost review DESK-1. You are one of three researchers (Codex,
Grok, Gemini) who answer the SAME question independently; Claude compares the answers.

QUESTION (from the desk owner): with the desk's real execution cost, is there ANY way to make money
from the signals we have already studied? Look hard, be honest about what is evidence and what is
search.

BACKGROUND. Five signals were studied with a deliberately conservative research cost (one full tick
plus USD 2.50 per round trip, about 1.4 price bps on ZN). Read each study's `FINAL.md`, `README.md`
(pre-registration and amendments) and `review_r1.md`:
- `research/signals/GK-112/`: fade the first minute after 08:30 releases (rejected: the market keeps
  the move); GK-112C, ride the first minute (watch: gross continuation +1.7 price bps on ZN over 3
  minutes, about the research cost). The 08:30 holdout 2024-01..2025-07 is STILL CLEAN.
- `research/signals/AUC-1/`: Treasury auction price pressure (watch: gross +0.44 bp of yield per
  auction in development, t 3.0, net about zero at the research cost; AUC-1b failed its holdout).
- `research/signals/EOM-1/`: month-end duration bid (watch: development +17.4 price bps a month,
  t 4.2; holdout +5.9, t 0.88).
- `research/signals/FOMC-1/`: FOMC-window drift (H1 validated, holdout +21.2 price bps a meeting,
  t 1.22) and statement vs press conference (H2 rejected).
- `research/signals/ZQ-1/`: risk premium in Fed funds futures (in progress; STIR, no desk cost:
  out of scope here unless you find something with the research cost).

THE DESK COST. The desk's realized execution cost is a per-order linear model in bp of YIELD per
unit DV01, ALL-IN (platform, exchange and clearing fees included): cost_bp(k) = c1 + c2 * k with k
the order's DV01 in USD thousands; a round trip is two orders; sizes are valid only inside the
fitted range [dv01_min_k, dv01_max_k]. Load it with
`ustalpha.eval.desk_cost.load(DATA_DIR / "desk_cost.toml")` (`from ustalpha.config import DATA_DIR`);
futures are keyed by root (ZT, ZF, ZN, TN, ZB, UB). The table is CONFIDENTIAL: never write its
parameters (c1, c2, the per-size cost of an instrument) into any delivered file; report P&L, t,
Sharpe and sizes only. What the desk told us about its execution: an order-book-imbalance algo,
passive at the top level unless the imbalance is strongly on the aggressive side, re-posting if the
market moves away. Our own quote data (12 months of 1-second BBO) shows: spreads are one tick more
than 99% of the time in normal hours (half a spread = 0.07-0.11 bp of yield per side); in the five
minutes after an 08:30 payroll or CPI release top-of-book depth falls to about a quarter of normal
and the spread widens slightly. So treat the desk cost as a floor for trades that must fill within
seconds of a release, an auction close or an FOMC statement, and say how you would model it.

DATA: `USTALPHA_DATA_DIR` points at `data/review/desk1`, which holds ONLY the four study extracts
(holdouts physically removed) and the cost table. Read them with the study readers:
`ustalpha.studies.gk112`, `.auc1`, `.eom1`, `.fomc1` (see each module's docstring and each study's
brief in `research/briefs/signal_*_study.md`). You may import and reuse any study's code in
`research/signals/<ID>/<researcher>/study.py`. Never try to obtain holdout data. Run Python with
`.venv/bin/python <file>`; no network.

WHAT TO DO, for each of GK-112 (fade and ride), AUC-1, EOM-1 and FOMC-1:
1. Re-price the pre-registered primary at the desk cost (orders of USD 1k and 10k DV01) on
   development and validation.
2. Search for the design that makes the most money at the desk cost: the study's pre-registered
   family plus at most 30 new variants per signal, DECLARED in your REPORT before you run them
   (contracts, windows, holds, filters known at entry, baskets, curve or spread versions, passive
   entry rules). Select on development only; report validation (seen); count every variant and
   apply Holm and the deflated Sharpe.
3. For your best design per signal: the order size that maximises expected USD P&L per trade under
   the cost curve (capped at the fitted range and at a realistic share of top-of-book depth) and
   that P&L per trade and per year, with its standard deviation.
4. Execution realism: can the desk's passive-first algo get that cost at that time of day? If not,
   what cost would you assume, and does the design still pay?
5. Verdict per signal: "makes money at the desk cost" yes / no / maybe, with the evidence, and what
   it would take to confirm it (paper trading; for the 08:30 family, the clean holdout, which only
   Claude may run).
Finish with a ranked list of the candidates worth paper trading and the ones that are dead even at
the desk cost.

YOUR WORKSPACE: this directory is your own git worktree. Write ONLY under
`research/signals/DESK-1/<you>/` (codex, grok or gemini). Write EVERY file, scratch included,
inside that folder. Do not edit library code, configs or anything else. Do not read other
researchers' DESK-1 folders or their git history. One command per shell call.

DELIVER (under `research/signals/DESK-1/<you>/`): `review.py` (recomputes everything from the data
directory; deterministic, causal), `results.json` (per signal: primary at the desk cost, variants
searched with development and validation numbers, best design, sizing, verdict; n_variants), and
`REPORT.md` (one section per signal, then the ranked list; plain language at the top). Units in
names (`_pbps`, `_bp`, `_usd`). Finish with `make format && make check` passing.
