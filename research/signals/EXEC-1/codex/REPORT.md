# EXEC-1 · ZN execution on the estimate window

2025-12-01 through 2026-07-31. Costs and savings are yield bp per order.

- **5-minute grid, USD 3k DV01.** P2 saved 0.0261 bp per order against P0 (day-clustered t = 36.92). It met the estimate leg of the t ≥ 2 gate.
- **INTRA-1 clocks, USD 3k DV01.** P2 saved 0.0263 bp per order against P0 (day-clustered t = 34.49). It met the estimate leg of the t ≥ 2 gate.

The registered headline is the full-size P2 comparison in the confirm window. Confirmation is pending and requires t ≥ 2 in both windows.

## Coverage and sizing

- The replay covered 164 of 175 New York weekdays. Full closures fell on 2025-12-25, 2026-01-01. Rolls fell on 2026-02-26, 2026-05-28. Half days fell on 2025-12-24, 2026-01-19, 2026-02-16, 2026-04-03, 2026-05-25, 2026-06-19, 2026-07-03.
- 13,532 of 13,776 clocks remained after 244 event exclusions, 0 missing sizing quotes and 0 missing entry or deadline quotes. 11,564 retained clocks fall on the INTRA-1 grid.
- The calendars supply 36 BLS, 24 10:00, 60 13:00 auction and 6 scheduled FOMC clocks. 11 auction rows close at 11:30 ET. 2 10:00 rows carry the January flag.
- The median DV01 proxy was USD 70.11 per bp per contract (range 68.15 to 71.60). Full order sizes were 42 contracts on 51 days, 43 contracts on 82 days, 44 contracts on 31 days.
- Trailing volatility cutoffs were 0.7132 and 0.9668 bp. 13 retained clocks had unavailable volatility.
- In 3,994,361 regular-session and warm-up quotes, the audit found 0 locks, 0 crosses and 0 invalid prices or sizes. In 10,374,424 trades, 130,085 have an unspecified side and 1,687 repeat all selected trade fields. 0 passive pieces across policies and sizes were more than two spreads outside the fill-time BBO.

## Cost per order and paired savings

Positive cost is paid. Positive savings favor the alternative. Both means use day-clustered standard errors. Median standard errors use the day bootstrap.

