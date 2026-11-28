# Rules for every agent (Claude, Codex, Gemini/Antigravity, Grok)

Goal: a broad multi-asset alpha research library whose primary target is US Treasuries at 5-30 minute horizons (CME futures TU, 3Y, FV, TY, TN, TWE, US, WN; cash OTR 2y-30y): outright duration, curves, flies, basis. Features may come from any asset class (rates, STIR, equities, commodities, FX, credit, vol, events).

Ownership: Claude owns this repo and is the only one who commits. Contributions from other agents are accepted only after `make check` passes and Claude reviews the diff.

**Read [`CONTRIBUTING.md`](CONTRIBUTING.md) before writing any code.** It is binding.

Skills (open SKILL.md standard) in `.claude/skills/` (also at `.agents/skills/`):
- `ust-alpha-research` - research protocol and fail-closed gates. Read before evaluating any signal.
- `ust-factor-library` - candidate factors.
- `ust-portfolio-optimizer` - signal combination, risk model, optimizer.
- `ai-fleet` - Claude orchestrating Codex / Grok / Antigravity.

Hard rules
1. No lookahead: values at t use only data timestamped <= t; targets start at t + latency. Every factor has an `assert_causal` test.
2. UTC tz-aware timestamps. Units in names (`_bp` yield bp, `_pbps` price bps, `_ticks`, `_usd`). Rolls and session breaks never crossed.
3. Log every trial in `research/trials.csv`, failures included.
4. Never touch credentials, `.env`, broker/execution configs, or place orders. Research only.
5. Stay inside the paths named in your brief; run `make format && make check` before finishing; state uncertainty; cite sources with URLs; never invent citations.

Commands: `uv sync --locked` · `make check` (ruff + mypy strict + pytest) · `make notebooks` (execute deliverables).

Data: `docs/DATA.md`, `configs/data_sources.toml` (existing Databento data is read-only in `~/Desktop/Signal_research/data`).

Layout: `src/ustalpha/` (library) · `tests/` · `notebooks/` (deliverables) · `configs/` · `scripts/` · `research/` (briefs, lit, signals, trials) · `docs/` · `runs/` (fleet outputs, not committed) · `data/` (local, not committed).
