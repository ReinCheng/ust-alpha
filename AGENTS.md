# UST intraday alpha project - rules for every agent (Claude, Codex, Grok, Antigravity)

Goal: find many intraday (5-30 minute) signals for US Treasuries (cash OTR 2y-30y; CME futures TU, 3Y, FV, TY, TN, TWE, US, WN), and combine them with a cost-aware optimizer to trade outright duration, curves, flies and basis.

Skills (open SKILL.md standard) live in `.claude/skills/` (also linked at `.agents/skills/`):
- `ust-alpha-research` - research protocol and fail-closed gates. Read it before evaluating any signal.
- `ust-factor-library` - candidate factors.
- `ust-portfolio-optimizer` - signal combination, risk model, optimizer.
- `ai-fleet` - Claude orchestrating Codex / Grok / Antigravity.

Hard rules
1. No lookahead: features at time t use only data timestamped <= t; targets start at t + latency.
2. Returns in bp of yield, DV01-normalized; mid prices; roll and session breaks masked.
3. Log every trial in `research/trials.csv`, including failures.
4. Never touch credentials, broker/execution configs, or place orders. Research only.
5. Workers: stay inside the paths named in your brief; state uncertainty; cite sources with URLs; never invent citations.

Data: see `docs/DATA.md` and `configs/data_sources.toml` (existing Databento data lives read-only in ~/Desktop/Signal_research/data).

Layout: `data/` (raw/clean, not committed) · `src/factors/` · `src/` (targets, backtest, optimizer) · `research/` (briefs, lit, signals, trials) · `runs/` (fleet outputs) · `docs/`.
