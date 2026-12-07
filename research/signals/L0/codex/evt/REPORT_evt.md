# L0 batch 9 development screen

Neither card passes to L1. AUC-3 H1 lost **0.1521 bp per event** net (Newey–West t **−2.228**) and its larger-surprise subset lost **0.2544 bp**. REL-1 H1 lost **0.1692 bp per event** (t **−1.225**) and the ZF continuation also lost money. The REL-1 disagreement fade averaged **+0.0058 bp gross** across 34 events and **−0.0486 bp net**. Both primaries lost money in all three sub-periods.

The run `codex-r0-20261207` used the frozen `l0b9` extract, with development sessions from 2010-06-07 through 2018-12-31. Returns are signed yield-equivalent bp at USD 3,000 DV01 per order, using the card’s fixed duration proxies and two `desk-v1` orders per trade. The six rows below are the registered rules. [Batch card](../../batch_2026-12-07_evt.md) · [Research process](../../../PROCESS.md)

## Development results

| Rule | Events | Trades | Events/year | Gross bp/event | Net bp/event | Gross NW t | Net NW t | Net hit/event | Gross bp/trade | Net bp/trade | Net hit/trade |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| AUC-3/H1 | 533 | 533 | 62.20 | −0.1066 | −0.1521 | −1.562 | −2.228 | 43.9% | −0.1066 | −0.1521 | 43.9% |
| AUC-3/S1 | 531 | 458 | 61.96 | −0.0064 | −0.0465 | −0.093 | −0.670 | 40.1% | −0.0075 | −0.0539 | 46.5% |
| AUC-3/S2 | 252 | 252 | 29.41 | −0.2088 | −0.2544 | −2.436 | −2.966 | 40.9% | −0.2088 | −0.2544 | 40.9% |
| REL-1/H1 | 276 | 276 | 32.21 | −0.1149 | −0.1692 | −0.832 | −1.225 | 44.2% | −0.1149 | −0.1692 | 44.2% |
| REL-1/S1 | 34 | 34 | 3.97 | +0.0058 | −0.0486 | +0.012 | −0.103 | 47.1% | +0.0058 | −0.0486 | 47.1% |
| REL-1/S2 | 275 | 275 | 32.09 | −0.1139 | −0.1536 | −0.947 | −1.276 | 45.1% | −0.1139 | −0.1536 | 45.1% |

The largest event share uses the event contributing most in the direction of the full-sample net sum, which is the largest loss for each of these rows. It can exceed 100% when other events offset that loss. The five-event trim removes the five highest net outcomes once, then recomputes the stats in chronological order.

| Rule | Net SD (bp) | Dev MDE (bp) | Projected four-year events | Four-year MDE (bp) | Largest event share | Gross / round trip |
|---|---:|---:|---:|---:|---:|---:|
| AUC-3/H1 | 1.4678 | 0.1781 | 248.78 | 0.2607 | 7.8% | −2.340× |
| AUC-3/S1 | 1.4332 | 0.1742 | 247.85 | 0.2550 | 25.8% | −0.161× |
| AUC-3/S2 | 1.4470 | 0.2554 | 117.62 | 0.3738 | 9.9% | −4.587× |
| REL-1/H1 | 2.3244 | 0.3920 | 128.83 | 0.5737 | 14.1% | −2.115× |
| REL-1/S1 | 2.4919 | 1.1973 | 15.87 | 1.7524 | 296.3% | +0.106× |
| REL-1/S2 | 1.9980 | 0.3375 | 128.36 | 0.4941 | 14.0% | −2.872× |

### L1 gates

The sign gate uses the sign of the full-sample net mean. Consistent losses can pass that gate. A card advances only when its H1 passes all four gates.

