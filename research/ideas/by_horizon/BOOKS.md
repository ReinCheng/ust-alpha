# Verified ideas by holding period

Each book is researched on its own. Rules: `src/ustalpha/ideas/horizon.py` (holding period of the trade, from the agent's `horizon_min` / `horizon_class`).

| book | what | ideas | testable now |
|---|---|---|---|
| [A_intraday_5_60m](A_intraday_5_60m.md) | Intraday 5-60 min (core 5-30 min book) | 200 | 38 |
| [B_intraday_hours](B_intraday_hours.md) | Intraday, 1 hour to end of session | 2 | 2 |
| [C_overnight_1_2d](C_overnight_1_2d.md) | Overnight to 2 days | 2 | 1 |
| [D_multiday_3_10d](D_multiday_3_10d.md) | Multi-day, 3-10 days | 9 | 2 |
| [E_weeks_plus](E_weeks_plus.md) | Weeks or longer | 3 | 0 |
| [F_conditioner](F_conditioner.md) | Conditioners and regime filters (gate or size other trades) | 121 | 17 |
| [G_method_tool](G_method_tool.md) | Methods, tools and data (not a trade by themselves) | 48 | 5 |

## Category x book

| category             |   A_intraday_5_60m |   B_intraday_hours |   C_overnight_1_2d |   D_multiday_3_10d |   E_weeks_plus |   F_conditioner |   G_method_tool |
|:---------------------|-------------------:|-------------------:|-------------------:|-------------------:|---------------:|----------------:|----------------:|
| alternative_data     |                 10 |                  0 |                  0 |                  1 |              0 |               8 |               1 |
| auction_supply       |                 25 |                  1 |                  0 |                  0 |              0 |               4 |               0 |
| basis_repo           |                 15 |                  0 |                  0 |                  3 |              0 |              16 |               4 |
| calendar_seasonality |                 13 |                  0 |                  1 |                  0 |              0 |               7 |               0 |
| cash_rv              |                  0 |                  1 |                  0 |                  1 |              0 |               1 |               0 |
| cross_asset          |                 15 |                  0 |                  0 |                  0 |              0 |               2 |               0 |
| curve_rv             |                  7 |                  0 |                  0 |                  0 |              0 |               8 |               2 |
| event_macro          |                 20 |                  0 |                  0 |                  0 |              0 |               2 |               1 |
| microstructure       |                 18 |                  0 |                  1 |                  0 |              0 |               9 |               1 |
| ml_method            |                  0 |                  0 |                  0 |                  0 |              0 |               0 |              22 |
| order_flow           |                  5 |                  0 |                  0 |                  0 |              0 |               0 |               1 |
| other                |                  0 |                  0 |                  0 |                  0 |              0 |               0 |               8 |
| positioning_flows    |                 18 |                  0 |                  0 |                  0 |              0 |              10 |               0 |
| regime_filter        |                  2 |                  0 |                  0 |                  0 |              0 |              29 |               0 |
| risk_execution       |                 10 |                  0 |                  0 |                  0 |              0 |              13 |               4 |
| sentiment_text       |                  9 |                  0 |                  0 |                  0 |              0 |               2 |               0 |
| stir_policy          |                  1 |                  0 |                  0 |                  3 |              1 |               0 |               0 |
| swaps_spreads        |                  0 |                  0 |                  0 |                  1 |              2 |               0 |               0 |
| technical_indicator  |                 18 |                  0 |                  0 |                  0 |              0 |               2 |               4 |
| vol_options          |                 14 |                  0 |                  0 |                  0 |              0 |               8 |               0 |