| Clocks | Size | Policy | Orders | Days | Mean | Mean SE | Median | Median SE | Saving | Saving SE | Saving t |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 5-minute grid | 10 contracts | P0 | 27,064 | 164 | 0.1118 | 0.0001 | 0.1115 | 0.0002 | — | — | — |
| 5-minute grid | 10 contracts | P1-5s | 27,064 | 164 | 0.1085 | 0.0003 | 0.1114 | 0.0002 | 0.0033 | 0.0003 | 13.08 |
| 5-minute grid | 10 contracts | P1-15s | 27,064 | 164 | 0.1046 | 0.0004 | 0.1113 | 0.0002 | 0.0072 | 0.0004 | 17.29 |
| 5-minute grid | 10 contracts | P1-30s | 27,064 | 164 | 0.0998 | 0.0006 | 0.1112 | 0.0002 | 0.0121 | 0.0006 | 21.71 |
| 5-minute grid | 10 contracts | P1-60s | 27,064 | 164 | 0.0929 | 0.0007 | 0.1109 | 0.0002 | 0.0190 | 0.0007 | 28.33 |
| 5-minute grid | 10 contracts | P2 | 27,064 | 164 | 0.0854 | 0.0007 | 0.1111 | 0.0002 | 0.0264 | 0.0007 | 37.21 |
| 5-minute grid | USD 3k DV01 | P0 | 27,064 | 164 | 0.1121 | 0.0001 | 0.1115 | 0.0002 | — | — | — |
| 5-minute grid | USD 3k DV01 | P1-5s | 27,064 | 164 | 0.1088 | 0.0002 | 0.1114 | 0.0002 | 0.0033 | 0.0002 | 13.02 |
| 5-minute grid | USD 3k DV01 | P1-15s | 27,064 | 164 | 0.1049 | 0.0004 | 0.1113 | 0.0002 | 0.0072 | 0.0004 | 16.94 |
| 5-minute grid | USD 3k DV01 | P1-30s | 27,064 | 164 | 0.1001 | 0.0005 | 0.1112 | 0.0002 | 0.0119 | 0.0006 | 21.22 |
| 5-minute grid | USD 3k DV01 | P1-60s | 27,064 | 164 | 0.0932 | 0.0007 | 0.1109 | 0.0002 | 0.0188 | 0.0007 | 27.77 |
| 5-minute grid | USD 3k DV01 | P2 | 27,064 | 164 | 0.0860 | 0.0007 | 0.1111 | 0.0002 | 0.0261 | 0.0007 | 36.92 |
| INTRA-1 clocks | 10 contracts | P0 | 23,128 | 164 | 0.1118 | 0.0001 | 0.1115 | 0.0002 | — | — | — |
| INTRA-1 clocks | 10 contracts | P1-5s | 23,128 | 164 | 0.1084 | 0.0003 | 0.1114 | 0.0002 | 0.0034 | 0.0003 | 12.12 |
| INTRA-1 clocks | 10 contracts | P1-15s | 23,128 | 164 | 0.1044 | 0.0005 | 0.1113 | 0.0002 | 0.0074 | 0.0005 | 15.81 |
| INTRA-1 clocks | 10 contracts | P1-30s | 23,128 | 164 | 0.0995 | 0.0006 | 0.1112 | 0.0002 | 0.0123 | 0.0006 | 19.87 |
| INTRA-1 clocks | 10 contracts | P1-60s | 23,128 | 164 | 0.0923 | 0.0008 | 0.1108 | 0.0002 | 0.0195 | 0.0008 | 25.65 |
| INTRA-1 clocks | 10 contracts | P2 | 23,128 | 164 | 0.0852 | 0.0007 | 0.1111 | 0.0002 | 0.0266 | 0.0008 | 34.82 |
| INTRA-1 clocks | USD 3k DV01 | P0 | 23,128 | 164 | 0.1120 | 0.0001 | 0.1115 | 0.0002 | — | — | — |
| INTRA-1 clocks | USD 3k DV01 | P1-5s | 23,128 | 164 | 0.1087 | 0.0003 | 0.1114 | 0.0002 | 0.0033 | 0.0003 | 11.88 |
| INTRA-1 clocks | USD 3k DV01 | P1-15s | 23,128 | 164 | 0.1047 | 0.0005 | 0.1113 | 0.0002 | 0.0074 | 0.0005 | 15.59 |
| INTRA-1 clocks | USD 3k DV01 | P1-30s | 23,128 | 164 | 0.0999 | 0.0006 | 0.1112 | 0.0002 | 0.0121 | 0.0006 | 19.43 |
| INTRA-1 clocks | USD 3k DV01 | P1-60s | 23,128 | 164 | 0.0927 | 0.0008 | 0.1108 | 0.0002 | 0.0194 | 0.0008 | 25.27 |
| INTRA-1 clocks | USD 3k DV01 | P2 | 23,128 | 164 | 0.0857 | 0.0007 | 0.1111 | 0.0002 | 0.0263 | 0.0008 | 34.49 |

## Passive fill rates and timing

Percentages use all orders or contracts in each group. Every replayed order completes under the fixed crossing assumption. Times show mean / median seconds from decision. The first passive fill column uses orders with a passive fill.