| Rule | Net t ≥ 2.0 | Same net sign in ≥ 2 periods | Gross ≥ 3× round trip | Four-year MDE ≤ dev net mean | All gates |
|---|---|---|---|---|---|
| AUC-3/H1 | Fail | Pass (3/3) | Fail | Fail | Fail |
| AUC-3/S1 | Fail | Pass (2/3) | Fail | Fail | Fail |
| AUC-3/S2 | Fail | Pass (3/3) | Fail | Fail | Fail |
| REL-1/H1 | Fail | Pass (3/3) | Fail | Fail | Fail |
| REL-1/S1 | Fail | Fail (1/3) | Fail | Fail | Fail |
| REL-1/S2 | Fail | Pass (3/3) | Fail | Fail | Fail |

### Sub-periods and five-event trim

| Rule | Sample | Events | Trades | Gross bp/event | Net bp/event | Net NW t | Net hit/event |
|---|---|---:|---:|---:|---:|---:|---:|
| AUC-3/H1 | 2010–12 | 137 | 137 | −0.2424 | −0.2878 | −1.694 | 38.0% |
| AUC-3/H1 | 2013–15 | 197 | 197 | −0.0910 | −0.1363 | −1.221 | 48.2% |
| AUC-3/H1 | 2016–18 | 199 | 199 | −0.0285 | −0.0745 | −0.870 | 43.7% |
| AUC-3/H1 | Without best five | 528 | 528 | −0.1534 | −0.1989 | −3.034 | 43.4% |
| AUC-3/S1 | 2010–12 | 137 | 117 | +0.2031 | +0.1636 | +0.835 | 40.1% |
| AUC-3/S1 | 2013–15 | 196 | 168 | −0.1763 | −0.2162 | −2.389 | 38.8% |
| AUC-3/S1 | 2016–18 | 198 | 173 | +0.0168 | −0.0238 | −0.287 | 41.4% |
| AUC-3/S1 | Without best five | 526 | 453 | −0.0586 | −0.0986 | −1.654 | 39.5% |
| AUC-3/S2 | 2010–12 | 59 | 59 | −0.3500 | −0.3961 | −2.169 | 35.6% |
| AUC-3/S2 | 2013–15 | 95 | 95 | −0.1954 | −0.2411 | −1.470 | 47.4% |
| AUC-3/S2 | 2016–18 | 98 | 98 | −0.1370 | −0.1819 | −1.692 | 37.8% |
| AUC-3/S2 | Without best five | 247 | 247 | −0.2713 | −0.3167 | −3.460 | 39.7% |
| REL-1/H1 | 2010–12 | 79 | 79 | +0.0207 | −0.0336 | −0.127 | 48.1% |
| REL-1/H1 | 2013–15 | 104 | 104 | −0.0688 | −0.1231 | −0.612 | 48.1% |
| REL-1/H1 | 2016–18 | 93 | 93 | −0.2817 | −0.3361 | −1.353 | 36.6% |
| REL-1/H1 | Without best five | 271 | 271 | −0.2306 | −0.2849 | −2.195 | 43.2% |
| REL-1/S1 | 2010–12 | 12 | 12 | +0.5402 | +0.4859 | +0.807 | 66.7% |
| REL-1/S1 | 2013–15 | 10 | 10 | −1.1111 | −1.1654 | −2.669 | 30.0% |
| REL-1/S1 | 2016–18 | 12 | 12 | +0.4021 | +0.3477 | +0.383 | 41.7% |
| REL-1/S1 | Without best five | 29 | 29 | −0.7569 | −0.8112 | −2.569 | 37.9% |
| REL-1/S2 | 2010–12 | 79 | 79 | −0.0210 | −0.0606 | −0.303 | 46.8% |
| REL-1/S2 | 2013–15 | 103 | 103 | −0.0408 | −0.0805 | −0.421 | 47.6% |
| REL-1/S2 | 2016–18 | 93 | 93 | −0.2738 | −0.3134 | −1.437 | 40.9% |
| REL-1/S2 | Without best five | 270 | 270 | −0.2090 | −0.2486 | −2.195 | 44.1% |

## Event accounting

| Calendar | Eligible by card clock | Missing session | Early close | Roll | FOMC statement | After exclusions |
|---|---:|---:|---:|---:|---:|---:|
| AUC-3 auction rows | 592 | 0 | 0 | 0 | 17 | 575 |
| REL-1 unique BLS dates | 445 | 2 | 2 | 3 | 17 | 421 |

