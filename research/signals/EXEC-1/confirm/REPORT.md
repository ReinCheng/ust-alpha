**Confirm window 2026-08-01..2026-11-30, run once by Claude.** Headline (P2 against P0, 5-minute grid, USD 3k DV01): saving 0.0261 bp (t 36.92) on the estimate window and 0.0300 bp (t 31.37) on the confirm window: the saving counts (t >= 2 in both). The text below is the frozen estimate report template applied to the confirm window.

# EXEC-1 · ZN execution on the confirm window

2026-08-01 through 2026-11-30. Costs and savings are yield bp per order.

- **5-minute grid, USD 3k DV01.** P2 saved 0.0300 bp per order against P0 (day-clustered t = 31.37). It met the confirm leg of the t ≥ 2 gate.
- **INTRA-1 clocks, USD 3k DV01.** P2 saved 0.0302 bp per order against P0 (day-clustered t = 27.94). It met the confirm leg of the t ≥ 2 gate.

The registered headline is the full-size P2 comparison in the confirm window. Confirmation is pending and requires t ≥ 2 in both windows.

## Coverage and sizing

- The replay covered 82 of 86 New York weekdays. Full closures fell on . Rolls fell on 2026-08-28, 2026-11-26. Half days fell on 2026-09-07, 2026-11-27.
- 6,768 of 6,888 clocks remained after 120 event exclusions, 0 missing sizing quotes and 0 missing entry or deadline quotes. 5,784 retained clocks fall on the INTRA-1 grid.
- The calendars supply 17 BLS, 12 10:00, 29 13:00 auction and 2 scheduled FOMC clocks. 3 auction rows close at 11:30 ET. 0 10:00 rows carry the January flag.
- The median DV01 proxy was USD 66.97 per bp per contract (range 65.60 to 68.63). Full order sizes were 44 contracts on 29 days, 45 contracts on 44 days, 46 contracts on 9 days.
- Trailing volatility cutoffs were 0.8554 and 1.1603 bp. 14 retained clocks had unavailable volatility.
- In 2,058,919 regular-session and warm-up quotes, the audit found 1 locks, 0 crosses and 0 invalid prices or sizes. In 6,157,103 trades, 92,523 have an unspecified side and 927 repeat all selected trade fields. 0 passive pieces across policies and sizes were more than two spreads outside the fill-time BBO.

## Cost per order and paired savings

Positive cost is paid. Positive savings favor the alternative. Both means use day-clustered standard errors. Median standard errors use the day bootstrap.

| Clocks | Size | Policy | Orders | Days | Mean | Mean SE | Median | Median SE | Saving | Saving SE | Saving t |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5-minute grid | 10 contracts | P0 | 13,536 | 82 | 0.1166 | 0.0002 | 0.1167 | 0.0002 | — | — | — |
| 5-minute grid | 10 contracts | P1-5s | 13,536 | 82 | 0.1125 | 0.0004 | 0.1167 | 0.0003 | 0.0041 | 0.0004 | 9.97 |
| 5-minute grid | 10 contracts | P1-15s | 13,536 | 82 | 0.1079 | 0.0006 | 0.1164 | 0.0003 | 0.0088 | 0.0006 | 13.86 |
| 5-minute grid | 10 contracts | P1-30s | 13,536 | 82 | 0.1027 | 0.0009 | 0.1160 | 0.0004 | 0.0140 | 0.0009 | 15.95 |
| 5-minute grid | 10 contracts | P1-60s | 13,536 | 82 | 0.0956 | 0.0011 | 0.1152 | 0.0004 | 0.0210 | 0.0011 | 19.36 |
| 5-minute grid | 10 contracts | P2 | 13,536 | 82 | 0.0861 | 0.0010 | 0.1159 | 0.0004 | 0.0306 | 0.0010 | 31.17 |
| 5-minute grid | USD 3k DV01 | P0 | 13,536 | 82 | 0.1171 | 0.0002 | 0.1167 | 0.0002 | — | — | — |
| 5-minute grid | USD 3k DV01 | P1-5s | 13,536 | 82 | 0.1130 | 0.0004 | 0.1167 | 0.0003 | 0.0041 | 0.0004 | 9.93 |
| 5-minute grid | USD 3k DV01 | P1-15s | 13,536 | 82 | 0.1085 | 0.0006 | 0.1164 | 0.0003 | 0.0087 | 0.0006 | 13.91 |
| 5-minute grid | USD 3k DV01 | P1-30s | 13,536 | 82 | 0.1033 | 0.0008 | 0.1160 | 0.0004 | 0.0138 | 0.0009 | 15.96 |
| 5-minute grid | USD 3k DV01 | P1-60s | 13,536 | 82 | 0.0963 | 0.0011 | 0.1152 | 0.0004 | 0.0208 | 0.0011 | 19.18 |
| 5-minute grid | USD 3k DV01 | P2 | 13,536 | 82 | 0.0871 | 0.0009 | 0.1159 | 0.0004 | 0.0300 | 0.0010 | 31.37 |
| INTRA-1 clocks | 10 contracts | P0 | 11,568 | 82 | 0.1166 | 0.0002 | 0.1167 | 0.0002 | — | — | — |
| INTRA-1 clocks | 10 contracts | P1-5s | 11,568 | 82 | 0.1126 | 0.0004 | 0.1167 | 0.0003 | 0.0040 | 0.0004 | 9.52 |
| INTRA-1 clocks | 10 contracts | P1-15s | 11,568 | 82 | 0.1078 | 0.0006 | 0.1164 | 0.0003 | 0.0088 | 0.0007 | 13.52 |
| INTRA-1 clocks | 10 contracts | P1-30s | 11,568 | 82 | 0.1027 | 0.0009 | 0.1160 | 0.0004 | 0.0139 | 0.0009 | 15.18 |
| INTRA-1 clocks | 10 contracts | P1-60s | 11,568 | 82 | 0.0955 | 0.0011 | 0.1152 | 0.0004 | 0.0212 | 0.0011 | 18.51 |
| INTRA-1 clocks | 10 contracts | P2 | 11,568 | 82 | 0.0860 | 0.0011 | 0.1159 | 0.0004 | 0.0306 | 0.0011 | 28.24 |
| INTRA-1 clocks | USD 3k DV01 | P0 | 11,568 | 82 | 0.1171 | 0.0002 | 0.1167 | 0.0002 | — | — | — |
| INTRA-1 clocks | USD 3k DV01 | P1-5s | 11,568 | 82 | 0.1131 | 0.0004 | 0.1167 | 0.0003 | 0.0040 | 0.0004 | 9.66 |
| INTRA-1 clocks | USD 3k DV01 | P1-15s | 11,568 | 82 | 0.1084 | 0.0006 | 0.1164 | 0.0003 | 0.0088 | 0.0007 | 13.43 |
| INTRA-1 clocks | USD 3k DV01 | P1-30s | 11,568 | 82 | 0.1032 | 0.0009 | 0.1160 | 0.0004 | 0.0139 | 0.0009 | 15.00 |
| INTRA-1 clocks | USD 3k DV01 | P1-60s | 11,568 | 82 | 0.0961 | 0.0011 | 0.1152 | 0.0004 | 0.0211 | 0.0012 | 18.16 |
| INTRA-1 clocks | USD 3k DV01 | P2 | 11,568 | 82 | 0.0870 | 0.0010 | 0.1159 | 0.0004 | 0.0302 | 0.0011 | 27.94 |