| Clocks | Size | Policy | Posted % | Any passive % | All passive % | Contracts passive % | First fill s | Completion s | First passive s |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 5-minute grid | 10 contracts | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| 5-minute grid | 10 contracts | P1-5s | 100.0% | 5.9% | 5.8% | 5.8% | 4.82 / 5.00 | 4.82 / 5.00 | 1.87 / 1.55 |
| 5-minute grid | 10 contracts | P1-15s | 100.0% | 11.7% | 11.6% | 11.7% | 13.91 / 15.00 | 13.93 / 15.00 | 5.70 / 4.99 |
| 5-minute grid | 10 contracts | P1-30s | 100.0% | 19.5% | 19.4% | 19.4% | 26.53 / 30.00 | 26.56 / 30.00 | 12.19 / 10.97 |
| 5-minute grid | 10 contracts | P1-60s | 100.0% | 29.4% | 29.3% | 29.4% | 49.08 / 60.00 | 49.13 / 60.00 | 22.84 / 19.97 |
| 5-minute grid | 10 contracts | P2 | 77.2% | 18.0% | 17.9% | 18.0% | 19.91 / 30.00 | 19.94 / 30.00 | 11.97 / 10.59 |
| 5-minute grid | USD 3k DV01 | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| 5-minute grid | USD 3k DV01 | P1-5s | 100.0% | 5.9% | 5.5% | 5.7% | 4.82 / 5.00 | 4.83 / 5.00 | 1.87 / 1.55 |
| 5-minute grid | USD 3k DV01 | P1-15s | 100.0% | 11.7% | 11.4% | 11.5% | 13.91 / 15.00 | 13.96 / 15.00 | 5.70 / 4.99 |
| 5-minute grid | USD 3k DV01 | P1-30s | 100.0% | 19.5% | 19.1% | 19.3% | 26.53 / 30.00 | 26.63 / 30.00 | 12.19 / 10.97 |
| 5-minute grid | USD 3k DV01 | P1-60s | 100.0% | 29.4% | 29.2% | 29.3% | 49.08 / 60.00 | 49.27 / 60.00 | 22.84 / 19.97 |
| 5-minute grid | USD 3k DV01 | P2 | 77.2% | 18.0% | 17.7% | 17.9% | 19.91 / 30.00 | 20.01 / 30.00 | 11.97 / 10.59 |
| INTRA-1 clocks | 10 contracts | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| INTRA-1 clocks | 10 contracts | P1-5s | 100.0% | 5.6% | 5.5% | 5.6% | 4.83 / 5.00 | 4.83 / 5.00 | 1.93 / 1.65 |
| INTRA-1 clocks | 10 contracts | P1-15s | 100.0% | 11.5% | 11.4% | 11.4% | 13.95 / 15.00 | 13.96 / 15.00 | 5.82 / 5.12 |
| INTRA-1 clocks | 10 contracts | P1-30s | 100.0% | 19.6% | 19.5% | 19.5% | 26.57 / 30.00 | 26.60 / 30.00 | 12.46 / 11.52 |
| INTRA-1 clocks | 10 contracts | P1-60s | 100.0% | 29.6% | 29.6% | 29.6% | 49.05 / 60.00 | 49.10 / 60.00 | 23.08 / 20.35 |
| INTRA-1 clocks | 10 contracts | P2 | 77.2% | 18.1% | 18.0% | 18.1% | 19.93 / 30.00 | 19.96 / 30.00 | 12.21 / 11.03 |
| INTRA-1 clocks | USD 3k DV01 | P0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.00 / 0.00 | 0.00 / 0.00 | — / — |
| INTRA-1 clocks | USD 3k DV01 | P1-5s | 100.0% | 5.6% | 5.3% | 5.5% | 4.83 / 5.00 | 4.84 / 5.00 | 1.93 / 1.65 |
| INTRA-1 clocks | USD 3k DV01 | P1-15s | 100.0% | 11.5% | 11.2% | 11.3% | 13.95 / 15.00 | 14.00 / 15.00 | 5.82 / 5.12 |
| INTRA-1 clocks | USD 3k DV01 | P1-30s | 100.0% | 19.6% | 19.2% | 19.4% | 26.57 / 30.00 | 26.67 / 30.00 | 12.46 / 11.52 |
| INTRA-1 clocks | USD 3k DV01 | P1-60s | 100.0% | 29.6% | 29.4% | 29.6% | 49.05 / 60.00 | 49.23 / 60.00 | 23.08 / 20.35 |
| INTRA-1 clocks | USD 3k DV01 | P2 | 77.2% | 18.1% | 17.8% | 18.0% | 19.93 / 30.00 | 20.02 / 30.00 | 12.21 / 11.03 |

## Passive fill markouts

Cells show signed fill markout / adverse selection in yield bp, followed by observed contracts. Both means are contract-weighted. Positive markout favors the position. Positive adverse selection is unfavorable. P0 crosses at entry. JSON includes standard errors and omitted piece counts by horizon and reason.