For AUC-3, 34 of the 575 rows lacked the six-auction surprise. S1 lacked exact reaction marks on 5 of the remaining 541 rows and recorded 73 flat reactions. Of the 541 surprise-eligible auctions, 24 lacked the pooled median and 261 were at or below it. For REL-1, 23 of the 421 dates lacked a complete four-root reaction. Of the 398 complete dates, 276 agreed, 34 disagreed and 88 met neither condition.

| Rule | Selected events before fills | Missing required fill | Scored events |
|---|---:|---:|---:|
| AUC-3/H1 | 541 | 8 | 533 |
| AUC-3/S1 | 536 | 5 | 531 |
| AUC-3/S2 | 256 | 4 | 252 |
| REL-1/H1 | 276 | 0 | 276 |
| REL-1/S1 | 34 | 0 | 34 |
| REL-1/S2 | 276 | 1 | 275 |

## H1 impulse paths

Values are mean gross bp from the entry close to each labeled minute close, signed in the selected trade’s direction. Each cell gives the mean, its pointwise 95% Newey–West interval, and the number of available exact marks. The pre-entry path is conditional on the eventual signal direction. The JSON contains the same paths for S1 and S2.

| Card | Bar label (NY) | Development | 2010–15 | 2016–18 |
|---|---|---|---|---|
| AUC-3 | 12:45 | −0.526 [−0.626, −0.426] (520) | −0.613 [−0.753, −0.474] (326) | −0.379 [−0.492, −0.265] (194) |
| AUC-3 | 12:59 | −0.480 [−0.571, −0.389] (532) | −0.538 [−0.668, −0.408] (333) | −0.383 [−0.485, −0.282] (199) |
| AUC-3 | 13:02 | −0.032 [−0.069, +0.005] (530) | −0.027 [−0.081, +0.026] (332) | −0.039 [−0.084, +0.005] (198) |
| AUC-3 | 13:05 | 0.000 [0.000, 0.000] (533) | 0.000 [0.000, 0.000] (334) | 0.000 [0.000, 0.000] (199) |
| AUC-3 | 13:30 | +0.030 [−0.042, +0.102] (521) | +0.007 [−0.096, +0.109] (328) | +0.070 [−0.017, +0.157] (193) |
| AUC-3 | 14:00 | −0.047 [−0.150, +0.057] (525) | −0.095 [−0.243, +0.052] (330) | +0.036 [−0.088, +0.161] (195) |
| AUC-3 | 14:30 | −0.107 [−0.218, +0.005] (525) | −0.155 [−0.313, +0.002] (328) | −0.026 [−0.171, +0.118] (197) |
| AUC-3 | 14:55 | −0.107 [−0.240, +0.027] (533) | −0.153 [−0.342, +0.036] (334) | −0.029 [−0.196, +0.139] (199) |
| REL-1 | 08:15 | −2.539 [−2.887, −2.192] (275) | −2.916 [−3.357, −2.475] (182) | −1.803 [−2.133, −1.473] (93) |
| REL-1 | 08:29 | −2.658 [−3.015, −2.300] (276) | −3.087 [−3.531, −2.643] (183) | −1.812 [−2.114, −1.510] (93) |
| REL-1 | 08:34 | −0.041 [−0.097, +0.016] (276) | −0.062 [−0.138, +0.015] (183) | 0.000 [−0.068, +0.069] (93) |
| REL-1 | 08:35 | 0.000 [0.000, 0.000] (276) | 0.000 [0.000, 0.000] (183) | 0.000 [0.000, 0.000] (93) |
| REL-1 | 09:00 | −0.065 [−0.260, +0.130] (276) | +0.039 [−0.177, +0.255] (183) | −0.270 [−0.643, +0.102] (93) |
| REL-1 | 09:25 | −0.042 [−0.306, +0.221] (276) | +0.037 [−0.294, +0.367] (183) | −0.197 [−0.613, +0.218] (93) |
| REL-1 | 09:55 | −0.115 [−0.386, +0.156] (276) | −0.030 [−0.347, +0.287] (183) | −0.282 [−0.769, +0.205] (93) |