## Passive fill rates and timing

Percentages use all orders or contracts in each group. Every replayed order completes under the fixed crossing assumption. Times show mean / median seconds from decision. The first passive fill column uses orders with a passive fill.

| Clocks | Size | Policy | Posted % | Any passive % | All passive % | Contracts passive % | First fill s | Completion s | First passive s |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 5-minute grid | 10 contracts | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| 5-minute grid | 10 contracts | P1-5s | 100.0% | 6.6% | 6.5% | 6.6% | 4.80 / 5.00 | 4.80 / 5.00 | 1.91 / 1.55 |
| 5-minute grid | 10 contracts | P1-15s | 100.0% | 14.0% | 13.9% | 13.9% | 13.75 / 15.00 | 13.77 / 15.00 | 6.05 / 5.44 |
| 5-minute grid | 10 contracts | P1-30s | 100.0% | 22.6% | 22.5% | 22.5% | 25.93 / 30.00 | 25.96 / 30.00 | 11.95 / 11.02 |
| 5-minute grid | 10 contracts | P1-60s | 100.0% | 33.4% | 33.3% | 33.4% | 47.34 / 60.00 | 47.39 / 60.00 | 22.14 / 18.55 |
| 5-minute grid | 10 contracts | P2 | 76.8% | 20.9% | 20.8% | 20.9% | 19.21 / 30.00 | 19.24 / 30.00 | 11.66 / 10.52 |
| 5-minute grid | USD 3k DV01 | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| 5-minute grid | USD 3k DV01 | P1-5s | 100.0% | 6.6% | 6.1% | 6.4% | 4.80 / 5.00 | 4.82 / 5.00 | 1.91 / 1.55 |
| 5-minute grid | USD 3k DV01 | P1-15s | 100.0% | 14.0% | 13.6% | 13.8% | 13.75 / 15.00 | 13.81 / 15.00 | 6.05 / 5.44 |
| 5-minute grid | USD 3k DV01 | P1-30s | 100.0% | 22.6% | 22.2% | 22.4% | 25.93 / 30.00 | 26.05 / 30.00 | 11.95 / 11.02 |
| 5-minute grid | USD 3k DV01 | P1-60s | 100.0% | 33.4% | 33.1% | 33.3% | 47.34 / 60.00 | 47.56 / 60.00 | 22.14 / 18.55 |
| 5-minute grid | USD 3k DV01 | P2 | 76.8% | 20.9% | 20.5% | 20.7% | 19.21 / 30.00 | 19.33 / 30.00 | 11.66 / 10.52 |
| INTRA-1 clocks | 10 contracts | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| INTRA-1 clocks | 10 contracts | P1-5s | 100.0% | 6.5% | 6.3% | 6.4% | 4.80 / 5.00 | 4.81 / 5.00 | 1.92 / 1.55 |
| INTRA-1 clocks | 10 contracts | P1-15s | 100.0% | 13.9% | 13.7% | 13.8% | 13.77 / 15.00 | 13.79 / 15.00 | 6.13 / 5.53 |
| INTRA-1 clocks | 10 contracts | P1-30s | 100.0% | 22.6% | 22.6% | 22.6% | 25.94 / 30.00 | 25.97 / 30.00 | 12.07 / 11.42 |
| INTRA-1 clocks | 10 contracts | P1-60s | 100.0% | 33.6% | 33.5% | 33.6% | 47.31 / 60.00 | 47.35 / 60.00 | 22.24 / 18.68 |
| INTRA-1 clocks | 10 contracts | P2 | 76.8% | 21.0% | 20.9% | 21.0% | 19.20 / 30.00 | 19.23 / 30.00 | 11.77 / 10.88 |
| INTRA-1 clocks | USD 3k DV01 | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| INTRA-1 clocks | USD 3k DV01 | P1-5s | 100.0% | 6.5% | 6.0% | 6.2% | 4.80 / 5.00 | 4.83 / 5.00 | 1.92 / 1.55 |
| INTRA-1 clocks | USD 3k DV01 | P1-15s | 100.0% | 13.9% | 13.5% | 13.7% | 13.77 / 15.00 | 13.84 / 15.00 | 6.13 / 5.53 |
| INTRA-1 clocks | USD 3k DV01 | P1-30s | 100.0% | 22.6% | 22.3% | 22.5% | 25.94 / 30.00 | 26.06 / 30.00 | 12.07 / 11.42 |
| INTRA-1 clocks | USD 3k DV01 | P1-60s | 100.0% | 33.6% | 33.3% | 33.5% | 47.31 / 60.00 | 47.51 / 60.00 | 22.24 / 18.68 |
| INTRA-1 clocks | USD 3k DV01 | P2 | 76.8% | 21.0% | 20.6% | 20.8% | 19.20 / 30.00 | 19.32 / 30.00 | 11.77 / 10.88 |