| Clocks | Size | Policy | +10 s | +60 s | +300 s |
|---|---|---|---:|---:|---:|
| 5-minute grid | 10 contracts | P1-5s | -0.0431 / 0.0935 (15,727) | -0.0434 / 0.0939 (15,727) | -0.0240 / 0.0750 (15,154) |
| 5-minute grid | 10 contracts | P1-15s | -0.0467 / 0.0682 (31,549) | -0.0409 / 0.0624 (31,549) | -0.0347 / 0.0567 (30,489) |
| 5-minute grid | 10 contracts | P1-30s | -0.0526 / 0.0554 (52,584) | -0.0414 / 0.0441 (52,584) | -0.0356 / 0.0386 (51,176) |
| 5-minute grid | 10 contracts | P1-60s | -0.0541 / 0.0493 (79,449) | -0.0429 / 0.0382 (79,449) | -0.0400 / 0.0353 (77,621) |
| 5-minute grid | 10 contracts | P2 | -0.0509 / 0.0544 (48,664) | -0.0397 / 0.0432 (48,664) | -0.0327 / 0.0364 (47,386) |
| 5-minute grid | USD 3k DV01 | P1-5s | -0.0438 / 0.0924 (65,962) | -0.0450 / 0.0936 (65,962) | -0.0268 / 0.0762 (63,571) |
| 5-minute grid | USD 3k DV01 | P1-15s | -0.0475 / 0.0670 (133,887) | -0.0422 / 0.0616 (133,887) | -0.0363 / 0.0564 (129,352) |
| 5-minute grid | USD 3k DV01 | P1-30s | -0.0531 / 0.0543 (224,107) | -0.0423 / 0.0434 (224,107) | -0.0365 / 0.0380 (218,092) |
| 5-minute grid | USD 3k DV01 | P1-60s | -0.0545 / 0.0484 (339,937) | -0.0435 / 0.0374 (339,937) | -0.0404 / 0.0344 (332,116) |
| 5-minute grid | USD 3k DV01 | P2 | -0.0514 / 0.0531 (207,335) | -0.0407 / 0.0424 (207,335) | -0.0336 / 0.0357 (201,879) |
| INTRA-1 clocks | 10 contracts | P1-5s | -0.0367 / 0.0885 (12,926) | -0.0366 / 0.0883 (12,926) | -0.0207 / 0.0726 (12,809) |
| INTRA-1 clocks | 10 contracts | P1-15s | -0.0447 / 0.0657 (26,476) | -0.0377 / 0.0586 (26,476) | -0.0357 / 0.0568 (26,276) |
| INTRA-1 clocks | 10 contracts | P1-30s | -0.0518 / 0.0532 (45,127) | -0.0390 / 0.0404 (45,127) | -0.0369 / 0.0385 (44,799) |
| INTRA-1 clocks | 10 contracts | P1-60s | -0.0540 / 0.0482 (68,512) | -0.0411 / 0.0352 (68,512) | -0.0401 / 0.0344 (68,014) |
| INTRA-1 clocks | 10 contracts | P2 | -0.0496 / 0.0514 (41,817) | -0.0370 / 0.0388 (41,817) | -0.0337 / 0.0357 (41,489) |
| INTRA-1 clocks | USD 3k DV01 | P1-5s | -0.0372 / 0.0876 (54,246) | -0.0380 / 0.0885 (54,246) | -0.0236 / 0.0742 (53,766) |
| INTRA-1 clocks | USD 3k DV01 | P1-15s | -0.0454 / 0.0646 (112,388) | -0.0388 / 0.0581 (112,388) | -0.0376 / 0.0569 (111,527) |
| INTRA-1 clocks | USD 3k DV01 | P1-30s | -0.0522 / 0.0522 (192,367) | -0.0398 / 0.0399 (192,367) | -0.0378 / 0.0380 (190,985) |
| INTRA-1 clocks | USD 3k DV01 | P1-60s | -0.0543 / 0.0473 (293,189) | -0.0416 / 0.0345 (293,189) | -0.0405 / 0.0336 (291,073) |
| INTRA-1 clocks | USD 3k DV01 | P2 | -0.0500 / 0.0503 (178,214) | -0.0379 / 0.0381 (178,214) | -0.0346 / 0.0351 (176,832) |

## Cost by hour and volatility

Cells show mean (SE) / median (SE), in yield bp. The full hour-by-volatility table, paired savings and fill statistics for each cell are in [results.json](results.json).

### New York hour