## Judgment calls and open doubts

| Item | Implementation and consequence |
|---|---|
| Minute label | The close of the 13:05 bar is available at 13:06 NY, and the 14:55 bar closes at 14:56. The release trade uses the closes of the 08:35 and 09:55 bars. Auction S1 uses the closes of 12:59 and 13:02, and REL reactions use the closes of 08:29 and 08:34. The query requests exact timestamps in UTC through each card’s exit bar. |
| Session exclusions | Applied in order of missing session, early close, any `rolled` flag across the five roots, and FOMC `statement`. The extract’s `has_last_hour` flag is the early-close proxy. A late-session data outage could also clear the flag. The FOMC CSV extends past 2018 despite the card’s description. The calendar reader stops at the development cutoff. |
| Dealer-share history | Used the last six earlier nominal 13:00 auctions of the same original term in development. An otherwise qualifying auction on an excluded futures trading day still contributes a historical dealer share. The extract does not timestamp the release of each allocation, so availability by the 13:05 order follows the card. |
| Pooled S2 median | Used 24 earlier auctions with a defined surprise and an eligible session, regardless of later fill availability. Both rows at a simultaneous auction clock use the same strictly earlier history. Equality with the median skips the trade. |
| AUC-3 S1 sample | Applied the six-auction requirement to all AUC-3 rules, consistent with the card’s instruction to skip an auction without six predecessors. Exact zero price reactions are eligible flats with zero P&L, zero cost and no hit. |
| REL-1 sample | Required all four price reactions for classification. A zero is neutral, and S1 requires a nonzero ZN reaction with a true opposite elsewhere on the curve. S2 uses the same agreement decisions and its own ZF fill coverage. |
| Missing bars and execution | A missing required close makes that trade unscored. Each matched pair uses one dated front contract and one session. The OHLCV extract supports close-price marks. Actual fills, spreads and depth at those clocks are unverified. |
| Inference and power | The event series keeps chronological calendar rows, including a concurrent auction pair in the AUC-3 sample. Newey–West uses five event lags. MDE uses the normal approximation `(z₀.₉₇₅ + z₀.₈₀) × sample net SD / √N` at observed N and `4 × events/year`. The projection uses the full 8.5696-year development span and assumes stable event rates, event variance and independent observations for power. |
| P&L and cost gate | Gross is `side × 10,000 × (exit / entry − 1) / duration`. The gross multiple divides aggregate gross by aggregate incurred round-trip cost, so the flat observations have no weight in the cost denominator. |
| Trial intake | The batch card names the central L0 log. The contribution scope puts this worker’s rows in `trials_evt.jsonl` for intake. |

Calendar provenance comes from the extract’s source fields. [Treasury FiscalData auctions](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/) · [TreasuryDirect auction query](https://www.treasurydirect.gov/auctions/auction-query/) · BLS archives for [employment](https://www.bls.gov/bls/news-release/empsit.htm), [CPI](https://www.bls.gov/bls/news-release/cpi.htm), [PPI](https://www.bls.gov/bls/news-release/ppi.htm), [import prices](https://www.bls.gov/bls/news-release/ximpim.htm) and [ECI](https://www.bls.gov/bls/news-release/eci.htm) · [Federal Reserve FOMC archive](https://www.federalreserve.gov/monetarypolicy/fomchistorical2010.htm)

## Reproduction

Run from the repository root with `USTALPHA_DATA_DIR` pointing to the frozen `l0b9` extract.

```sh
uv run --locked python research/signals/L0/codex/evt/screen_evt.py
MYPYPATH=src uv run --locked mypy --strict research/signals/L0/codex/evt/screen_evt.py research/signals/L0/codex/evt/test_screen_evt.py
uv run --locked pytest research/signals/L0/codex/evt/test_screen_evt.py
```

The exact aggregate values and candidate counts are in [results_evt.json](results_evt.json). The [trial log](trials_evt.jsonl) records the script hash, metrics and gates for each candidate.