## Passive fill markouts

Cells show signed fill markout / adverse selection in yield bp, followed by observed contracts. Both means are contract-weighted. Positive markout favors the position. Positive adverse selection is unfavorable. P0 crosses at entry. JSON includes standard errors and omitted piece counts by horizon and reason.

| Clocks | Size | Policy | +10 s | +60 s | +300 s |
|---|---|---|---:|---:|---:|
| 5-minute grid | 10 contracts | P1-5s | -0.0452 / 0.1013 (8,875) | -0.0622 / 0.1183 (8,875) | -0.0519 / 0.1086 (8,575) |
| 5-minute grid | 10 contracts | P1-15s | -0.0502 / 0.0664 (18,864) | -0.0554 / 0.0717 (18,864) | -0.0547 / 0.0718 (18,294) |
| 5-minute grid | 10 contracts | P1-30s | -0.0519 / 0.0514 (30,517) | -0.0546 / 0.0542 (30,517) | -0.0590 / 0.0590 (29,687) |
| 5-minute grid | 10 contracts | P1-60s | -0.0540 / 0.0471 (45,198) | -0.0498 / 0.0429 (45,198) | -0.0520 / 0.0454 (44,178) |
| 5-minute grid | 10 contracts | P2 | -0.0514 / 0.0522 (28,277) | -0.0542 / 0.0550 (28,277) | -0.0607 / 0.0620 (27,527) |
| 5-minute grid | USD 3k DV01 | P1-5s | -0.0471 / 0.0995 (38,574) | -0.0642 / 0.1166 (38,574) | -0.0553 / 0.1081 (37,226) |
| 5-minute grid | USD 3k DV01 | P1-15s | -0.0520 / 0.0652 (83,482) | -0.0572 / 0.0704 (83,482) | -0.0556 / 0.0696 (80,924) |
| 5-minute grid | USD 3k DV01 | P1-30s | -0.0534 / 0.0509 (135,724) | -0.0558 / 0.0533 (135,724) | -0.0594 / 0.0574 (131,998) |
| 5-minute grid | USD 3k DV01 | P1-60s | -0.0552 / 0.0467 (201,844) | -0.0508 / 0.0423 (201,844) | -0.0528 / 0.0446 (197,269) |
| 5-minute grid | USD 3k DV01 | P2 | -0.0529 / 0.0517 (125,644) | -0.0554 / 0.0541 (125,644) | -0.0612 / 0.0603 (122,279) |
| INTRA-1 clocks | 10 contracts | P1-5s | -0.0463 / 0.1031 (7,426) | -0.0657 / 0.1225 (7,426) | -0.0485 / 0.1055 (7,366) |
| INTRA-1 clocks | 10 contracts | P1-15s | -0.0502 / 0.0661 (15,952) | -0.0555 / 0.0713 (15,952) | -0.0525 / 0.0684 (15,832) |
| INTRA-1 clocks | 10 contracts | P1-30s | -0.0518 / 0.0505 (26,145) | -0.0552 / 0.0539 (26,145) | -0.0578 / 0.0563 (25,945) |
| INTRA-1 clocks | 10 contracts | P1-60s | -0.0536 / 0.0453 (38,839) | -0.0495 / 0.0411 (38,839) | -0.0506 / 0.0422 (38,589) |
| INTRA-1 clocks | 10 contracts | P2 | -0.0518 / 0.0517 (24,245) | -0.0548 / 0.0547 (24,245) | -0.0590 / 0.0587 (24,075) |
| INTRA-1 clocks | USD 3k DV01 | P1-5s | -0.0478 / 0.1008 (32,198) | -0.0671 / 0.1201 (32,198) | -0.0507 / 0.1038 (31,927) |
| INTRA-1 clocks | USD 3k DV01 | P1-15s | -0.0517 / 0.0644 (70,685) | -0.0567 / 0.0694 (70,685) | -0.0541 / 0.0669 (70,145) |
| INTRA-1 clocks | USD 3k DV01 | P1-30s | -0.0531 / 0.0497 (116,392) | -0.0559 / 0.0525 (116,392) | -0.0584 / 0.0549 (115,491) |
| INTRA-1 clocks | USD 3k DV01 | P1-60s | -0.0546 / 0.0447 (173,518) | -0.0503 / 0.0403 (173,518) | -0.0514 / 0.0415 (172,394) |
| INTRA-1 clocks | USD 3k DV01 | P2 | -0.0532 / 0.0509 (107,837) | -0.0555 / 0.0533 (107,837) | -0.0597 / 0.0573 (107,072) |

