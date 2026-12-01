# How each signal is researched (user's process, 2026-11-30)

1. **Pre-registration** (Claude): `research/signals/<idea-id>/README.md` from the research skill's
   template, written before any result is seen: hypothesis, signal, entry/exit, data snapshot,
   development / validation / holdout windows, cost model, kill criteria.
2. **Independent studies**: Codex, Grok and Gemini each research the signal on their own, in an
   isolated workspace, from the same brief and the same data (`ustalpha.data.store`); Claude does
   its own study in parallel. Signal studies always run at the
   highest effort each tool accepts: `fleet.py --preset research` = Codex `max`, Grok `xhigh`,
   Gemini `gemini-4-neon-xhigh`.
3. **Critique** (Claude): what each study did well and badly (causality, costs, overfitting, code
   quality, statistics), written to `research/signals/<idea-id>/review_r1.md` and sent to each worker.
4. **Improve**: every worker revises at least once on that critique.
5. **Aggregate** (Claude): the best design, re-run end to end through the gates in the
   `ust-alpha-research` skill, logged in `research/trials.csv`, delivered as a notebook and shown to
   the user.
Holdout data is touched once, at the end, by Claude only.
6. **Desk view** (Claude, from 2026-11-30, for every signal that earns money under the research
   cost): re-price it with the desk's realized execution cost (a per-order linear model in bp of
   yield per unit DV01, all-in: platform, exchange and clearing fees included;
   `ustalpha.eval.desk_cost`). The parameters are private and stay outside the repository and out
   of worker briefs; the owner allows the resulting P&L on the public pages. Report (a) net P&L at the desk cost, (b) the best Sharpe
   over the development grid at that cost, with its validation and holdout numbers, and (c) the
   order size that maximises expected USD P&L per trade and that P&L, capped at the sizes the cost
   model was fitted on and at the depth available at the trade's time of day. Decisions stay on
   the pre-registered research cost (one tick + USD 2.50 per round trip); the desk view is reported
   beside it. Event-time trades (08:30 releases, auctions, FOMC) treat the desk cost as a floor,
   because top-of-book depth falls to about a quarter of normal in the first minutes after a
   release.

## First signal: GK-112, post-release first-minute reversal (book A)
Why first: the most testable idea we hold. 08:30 ET release times are fixed in advance, 1-minute bars
since 2010 give hundreds of events (NFP, CPI, PPI, retail sales, claims) instead of the 44 in the
round-3 quick test (30-minute reversal -3.7 pbps, t = -1.7), the design needs only data that is
knowable at decision time, and the 12-month quote archive calibrates costs.
