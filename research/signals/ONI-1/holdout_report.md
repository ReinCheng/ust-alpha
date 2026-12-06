# ONI-1 · Holdout result (single run)

Run 2026-12-06T19:40:53+00:00 .. 2026-12-06T19:41:02+00:00, commit `50e52d7cf32c`, plan `HOLDOUT.md`, window 2023-01-01 .. 2026-11-20 (`configs/holdouts.toml` `[oni1]`).

**Stage 1 (flow only):** 172 signals (83 long, 89 short) in 1006 scored sessions; expected 80-150.

**Decision:** verdict `rejected`, use `none`, stage `closed`. holdout mean net -0.03306 bp per trade <= 0 at desk-v1.

| line (per trade, bp; USD 3k DV01 per order) | trades | mean | per session | daily NW t | USD per session |
|---|---:|---:|---:|---:|---:|
| desk-v1 (decision) | 172 | -0.03306 | -0.005652 | -0.220928 | -16.957175 |
| one side crossed | 172 | -0.11749 | -0.020088 | -0.784944 | -60.263219 |
| both sides crossed (0.2232 bp) | 172 | -0.20192 | -0.034523 | -1.346144 | -103.569263 |
| tick-v1 (registered stress) | 172 | -0.238516 | -0.04078 | -1.587982 | -122.339983 |
| gross | 172 | 0.02128 | 0.003638 | 0.14209 | 10.915031 |

- Slope of the overnight return on z: 0.01346 bp per unit (White t 0.203819, 971 sessions).
- Sides against the window's unconditional overnight return (0.085827 bp): long after selling -0.139852, short after buying 0.177335.
- Entry 30 / 60 minutes later, gross per trade: 0.003602 / -0.071065.
- Long / short trades, net: -0.108365 (83) / 0.037168 (89); hit rate 0.494186.
- Price fade (b), net per trade: -0.069747; H1 minus (b) t 0.076938 (reused read, SEAS-2 lead).
- Quote replay from 2025-11-30: {"trades_in_quote_span": 60, "replayed": 58, "missing_quotes": 2, "mean_bar_gross_bp": -0.351263, "mean_desk_net_bp": -0.405603, "mean_mid_gross_bp": -0.344441, "mean_marketable_net_bp": -0.605997, "mean_resting_net_bp": -0.571845, "mean_spread_ticks_entry": 1.0, "mean_spread_ticks_exit": 1.0, "t_marketable_net_bp": -2.339166, "t_resting_net_bp": -2.191108, "rest_entry_fill_share": 0.413793, "rest_exit_fill_share": 0.62069, "implied_round_trip_cost_bp": {"marketable": 0.261556, "resting": 0.227404}}.
- LIQ-1 (post-rejection, decides nothing): Delta per session -0.001944.

By year (net per trade, trades): 2023 -0.059114 (30), 2024 0.248119 (44), 2025 0.014795 (46), 2026 -0.298283 (52)

Full numbers: `HOLDOUT_RESULT.json`. Prices are not published.