| Clocks | Size | New York hour | P0 | P1-5s | P1-15s | P1-30s | P1-60s | P2 |
|---|---|---|---|---|---|---|---|---|
| 5-minute grid | 10 contracts | 08:00 | 0.1120 (0.0002) / 0.1115 (0.0002) | 0.1083 (0.0010) / 0.1114 (0.0002) | 0.1038 (0.0012) / 0.1112 (0.0002) | 0.0976 (0.0015) / 0.1110 (0.0002) | 0.0900 (0.0019) / 0.1105 (0.0002) | 0.0812 (0.0016) / 0.1110 (0.0002) |
| 5-minute grid | 10 contracts | 09:00 | 0.1118 (0.0001) / 0.1115 (0.0002) | 0.1054 (0.0007) / 0.1114 (0.0002) | 0.1013 (0.0010) / 0.1113 (0.0002) | 0.0943 (0.0016) / 0.1110 (0.0002) | 0.0872 (0.0021) / 0.1104 (0.0001) | 0.0774 (0.0016) / 0.1109 (0.0002) |
| 5-minute grid | 10 contracts | 10:00 | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1075 (0.0008) / 0.1114 (0.0002) | 0.1019 (0.0012) / 0.1113 (0.0002) | 0.0968 (0.0014) / 0.1111 (0.0002) | 0.0870 (0.0020) / 0.1106 (0.0001) | 0.0825 (0.0016) / 0.1110 (0.0002) |
| 5-minute grid | 10 contracts | 11:00 | 0.1117 (0.0001) / 0.1115 (0.0002) | 0.1084 (0.0005) / 0.1114 (0.0002) | 0.1036 (0.0009) / 0.1113 (0.0002) | 0.0994 (0.0012) / 0.1112 (0.0002) | 0.0921 (0.0017) / 0.1108 (0.0002) | 0.0846 (0.0014) / 0.1111 (0.0002) |
| 5-minute grid | 10 contracts | 12:00 | 0.1117 (0.0001) / 0.1115 (0.0002) | 0.1100 (0.0004) / 0.1114 (0.0002) | 0.1063 (0.0006) / 0.1114 (0.0002) | 0.1019 (0.0009) / 0.1112 (0.0002) | 0.0960 (0.0015) / 0.1109 (0.0002) | 0.0883 (0.0013) / 0.1111 (0.0002) |
| 5-minute grid | 10 contracts | 13:00 | 0.1117 (0.0001) / 0.1115 (0.0002) | 0.1099 (0.0004) / 0.1115 (0.0002) | 0.1071 (0.0006) / 0.1114 (0.0002) | 0.1043 (0.0008) / 0.1112 (0.0002) | 0.0988 (0.0013) / 0.1111 (0.0002) | 0.0930 (0.0012) / 0.1111 (0.0002) |
| 5-minute grid | 10 contracts | 14:00 | 0.1118 (0.0001) / 0.1115 (0.0002) | 0.1100 (0.0004) / 0.1115 (0.0002) | 0.1080 (0.0007) / 0.1114 (0.0002) | 0.1040 (0.0009) / 0.1112 (0.0002) | 0.0989 (0.0012) / 0.1111 (0.0002) | 0.0913 (0.0012) / 0.1111 (0.0002) |
| 5-minute grid | USD 3k DV01 | 08:00 | 0.1127 (0.0002) / 0.1115 (0.0002) | 0.1090 (0.0010) / 0.1114 (0.0002) | 0.1044 (0.0012) / 0.1112 (0.0002) | 0.0984 (0.0015) / 0.1110 (0.0002) | 0.0910 (0.0019) / 0.1105 (0.0002) | 0.0825 (0.0016) / 0.1110 (0.0002) |
| 5-minute grid | USD 3k DV01 | 09:00 | 0.1121 (0.0002) / 0.1115 (0.0002) | 0.1059 (0.0007) / 0.1115 (0.0002) | 0.1016 (0.0010) / 0.1113 (0.0002) | 0.0947 (0.0016) / 0.1110 (0.0002) | 0.0876 (0.0021) / 0.1104 (0.0001) | 0.0779 (0.0016) / 0.1109 (0.0002) |
| 5-minute grid | USD 3k DV01 | 10:00 | 0.1121 (0.0002) / 0.1115 (0.0002) | 0.1078 (0.0008) / 0.1114 (0.0002) | 0.1022 (0.0012) / 0.1113 (0.0002) | 0.0973 (0.0014) / 0.1111 (0.0002) | 0.0874 (0.0020) / 0.1106 (0.0001) | 0.0831 (0.0016) / 0.1110 (0.0002) |
| 5-minute grid | USD 3k DV01 | 11:00 | 0.1118 (0.0001) / 0.1115 (0.0002) | 0.1085 (0.0005) / 0.1114 (0.0002) | 0.1037 (0.0008) / 0.1113 (0.0002) | 0.0997 (0.0012) / 0.1112 (0.0002) | 0.0925 (0.0017) / 0.1108 (0.0002) | 0.0850 (0.0014) / 0.1111 (0.0002) |
| 5-minute grid | USD 3k DV01 | 12:00 | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1102 (0.0004) / 0.1114 (0.0002) | 0.1065 (0.0006) / 0.1114 (0.0002) | 0.1020 (0.0009) / 0.1112 (0.0002) | 0.0961 (0.0015) / 0.1109 (0.0002) | 0.0885 (0.0012) / 0.1111 (0.0002) |
| 5-minute grid | USD 3k DV01 | 13:00 | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1101 (0.0003) / 0.1115 (0.0002) | 0.1075 (0.0006) / 0.1114 (0.0002) | 0.1046 (0.0008) / 0.1112 (0.0002) | 0.0991 (0.0013) / 0.1111 (0.0002) | 0.0934 (0.0012) / 0.1111 (0.0002) |
| 5-minute grid | USD 3k DV01 | 14:00 | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1103 (0.0004) / 0.1115 (0.0002) | 0.1082 (0.0007) / 0.1114 (0.0002) | 0.1045 (0.0008) / 0.1112 (0.0002) | 0.0991 (0.0012) / 0.1111 (0.0002) | 0.0919 (0.0012) / 0.1111 (0.0002) |
| INTRA-1 clocks | 10 contracts | 08:00 | 0.1122 (0.0003) / 0.1116 (0.0002) | 0.1093 (0.0015) / 0.1115 (0.0002) | 0.1048 (0.0019) / 0.1113 (0.0002) | 0.0967 (0.0022) / 0.1110 (0.0002) | 0.0884 (0.0028) / 0.1105 (0.0002) | 0.0804 (0.0026) / 0.1110 (0.0002) |
| INTRA-1 clocks | 10 contracts | 09:00 | 0.1118 (0.0001) / 0.1115 (0.0002) | 0.1054 (0.0007) / 0.1114 (0.0002) | 0.1013 (0.0010) / 0.1113 (0.0002) | 0.0943 (0.0016) / 0.1110 (0.0002) | 0.0872 (0.0021) / 0.1104 (0.0001) | 0.0774 (0.0016) / 0.1109 (0.0002) |
| INTRA-1 clocks | 10 contracts | 10:00 | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1075 (0.0008) / 0.1114 (0.0002) | 0.1019 (0.0012) / 0.1113 (0.0002) | 0.0968 (0.0014) / 0.1111 (0.0002) | 0.0870 (0.0020) / 0.1106 (0.0001) | 0.0825 (0.0016) / 0.1110 (0.0002) |
| INTRA-1 clocks | 10 contracts | 11:00 | 0.1117 (0.0001) / 0.1115 (0.0002) | 0.1084 (0.0005) / 0.1114 (0.0002) | 0.1036 (0.0009) / 0.1113 (0.0002) | 0.0994 (0.0012) / 0.1112 (0.0002) | 0.0921 (0.0017) / 0.1108 (0.0002) | 0.0846 (0.0014) / 0.1111 (0.0002) |
| INTRA-1 clocks | 10 contracts | 12:00 | 0.1117 (0.0001) / 0.1115 (0.0002) | 0.1100 (0.0004) / 0.1114 (0.0002) | 0.1063 (0.0006) / 0.1114 (0.0002) | 0.1019 (0.0009) / 0.1112 (0.0002) | 0.0960 (0.0015) / 0.1109 (0.0002) | 0.0883 (0.0013) / 0.1111 (0.0002) |
| INTRA-1 clocks | 10 contracts | 13:00 | 0.1117 (0.0001) / 0.1115 (0.0002) | 0.1099 (0.0004) / 0.1115 (0.0002) | 0.1071 (0.0006) / 0.1114 (0.0002) | 0.1043 (0.0008) / 0.1112 (0.0002) | 0.0988 (0.0013) / 0.1111 (0.0002) | 0.0930 (0.0012) / 0.1111 (0.0002) |
| INTRA-1 clocks | 10 contracts | 14:00 | 0.1118 (0.0001) / 0.1115 (0.0002) | 0.1094 (0.0005) / 0.1115 (0.0002) | 0.1075 (0.0010) / 0.1114 (0.0002) | 0.1046 (0.0013) / 0.1113 (0.0002) | 0.0973 (0.0017) / 0.1111 (0.0002) | 0.0911 (0.0016) / 0.1111 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | 08:00 | 0.1129 (0.0003) / 0.1116 (0.0002) | 0.1100 (0.0015) / 0.1115 (0.0002) | 0.1055 (0.0019) / 0.1113 (0.0002) | 0.0977 (0.0022) / 0.1110 (0.0002) | 0.0897 (0.0028) / 0.1105 (0.0002) | 0.0820 (0.0026) / 0.1110 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | 09:00 | 0.1121 (0.0002) / 0.1115 (0.0002) | 0.1059 (0.0007) / 0.1115 (0.0002) | 0.1016 (0.0010) / 0.1113 (0.0002) | 0.0947 (0.0016) / 0.1110 (0.0002) | 0.0876 (0.0021) / 0.1104 (0.0001) | 0.0779 (0.0016) / 0.1109 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | 10:00 | 0.1121 (0.0002) / 0.1115 (0.0002) | 0.1078 (0.0008) / 0.1114 (0.0002) | 0.1022 (0.0012) / 0.1113 (0.0002) | 0.0973 (0.0014) / 0.1111 (0.0002) | 0.0874 (0.0020) / 0.1106 (0.0001) | 0.0831 (0.0016) / 0.1110 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | 11:00 | 0.1118 (0.0001) / 0.1115 (0.0002) | 0.1085 (0.0005) / 0.1114 (0.0002) | 0.1037 (0.0008) / 0.1113 (0.0002) | 0.0997 (0.0012) / 0.1112 (0.0002) | 0.0925 (0.0017) / 0.1108 (0.0002) | 0.0850 (0.0014) / 0.1111 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | 12:00 | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1102 (0.0004) / 0.1114 (0.0002) | 0.1065 (0.0006) / 0.1114 (0.0002) | 0.1020 (0.0009) / 0.1112 (0.0002) | 0.0961 (0.0015) / 0.1109 (0.0002) | 0.0885 (0.0012) / 0.1111 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | 13:00 | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1101 (0.0003) / 0.1115 (0.0002) | 0.1075 (0.0006) / 0.1114 (0.0002) | 0.1046 (0.0008) / 0.1112 (0.0002) | 0.0991 (0.0013) / 0.1111 (0.0002) | 0.0934 (0.0012) / 0.1111 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | 14:00 | 0.1120 (0.0002) / 0.1115 (0.0002) | 0.1098 (0.0005) / 0.1115 (0.0002) | 0.1078 (0.0010) / 0.1114 (0.0002) | 0.1051 (0.0013) / 0.1113 (0.0002) | 0.0974 (0.0017) / 0.1111 (0.0002) | 0.0918 (0.0015) / 0.1111 (0.0002) |

