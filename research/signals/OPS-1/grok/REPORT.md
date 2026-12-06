# OPS-1 · Grok round 1 (`grok-r1-20261206`)

Pre-registered gates 1–3 pass on the desk cost at USD 3k DV01 per leg. The holdout was not run. `validated` is not claimed. The same trades lose money under the one-tick stress, development is mostly the ultra bond against the classic bond, and validation’s pair mean falls to 0.028 bp once 2021 is left out.

## (a) What I did, and every deviation

`study.py` follows `research/signals/OPS-1/README.md` including Amendments 1–3 and `PROCESS.md` sections 2b and 3. Coupon purchases and sales with par accepted of at least USD 100 million are mapped to ZT, ZF, ZN, TN (from 2016-01-11), ZB and UB. A future is covered when its shortest deliverable date sits inside the operation’s maturity range. That date is the first calendar day of the front contract’s delivery month plus the CME minimum term (1y9m, 4y2m, 6y6m, 9y5m, 15y, 25y). The delivery month is the expiration month. In this extract that month matches the contract-code letter on every futures row.

The hedge is the nearest uncovered future by absolute minimum-term gap. Ties take the shorter term. Mixed directions on one future skip that future. None occurred. The exit clock is the latest `closeTime` among the operations that cover the future. Both legs use the contract that is front on the operation session, for the entry and the exit, so a return stays on one contract. The entry is the 15:00 mark of the last prior session that has one: the close of the 14:59 New York bar, or the last positive bar from 14:00 to 14:59. There is no cap on how far back that session is (C1). The longest walk was 3 sessions, and the two legs always entered on the same session. The exit is the close of the bar that starts one minute before the window ends, or the last positive bar in the 15 minutes before that. One ZN future-day had no exit bar and is listed, not traded. 984 of 985 hedged purchases were priced.

Yield-bp P&L of one unit long is `(exit − entry) / entry × 10,000 / D` with the CRV-1 durations (Amendment 1). The pair is `direction × (r_F − r_G)`. The desk cost is four orders of USD 3k DV01, two per leg, each root at its own cost. A weight `w` pays `4|w|` orders. The stress is one tick plus USD 2.50 per contract per round trip on both legs, with the contract count set at that leg’s own entry price so the leg is USD 3k DV01, and with the tick of that instrument id, symbol and session. The extract’s `contract_multiplier` is the Databento int32 sentinel, so face value is the CME face in `ustalpha.units` (ZT USD 200,000, the others USD 100,000). ZT has two ticks in the instrument table, 1/128 and 1/256. Each contract uses its own.

The daily Newey–West t uses every eligible operation day. A day with no pair is zero. That is 764 development days and 405 validation days, the counts named in Amendment 2. The lag is `max(floor(4 (T/100)^(2/9)), 2)`. Development and validation are never pooled. Cuts are not estimated inside a later window. Secondary 4 uses only earlier operations.

Deviations and readings, all disclosed in `results.json`:

- Secondary 4 keeps the original clip to [0.25, 2] units. Amendment 2 replaced the normaliser (median par of at least 10 earlier operations covering the same future) and left the clip in place. The numerator is the sum of par accepted on the operations that cover F that day. Par is published after the close, so S4 is a size diagnostic, as Amendment 1 says.
- The overnight and intraday parts divide both segments by the entry price, so they add up to the pair gross. Every H1 pair had an 08:59 mark or an 08:45–08:58 fallback. The gap versus the full gross is under 10⁻¹⁴ bp.
- Front-switch pairs are those whose traded contract was not the front contract on the entry session. There are 23 (11 development, 12 validation). Amendment 2’s phrase “the 18 front-switch pairs” is round 1’s count under its reading. This study reports 23 and the result without them.
- Per-pair stress is omitted from the public pair rows. The tick formula identifies the entry price. Means are reported.
- The SUP-1 correlation is unavailable. The monthly supply table is not in the OPS-1 extract, and no proxy was substituted.
- Amendment 3’s different-sector report reprices each H1 purchase template (F, G) long F short G on other days in the same window when the Fed bought some future and no operation covered F or G. The exit is that day’s latest purchase close.
- The path figure is the mean cumulative gross on pairs that have every 5-minute mark from 90 minutes before the close to 90 minutes after (293 development, 373 validation). The landmarks use the full pair sample. The next session’s 15:00 stays on the same contract and is left out when that contract has no mark.
- Matched dates may fall a few days outside the window. The desk cost cancels, so excess net equals excess gross. The daily excess t puts a zero on an eligible day with no matched pair. The gate uses the per-pair mean. On average 1.70 of the four candidate dates were sessions with no coupon operation of any size.
- Holm p-values are one-sided normal tails of the Newey–West t. The annualised Sharpe multiplies the operation-day Sharpe by the square root of operation days per year, measured from the first operation day to the last. It is not a 252-day Sharpe.
- Secondary 3’s “share of sales” counts negative direction. After the reversal, purchases are negative, so that share is near 1. It is not a count of Fed sales.
- One exclusion reason is prefixed twice (`ZN:ZN:no_exit_bar`). The row is the single missing exit.

Every Treasury row is either mapped into a traded pair or listed once with a reason: 1,592 = 935 mapped + 657 exclusions. Corrupting every price after each exit left all 1,968 entry and exit marks unchanged. Changing par accepted left the H1 map unchanged and moved the S4 weights. The development gross standard deviation is 1.25 bp, against the pre-registration’s prior of about 2 bp for a hedged pair.

## (b) Results, and each kill criterion

Decision cost `desk-v1`, stress `tick-v1`, USD 3k DV01 per leg. Seven variants are counted: H1 and S1–S6. The benchmark, the stress, the by-year and by-future splits, and the diagnostics are reported and not counted. Deflated Sharpe uses those seven development daily series.

### H1

| | Development | Validation |
|---|---:|---:|
| Eligible operation days | 764 | 405 |
| Days with a pair | 515 | 368 |
| Pairs | 532 | 452 |
| Share of sales | 2.8% (15 pairs) | 0 |
| Mean gross bp per pair | 0.268 | 0.199 |
| Mean desk-net bp per pair | 0.185 | 0.115 |
| Mean stress-net bp per pair | −0.104 | −0.150 |
| Mean desk-net bp per day | 0.129 | 0.129 |
| Newey–West t (lag) | 3.65 (6) | 1.67 (5) |
| Stress-net daily t | −2.09 | −2.33 |
| Pair hit rate | 59.0% | 52.9% |
| Day hit rate, zeros included | 39.9% | 48.1% |
| Annualised Sharpe, operation days | 1.24 | 1.02 |
| Operation days per year | 105 | 158 |
| USD per pair, at USD 3k per leg | 554 | 346 |
| USD per operation day | 386 | 387 |

The day hit rate counts a zero day as a miss. About a third of development operation days have no tradable pair.

Concentration, development daily net: best day 2010-09-01 at +6.31 bp, worst day 2010-11-04 at −8.74 bp. The mean without the best day is 0.121 bp and without the worst day is 0.140 bp, against 0.129 bp. Leave-one-year-out t stays between 3.07 and 3.66. Leaving out 2010, the strongest year (pair net 0.756 bp on 38 pairs), leaves a daily t of 3.07.

| Year | Days | Pairs | Net bp per pair | Daily t |
|---|---:|---:|---:|---:|
| 2010 | 48 | 38 | 0.756 | 2.17 |
| 2011 | 159 | 105 | 0.228 | 1.83 |
| 2012 | 211 | 141 | 0.116 | 1.24 |
| 2013 | 200 | 144 | 0.129 | 1.74 |
| 2014 | 138 | 98 | 0.107 | 1.44 |
| 2016 | 4 | 3 | −0.067 |  |
| 2017 | 4 | 3 | 0.161 |  |
| 2019 | 37 | 26 | −0.329 | −1.39 |
| 2020 | 171 | 214 | 0.075 | 0.71 |
| 2021 | 176 | 189 | 0.237 | 2.45 |
| 2022 | 21 | 23 | −0.005 | −0.02 |