## Cost by hour and volatility

Cells show mean (SE) / median (SE), in yield bp. The full hour-by-volatility table, paired savings and fill statistics for each cell are in [results.json](results.json).

### New York hour

| Clocks | Size | New York hour | P0 | P1-5s | P1-15s | P1-30s | P1-60s | P2 |
|---|---|---|---|---|---|---|---|---|
| 5-minute grid | 10 contracts | 08:00 | 0.1172 (0.0003) / 0.1167 (0.0002) | 0.1124 (0.0017) / 0.1166 (0.0003) | 0.1070 (0.0020) / 0.1163 (0.0003) | 0.1023 (0.0024) / 0.1161 (0.0004) | 0.0934 (0.0035) / 0.1144 (0.0005) | 0.0858 (0.0024) / 0.1160 (0.0004) |
| 5-minute grid | 10 contracts | 09:00 | 0.1167 (0.0002) / 0.1167 (0.0002) | 0.1118 (0.0010) / 0.1166 (0.0003) | 0.1058 (0.0015) / 0.1163 (0.0004) | 0.0993 (0.0022) / 0.1154 (0.0004) | 0.0909 (0.0033) / 0.1143 (0.0002) | 0.0814 (0.0023) / 0.1154 (0.0004) |
| 5-minute grid | 10 contracts | 10:00 | 0.1166 (0.0002) / 0.1168 (0.0002) | 0.1111 (0.0008) / 0.1166 (0.0003) | 0.1050 (0.0014) / 0.1164 (0.0004) | 0.0985 (0.0021) / 0.1155 (0.0004) | 0.0880 (0.0031) / 0.1142 (0.0002) | 0.0830 (0.0022) / 0.1155 (0.0004) |
| 5-minute grid | 10 contracts | 11:00 | 0.1166 (0.0002) / 0.1168 (0.0002) | 0.1106 (0.0008) / 0.1167 (0.0003) | 0.1061 (0.0012) / 0.1164 (0.0004) | 0.0987 (0.0018) / 0.1158 (0.0004) | 0.0924 (0.0023) / 0.1145 (0.0004) | 0.0806 (0.0023) / 0.1157 (0.0004) |
| 5-minute grid | 10 contracts | 12:00 | 0.1165 (0.0002) / 0.1167 (0.0002) | 0.1133 (0.0007) / 0.1167 (0.0003) | 0.1086 (0.0011) / 0.1167 (0.0003) | 0.1055 (0.0017) / 0.1163 (0.0004) | 0.1005 (0.0023) / 0.1155 (0.0005) | 0.0883 (0.0024) / 0.1160 (0.0004) |
| 5-minute grid | 10 contracts | 13:00 | 0.1165 (0.0002) / 0.1167 (0.0002) | 0.1146 (0.0006) / 0.1166 (0.0003) | 0.1114 (0.0011) / 0.1165 (0.0003) | 0.1070 (0.0014) / 0.1164 (0.0004) | 0.1002 (0.0020) / 0.1157 (0.0004) | 0.0921 (0.0020) / 0.1161 (0.0004) |
| 5-minute grid | 10 contracts | 14:00 | 0.1165 (0.0002) / 0.1168 (0.0002) | 0.1140 (0.0008) / 0.1167 (0.0003) | 0.1113 (0.0011) / 0.1165 (0.0003) | 0.1074 (0.0014) / 0.1163 (0.0003) | 0.1039 (0.0020) / 0.1158 (0.0004) | 0.0916 (0.0019) / 0.1161 (0.0003) |
| 5-minute grid | USD 3k DV01 | 08:00 | 0.1182 (0.0004) / 0.1167 (0.0002) | 0.1136 (0.0016) / 0.1166 (0.0003) | 0.1079 (0.0020) / 0.1163 (0.0003) | 0.1039 (0.0024) / 0.1162 (0.0004) | 0.0944 (0.0035) / 0.1144 (0.0005) | 0.0879 (0.0024) / 0.1161 (0.0004) |
| 5-minute grid | USD 3k DV01 | 09:00 | 0.1174 (0.0003) / 0.1167 (0.0002) | 0.1120 (0.0009) / 0.1166 (0.0003) | 0.1062 (0.0015) / 0.1163 (0.0004) | 0.0999 (0.0022) / 0.1154 (0.0004) | 0.0919 (0.0032) / 0.1143 (0.0002) | 0.0826 (0.0023) / 0.1155 (0.0004) |
| 5-minute grid | USD 3k DV01 | 10:00 | 0.1171 (0.0003) / 0.1168 (0.0002) | 0.1116 (0.0008) / 0.1166 (0.0003) | 0.1052 (0.0014) / 0.1164 (0.0004) | 0.0988 (0.0021) / 0.1155 (0.0004) | 0.0883 (0.0031) / 0.1142 (0.0002) | 0.0838 (0.0021) / 0.1155 (0.0004) |
| 5-minute grid | USD 3k DV01 | 11:00 | 0.1169 (0.0003) / 0.1168 (0.0002) | 0.1113 (0.0008) / 0.1167 (0.0003) | 0.1071 (0.0012) / 0.1164 (0.0004) | 0.0994 (0.0017) / 0.1158 (0.0004) | 0.0932 (0.0023) / 0.1145 (0.0004) | 0.0816 (0.0023) / 0.1157 (0.0004) |
| 5-minute grid | USD 3k DV01 | 12:00 | 0.1165 (0.0002) / 0.1167 (0.0002) | 0.1134 (0.0007) / 0.1167 (0.0003) | 0.1094 (0.0011) / 0.1167 (0.0003) | 0.1059 (0.0017) / 0.1163 (0.0004) | 0.1009 (0.0023) / 0.1155 (0.0005) | 0.0888 (0.0023) / 0.1160 (0.0004) |
| 5-minute grid | USD 3k DV01 | 13:00 | 0.1169 (0.0002) / 0.1167 (0.0002) | 0.1148 (0.0005) / 0.1166 (0.0003) | 0.1116 (0.0011) / 0.1165 (0.0003) | 0.1073 (0.0013) / 0.1164 (0.0004) | 0.1006 (0.0020) / 0.1158 (0.0004) | 0.0928 (0.0020) / 0.1162 (0.0004) |
| 5-minute grid | USD 3k DV01 | 14:00 | 0.1169 (0.0003) / 0.1168 (0.0002) | 0.1142 (0.0008) / 0.1167 (0.0003) | 0.1119 (0.0010) / 0.1165 (0.0003) | 0.1082 (0.0014) / 0.1163 (0.0003) | 0.1046 (0.0021) / 0.1158 (0.0004) | 0.0925 (0.0019) / 0.1161 (0.0003) |
| INTRA-1 clocks | 10 contracts | 08:00 | 0.1175 (0.0006) / 0.1167 (0.0002) | 0.1140 (0.0029) / 0.1168 (0.0003) | 0.1085 (0.0033) / 0.1163 (0.0003) | 0.1054 (0.0036) / 0.1162 (0.0005) | 0.0964 (0.0054) / 0.1143 (0.0029) | 0.0869 (0.0039) / 0.1160 (0.0004) |
| INTRA-1 clocks | 10 contracts | 09:00 | 0.1167 (0.0002) / 0.1167 (0.0002) | 0.1118 (0.0010) / 0.1166 (0.0003) | 0.1058 (0.0015) / 0.1163 (0.0004) | 0.0993 (0.0022) / 0.1154 (0.0004) | 0.0909 (0.0033) / 0.1143 (0.0002) | 0.0814 (0.0023) / 0.1154 (0.0004) |
| INTRA-1 clocks | 10 contracts | 10:00 | 0.1166 (0.0002) / 0.1168 (0.0002) | 0.1111 (0.0008) / 0.1166 (0.0003) | 0.1050 (0.0014) / 0.1164 (0.0004) | 0.0985 (0.0021) / 0.1155 (0.0004) | 0.0880 (0.0031) / 0.1142 (0.0002) | 0.0830 (0.0022) / 0.1155 (0.0004) |
| INTRA-1 clocks | 10 contracts | 11:00 | 0.1166 (0.0002) / 0.1168 (0.0002) | 0.1106 (0.0008) / 0.1167 (0.0003) | 0.1061 (0.0012) / 0.1164 (0.0004) | 0.0987 (0.0018) / 0.1158 (0.0004) | 0.0924 (0.0023) / 0.1145 (0.0004) | 0.0806 (0.0023) / 0.1157 (0.0004) |
| INTRA-1 clocks | 10 contracts | 12:00 | 0.1165 (0.0002) / 0.1167 (0.0002) | 0.1133 (0.0007) / 0.1167 (0.0003) | 0.1086 (0.0011) / 0.1167 (0.0003) | 0.1055 (0.0017) / 0.1163 (0.0004) | 0.1005 (0.0023) / 0.1155 (0.0005) | 0.0883 (0.0024) / 0.1160 (0.0004) |
| INTRA-1 clocks | 10 contracts | 13:00 | 0.1165 (0.0002) / 0.1167 (0.0002) | 0.1146 (0.0006) / 0.1166 (0.0003) | 0.1114 (0.0011) / 0.1165 (0.0003) | 0.1070 (0.0014) / 0.1164 (0.0004) | 0.1002 (0.0020) / 0.1157 (0.0004) | 0.0921 (0.0020) / 0.1161 (0.0004) |
| INTRA-1 clocks | 10 contracts | 14:00 | 0.1166 (0.0003) / 0.1167 (0.0002) | 0.1154 (0.0011) / 0.1166 (0.0002) | 0.1116 (0.0015) / 0.1165 (0.0003) | 0.1095 (0.0021) / 0.1163 (0.0003) | 0.1055 (0.0029) / 0.1160 (0.0003) | 0.0952 (0.0025) / 0.1161 (0.0003) |
| INTRA-1 clocks | USD 3k DV01 | 08:00 | 0.1190 (0.0008) / 0.1168 (0.0002) | 0.1155 (0.0029) / 0.1168 (0.0003) | 0.1096 (0.0034) / 0.1163 (0.0003) | 0.1072 (0.0038) / 0.1162 (0.0005) | 0.0973 (0.0054) / 0.1143 (0.0018) | 0.0894 (0.0040) / 0.1161 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | 09:00 | 0.1174 (0.0003) / 0.1167 (0.0002) | 0.1120 (0.0009) / 0.1166 (0.0003) | 0.1062 (0.0015) / 0.1163 (0.0004) | 0.0999 (0.0022) / 0.1154 (0.0004) | 0.0919 (0.0032) / 0.1143 (0.0002) | 0.0826 (0.0023) / 0.1155 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | 10:00 | 0.1171 (0.0003) / 0.1168 (0.0002) | 0.1116 (0.0008) / 0.1166 (0.0003) | 0.1052 (0.0014) / 0.1164 (0.0004) | 0.0988 (0.0021) / 0.1155 (0.0004) | 0.0883 (0.0031) / 0.1142 (0.0002) | 0.0838 (0.0021) / 0.1155 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | 11:00 | 0.1169 (0.0003) / 0.1168 (0.0002) | 0.1113 (0.0008) / 0.1167 (0.0003) | 0.1071 (0.0012) / 0.1164 (0.0004) | 0.0994 (0.0017) / 0.1158 (0.0004) | 0.0932 (0.0023) / 0.1145 (0.0004) | 0.0816 (0.0023) / 0.1157 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | 12:00 | 0.1165 (0.0002) / 0.1167 (0.0002) | 0.1134 (0.0007) / 0.1167 (0.0003) | 0.1094 (0.0011) / 0.1167 (0.0003) | 0.1059 (0.0017) / 0.1163 (0.0004) | 0.1009 (0.0023) / 0.1155 (0.0005) | 0.0888 (0.0023) / 0.1160 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | 13:00 | 0.1169 (0.0002) / 0.1167 (0.0002) | 0.1148 (0.0005) / 0.1166 (0.0003) | 0.1116 (0.0011) / 0.1165 (0.0003) | 0.1073 (0.0013) / 0.1164 (0.0004) | 0.1006 (0.0020) / 0.1158 (0.0004) | 0.0928 (0.0020) / 0.1162 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | 14:00 | 0.1171 (0.0004) / 0.1167 (0.0002) | 0.1156 (0.0011) / 0.1166 (0.0002) | 0.1120 (0.0016) / 0.1165 (0.0003) | 0.1098 (0.0021) / 0.1163 (0.0003) | 0.1059 (0.0029) / 0.1160 (0.0003) | 0.0958 (0.0024) / 0.1161 (0.0003) |

