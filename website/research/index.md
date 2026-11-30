# Research process

## Four independent studies, one critique, one aggregation

```mermaid
flowchart LR
    P["Pre-registration<br/>(design fixed before results)"] --> C1["Codex study"]
    P --> C2["Grok study"]
    P --> C3["Gemini study"]
    P --> C4["Claude study"]
    C1 & C2 & C3 & C4 --> R["Critique<br/>what each did well / badly"]
    R --> V1["Codex revision"]
    R --> V2["Grok revision"]
    R --> V3["Gemini revision"]
    V1 & V2 & V3 --> A["Aggregation by Claude<br/>best design, gates end to end"]
    A --> H["Holdout, once"]
    H --> W["Signal page + notebook"]
```

--8<-- "_gen/process.md"

## Validation gates (fail-closed, in order)

A signal must pass every gate in order; the first failure ends the study and the signal is logged as
rejected with the reason.

| Gate | Pass condition (defaults, tightened per signal) |
|---|---|
| G0 data trust | ≥ 98% of session bars present; no duplicate or backward timestamps; rolls handled; spot-checks against a second source |
| G1 predictive | Information coefficient at the target horizon with Newey-West t ≥ 3; same sign in ≥ 70% of months |
| G2 decay and delay | Plausible decay over 1-60 minutes; ≥ 70% of the effect left after a realistic entry delay |
| G3 robustness | Holds across years, volatility regimes, event and non-event periods and at least two adjacent tenors; no knife-edge parameters |
| G4 economics | Net of spread, fees and 1.5x slippage stress: mean net bp per trade > 0 with t ≥ 2; capacity reported |
| G5 multiple testing | Every variant logged; deflated Sharpe probability > 0.95 or survives Holm / White reality check; probability of backtest overfitting < 0.3 |
| G6 incremental | Adds out-of-sample value to the signals already combined |

Decisions: `reject` · `watch` (promising, blocked by data or sample) · `research-pass` (G0-G4) ·
`combinable` (G0-G6) · `production-candidate` (combinable + at least 4 weeks of paper trading).

## Rules that apply to every study

- **No lookahead.** A value at time *t* uses only data received by *t*; targets start at *t* plus
  latency; every factor has an automated causality test that corrupts future data and checks the
  output does not change.
- **Holdout once.** The holdout window is touched a single time, at the end, by Claude.
- **Every trial is logged**, failures included: [trials log](trials.md).
- **Costs always.** No result is reported gross only.