2015 and 2018 have no eligible operation day. Validation leave-one-year-out t runs from 0.30 (2021 left out) to 2.00 (2019 left out). The 263 validation pairs outside 2021 average 0.028 bp net. Kill 2 is the full-window mean, which is positive. The confirmation is 2021.

Overnight gross is 0.141 bp in development and 0.118 bp in validation. Intraday gross, from the 08:59 mark to the exit, is 0.128 bp and 0.081 bp. In the early sample the move is already partly in place before the New York morning, and there is a further move into the close.

Purchased future, desk net bp per pair (daily t on the days that future traded):

| Future | Dev pairs | Dev net | Dev t | Val pairs | Val net | Val t |
|---|---:|---:|---:|---:|---:|---:|
| ZT | 27 | −0.056 | −0.10 | 63 | 0.210 | 0.75 |
| ZF | 55 | 0.217 | 1.24 | 60 | 0.393 | 2.94 |
| ZN | 118 | 0.126 | 1.46 | 60 | −0.097 | −0.57 |
| TN | 2 | 0.338 |  | 62 | 0.142 | 1.03 |
| ZB | 52 | 0.033 | 0.12 | 78 | −0.290 | −1.77 |
| UB | 278 | 0.254 | 6.65 | 129 | 0.271 | 3.11 |

Development is 272 UB-versus-ZB pairs out of 532. The other 254 development pairs average 0.109 bp net. UB versus ZB is a tight spread: the daily standard deviation implied by the mean, the t and the 278 days is about 0.64 bp, so a quarter of a basis point is a large t. Validation is broader. ZF, the 4y2m sector, is the strongest validation leg. ZB is negative. The sector that carries the result is not the same sector in the two windows.

Without the 23 front-switch pairs, development net is 0.166 bp with daily t 3.25, and validation net is 0.130 bp with daily t 1.97. The rolls are not the result.

Dropping 2020-03-12 through 2020-04-30 removes 34 validation days and 55 pairs. Validation net is then 0.080 bp and the daily t is 1.17. Those six weeks are not the whole validation mean. 2021 is.

### Benchmark (b)

Same pair, same direction, same exit clock, on d−14, d−7, d+7 and d+14 when that date is a session with no coupon operation of any size, including the small-value tests. Development: 370 of 532 pairs have at least one match, mean excess net 0.207 bp, daily t 2.33 (2.34 on the 357 days that have a match). Validation: 299 of 452 pairs, excess 0.126 bp, daily t 1.17. The matched days earned slightly less than zero, so the excess is a bit larger than H1 itself. Neighbouring weeks are often operation weeks, which is why only 1.70 dates per pair survive.

### Different sector, and the path

On days the Fed bought some other sector and neither leg was covered, the same purchase templates average −0.040 bp gross in development (−0.125 bp after the desk cost, daily t −3.07, 1,894 pairs) and −0.010 bp gross in validation (−0.093 bp net, t −2.31, 4,690 pairs). The gross on the wrong sector is about zero. The desk cost then makes it negative. This sample reuses templates across many days, so the t is not a second independent test.

Cumulative gross from the prior 15:00, full sample:

| Point | Development | Validation |
|---|---:|---:|
| 08:59 | 0.141 | 0.118 |
| 30 min before the exit | 0.166 | 0.126 |
| Exit | 0.268 | 0.199 |
| 30 min after the exit | 0.202 | 0.189 |
| Same-day 15:00 | 0.118 | 0.178 |
| Next session 15:00 | −0.019 | 0.179 |

