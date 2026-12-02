# ust-alpha

This research library covers CME Treasury futures (ZT, Z3N, ZF, ZN, TN, TWE, ZB, UB), cash Treasuries
(on- and off-the-run, bills, TIPS), SOFR futures and options (SR1, SR3), and Fed Funds futures (ZQ).
It covers outright duration, curves, flies, futures basis, cash RV, swap and invoice spreads, and
STIR. Ideas are filed by **holding period** and researched one book at a time.

| book | holding period |
|---|---|
| A | intraday 5-60 min (the core 5-30 minute book) |
| B | intraday, 1 hour to the close |
| C / D / E | overnight to 2 days / 3-10 days / 2 weeks or longer (cash RV, basis, swap spreads, STIR) |
| F / G | conditioners that gate other trades / methods and tools |

The project website explains each published signal, its data pipeline, method and results. The site
rebuilds on pushes to `main`. [Project website](https://reincheng.github.io/ust-alpha/)

## Start here

| If you want... | open |
|---|---|
| the ranked list of ideas per book | [`notebooks/03_final_idea_list.ipynb`](notebooks/03_final_idea_list.ipynb), [`research/ideas/final/README.md`](research/ideas/final/README.md) |
| what hedge-fund pods trade in rates (public evidence) | [`research/pods/README.md`](research/pods/README.md), [`notebooks/04_pod_strategies.ipynb`](notebooks/04_pod_strategies.ipynb) |
| what has been tested and what is next | [Study registry](research/signals/registry.toml), [trials ledger](research/trials.csv), [study queue](research/signals/QUEUE.md), [roadmap](docs/ROADMAP.md) |
| available data, local paths and the download plan | [Data inventory](docs/DATA.md), [local data layout](docs/DATA_LAYOUT.md), [Databento Standard plan](docs/DATA_PLAN_STANDARD.md) |
| how to build data, run notebooks or rebuild the catalog | [Script index](docs/SCRIPTS.md), [Makefile](Makefile) |
| everything under `research/` | [`research/README.md`](research/README.md) |

## Setup and commands

Install `uv` and run these commands from the repository root. `.python-version` selects Python
3.15, and `uv.lock` pins the environment, including pandas 3 and NumPy 2.

```bash
uv python install 3.15
uv sync --locked
uv run --locked python --version
make format && make check
```

| Command | What it does |
|---|---|
| `make format` | Format with Ruff and apply safe lint fixes |
| `make check` | Run Ruff lint and format checks, strict mypy and pytest excluding network tests |
| `make ideas` | Rebuild generated files in `research/ideas/` from the raw answers and reviews |
| `make notebooks` | Execute numbered notebooks in place, reporting skips for missing local data |
| `make notebooks-ci` | Run the offline notebook check without replacing committed notebooks |
| `make usage` | Show token use and account limits for the AI workers |
| `make site` | Build the website after `uv sync --locked --group site`. Run `make site-serve` to preview it locally. |

CI runs `make check`, `make ideas-check` and `make notebooks-ci`. `make ideas-check` compares the
committed idea outputs with a fresh rebuild.

## Layout

| Path | What |
|---|---|
| `src/ustalpha/` | Library with configuration, units, data loaders and builders, study extract readers, evaluation and idea catalog tools. `factors/` is reserved for the factor interface. |
| `tests/` | unit tests; every factor needs an `assert_causal` test |
| `notebooks/` | deliverables (`NN_topic.ipynb`); each declares in metadata whether it needs local data or the network |
| `scripts/` | command-line entry points for builds, downloads, extracts and reports |
| `configs/` | data sources, download waves and splits, holdouts, and event calendars |
| `research/` | idea catalog, trials ledger, briefs, literature, exploratory tests and published studies |
| `docs/` | roadmap, data inventory, local data layout and script index |
| `website/` | hand-written pages and inputs for the MkDocs site |
| `data/`, `runs/` | ignored local data and worker outputs |
| `.claude/skills/` | research protocol, factor library, optimizer, AI-fleet orchestration |
| `.agents/memory/` | standing memory for each AI worker (written by Claude) |

Standards for every contributor (human or AI): [`CONTRIBUTING.md`](CONTRIBUTING.md). Agent rules:
[`AGENTS.md`](AGENTS.md). Secrets (e.g. `DATABENTO_API_KEY`) live outside the repo in
`~/.config/ust-alpha/secrets.env` or the environment; never in this folder.