### Trailing volatility tercile

| Clocks | Size | Trailing volatility tercile | P0 | P1-5s | P1-15s | P1-30s | P1-60s | P2 |
|---|---|---|---|---|---|---|---|---|
| 5-minute grid | 10 contracts | low | 0.1158 (0.0002) / 0.1153 (0.0005) | 0.1136 (0.0004) / 0.1152 (0.0005) | 0.1109 (0.0007) / 0.1152 (0.0005) | 0.1068 (0.0009) / 0.1149 (0.0005) | 0.1006 (0.0011) / 0.1144 (0.0004) | 0.0926 (0.0013) / 0.1144 (0.0004) |
| 5-minute grid | 10 contracts | mid | 0.1168 (0.0002) / 0.1168 (0.0002) | 0.1128 (0.0008) / 0.1168 (0.0002) | 0.1069 (0.0009) / 0.1167 (0.0002) | 0.1011 (0.0012) / 0.1164 (0.0003) | 0.0932 (0.0018) / 0.1156 (0.0004) | 0.0851 (0.0016) / 0.1163 (0.0004) |
| 5-minute grid | 10 contracts | high | 0.1174 (0.0002) / 0.1171 (0.0002) | 0.1112 (0.0007) / 0.1170 (0.0002) | 0.1059 (0.0012) / 0.1169 (0.0002) | 0.1002 (0.0016) / 0.1166 (0.0002) | 0.0933 (0.0022) / 0.1156 (0.0004) | 0.0806 (0.0017) / 0.1166 (0.0002) |
| 5-minute grid | 10 contracts | unclassified | 0.1163 (0.0005) / 0.1164 (0.0007) | 0.1080 (0.0083) / 0.1150 (0.0053) | 0.0995 (0.0113) / 0.1163 (0.0074) | 0.0832 (0.0146) / 0.1155 (0.0136) | 0.0581 (0.0203) / 0.1142 (0.0741) | 0.0662 (0.0199) / 0.1155 (0.0074) |
| 5-minute grid | USD 3k DV01 | low | 0.1160 (0.0002) / 0.1153 (0.0005) | 0.1139 (0.0004) / 0.1152 (0.0005) | 0.1114 (0.0007) / 0.1152 (0.0005) | 0.1072 (0.0009) / 0.1151 (0.0005) | 0.1010 (0.0011) / 0.1144 (0.0004) | 0.0931 (0.0013) / 0.1144 (0.0005) |
| 5-minute grid | USD 3k DV01 | mid | 0.1174 (0.0002) / 0.1168 (0.0001) | 0.1134 (0.0008) / 0.1168 (0.0002) | 0.1075 (0.0009) / 0.1167 (0.0002) | 0.1017 (0.0012) / 0.1165 (0.0003) | 0.0940 (0.0018) / 0.1156 (0.0004) | 0.0864 (0.0015) / 0.1163 (0.0004) |
| 5-minute grid | USD 3k DV01 | high | 0.1180 (0.0002) / 0.1171 (0.0002) | 0.1117 (0.0007) / 0.1170 (0.0002) | 0.1066 (0.0011) / 0.1169 (0.0002) | 0.1011 (0.0015) / 0.1167 (0.0002) | 0.0940 (0.0022) / 0.1156 (0.0004) | 0.0820 (0.0016) / 0.1166 (0.0002) |
| 5-minute grid | USD 3k DV01 | unclassified | 0.1163 (0.0005) / 0.1164 (0.0007) | 0.1080 (0.0083) / 0.1150 (0.0053) | 0.0995 (0.0113) / 0.1163 (0.0074) | 0.0832 (0.0146) / 0.1155 (0.0136) | 0.0581 (0.0203) / 0.1142 (0.0741) | 0.0662 (0.0199) / 0.1155 (0.0074) |
| INTRA-1 clocks | 10 contracts | low | 0.1158 (0.0002) / 0.1152 (0.0005) | 0.1135 (0.0005) / 0.1152 (0.0005) | 0.1108 (0.0007) / 0.1151 (0.0005) | 0.1073 (0.0009) / 0.1145 (0.0005) | 0.1010 (0.0013) / 0.1144 (0.0004) | 0.0935 (0.0014) / 0.1144 (0.0004) |
| INTRA-1 clocks | 10 contracts | mid | 0.1167 (0.0002) / 0.1168 (0.0002) | 0.1131 (0.0009) / 0.1168 (0.0002) | 0.1071 (0.0010) / 0.1167 (0.0003) | 0.1012 (0.0012) / 0.1164 (0.0004) | 0.0922 (0.0019) / 0.1155 (0.0004) | 0.0850 (0.0016) / 0.1161 (0.0004) |
| INTRA-1 clocks | 10 contracts | high | 0.1173 (0.0002) / 0.1171 (0.0003) | 0.1114 (0.0007) / 0.1170 (0.0002) | 0.1058 (0.0011) / 0.1169 (0.0002) | 0.1000 (0.0017) / 0.1167 (0.0002) | 0.0936 (0.0023) / 0.1155 (0.0005) | 0.0804 (0.0019) / 0.1166 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | low | 0.1160 (0.0003) / 0.1152 (0.0005) | 0.1138 (0.0005) / 0.1152 (0.0005) | 0.1112 (0.0007) / 0.1151 (0.0005) | 0.1076 (0.0009) / 0.1145 (0.0005) | 0.1015 (0.0013) / 0.1144 (0.0004) | 0.0939 (0.0014) / 0.1144 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | mid | 0.1174 (0.0002) / 0.1168 (0.0002) | 0.1137 (0.0008) / 0.1168 (0.0002) | 0.1077 (0.0010) / 0.1167 (0.0003) | 0.1019 (0.0012) / 0.1164 (0.0004) | 0.0930 (0.0019) / 0.1155 (0.0004) | 0.0863 (0.0016) / 0.1162 (0.0004) |
| INTRA-1 clocks | USD 3k DV01 | high | 0.1179 (0.0002) / 0.1171 (0.0003) | 0.1118 (0.0006) / 0.1170 (0.0002) | 0.1065 (0.0011) / 0.1169 (0.0002) | 0.1007 (0.0017) / 0.1167 (0.0002) | 0.0942 (0.0023) / 0.1155 (0.0005) | 0.0815 (0.0018) / 0.1166 (0.0002) |