In development the pair peaks at the operation close and has given the gain back by the next session’s 15:00. In validation the level reached at the close is still there the next afternoon. `path_around_close.png` shows the same peak on the balanced 5-minute subset: development spikes at the close and fades, validation steps up into the close and stays up.

### Secondary family, development only

Holm is applied to the six one-sided p-values. S4 is in the family and is not a tradable rule.

| Test | Pairs | Net bp per pair | Daily t | Holm p |
|---|---:|---:|---:|---:|
| S1 outright purchased future | 532 | 0.715 | 4.78 | < 0.001 |
| S2 entry at the 08:44 bar | 521 | 0.066 | 2.12 | 0.051 |
| S3 reversed from the close to 15:00 | 531 | 0.067 | 2.06 | 0.051 |
| S4 sized by par versus the earlier median | 480 | 0.111 | 2.38 | 0.034 |
| S5 MBS, long ZN short ZF, 2013-12..2018 | 998 | −0.031 | −1.14 | 0.87 |
| S6 purchases only | 517 | 0.200 | 4.09 | < 0.001 |

S1’s stress net is positive (about 0.59 bp per pair). The purchased future rallied by more than the spread: gross outright 0.761 bp against pair gross 0.268 bp, so the hedge rallied too. S1 is a duration position on operation days. It is not the decision rule. S2 keeps a smaller edge once the overnight is dropped, in line with the 0.141 bp overnight piece. S3’s positive net is the development give-back seen on the path. S5, agency MBS into long ZN short ZF, is flat before cost and negative after it. The 15 sale pairs lost 0.336 bp net each. S6, which drops them and keeps sale-only days as zeros, is a bit stronger than H1.

Deflated Sharpe on the development H1 operation-day series (per-day Sharpe 0.121, skew −0.30, Pearson kurtosis 18.3, 764 days, 7 trials): 0.970 when the trial dispersion is the null standard error `1/sqrt(n−1)`, and 0.818 when it is the sample standard deviation of the seven development daily Sharpes. Those seven series share days, so the second dispersion is the dispersion of correlated variants. The high kurtosis is in the formula. This is a description of selection across the pre-registered family, not a replacement for the kill criteria.

### Kill criteria

1. Development mean desk-net per pair is 0.185 > 0, and the daily Newey–West t is 3.65 ≥ 1.5. **Pass.**
2. Validation mean desk-net per pair is 0.115 > 0. **Pass.**
3. Development H1 exceeds benchmark (b) by 0.207 bp per matched pair. **Pass.** This gate binds only because 1 and 2 pass.
4. The buyback holdout is not in the extract and was not run. The verdict is `l1_pass`: gates 1–3 pass. It is not `validated`.

The stress is not a kill criterion. Under the stress, mean net is −0.104 bp in development and −0.150 bp in validation, and both daily t statistics are below −2. A book that pays a full tick on the round trip does not keep this edge. The pre-registered decision cost does.

## (c) D’Amico and King (2013) and NY Fed SR 1183

The comparison uses the magnitudes the pre-registration states, not a fresh read of either paper. There was no network in this run.

D’Amico and King, “Flow and stock effects of large-scale treasury purchases,” Journal of Financial Economics 108(2), 2013, as cited in the pre-registration: in the 2009 programme the purchased sector’s yields fell about 3.5 bp on operation days. This study’s outright purchased future, S1, richens by 0.76 bp gross from the prior 15:00 to the window close. The hedged pair richens by 0.27 bp gross. Both are a fraction of 3.5 bp. That is what the pre-registration expected from a future that delivers one bond while the operation buys a range, on a later and smaller set of operations. The development path has given the 0.27 bp back by the next session’s 15:00, which is the shape of a flow effect that does not remain as a stock effect. The validation path does not give it back over that same horizon.

