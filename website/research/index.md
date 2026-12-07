# Research process

## Workflow at a glance (role-split builds since 6–7 December 2026)

Early working papers ran four independent copies (Claude, Codex, Grok and Antigravity) in separate
workspaces. Under the current protocol in `PROCESS.md` below, new studies pass a Day-0 power gate
and split roles across two independent builds plus red-team review; rules rejected in development or
validation close without running a holdout.

```mermaid
flowchart LR
    D0["Day-0 card + power gate<br/>(L0 screen / pre-registration)"] --> C1["Claude<br/>mechanism + H1"]
    D0 --> C2["Codex<br/>implementation + H1"]
    C1 & C2 --> ID["Trade-by-trade identity check<br/>+ review"]
    ID --> RT["Red team<br/>(Grok or Antigravity)"]
    RT --> R2["Round 2 (optional)<br/>dev selection, val veto"]
    R2 --> BR["Blind replication<br/>(before holdout)"]
    BR --> H["Holdout, once<br/>(NW t ≥ 2.0 from 2026-12-07)"]
    H --> W["FINAL + decision.json + paper"]
```

--8<-- "_gen/process.md"

## Summary of binding status and decision rules

Per `PROCESS.md` sections 4 and 6 above:

- **Holdout bar:** from 2026-12-07 a new registration reaches `validated` only at holdout Newey-West
  $t \ge 2.0$ ($1.0 \le t < 2.0$ gives `watch` with a forward ledger); earlier frozen studies keep
  their own pre-registered gates.
- **Three-field status (`decision.json`):**
  - `stage`: `queued` · `pre-registered` · `in study` · `in review` · `round 2` · `holdout` · `closed`
  - `verdict`: `rejected` · `watch` · `validated`
  - `use`: `none` · `research benchmark` · `combination candidate` · `forward watch`
- **No live trading from this repository:** nothing in this repository places orders; any live
  trading is the owner's separate decision and action.

## Rules that apply to every study

- **No lookahead.** A value at time *t* uses only data received by *t*; targets start at *t* plus
  latency; every factor has an automated causality test that corrupts future data and checks the
  output does not change.
- **Holdout once.** The holdout window is touched a single time, at the end, by Claude.
- **Every trial is logged**, failures included: [trials log](trials.md).
- **Costs always.** No result is reported gross only.
