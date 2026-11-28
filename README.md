# ust-alpha

Multi-asset alpha research for **US Treasuries at 5–30 minute horizons**: CME futures (TU, 3Y, FV, TY, TN, TWE, US, WN) and cash OTRs (2y–30y), traded as outright duration, curves, flies and basis. Features come from everything that moves rates: rates, STIR, equities, commodities, FX, credit, volatility, events.

Results are delivered as **runnable Jupyter notebooks** in [`notebooks/`](notebooks/). Every notebook runs top to bottom from a clean checkout.

## Quick start

```bash
uv sync --locked          # Python 3.13 environment from uv.lock
make check                # ruff lint + format check, mypy (strict), pytest
make notebooks            # execute every notebook end to end
uv run jupyter lab        # explore
```

## Layout

| Path | What |
|---|---|
| `src/ustalpha/` | Library: `config`, `units`, `data/` (vendor-agnostic loaders), `eval/` (IC, validation), `factors/` |
| `tests/` | Unit tests, including mandatory no-lookahead tests for every factor |
| `notebooks/` | Deliverables, numbered (`NN_topic.ipynb`) |
| `configs/` | Data sources, universes, horizons (TOML) |
| `research/` | Briefs, literature (verified), signal write-ups, `trials.csv` |
| `docs/` | Roadmap, data inventory, design notes |
| `.claude/skills/` | Research protocol, factor library, optimizer, AI-fleet orchestration |

Standards for every contributor (human or AI): [`CONTRIBUTING.md`](CONTRIBUTING.md). Agent rules: [`AGENTS.md`](AGENTS.md).