## Judgment calls

| Choice | Implementation |
|---|---|
| Sessions and roll days | Use prior-session volume fronts from the supplied roll table, matching ID and symbol on each New York session date. Exclude flagged rolls and front changes. Christmas and New Year's Day have no daytime front session. A half day has no front trade between 14:55 and 15:00 ET inclusive. That tape rule also catches an outage covering the close. [CME holiday hours](https://www.cmegroup.com/trading-hours). |
| Clocks | Both sides independently every five minutes from 08:00 through 14:55 ET. Repeat the summary on the 08:30 to 14:25 ET decision subset in the INTRA-1 registration, using both sides at each clock. Each order is a separate replay with the same unmodified tape. [INTRA-1 decision grid](../../INTRA-1/README.md#1-definitions). |
| Event minutes | Exclude the full minutes e-1 through e+5 inclusive, corresponding to the interval [e-1 min, e+6 min). Drop a clock if its longest order could overlap that interval. Use supplied 08:30 BLS and 10:00 releases, 13:00 competitive note and bond auction closes and scheduled FOMC statements. Coalesce repeated clocks. The 10:00 calendar is rule-based and includes the flagged January dates. |
| Quote and trade clocks | Use BBO interval-end `ts_recv` and trade receive `ts_recv`, both in UTC. Use the latest BBO at or before the query, with maximum age 30 seconds. A locked, crossed, one-sided or invalid last snapshot makes that query unavailable. Require a decision quote and all four deadline quotes for common support. Keep trade rows in feed order, including ties and repeated fields. The extract has no unique trade ID. [Databento BBO](https://databento.com/docs/schemas/bbo), [Databento trades](https://databento.com/docs/schemas/trades). |
| Queue through quote moves | Hold the original limit and join-depth queue until expiry even when the touch moves away and comes back. Deplete the queue with contra-side volume at the limit. Any strict trade-through fills the remainder at the limit, including prints with unspecified side. Keep the original queue through cancellations and depth resets. The skill's generic queue simulator credits quote moves and depth drops, so the replay implements the registered trade-only FIFO rule directly. [Databento CME normalization](https://databento.com/docs/datasets/glbx-mdp3). |
| Partial fills and ties | The contract that exactly clears the queue ahead earns no fill. Credit surplus contracts in order up to the requested amount. A trade's timestamp must be strictly after joining and strictly before T. Cross the open remainder at T, with fresh display at or before T. Use the same queue path for each T and size, clipping it to the order. |
| Taking liquidity | Use the opposing displayed size first. Price every additional contract one outright tick worse. CME ZN is USD 1,000 per point and one tick is 1/64 point (USD 15.625). L1 measures visible touch depth. Deeper book impact, hidden liquidity, explicit costs, transmission latency and tape response are outside this approximation. [CME ZN contract specifications](https://www.cmegroup.com/markets/interest-rates/us-treasury/10-year-us-treasury-note/specs). |
| Daily size and cost | Set the day's full clip using the 08:00 ET as-of mid P, with DV01 per contract equal to 6.3 x P x USD 1,000 / 10,000. Round USD 3,000 divided by DV01 to the nearest contract (ties to even). The plan supplies the 6.3 CTD-duration proxy. CME supplies the contract multiplier and duration approximation. Use the decision mid for the return denominator of each order and weight fills by contracts. A positive signed cost is paid. [CME DV01 calculation](https://www.cmegroup.com/trading/interest-rates/files/Calculating_the_Dollar_Value_of_a_Basis_Point.pdf). |
| P2 decision | Cross for I > 0.3 on buys or I < -0.3 on sells. Equality rests for 30 seconds. The rest branch shares the P1-30s replay. |
| Volatility | Use the square root of the sum of squared one-minute log-mid returns over the preceding 30 minutes, through the decision, in yield bp. Warm up from 07:30 ET on the same session. Historical event minutes can enter the trailing measurement. Estimate pooled tercile cuts across unique retained clocks, assign ties downward and reuse the cuts for the INTRA-1 subset. The cuts describe the sample. Missing volatility has its own reporting cell. |
| Inference | Give every order equal weight. Pair P0 and the alternative on decision, side and size, then calculate P0 cost minus alternative cost. CR1 standard errors use New York session days and retain all within-day dependence. Bootstrap medians with 1,000 whole-day draws of the sample's cluster count, seed 20261207, with the volatility cuts fixed. |
| Fill rates and elapsed time | Report how often orders fill partly or fully passively and what share of contracts do. Use all orders as the displayed denominator, including P2 immediate crosses. Also report the conditional rates among posted orders in JSON. Time starts at decision. First fill and completion include immediate and deadline crosses. Passive wait conditions on at least one passive fill. |
| Markouts | Use each passive piece's trade timestamp and quantity, with the skill's causal `markout_tca.py` and the fill-time as-of mid as denominator. Report signed future mid minus fill (positive favorable) and negative signed mid-to-mid change (positive adverse). Censor a horizon if it touches an event minute, passes 15:00 ET or lacks valid as-of quotes in the same observed session segment. Cluster by day and weight by contracts. |

## Reproduction

Point `USTALPHA_DATA_DIR` to the estimate extract and run from the repository root.

```sh
uv run --locked python research/signals/EXEC-1/codex/exec1.py
```

The JSON includes the source hash and the aggregate trial ledger for the fixed policies. [EXEC-1 measurement plan](../README.md).
