# L0 batch 26: three cross-asset and crowding sleeves from Antigravity's scout (pre-registration)

Written 2026-12-08 10:22 New York by Claude, before any return of these cards was computed. Source:
`research/ideas/scout_agy_2026-12-07/SCOUT3.md` rows 10-12 (rules, mechanisms and citations there).
Futures lane, harness `ustalpha.screen`: development 2010-06-07..2018-12-31 decides L0; validation
2019-2022 and recent 2023-2024 for book admission (read once each); 2025+ sealed. desk-v1 at USD 3k DV01;
batch 16 gates and book admission (plus recent: net > 0 and net without the best five days > 0).

## L1 SBREG-1: stock-bond correlation regime switches the equity-to-bond lead
**H1 (`SBREG-1/H1/fri10`):** every Friday at the 15:00 mark, rho = 63-session correlation of ES and ZN
daily returns (15:00-to-15:00, ZN as price return); z = ES 10-session return / its 252-session daily sd x
sqrt(10). If |z| >= 1.0 and rho > +0.20: hold ZN in sign(z) for 10 sessions; if |z| >= 1.0 and rho <
-0.20: hold ZN in -sign(z); otherwise flat. Mechanism: macro regimes flip the stock-bond beta (Campbell,
Pflueger and Viceira 2020; Cieslak and Pang 2021).

## L2 EVRP-1: the equity variance risk premium and the long bond
**H1 (`EVRP-1/H1/zb20`):** every Friday at 15:00, EVRP = (VIX/100)^2 - annualised 21-session realised
variance of ES daily log returns (VIX and ES closes of the previous session), z-scored over the trailing
156 weeks; z >= +1.0: long ZB for 20 sessions; z <= -1.0: short ZB for 20 sessions. **S1
(`EVRP-1/S1/flat`):** the DV01-neutral ZB/ZT flattener instead. Mechanism: Mueller, Sabtchevsky, Vedolin
and Whelan (equity and Treasury variance premia predict long-bond excess returns).

## L3 CTACRD-1: fade trend-and-positioning exhaustion
**H1 (`CTACRD-1/H1/fade10`):** every Monday at 15:00 (Friday's legacy COT, released Friday 15:30, and
the Friday 15:00 ZN mark), S = sign(r21) + sign(r63) + sign(r126) of ZN price returns; zc = 156-week
z-score of non-commercial net position as a share of open interest. If S = +3, zc >= +1.5 and ZN's
10-session realised vol exceeds its 63-session median: short ZN 10 sessions; mirror (S = -3, zc <=
-1.5, same vol rule): long ZN. Mechanism: crowded trend funds de-risk together (Baltas 2019).

Screener: Claude background agent (`research/signals/L0/claude/b26/`), run id `claude-r0-20261208`.

## Results

| card | dev trades | dev net bp/trade (t) | val t | recent t | verdict |
|---|---|---|---|---|---|
| SBREG-1 H1 | 43 | +2.13 (0.74) | 0.24 | -0.02 | rejected at L0 (t, MDE); in development the positive-correlation regime almost never occurred (0.7% of Fridays), so half the hypothesis had no test |
| EVRP-1 H1 | 25 | -5.22 (-1.38) | -0.26 | -1.59 | rejected (every gate) |
| EVRP-1 S1 (flattener) | 25 | -2.77 (-1.11) | -1.07 | 0.32 | rejected |
| CTACRD-1 H1 | | | | | **not run**: the local legacy COT table holds open interest only, no non-commercial positions |
| CTACRD-1 P1 (TFF leveraged-fund proxy) | 9 | +7.23 (1.72) | no trades | -0.67 | rejected; a proxy decides nothing |

Data gap to close: the CFTC legacy futures-only report with non-commercial long and short (the fetch
script keeps open interest only).
