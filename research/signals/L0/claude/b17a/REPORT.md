# L0 batch 17 screen (Claude agent C): N1-N5

I screened cards N1-N5 of `research/signals/L0/batch_2026-12-07_b17_sleeves.md` as written, under batch 16's sleeve-track rules.

**Verdict: all five H1s fail L0, and none is a book candidate.** No secondary is significant either: the lowest Holm p is 0.10. Only two H1s, FLYPCA-1 and LIBOIS-1, made money in development with NW t above 1. Both lost money in validation.

| card | dev net/trade | dev t | val net/trade | val t | L0 | book-candidate |
|---|---|---|---|---|---|---|
| N1 FLYPCA-1 | +0.536 | +1.47 | −0.635 | −1.26 | fail | no |
| N2 FOMCCRV-1 | +0.282 | +0.14 | +2.306 | +0.67 | fail | no |
| N3 EQDD-1 | −1.943 | −0.53 | −9.763 | −1.51 | fail | no |
| N4 LIBOIS-1 | +2.986 | +1.08 | −10.243 | −0.96 | fail | no |
| N5 AUCRES-1 | −0.482 | −0.58 | −1.155 | −1.18 | fail | no |

## Files and checks

All files are in `research/signals/L0/claude/b17a/`:
- `screen_b17a.py`. Its docstring holds the rulings, written before any return was computed. A short "post-run notes" block was added after the first run; no ruling changed.
- `test_screen_b17a.py`: 21 known-answer tests, all passing. They cover input timing (an input public at a session's own 15:00 mark trades at the next mark; auction results at 13:02 trade that day; STIR settlements trade the next day), roll exits, PCA weights, the fly z, the N1 state machine (causality and exit rules), the week-end calendar, no-stacking, the ZQ month mapping, rolling z, the STIR cost, and the trade engine.
- `results.json`.
- `trials.jsonl`: 347 rows, run `claude-c-r0-20261207`, samples development and validation, cost ids `desk-v1` (and `tick-v1` for N3 Sb). Every row passes `validate_trial`. 24 rows have status `failed` on purpose: they are share metrics that are undefined when total net is 0 or less.
- Figures: `fig1_cumulative_net.png` and `fig2_net_by_year.png` (H1 only, no price levels).
- `ruff format` and `ruff check` are clean.

**Data and timing:**
- Calendar: 3,141 sessions, 2010-06-08..2022-12-30. All of ZT, ZF, ZN, ZB and UB have a 15:00 mark on each; none were excluded.
- Last date read per source: rates_1m (five roots), GSW, ES, EFFR, the GE/SR3/ZQ strip all end 2022-12-30. FOMC calendar 2022-12-14. Auctions 2022-12-28. EOM-1 ledger 2022-06-30. Nothing from 2023 on was read, and the script asserts it.

**Round trips at USD 3k DV01 per leg:**
- N1 fly: 0.142 bp at unit wings; the mean actual round trip is 0.10 bp.
- N2 ZB/ZF: 0.069 bp.
- N3 ZT/ZN: 0.090 bp. N3 red pack (`tick-v1`): 0.60 bp.
- N4 ZN: 0.054 bp.
- N5: ZT 0.036, ZF 0.040, ZN 0.054, ZB 0.030 bp.

## Rulings that matter

- **Entry timing (R2):** a signal computed from a session's own 15:00 mark trades at the next session's mark. Cards N2 and N3 say "from that day's 15:00 mark"; the batch-16 rule (execute strictly after the input is public) took precedence.
- **Rolls:** if any leg rolls before the planned exit, the whole trade exits at the last mark before the roll.
- **Windows:** each trade belongs to the window of its decision date (the ledger v1.1 convention).
- **EOM-1 correlation:** decided on pooled development + validation sessions; each window is also shown.
- **N4 month mapping:** the three ZQ months with the most days inside the GE reference period. That is M+1..M+3 on 82% of days and M..M+2 on 18% (corrected in the post-run note).
- **N4 validation:** decisions stop at the strip switch, 2022-06-06. That leaves 3.4 years, so validation was judged normally.
- **Christmas Eve:** two auctions (2018-12-24, 2019-12-24) fell on early closes with no 14:xx bar. They entered at the next mark.

## N1 FLYPCA-1: PCA fly 5s10s30s (ZF/ZN/UB)

- **Signal:** the first decision is 2011-06-13. Median weights at entry were ZF −0.78, ZN +1, UB −0.35.
- **Development exits:** time 24, target 14, roll 8, stop 5.

| | dev | val |
|---|---|---|
| trades | 51 | 34 |
| gross / net per trade (bp) | +0.638 / +0.536 | −0.533 / −0.635 |
| daily NW t (net) | +1.47 | −1.26 |
| Sharpe | +0.48 | −0.62 |
| gross / round trip | 6.2× | −5.3× |
| turnover | 6.7 trades/yr, 29 units/yr, in position 34% | 8.9 trades/yr, 38 units/yr, 41% |
| top-5 share of net | 82% | undefined (net < 0) |
| EOM-1 correlation | +0.013 | +0.012 (pooled +0.013) |

- **By year (net bp):** 2011 +9.2, 2012 −2.6, 2013 −7.6, 2014 +5.9, 2015 +8.3, 2016 +8.0, 2017 +5.5, 2018 +1.5 | 2019 +3.5, 2020 +8.2, 2021 −11.2, 2022 −22.1.
- **Sub-periods (dev, net bp):** 2010-12 +6.5, 2013-15 +6.6, 2016-18 +15.0.
- **Long/short:**
  - Buy belly: dev 24 trades, +0.67 bp each; val 11 trades, −0.58.
  - Sell belly: dev 27 trades, +0.42; val 23 trades, −0.66.
- **Level beta:** −0.02 in dev and −0.05 in val, so the fly is close to level-neutral.
- **L0 gates:**
  - t 1.47 is below 2.0: fail.
  - Sub-periods 3 of 3 positive: pass.
  - Gross 6.2× round trip: pass.
  - MDE 0.92 is above the dev mean 0.54: fail.
- **Admission:**
  - Pass: dev mean > 0, dev t ≥ 1, dev mean without five best days > 0 (+0.005), dev year share 34%, correlation.
  - Fail: val mean < 0, val mean without five best days < 0, val year share undefined.
- **Secondary (a), 2s5s10s:** dev net −0.062 bp, t −0.19 (Holm p 0.85). Val net +0.658, t +1.23.

## N2 FOMCCRV-1: post-FOMC 5s30s

- **Events:** 100 scheduled statements. The three before the calendar start were dropped, and no change spanned a roll.
- **Signal:** |ZT change| ≥ 3 bp on 43% of statements. 43 trades fired: 19 hawkish, 24 dovish.

| | dev | val |
|---|---|---|
| trades | 27 | 16 |
| gross / net per trade | +0.351 / +0.282 | +2.375 / +2.306 |
| NW t | +0.14 | +0.67 |
| Sharpe | +0.04 | +0.31 |
| gross / round trip | 5.1× | 34× |
| turnover | 3.2 trades/yr, in position 24% | 4.1 trades/yr, 30% |
| top-5 share of net | 997% | 136% |
| EOM-1 correlation | +0.005 | +0.081 (pooled +0.029) |

- **By year:** 2010 +40.0, 2011 −21.1, 2013 −9.2, 2014 +9.7, 2015 −2.3, 2016 −18.9, 2017 +5.9, 2018 +3.5 | 2019 +25.7, 2020 −6.2, 2021 +8.5, 2022 +8.8.
- **Sub-periods (dev):** 2010-12 +18.9, 2013-15 −1.8, 2016-18 −9.4.
- **Long/short:**
  - Flatteners: dev 12, −3.04 bp each; val 7, +7.53.
  - Steepeners: dev 15, +2.94; val 9, −1.76.
  - The two sides switch sign between the windows.
- **L0 gates:** t fail; sub-periods fail (1 of 3 positive); gross 5.1× pass; MDE 5.8 is above 0.28, fail.
- **Admission:**
  - Pass: dev mean > 0, val mean > 0, correlation.
  - Fail: dev t 0.14; the mean without the five best days is below zero in both windows; 2010 holds 526% of dev net; 2019 holds 70% of val net.
- **Secondary (a), 6 bp:** dev net +4.746 bp on 10 trades, t +1.65 (Holm p 0.10). Val net −0.835 on 7 trades.

## N3 EQDD-1: ES drawdown 2s10s steepener

- **Signal:** 55 signal weeks out of 656, and 18 of them are in 2022. 21 trades after no-stacking.

| | dev | val |
|---|---|---|
| trades | 11 | 9 |
| gross / net per trade | −1.853 / −1.943 | −9.672 / −9.763 |
| NW t | −0.53 | −1.51 |
| Sharpe | −0.17 | −0.68 |
| gross / round trip | −20.5× | −107× |
| turnover | 1.5 trades/yr, in position 7% | 2.5 trades/yr, 18% |
| top-5 share | undefined | undefined |
| EOM-1 correlation | −0.063 | +0.013 (pooled −0.025) |

- **By year:** 2011 +16.4, 2012 −15.7, 2014 +8.1, 2015 +4.5, 2016 −18.3, 2018 −11.6 | 2019 −7.7, 2020 +13.7, 2022 −93.9.
- **Sub-periods (dev):** 2010-12 +0.7, 2013-15 +12.6, 2016-18 −29.9.
- **Sides:** steepener only.
- **Level beta:** +0.54 per bp of ZN in dev (correlation 0.82). This "curve" trade behaves mainly like a duration trade. In 2022 the front end sold off with stocks, and the steepener lost.
- **L0 gates:** t fail; sub-periods pass (2 of 3); gross < 0, fail; MDE 9.8 fail.
- **Admission:** fails every check except correlation.
- **Secondaries:**
  - (a) EFFR ≥ 1% gate: 3 dev trades, net −5.43, t −1.71 (Holm p 0.18).
  - (b) Red pack (`tick-v1`): dev net +3.79 on 11 trades, t +0.73 (Holm p 0.46). Val net −14.09.

## N4 LIBOIS-1: Eurodollar minus ZQ stress → ZN long

- **Spread:** defined on 3,015 days, mean 21.7 bp, sd 10.8 bp. First z on 2011-06-03.
- **Signal:** z ≥ 2 on 12% of days. 37 trades after no-stacking; 2 more were not placed because the contract rolled the session after entry.

| | dev | val (to 2022-06-06) |
|---|---|---|
| trades | 29 | 6 |
| gross / net per trade | +3.040 / +2.986 | −10.188 / −10.243 |
| NW t | +1.08 | −0.96 |
| Sharpe | +0.32 | −0.50 |
| gross / round trip | 56× | −187× |
| turnover | 3.9 trades/yr, in position 13% | 2.2 trades/yr, 7% |
| top-5 share | 166% | undefined |
| EOM-1 correlation | +0.042 | −0.004 (pooled +0.027) |

- **By year:** 2011 +36.2, 2012 −4.8, 2013 +18.1, 2015 +14.6, 2016 +48.2, 2018 −25.7 | 2019 −2.4, 2020 −22.9, 2022 −36.1.
- **Sub-periods (dev):** +31.4 / +32.6 / +22.6.
- **Sides:** long only. The level beta is −1.0 by construction (an outright ZN long), so this is pure duration timing.
- **L0 gates:** t fail; sub-periods pass; gross pass; MDE 7.7 is above 3.0, fail.
- **Admission:**
  - Pass: dev mean > 0, dev t ≥ 1, dev mean without five best days > 0 (+0.005), correlation.
  - Fail: val mean < 0, val mean without five best days < 0, 2016 holds 56% of dev net (limit 40%), val share undefined.
- **Secondary (a), z ≥ 1.5:** dev net +3.15 on 38 trades, t +1.35 (Holm p 0.18). Val net −5.06.

## N5 AUCRES-1: auction dealer share

- **Auctions:** 596 in the window: 2y 142, 5y 150, 10y 153, 30y 151.
- **Signal:** 231 fired, 85 short and 146 long.

| | dev | val |
|---|---|---|
| trades | 155 | 76 |
| gross / net per trade | −0.442 / −0.482 | −1.114 / −1.155 |
| NW t | −0.58 | −1.18 |
| Sharpe | −0.19 | −0.51 |
| gross / round trip | −11× | −27× |
| turnover | 18 trades/yr, 36 units/yr, in position 29% | 19 trades/yr, 27% |
| top-5 share | undefined | undefined |
| EOM-1 correlation | +0.007 | +0.096 (pooled +0.031) |

- **By year:** 2010 −44.4, 2011 −19.9, 2012 +40.5, 2013 +41.1, 2014 −42.9, 2015 +63.4, 2016 −9.4, 2017 +14.2, 2018 −91.4 | 2019 −21.0, 2020 −17.8, 2021 +8.2, 2022 −57.2.
- **Sub-periods (dev):** −23.8 / +61.6 / −86.6.
- **Long/short:**
  - Long (low dealer share): dev 89 trades, +1.02 bp each; val 57, −0.47.
  - Short (high dealer share): dev 66, −2.50; val 19, −3.23. The card's main claim, shorting the tenor when dealers are stuck, loses in both windows.
- **By tenor (dev, information only):** 2y −2.04, 5y −0.53, 10y +0.43, 30y +0.23 bp per trade.
- **L0 gates:** all four fail.
- **Admission:** all fail except correlation.
- **Secondary (a), 10-session hold:** dev net +0.746, t +0.74 (Holm p 0.46). Val net +0.934, t +0.61. It is positive in both windows but weak, and still fails admission: dev t is below 1, the val mean without the five best days is below zero, and 2015 holds 70% of dev net.

## Rows for research/trials.csv

```
2026-12-07,FLYPCA-1,L0 batch 17 N1 (Claude agent C),"PCA3 fly ZF/ZN/UB (252-session PCA, belly ZN=1), 126-session cum-level z; |z|>=1.75 buy/sell belly; exit |z|<=0.25, |z|>=3.5 or 20 sessions; weights frozen; 3k DV01 belly; desk-v1",yield bp per trade,<=20 sessions,,,0.536,0.48,"51 dev trades 2011-06..2018-12; 34 val",L0,rejected,"dev net t 1.47 (3/3 sub-periods +, gross 6.2x RT, MDE 0.92 > 0.54); val net -0.635 t -1.26; book: val mean<0; EOM-1 r +0.01; Sa 2s5s10s dev t -0.19 Holm 0.85"
2026-12-07,FOMCCRV-1,L0 batch 17 N2 (Claude agent C),"scheduled FOMC: ZT 15:00 change >=+3bp -> 5s30s flattener (long ZB short ZF), <=-3bp steepener, next-session mark, 19 sessions; 3k DV01 per leg; desk-v1",yield bp per trade,19 sessions,,,0.282,0.04,"27 dev trades; 16 val",L0,rejected,"dev net t 0.14; only 2010-12 positive; 2010 = 526% of dev net; MDE 5.8; val net +2.31 t 0.67; flattener/steepener signs flip across windows; Sa 6bp dev t 1.65 Holm 0.10, val -0.84; EOM-1 r +0.03"
2026-12-07,EQDD-1,L0 batch 17 N3 (Claude agent C),"ES 21-session return <=-5% at week's last session -> 2s10s steepener (long ZT short ZN) next mark, 20 sessions, no stacking; 3k DV01 per leg; desk-v1",yield bp per trade,20 sessions,,,-1.943,-0.17,"11 dev trades; 9 val",L0,rejected,"dev net t -0.53; val net -9.76 t -1.51 (2022 -94 bp); level beta +0.54 (a duration trade); Sa EFFR>=1% 3 dev trades t -1.71 Holm 0.18; Sb red pack tick-v1 dev t 0.73 Holm 0.46, val -14.1; EOM-1 r -0.02"
2026-12-07,LIBOIS-1,L0 batch 17 N4 (Claude agent C),"front ED implied rate minus mean ZQ of the 3 months with most reference days, 252-session z >= 2 -> ZN long 10 sessions, no stacking; GE to 2022-06-06; 3k DV01; desk-v1",yield bp per trade,10 sessions,,,2.986,0.32,"29 dev trades 2011-2018; 6 val",L0,rejected,"dev net t 1.08 (3/3 sub-periods +, gross 56x RT, MDE 7.7 > 3.0); 2016 = 56% of dev net; val net -10.2 t -0.96; Sa z>=1.5 dev t 1.35 Holm 0.18, val -5.06; EOM-1 r +0.03"
2026-12-07,AUCRES-1,L0 batch 17 N5 (Claude agent C),"2/5/10/30y nominal auctions: dealer share z vs previous 12 of tenor; z>=1 short / z<=-1 long the tenor future (ZT/ZF/ZN/ZB) at the auction day's mark, 5 sessions; 3k DV01; desk-v1",yield bp per trade,5 sessions,,,-0.482,-0.19,"155 dev trades; 76 val",L0,rejected,"dev net t -0.58; shorts -2.50 bp/trade dev, -3.23 val; val net -1.16 t -1.18; Sa 10-session hold dev t 0.74 Holm 0.46, val +0.93 t 0.61; EOM-1 r +0.03"
```
