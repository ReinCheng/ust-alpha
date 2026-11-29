# Verified ideas by holding period

Each book is researched on its own. Rules: `src/ustalpha/ideas/horizon.py` (holding period of the trade, from the agent's `horizon_min` / `horizon_class`).

| book | what | ideas | testable now |
|---|---|---|---|
| [A_intraday_5_60m](A_intraday_5_60m.md) | Intraday 5-60 min (core 5-30 min book) | 262 | 52 |
| [B_intraday_hours](B_intraday_hours.md) | Intraday, 1 hour to end of session | 12 | 8 |
| [C_overnight_1_2d](C_overnight_1_2d.md) | Overnight to 2 days | 60 | 12 |
| [D_multiday_3_10d](D_multiday_3_10d.md) | Multi-day, 3-10 days | 98 | 13 |
| [E_weeks_plus](E_weeks_plus.md) | Weeks or longer | 36 | 3 |
| [F_conditioner](F_conditioner.md) | Conditioners and regime filters (gate or size other trades) | 177 | 25 |
| [G_method_tool](G_method_tool.md) | Methods, tools and data (not a trade by themselves) | 53 | 8 |

## Category x book

| category             |   A_intraday_5_60m |   B_intraday_hours |   C_overnight_1_2d |   D_multiday_3_10d |   E_weeks_plus |   F_conditioner |   G_method_tool |
|:---------------------|-------------------:|-------------------:|-------------------:|-------------------:|---------------:|----------------:|----------------:|
| alternative_data     |                 12 |                  0 |                  1 |                  1 |              0 |               8 |               1 |
| auction_supply       |                 34 |                  4 |                  6 |                  4 |              2 |               4 |               0 |
| basis_repo           |                 19 |                  1 |                 17 |                 26 |              6 |              29 |               4 |
| calendar_seasonality |                 13 |                  0 |                  3 |                  2 |              0 |               7 |               0 |
| cash_rv              |                  8 |                  1 |                  7 |                 22 |              7 |               7 |               1 |
| cross_asset          |                 17 |                  1 |                  1 |                  0 |              1 |               2 |               0 |
| curve_rv             |                 11 |                  0 |                  2 |                  5 |              4 |              10 |               3 |
| event_macro          |                 25 |                  1 |                  1 |                  0 |              0 |               2 |               1 |
| microstructure       |                 21 |                  0 |                  1 |                  0 |              0 |               9 |               1 |
| ml_method            |                  0 |                  0 |                  0 |                  0 |              0 |               0 |              24 |
| order_flow           |                  5 |                  0 |                  0 |                  0 |              0 |               0 |               1 |
| other                |                  0 |                  0 |                  0 |                  0 |              0 |               0 |               8 |
| positioning_flows    |                 19 |                  0 |                  4 |                  8 |              2 |              12 |               0 |
| regime_filter        |                  2 |                  0 |                  0 |                  1 |              0 |              43 |               0 |
| risk_execution       |                 11 |                  0 |                  0 |                  1 |              0 |              19 |               4 |
| sentiment_text       |                 10 |                  0 |                  1 |                  0 |              0 |               2 |               0 |
| stir_policy          |                 14 |                  1 |                 13 |                 13 |              5 |               5 |               1 |
| swaps_spreads        |                  6 |                  2 |                  2 |                 13 |              7 |               4 |               0 |
| technical_indicator  |                 19 |                  0 |                  0 |                  0 |              0 |               2 |               4 |
| vol_options          |                 16 |                  1 |                  1 |                  2 |              2 |              12 |               0 |