D’Amico, Gillet, Schulhofer-Wohl and Seida, NY Fed Staff Report 1183 (2026), as cited in the pre-registration: 2020–2022 flow effects work mostly through relative prices, and are strongest in the 2–7 year sector. The pair is the relative-price test. Its gross is positive on the purchased sector and about zero when the same templates are run on days the Fed bought a different sector. That part agrees. The sector ranking agrees in validation and not in development. Validation’s strongest leg is ZF (shortest deliverable 4y2m), with net 0.393 bp and t 2.94. ZN, the 6y6m point, is flat. Development’s result is UB against ZB, the 25-year point against the 15-year point, not the 2–7 year sector. SR 1183’s level-versus-relative split also does not match S1: here the outright move is larger than the spread, because the hedge rallies as well on operation days.

## (d) Data problems

- The extract stops at 2022-12-31 and contains no buyback row. The holdout was not computable.
- `contract_multiplier` is unusable. Faces come from the library’s CME specs.
- The roll file has TN sessions from 2010-10-26. TN enters the map only on 2016-01-11, the launch named in the pre-registration.
- 288 eligible coupon operations cover none of the six shortest-deliverable dates. The futures grid is coarse relative to the Desk’s maturity buckets. They are excluded with a reason, not dropped silently.
- 92 eligible operations covered one or more futures and left no uncovered hedge. One ZN future-day had no exit bar.
- The matched-day control is thin: 1.70 dates per pair, and 162 development pairs have no match, because nearby weeks are often operation weeks.
- SUP-1’s monthly supply series is not in the extract, so the QE-correlation diagnostic is blank.
- The balanced path drops 239 of 532 development pairs that miss at least one 5-minute bar in the three-hour window. The landmarks, which need only one mark at a time, are the fuller description.
- 2016 and 2017 contribute four operation days each. They do not identify a mean.

## (e) What I would change in round 2

I would not change the cost id, the windows, the sector map, or the hedge rule. The gates were pre-registered.

I would add the benchmark split by purchased future, above all UB–ZB against ZF–ZN, before reading the validation concentration as one effect. I would compute the SUP-1 monthly correlation once the supply table is in the extract. I would reconcile the 23 front-switch pairs with the 18 named in Amendment 2 by writing both definitions side by side on the same pairs. I would fix the doubled exclusion prefix and stop calling S3’s reversed sign a sale share.

The economic question I would take to round 2 is the exit. Development peaks at the close and is gone the next afternoon, and the stress already consumes the desk-cost edge. A round-2 rule that still enters at the prior 15:00 and exits at the close will keep failing the stress. Any earlier exit, or any skip of UB–ZB, is a new rule and belongs in a new pre-registration, not in a repair of this one.

## (f) Plain language

On days when the New York Fed bought Treasury notes or bonds in one maturity range, the futures contract tied to that range beat a nearby contract the Fed did not buy. The position ran from the previous afternoon to the end of the Fed’s buying window, with equal interest-rate risk on each leg. After the desk’s trading cost the gain is small: about 0.18 bp per pair in 2010–2018 and about 0.12 bp in 2019–2022, roughly USD 550 and USD 350 per pair at USD 3k of risk on each leg. The same position on ordinary days a week or two away did not earn that, and it did not earn it when the Fed was buying a different part of the curve. A cost of one futures tick would have wiped the gain out. In the early years the result is mostly the very long bond against the classic bond, and by the next afternoon that gain had disappeared. In the later years the gain is real in 2021 and about zero in the other three years.

## Reproduce

From the worktree root, with `USTALPHA_DATA_DIR` pointing at the OPS-1 extract:

```
.venv/bin/python research/signals/OPS-1/grok/study.py
```

The script writes `results.json`, `trials.jsonl` and `path_around_close.png` next to itself. The code hash in `trials.jsonl` is the SHA-256 of `study.py` (`9905dca514a976f146341df08b99bbf3e9ef2760e64e801e14c71f484d92c809`).