### Trailing volatility tercile

| Clocks | Size | Trailing volatility tercile | P0 | P1-5s | P1-15s | P1-30s | P1-60s | P2 |
|---|---|---|---|---|---|---|---|---|
| 5-minute grid | 10 contracts | low | 0.1115 (0.0001) / 0.1110 (0.0002) | 0.1102 (0.0003) / 0.1109 (0.0002) | 0.1079 (0.0004) / 0.1109 (0.0002) | 0.1047 (0.0005) / 0.1109 (0.0002) | 0.0996 (0.0007) / 0.1106 (0.0002) | 0.0933 (0.0007) / 0.1107 (0.0002) |
| 5-minute grid | 10 contracts | mid | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1089 (0.0004) / 0.1115 (0.0002) | 0.1055 (0.0006) / 0.1114 (0.0002) | 0.1006 (0.0008) / 0.1114 (0.0002) | 0.0929 (0.0012) / 0.1111 (0.0002) | 0.0854 (0.0009) / 0.1112 (0.0002) |
| 5-minute grid | 10 contracts | high | 0.1121 (0.0001) / 0.1119 (0.0001) | 0.1063 (0.0005) / 0.1118 (0.0001) | 0.1003 (0.0008) / 0.1117 (0.0002) | 0.0940 (0.0010) / 0.1115 (0.0002) | 0.0861 (0.0013) / 0.1106 (0.0002) | 0.0776 (0.0013) / 0.1114 (0.0002) |
| 5-minute grid | 10 contracts | unclassified | 0.1120 (0.0004) / 0.1121 (0.0005) | 0.1120 (0.0004) / 0.1118 (0.0005) | 0.1120 (0.0004) / 0.1118 (0.0006) | 0.0946 (0.0116) / 0.1118 (0.0005) | 0.0861 (0.0136) / 0.1118 (0.0036) | 0.0946 (0.0116) / 0.1118 (0.0005) |
| 5-minute grid | USD 3k DV01 | low | 0.1116 (0.0001) / 0.1110 (0.0002) | 0.1104 (0.0003) / 0.1109 (0.0002) | 0.1081 (0.0004) / 0.1109 (0.0002) | 0.1050 (0.0005) / 0.1109 (0.0002) | 0.0999 (0.0007) / 0.1106 (0.0002) | 0.0937 (0.0007) / 0.1107 (0.0002) |
| 5-minute grid | USD 3k DV01 | mid | 0.1122 (0.0002) / 0.1115 (0.0002) | 0.1093 (0.0004) / 0.1115 (0.0002) | 0.1058 (0.0006) / 0.1114 (0.0002) | 0.1009 (0.0008) / 0.1114 (0.0002) | 0.0933 (0.0012) / 0.1111 (0.0002) | 0.0860 (0.0009) / 0.1112 (0.0002) |
| 5-minute grid | USD 3k DV01 | high | 0.1124 (0.0001) / 0.1119 (0.0001) | 0.1067 (0.0005) / 0.1118 (0.0001) | 0.1007 (0.0008) / 0.1117 (0.0002) | 0.0945 (0.0010) / 0.1115 (0.0002) | 0.0865 (0.0013) / 0.1106 (0.0002) | 0.0783 (0.0012) / 0.1114 (0.0002) |
| 5-minute grid | USD 3k DV01 | unclassified | 0.1120 (0.0004) / 0.1121 (0.0005) | 0.1120 (0.0004) / 0.1118 (0.0005) | 0.1120 (0.0004) / 0.1118 (0.0006) | 0.0946 (0.0116) / 0.1118 (0.0005) | 0.0861 (0.0136) / 0.1118 (0.0036) | 0.0946 (0.0116) / 0.1118 (0.0005) |
| INTRA-1 clocks | 10 contracts | low | 0.1114 (0.0001) / 0.1109 (0.0002) | 0.1102 (0.0004) / 0.1109 (0.0002) | 0.1082 (0.0005) / 0.1109 (0.0002) | 0.1048 (0.0006) / 0.1107 (0.0002) | 0.0995 (0.0008) / 0.1106 (0.0002) | 0.0936 (0.0007) / 0.1106 (0.0002) |
| INTRA-1 clocks | 10 contracts | mid | 0.1119 (0.0001) / 0.1115 (0.0002) | 0.1092 (0.0004) / 0.1115 (0.0002) | 0.1059 (0.0006) / 0.1114 (0.0002) | 0.1010 (0.0008) / 0.1114 (0.0002) | 0.0935 (0.0012) / 0.1111 (0.0002) | 0.0860 (0.0010) / 0.1112 (0.0002) |
| INTRA-1 clocks | 10 contracts | high | 0.1121 (0.0001) / 0.1119 (0.0001) | 0.1061 (0.0005) / 0.1118 (0.0001) | 0.0996 (0.0009) / 0.1117 (0.0002) | 0.0936 (0.0011) / 0.1115 (0.0002) | 0.0850 (0.0014) / 0.1106 (0.0002) | 0.0771 (0.0013) / 0.1114 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | low | 0.1116 (0.0001) / 0.1109 (0.0002) | 0.1104 (0.0004) / 0.1109 (0.0002) | 0.1084 (0.0005) / 0.1109 (0.0002) | 0.1051 (0.0006) / 0.1107 (0.0002) | 0.0997 (0.0008) / 0.1106 (0.0002) | 0.0940 (0.0007) / 0.1106 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | mid | 0.1121 (0.0002) / 0.1115 (0.0002) | 0.1095 (0.0004) / 0.1115 (0.0002) | 0.1062 (0.0006) / 0.1114 (0.0002) | 0.1014 (0.0008) / 0.1114 (0.0002) | 0.0938 (0.0012) / 0.1111 (0.0002) | 0.0865 (0.0010) / 0.1112 (0.0002) |
| INTRA-1 clocks | USD 3k DV01 | high | 0.1124 (0.0001) / 0.1119 (0.0001) | 0.1065 (0.0005) / 0.1118 (0.0001) | 0.1000 (0.0009) / 0.1117 (0.0002) | 0.0940 (0.0011) / 0.1115 (0.0002) | 0.0854 (0.0014) / 0.1106 (0.0002) | 0.0778 (0.0013) / 0.1114 (0.0002) |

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
