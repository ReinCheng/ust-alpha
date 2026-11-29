# Verified ideas by holding period

Each book is researched on its own. Rules: `src/ustalpha/ideas/horizon.py` (holding period of the trade, from the agent's `horizon_min` / `horizon_class`).

| book | what | ideas | testable now |
|---|---|---|---|
| [A_intraday_5_60m](A_intraday_5_60m.md) | Intraday 5-60 min (core 5-30 min book) | 271 | 55 |
| [B_intraday_hours](B_intraday_hours.md) | Intraday, 1 hour to end of session | 15 | 9 |
| [C_overnight_1_2d](C_overnight_1_2d.md) | Overnight to 2 days | 78 | 17 |
| [D_multiday_3_10d](D_multiday_3_10d.md) | Multi-day, 3-10 days | 121 | 16 |
| [E_weeks_plus](E_weeks_plus.md) | Weeks or longer | 45 | 4 |
| [F_conditioner](F_conditioner.md) | Conditioners and regime filters (gate or size other trades) | 152 | 27 |
| [G_method_tool](G_method_tool.md) | Methods, tools and data (not a trade by themselves) | 53 | 8 |

## Category x book

| category             |   A_intraday_5_60m |   B_intraday_hours |   C_overnight_1_2d |   D_multiday_3_10d |   E_weeks_plus |   F_conditioner |   G_method_tool |
|:---------------------|-------------------:|-------------------:|-------------------:|-------------------:|---------------:|----------------:|----------------:|
| alternative_data     |                 12 |                  0 |                  1 |                  1 |              0 |               8 |               1 |
| auction_supply       |                 34 |                  5 |                  7 |                  5 |              2 |               2 |               0 |
| basis_repo           |                 20 |                  1 |                 22 |                 32 |              6 |              20 |               4 |
| calendar_seasonality |                 14 |                  0 |                  6 |                  2 |              0 |               3 |               0 |
| cash_rv              |                  8 |                  1 |                  7 |                 24 |              8 |               6 |               1 |
| cross_asset          |                 17 |                  1 |                  1 |                  2 |              1 |               1 |               0 |
| curve_rv             |                 12 |                  0 |                  3 |                  7 |              4 |               6 |               3 |
| event_macro          |                 27 |                  1 |                  1 |                  0 |              0 |               2 |               1 |
| microstructure       |                 22 |                  0 |                  2 |                  0 |              0 |               9 |               1 |
| ml_method            |                  0 |                  0 |                  0 |                  0 |              0 |               0 |              24 |
| order_flow           |                  5 |                  0 |                  0 |                  0 |              0 |               0 |               1 |
| other                |                  0 |                  0 |                  0 |                  0 |              0 |               0 |               8 |
| positioning_flows    |                 19 |                  0 |                  4 |                  9 |              3 |              13 |               0 |
| regime_filter        |                  3 |                  0 |                  1 |                  2 |              1 |              47 |               0 |
| risk_execution       |                 12 |                  0 |                  0 |                  1 |              0 |              18 |               4 |
| sentiment_text       |                 10 |                  0 |                  1 |                  0 |              0 |               2 |               0 |
| stir_policy          |                 15 |                  1 |                 18 |                 18 |              6 |               1 |               1 |
| swaps_spreads        |                  6 |                  4 |                  2 |                 15 |             10 |               3 |               0 |
| technical_indicator  |                 19 |                  0 |                  0 |                  0 |              0 |               2 |               4 |
| vol_options          |                 16 |                  1 |                  2 |                  3 |              4 |               9 |               0 |
