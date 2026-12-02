# Execution Research Study Plan

Complete before running post-trade TCA, queue simulations, or execution-style comparisons.
Log any post-hoc changes under **Amendments** with date and reason.

```
study_id / version:
instrument(s) & venue:  e.g. CME Treasury futures (TY/FV outright FIFO; calendar spread pro-rata),
                        cash OTR bonds (LOB / RFQ), US equities (consolidated NBBO / primary LOB)
units & scale:          ticks (tick_size = ) | bp_yield (dv01_per_price_unit = ) | bps
sample & sessions:      UTC date range; regular vs extended sessions; exclusions (rolls, events)
clock definitions:      decision_ts | arrival_ts | entry_ts (= decision_ts + latency_ms) | fill_ts
assumed latency:        network + engine round-trip latency (ms)
order style(s) tested:  immediate aggressive | passive join touch (TTL = s, fallback = cancel/cross)
                        | child-order schedule (TWAP / VWAP / POV / Almgren-Chriss)
matching & cancel assumptions:
                        fifo / prorata; cancel bounds: conservative, proportional, optimistic
markout horizons:       e.g. 100ms, 1s, 5s, 30s, 60s, 300s (never crossing session breaks)
fee schedule:           maker fee/rebate and taker fee in effect during the sample period
benchmarks:             decision mid, arrival mid, interval VWAP, post-trade reversion mid
stress multiplier:      1.5x (or stricter) on spreads, adverse selection, and temporary impact
gross alpha baseline:   expected gross edge per one-way trade (same unit) and alpha half-life
kill / pass criteria:   1. Data audit: 0 blocking issues (else FIX_DATA)
                        2. Base net edge > 0 AND stress net edge > 0 AND retention >= 40% -> SURVIVES
                        3. Base net edge > 0 but fails stress or retention < 40% -> MARGINAL
                        4. Base net edge <= 0 -> FAILS_EXECUTION
```

## Amendments

(none yet)
