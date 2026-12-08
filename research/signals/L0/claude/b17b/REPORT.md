# L0 batch 17 screen (Claude agent D): N6-N9

I screened cards N6-N9 of `research/signals/L0/batch_2026-12-07_b17_sleeves.md` as written. I used the shared harness `src/ustalpha/screen/` under batch 16's sleeve-track rules.

**Verdict: all four H1s fail L0, and none is a book candidate.**

QTRBILL-1 is the only near miss. In development it passes three of the four main L0 gates: t +2.49, sub-period signs, and gross at least 3x the round trip. It fails only the validation MDE gate: 3.19 bp against a development mean of 2.88 bp. In validation it earns about zero, and its correlation with EOM-1 is 0.41. No secondary is admitted. The lowest Holm p is 0.047 (QTRBILL-1's white pack), but secondaries are never admitted on their own.

| card | dev net bp/trade (NW t) | val net bp/trade (NW t) | L0 | book-candidate |
|---|---|---|---|---|
| N6 BEMOM-1 | +0.950 (+0.61) | −0.744 (−0.26) | fail (t, MDE) | no (validation loses) |
| N7 NFPREV-1 | −1.035 (−0.46) | +4.766 (+0.81) | fail (all gates) | no (development loses) |
| N8 HOLI-1 | −0.509 (−0.94) | −0.097 (−0.11) | fail | no (loses in both windows) |
| N9 QTRBILL-1 | +2.881 (+2.49) | +0.071 (+0.03) | fail (MDE only) | no (EOM-1 r 0.41; concentration) |

## Files and checks

All files are in `research/signals/L0/claude/b17b/`:
- `screen_b17b.py`. Its docstring holds the rulings, written before any return was computed. No ruling changed after the run.
- `test_screen_b17b.py`: 12 known-answer tests, all passing. They cover:
  - the noon stamp executing at that session's mark, for Treasury and STIR legs;
  - a breakeven public at 16:15 New York trading the session after;
  - breakeven z sign and side, and that the z uses no future rows;
  - the payroll fade: it enters the next session, trades against the move, and its sd excludes the event day;
  - the holiday rule: holiday halts are kept; early closes and vendor gaps are dropped;
  - the pre-holiday and quarter-end entry sessions;
  - no stacking, and the Holm adjustment.
- `results.json`: per-variant summaries, the harness JSON and diagnostics (event counts, skips, the derived holiday list).
- `trials.jsonl`: 712 rows, run `claude-d-r0-20261207`, cost ids `desk-v1` (and `tick-v1` for the white pack).
  - Every row passes `validate_trial`.
  - 23 rows are written as `failed` on purpose: they are undefined values, such as shares when the total net is 0 or less.
- `fig1_cumulative_net.png` and `fig2_net_by_year.png`: H1 only, no price levels.
- `ruff format` and `ruff check` are clean. pytest passes.

**Data read:** nothing from 2023 on was read, and the script asserts it.
- Last date read: rates_1m ZT/ZN/ZB 2022-12-30; ZN bars 2022-12-30; T10YIE and T5YIE `available_at` 2022-12-30; payrolls 2022-12-02; CPI 2022-12-13.
- The STIR pack is read through the harness reader, which has its own window guard.

## Rulings that matter

- **Engine:** the harness conventions, unchanged. A position in force at a window's first mark is entered there, and every window closes flat. Rolls are carried at the roll mark (one exit and one entry order).
- **Entry clock (the b17a ruling):** a signal computed from a session's own 15:00 mark trades at the next session's mark. This binds N7, whose card says "from that day's 15:00 mark".
- **Breakevens:** each value trades at the first mark after its `available_at`. That is the next federal business day at 16:15 New York, so the trade is two sessions after the value's date.
- **Targets:** each card builds the units held after every mark of its root. Each decision is stamped 12:00 New York of the execution session. For N6 and N7 the run asserts that every entry stamp comes after its input was public.
- **No stacking for N6 and N7** (the b17a N3/N4 convention): a signal whose entry falls at or before the open trade's exit session is ignored.
- **N7 sd:** the 60 most recent defined 15:00 changes before the event day. The day itself is excluded from its own yardstick.
- **N8 holidays:** the repo has no SIFMA calendar, so I used the fallback you gave, with filters.
  - Rule: a weekday with no ZN 15:00 mark, and no bars that day or a last bar at 12:45-13:00 New York (the holiday halt), and on the CBOT rule calendar (`roll2.cbot_holidays`) or 2018-12-05.
  - Result: 109 days. That is the rule calendar minus three Good Friday early closes, plus 2018-12-05.
  - The filters drop the vendor gap on payroll day 2014-10-03.
  - **Gap to SIFMA:** Columbus Day, Veterans Day and 2012-10-30 (Sandy) are missing. SIFMA closed on those days but CME traded.
  - 2019-01-01 (development) and 2023-01-02 (validation) are dropped, because deriving them would need data past the window end.
- **N9:** E is the last ZT session of the quarter-end month. The white pack secondary trades the STIR settlements on the same dates.

## N6 BEMOM-1: 10-year breakeven momentum → ZN

- 33% of breakeven rows give a signal.

| | dev | val |
|---|---|---|
| trades | 107 | 51 |
| gross / net per trade (bp) | +1.012 / +0.950 | −0.681 / −0.744 |
| daily NW t (net) | +0.61 | −0.26 |
| Sharpe | +0.21 | −0.13 |
| gross / round trip | 18.6× | −12.5× |
| in position | 50% | 51% |
| top-5 share of net | 146% | undefined (net < 0) |
| EOM-1 correlation (admission) | +0.016 | |

- **By year (net bp):** 2010 −2.2, 2011 −130.7, 2012 +3.3, 2013 −25.6, 2014 +13.3, 2015 +97.2, 2016 +151.1, 2017 −26.4, 2018 +21.7 | 2019 −53.3, 2020 +71.3, 2021 −2.9, 2022 −53.0.
- **Sub-periods (dev, net bp):** 2010-12 −129.6, 2013-15 +84.9, 2016-18 +146.4.
- **Long/short:**
  - Long ZN (breakevens falling): dev 58 trades, +2.58 bp each; val 26, −0.21.
  - Short ZN (breakevens rising): dev 49, −0.98; val 25, −1.30. The short side loses in both windows.
- **L0 gates:**
  - t 0.61 is below 2.0: fail.
  - Sub-periods 2 of 3 positive: pass.
  - 2016-18 positive: pass.
  - Gross 18.6× round trip: pass.
  - MDE 4.39 is above the dev mean 0.95: fail.
- **Admission:**
  - Pass: dev mean > 0, dev mean without five best days > 0, correlation.
  - Fail: val mean < 0; dev t 0.63; val mean without five best days < 0; 2016 holds 149% of dev net; val share undefined.
- **Secondary (a), 5-year breakeven:** dev −0.297, t −0.20. Val +1.511, t +0.57. Holm p 1.0 for both.

## N7 NFPREV-1: payroll-day fade

- **Events:** 102 employment reports in development.
  - 3 had no 15:00 mark and were skipped: 2012-04-06 and 2015-04-03 (Good Friday early closes) and 2014-10-03 (vendor gap). In validation, 2021-04-02 was skipped for the same reason.
  - 2 had too short a history.
  - 16 fired in development.

| | dev | val |
|---|---|---|
| trades | 16 | 8 |
| gross / net per trade | −0.981 / −1.035 | +4.820 / +4.766 |
| NW t | −0.46 | +0.81 |
| Sharpe | −0.15 | +0.43 |
| gross / round trip | −18× | 89× |
| in position | 3.7% | 4.0% |
| EOM-1 correlation | 0.00 | |

- **By year:** 2011 −4.9, 2012 −6.6, 2013 +23.8, 2014 −4.2, 2015 −4.0, 2016 −11.0, 2018 −9.7 (2010 and 2017 had no trade) | 2019 −5.8, 2020 +18.9, 2021 −2.6, 2022 +27.7.
- **Sub-periods (dev):** −11.5 / +15.6 / −20.6.
- **Long/short:**
  - Long (fading a yield rise): dev 11, +0.65 bp each; val 5, −3.87.
  - Short: dev 5, −4.75; val 3, +19.15.
  - The sides flip sign between windows. Validation rests on three trades.
- **L0 gates:** all four fail. The MDE is 6.83.
- **Admission:**
  - Pass: val mean > 0, correlation.
  - Fail: dev mean < 0; dev t −0.46; the mean without the five best days is below zero in both windows; dev share undefined; val share 73%.
- **Secondary (a), CPI days:** dev 10 trades, +1.965, t +0.82 (Holm p 0.82). Val 5 trades, +2.33, t +0.70. It fails admission: dev t below 1, the means without the five best days are negative, and year shares are 53% (dev) and 112% (val).

## N8 HOLI-1: pre-holiday ZN long

- Holidays: 74 in development, 35 in validation (34 traded there; the 2019-01-01 trade enters in December 2018).

| | dev | val |
|---|---|---|
| trades | 74 | 34 |
| gross / net per trade | −0.455 / −0.509 | −0.043 / −0.097 |
| NW t | −0.94 | −0.11 |
| Sharpe | −0.32 | −0.06 |
| gross / round trip | −8.4× | −0.8× |
| in position | 3.5% | 3.4% |
| EOM-1 correlation | +0.09 | |

- **By year:** 2010 −31.6, 2011 +6.8, 2012 +5.1, 2013 −17.1, 2014 −14.1, 2015 −0.9, 2016 −12.6, 2017 +8.1, 2018 +18.6 | 2019 −12.6, 2020 −2.2, 2021 +2.0, 2022 +9.4.
- **Sub-periods (dev):** −19.7 / −32.1 / +14.1.
- **Sides:** long only.
- **L0 gates:** only "2016-18 positive" passes. The MDE is 1.62.
- **Admission:** fails every check except correlation.
- **Secondary (a), ZB:** dev −0.238, t −0.42. Val −0.242, t −0.29. Holm p 0.70.

## N9 QTRBILL-1: quarter-end ZT long, E−5 to E

| | dev | val |
|---|---|---|
| trades | 35 | 16 |
| gross / net per trade | +2.917 / +2.881 | +0.107 / +0.071 |
| NW t | +2.49 | +0.03 |
| Sharpe | +0.88 | +0.01 |
| gross / round trip | 81× | 3.0× |
| in position | 8.2% | 8.0% |
| top-5 share | 71% | 2,805% |
| hit rate / median trade | 71% / +2.8 bp | 62% / +1.0 bp |
| EOM-1 correlation | 0.41 (MTM), 0.31 (booked) | |

- **By year:** 2010 +10.1, 2011 −19.3, 2012 +8.0, 2013 +7.2, 2014 +12.9, 2015 +15.0, 2016 +46.1, 2017 −4.3, 2018 +25.1 | 2019 +11.4, 2020 +9.4, 2021 −3.8, 2022 −15.9.
- **Sub-periods (dev):** −1.2 / +35.1 / +66.9.
- **Sides:** long only.
- **Largest trades:**
  - Dev best: 2016-06-23..06-30 (Brexit) +21.8 bp, 2018-12-20..12-31 +19.2, 2016-03 +15.7.
  - Val: 2022-12 −24.0 and 2022-06 +14.4, so 2022 dominates validation.
- **L0 gates:**
  - t 2.49: pass.
  - Sub-periods 2 of 3 positive: pass.
  - 2016-18 positive: pass.
  - Gross 81× round trip: pass.
  - MDE 3.19 is above the dev mean 2.88: fail.
- **Admission:**
  - Pass: dev mean > 0; val mean > 0 (+0.001 bp/day); dev t 2.49; dev mean without five best days > 0 (+0.022).
  - Fail: val mean without five best days −0.065; 2016 holds 46% of dev net (limit 40%); validation's year share is undefined in practice (1005%); correlation with EOM-1 is 0.41.
- The EOM-1 correlation is structural: this is a month-end duration long, held in ZT, in three of every twelve months.
- **Secondary (a), white pack (`tick-v1`):** dev 35 trades, gross +2.13, net +1.53, t +1.99 (raw p 0.047, Holm p 0.047). Val 16 trades, +1.36, t +0.69. It fails admission: val mean without five best days −0.034, 2016 holds 52% of dev net, and the EOM-1 correlation is 0.31.
- **H1 Holm p:** 0.025 (raw 0.013).

## Rows for research/trials.csv

```
2026-12-07,BEMOM-1,L0 batch 17 N6 (Claude agent D),"FRED T10YIE at available_at (next fed business day 16:15 NY); 21-row change z over 252 (current incl.); z>=+1 ZN short, z<=-1 ZN long, first mark after publication, 10 sessions, no stacking; 3k DV01; desk-v1; harness",yield bp per trade,10 sessions,,,0.950,0.21,"107 dev trades; 51 val",L0,rejected,"dev net t 0.61 (sub-periods -130/+85/+146, gross 18.6x RT, MDE 4.39 > 0.95); 2016 = 149% of dev net; shorts lose both windows; val net -0.74 t -0.26; Sa 5y BE dev t -0.20 Holm 1.0, val +1.51; EOM-1 r +0.02"
2026-12-07,NFPREV-1,L0 batch 17 N7 (Claude agent D),"employment day ZN 15:00 dy vs sd of 60 prior sessions; |dy|>=2 sd -> fade (yield up -> long) at next session's mark, 5 sessions; 3k DV01; desk-v1; harness",yield bp per trade,5 sessions,,,-1.035,-0.15,"16 dev trades of 102 reports (3 no-mark days skipped); 8 val",L0,rejected,"dev net t -0.46; sub-periods -11.5/+15.6/-20.6; long/short signs flip across windows; val net +4.77 t 0.81 on 8 trades; Sa CPI dev t 0.82 Holm 0.82, val +2.33; EOM-1 r 0.00"
2026-12-07,HOLI-1,L0 batch 17 N8 (Claude agent D),"ZN long from mark two sessions before each full close to last session's mark (1 session); closes derived: no ZN mark + no bars or 12:45-13:00 halt + CBOT rule holiday or 2018-12-05 (no SIFMA calendar in repo; Columbus/Veterans not included); 3k DV01; desk-v1; harness",yield bp per trade,1 session,,,-0.509,-0.32,"74 dev trades; 34 val",L0,rejected,"dev net t -0.94; sub-periods -19.7/-32.1/+14.1; val net -0.10 t -0.11; Sa ZB dev t -0.42 Holm 0.70, val -0.24; EOM-1 r +0.09"
2026-12-07,QTRBILL-1,L0 batch 17 N9 (Claude agent D),"ZT long from mark of E-5 to mark of E, E = last ZT session of Mar/Jun/Sep/Dec; 3k DV01; desk-v1; harness",yield bp per trade,5 sessions,,,2.881,0.88,"35 dev trades; 16 val",L0,rejected,"dev net t 2.49, sub-periods 2/3 +, gross 81x RT, but MDE 3.19 > 2.88 (fails L0 on MDE only); 2016 = 46% of dev net (Brexit week +21.8); val net +0.07 t 0.03 (2022 -15.9); EOM-1 r 0.41 (structural month-end overlap); Sa white pack tick-v1 dev t 1.99 Holm 0.047, val +1.36 t 0.69, fails admission (val ex-best5, 2016 52%, r 0.31)"
```
