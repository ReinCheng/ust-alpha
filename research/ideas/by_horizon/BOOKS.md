# Verified ideas by holding period

Each book is researched on its own. Rules: `src/ustalpha/ideas/horizon.py` (holding period of the trade, from the agent's `horizon_min` / `horizon_class`).

| book | what | ideas | testable now |
|---|---|---|---|
| [A_intraday_5_60m](A_intraday_5_60m.md) | Intraday 5-60 min (core 5-30 min book) | 252 | 48 |
| [B_intraday_hours](B_intraday_hours.md) | Intraday, 1 hour to end of session | 7 | 6 |
| [C_overnight_1_2d](C_overnight_1_2d.md) | Overnight to 2 days | 49 | 7 |
| [D_multiday_3_10d](D_multiday_3_10d.md) | Multi-day, 3-10 days | 73 | 7 |
| [E_weeks_plus](E_weeks_plus.md) | Weeks or longer | 18 | 0 |
| [F_conditioner](F_conditioner.md) | Conditioners and regime filters (gate or size other trades) | 162 | 24 |
| [G_method_tool](G_method_tool.md) | Methods, tools and data (not a trade by themselves) | 48 | 5 |

## Category x book

| category             |   A_intraday_5_60m |   B_intraday_hours |   C_overnight_1_2d |   D_multiday_3_10d |   E_weeks_plus |   F_conditioner |   G_method_tool |
|:---------------------|-------------------:|-------------------:|-------------------:|-------------------:|---------------:|----------------:|----------------:|
| alternative_data     |                 11 |                  0 |                  1 |                  1 |              0 |               8 |               1 |
| auction_supply       |                 33 |                  3 |                  4 |                  3 |              1 |               4 |               0 |
| basis_repo           |                 19 |                  0 |                 13 |                 24 |              4 |              23 |               4 |
| calendar_seasonality |                 13 |                  0 |                  3 |                  1 |              0 |               7 |               0 |
| cash_rv              |                  8 |                  1 |                  7 |                 12 |              4 |               5 |               0 |
| cross_asset          |                 17 |                  1 |                  0 |                  0 |              1 |               2 |               0 |
| curve_rv             |                 10 |                  0 |                  2 |                  5 |              0 |              10 |               2 |
| event_macro          |                 25 |                  0 |                  0 |                  0 |              0 |               2 |               1 |
| microstructure       |                 20 |                  0 |                  1 |                  0 |              0 |               9 |               1 |
| ml_method            |                  0 |                  0 |                  0 |                  0 |              0 |               0 |              22 |
| order_flow           |                  5 |                  0 |                  0 |                  0 |              0 |               0 |               1 |
| other                |                  0 |                  0 |                  0 |                  0 |              0 |               0 |               8 |
| positioning_flows    |                 18 |                  0 |                  4 |                  5 |              2 |              13 |               0 |
| regime_filter        |                  2 |                  0 |                  0 |                  1 |              0 |              41 |               0 |
| risk_execution       |                 11 |                  0 |                  0 |                  1 |              0 |              18 |               4 |
| sentiment_text       |                  9 |                  0 |                  1 |                  0 |              0 |               2 |               0 |
| stir_policy          |                 11 |                  1 |                 11 |                  8 |              2 |               2 |               0 |
| swaps_spreads        |                  5 |                  0 |                  1 |                 11 |              4 |               3 |               0 |
| technical_indicator  |                 19 |                  0 |                  0 |                  0 |              0 |               2 |               4 |
| vol_options          |                 16 |                  1 |                  1 |                  1 |              0 |              11 |               0 |
