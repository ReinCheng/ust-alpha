# ust-alpha

Alpha research for a **US Treasury desk**: CME Treasury futures (TU/ZT, 3Y, FV/ZF, TY/ZN, TN, TWE,
US/ZB, WN/UB), cash Treasuries (on- and off-the-run, bills, TIPS), SOFR futures and options (SR1, SR3)
and Fed Funds futures (ZQ). Trades: outright duration, curves, flies, futures basis, cash RV, swap and
invoice spreads, STIR. Ideas are filed by **holding period** into books, researched one book at a time:

| book | holding period |
|---|---|
| A | intraday 5-60 min (the core 5-30 minute book) |
| B | intraday, 1 hour to the close |
| C / D / E | overnight to 2 days / 3-10 days / 2 weeks or longer (cash RV, basis, swap spreads, STIR) |
| F / G | conditioners that gate other trades / methods and tools |

**Website: <https://reincheng.github.io/ust-alpha/>** (every signal explained step by step, the data
pipeline, the portfolio method and all results; rebuilt on every push).

## Start here

| If you want... | open |
|---|---|
| the ranked list of ideas per book | [`notebooks/03_final_idea_list.ipynb`](notebooks/03_final_idea_list.ipynb), [`research/ideas/final/README.md`](research/ideas/final/README.md) |
| what hedge-fund pods trade in rates (public evidence) | [`research/pods/README.md`](research/pods/README.md), [`notebooks/04_pod_strategies.ipynb`](notebooks/04_pod_strategies.ipynb) |
| what has been tested and what is next | [`research/trials.csv`](research/trials.csv), [`docs/ROADMAP.md`](docs/ROADMAP.md) |
| the data we have and the free-data plan | [`docs/DATA.md`](docs/DATA.md), [`docs/DATA_PLAN_STANDARD.md`](docs/DATA_PLAN_STANDARD.md) |
| everything under `research/` | [`research/README.md`](research/README.md) |

## Commands

```bash
uv sync --locked      # Python 3.13 environment from uv.lock
make check            # ruff lint + format check, mypy (strict), pytest
make ideas            # rebuild every generated file in research/ideas/ from raw answers and reviews
make notebooks        # execute every notebook (ones needing absent data or network are skipped, loudly)
make usage            # tokens and 5-hour / weekly limits for Codex, Grok, Gemini, Claude
make site             # build the website locally (make site-serve to preview at 127.0.0.1:8765)
```

CI runs `make check`, `make ideas-check` (committed idea outputs must match a rebuild) and
`make notebooks-ci` (notebooks that need no network or vendor data).

## Layout

| Path | What |
|---|---|
| `src/ustalpha/` | library: `config`, `units`, `data/` (loaders, audits), `eval/` (IC, causality checks, quick tests), `ideas/` (idea schema, citation checks, books, ranking), `factors/` (next phase) |
| `tests/` | unit tests; every factor needs an `assert_causal` test |
| `notebooks/` | deliverables (`NN_topic.ipynb`); each declares in metadata whether it needs local data or the network |
| `scripts/` | thin command-line entry points over the library |
| `configs/` | data sources, consumed holdout windows, event calendar |
| `research/` | idea catalog, trials ledger, briefs, literature, quick tests ([index](research/README.md)) |
| `docs/` | roadmap, data inventory and strategy |
| `.claude/skills/` | research protocol, factor library, optimizer, AI-fleet orchestration |
| `.agents/memory/` | standing memory for each AI worker (written by Claude) |

Standards for every contributor (human or AI): [`CONTRIBUTING.md`](CONTRIBUTING.md). Agent rules:
[`AGENTS.md`](AGENTS.md). Secrets (e.g. `DATABENTO_API_KEY`) live outside the repo in
`~/.config/ust-alpha/secrets.env` or the environment; never in this folder.
