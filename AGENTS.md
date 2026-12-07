# Rules for every agent (Claude, Codex, Antigravity, Grok)

Goal: a broad multi-asset alpha research library for a US Treasury desk. Tradable: CME Treasury futures (TU, 3Y, FV, TY, TN, TWE, US, WN), cash Treasuries (on- and off-the-run, bills, TIPS), SOFR futures (SR1, SR3, e.g. SFRZ6), Fed Funds futures (ZQ). Not tradable (owner, 2026-12-07): options on futures, including Treasury (OZN, OZF, ...) and SOFR options; option data may be used only as inputs to futures and cash signals. Trades: outright duration, curves, flies, futures basis, cash RV, swap and invoice spreads, STIR. Two kinds of books: the core intraday book (5-30 minutes, up to 60) and slower books (overnight to weeks) for cash RV, basis, swap spreads and STIR. Every idea is filed by holding period in `research/ideas/by_horizon/` and each book is researched on its own; validation gates for the slower books are set when the first one starts. Features may come from any asset class (rates, STIR, equities, commodities, FX, credit, vol, events).

Ownership: Claude owns this repo and is the only one who commits. Contributions from other agents are accepted only after `make check` passes and Claude reviews the diff.

**Read [`CONTRIBUTING.md`](CONTRIBUTING.md) before writing any code** (code and tests) and
[`research/signals/PROCESS.md`](research/signals/PROCESS.md) before any study (process, costs,
holdouts, status, publication: the single source). Both are binding.

Skills (open SKILL.md standard) in `.claude/skills/` (also at `.agents/skills/`):
- `ust-alpha-research` - what is special about this market (sessions, rolls, DV01, units, event clocks) and fail-closed gates; project rules come from `PROCESS.md`.
- `ust-factor-library` - candidate factors.
- `ust-portfolio-optimizer` - signal combination, risk model, optimizer.
- `ai-fleet` - how tasks are dispatched to Codex / Grok / Antigravity (models, permissions, worktrees).
- `quant-signal-fleet` - how evidence is frozen, replicated, gated and sealed (pre-registration, one-time holdout claim).
- `quant-alpha-research` - how a test is designed (power, dependence, multiple testing, estimators) with a tested toolkit.
- `quant-backtesting` - correct simulation, fills, accounting, metrics (Codex).
- `quant-code-review` - review checklist and scanner for look-ahead, numerical and trading bugs (Codex).
- `execution-research` - markouts, fill probability, TCA, schedules (Antigravity).
- `portfolio-hedging` - DV01, CTD, key rates, PCA and minimum-variance hedges (Antigravity).
- `ust-market-microstructure` - Treasury cash and futures market structure (Grok).
- `latex-research-report` - LaTeX papers, tables, build with tectonic (Grok).
- `frontend-design` - Anthropic's official design skill (third-party, reviewed; see its SOURCE.md).

Hard rules
1. No lookahead: values at t use only data timestamped <= t; targets start at t + latency. Every factor has an `assert_causal` test.
2. UTC tz-aware timestamps. Units in names (`_bp` yield bp, `_pbps` price bps, `_ticks`, `_usd`). Rolls and session breaks never crossed.
3. Log every trial in `research/trials.csv`, failures included.
4. Never touch credentials, `.env`, broker/execution configs, or place orders. Research only.
5. Stay inside the paths named in your brief; run `make format && make check` before finishing; state uncertainty; cite sources with URLs; never invent citations.
6. Write modern Python 3.15 (pandas 3, numpy 2) exactly as `CONTRIBUTING.md` section 2a describes; run Python as `uv run --locked python`.

Commands: `uv sync --locked` · `make check` (ruff + mypy strict + pytest) · `make notebooks` (execute deliverables).

Data: `docs/DATA.md`, `docs/DATA_PLAN_STANDARD.md`, `docs/DATA_LAYOUT.md` (local `data/` tree, read through `ustalpha.data.store`), `configs/data_sources.toml` (existing Databento data is read-only in `~/Desktop/Signal_research/data`).

Layout: `src/ustalpha/` (library) · `tests/` · `notebooks/` (deliverables) · `configs/` · `scripts/` · `research/` (briefs, lit, signals, trials) · `docs/` · `runs/` (fleet outputs, not committed) · `data/` (local, not committed).
