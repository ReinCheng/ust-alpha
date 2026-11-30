# What the Databento Standard plan gives us at $0 (probed 2026-11-29)

Probed by Claude with free metadata calls only (`get_cost`, `get_billable_size`, `get_dataset_range`;
scripts in the session, results below). Nothing was downloaded. Rule from the user: **only data
included in Standard; no pay-as-you-go spend.** Licence: personal use, up to 2 devices, no commercial
use. Dataset: CME Globex `GLBX.MDP3` only (other venues such as ICE, Eurex, OPRA, Nasdaq quote > $0).

## Free history window per schema (ZN, end 2026-11-29; binary search on the first $0 start date)
| schema | level | free from | note |
|---|---|---|---|
| ohlcv-1s / 1m / 1h / 1d | L0 | 2010-06-07 (all history) | bars stamp the interval start |
| definition, statistics, status | L0 | 2010-06-07 | statistics = settlement, OI, cleared volume, session high/low etc. |
| trades, tbbo, mbp-1, bbo-1s, bbo-1m, cbbo-1m, cmbp-1 | L1 | 2025-11-28 (rolling 12 months) | window moves forward daily |
| mbp-10, mbo | L2 / L3 | 2026-10-28 (rolling 1 month) | window moves forward daily |

Rolling windows mean: what we download while subscribed we keep locally (subject to the licence),
so downloading L1 each month and L2/L3 each month **accumulates** history over time at no cost.
Open question for Databento support (user to ask): may downloaded data be kept after cancelling?

## Sizes (billable, uncompressed; delivered files are zstd-compressed, typically several times smaller)
| set | schema | window | GB |
|---|---|---|---|
| UST futures, all expiries (ZT Z3N ZF ZN TN TWE ZB UB, parent) | ohlcv-1m | 2010+ | 1.87 |
| same | ohlcv-1s | 2010+ | 12.35 |
| same | statistics / definition / status | 2010+ | 0.57 / 0.40 / 0.07 |
| same | trades | 12 m | 4.38 |
| same | tbbo (trade + BBO before it) | 12 m | 7.29 |
| same | bbo-1s | 12 m | 9.27 |
| same | mbp-1 (every top-of-book update) | 12 m | 263 (front contracts only: 236) |
| same | mbp-10 | 1 m | 253 (front only: 196) |
| same | mbo | 1 m | 47 (front only: 37) |
| STIR futures (SR3, SR1, ZQ, parent incl. spreads/packs) | ohlcv-1m / statistics | 2010+ | 2.75 / 4.33 |
| same | trades | 12 m | 2.13 (SR3 first 12: 0.43; ZQ first 13: 0.14) |
| same | mbp-1 / mbp-10 | 12 m / 1 m | 1,710 / 660 (too large; SR3 first 12 mbp-1: 789) |
| Treasury options (OZN OZB OZF OZT OUB OTN) | ohlcv-1m / ohlcv-1d | 2010+ | 0.78 / 0.21 |
| same | statistics (daily settlement and OI per strike) / definition | 2010+ | 37.7 / 42.9 |
| same | trades / bbo-1m | 12 m | 0.08 / 167 |
| SOFR and FF options (SR3, S0, S2, S3 mid-curves, OZQ) | ohlcv-1m / statistics / definition | 2010+ | 0.02 / 21.0 / 24.1 |
| same | trades / bbo-1m | 12 m | 0.01 / 113 |
| cross-asset futures (ES NQ RTY YM CL NG GC SI HG 6E 6J 6B 6A 6C BTC) | ohlcv-1m | 2010+ | 14.4 |
| same | trades | 12 m | 24.5 |
| every CME symbol | ohlcv-1d | 2010+ | 4.0 |

Disk: 715 GB free on this Mac. Already held (read-only, `~/Desktop/Signal_research/data`): ZT ZF ZN
TN ZB UB front, 1-second OHLCV + BBO + statistics, 2025-08-01..2026-11-20, 07:00-16:59 ET.

NOT in Standard (would cost money, so out of scope): L1 before 2025-11-28 (e.g. 2018+ trades for
signed flow history), depth before 2026-10-28, any non-CME venue (cash Treasuries, Eurex Bund, ICE
Gilt/Euribor, OPRA ETF options, equities), swaps, repo.
