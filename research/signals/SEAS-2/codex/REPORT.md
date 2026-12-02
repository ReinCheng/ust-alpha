# SEAS-2 · Time-of-day drift

## Round 2

**Reject SEAS-2 and preserve the holdout.** The development winner bought ZN from 18:00 to 19:00 New York time after the same dated contract fell from 15:00 to 17:00 in the preceding session. At USD 3,000 DV01 per order it earned **+$48/day** in development and **+$234/day** in validation at desk cost. The development Newey–West t of **1.50** missed the **2.5** gate. Annual desk Sharpe was **0.59** in development and **1.96** in validation. One-tick stress averaged **−$151/day** and **−$5/day**, respectively. Entering one minute later reduced validation desk Sharpe to **0.83** and produced a stress loss of **$136/day**. The rule falls short of the desk's Sharpe target of 2 to 3. [Amendment 1](../README.md#amendment-1-2026-12-02-narrow-round-2) · [Round 1 review](../review_r1.md)

### Declared development variants

The ten long variants were written to `results.json` before scoring, with rejection recorded as the expected outcome. The ZN hour anchors shorter holds and five-minute-later entries. The ZF and UB hours test whether the drift extends along the curve. The ZN sign filters distinguish reversal after late selling from continuation after late buying. The size filter tests whether the drift is stronger after larger late moves.

The ranking uses development desk-net daily Newey–West t from June 2010 through December 2018. Only the highest-ranked rule was scored in 2019–2022 validation. Each row uses 1,926 eligible development sessions, including zeros on flat and unfilled dates. [Declarations and scores](results.json) · [Trial ledger](trials.csv)

| Contract | Entry–exit ET | Prior move filter | Trades | Trades/day | Gross bp/day | Desk USD/day | Desk NW t | Desk Sharpe | Stress USD/day |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| ZN | 18:00–19:00 | All days | 1,606 | 0.834 | +0.0376 | −23 | −0.48 | −0.19 | −454 |
| ZN | 18:00–18:30 | All days | 1,606 | 0.834 | +0.0031 | −127 | −3.18 | −1.19 | −558 |
| ZN | 18:00–18:45 | All days | 1,606 | 0.834 | +0.0286 | −50 | −1.09 | −0.44 | −481 |
| ZN | 18:05–18:35 | All days | 1,607 | 0.834 | +0.0222 | −69 | −2.59 | −0.96 | −501 |
| ZN | 18:05–18:50 | All days | 1,607 | 0.834 | +0.0372 | −24 | −0.75 | −0.29 | −456 |
| ZF | 18:00–19:00 | All days | 1,606 | 0.834 | +0.0130 | −60 | −1.20 | −0.47 | −487 |
| UB | 18:00–19:00 | All days | 1,237 | 0.642 | +0.0091 | −64 | −1.99 | −0.68 | −191 |
| **ZN** | **18:00–19:00** | **Negative** | **741** | **0.385** | **+0.0368** | **+48** | **+1.50** | **+0.59** | **−151** |
| ZN | 18:00–19:00 | Positive | 673 | 0.349 | −0.0038 | −68 | −2.25 | −0.80 | −249 |
| ZN | 18:00–19:00 | Large absolute move | 526 | 0.273 | +0.0176 | +8 | +0.26 | +0.10 | −133 |

### Selected rule and execution sensitivity

Daily P&L includes all full ZN sessions. Trade counts are round trips. Sharpe annualizes daily P&L over 252 sessions. The delay moves entry to 18:01 and keeps the 19:00 exit, with the same filled dates in each window.

| Window and entry ET | Cost | Days | Trades | Trades/day | Net bp/day | Net USD/day | NW t | Annual Sharpe |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Development 18:00 | Desk | 1,926 | 741 | 0.385 | +0.0159 | +48 | +1.50 | +0.59 |
| Development 18:00 | Stress | 1,926 | 741 | 0.385 | −0.0505 | −151 | −4.73 | −1.87 |
| Validation 18:00 | Desk | 991 | 466 | 0.470 | +0.0780 | +234 | +3.80 | +1.96 |
| Validation 18:00 | Stress | 991 | 466 | 0.470 | −0.0017 | −5 | −0.09 | −0.04 |
| Development 18:01 | Desk | 1,926 | 741 | 0.385 | +0.0182 | +55 | +1.99 | +0.79 |
| Development 18:01 | Stress | 1,926 | 741 | 0.385 | −0.0481 | −144 | −5.18 | −2.07 |
| Validation 18:01 | Desk | 991 | 466 | 0.470 | +0.0343 | +103 | +1.63 | +0.83 |
| Validation 18:01 | Stress | 991 | 466 | 0.470 | −0.0453 | −136 | −2.17 | −1.10 |

Desk-net P&L per completed trade was **+0.0413 bp** in development and **+0.1658 bp** in validation. The development daily desk mean had a 95% HAC interval of **[−0.0048, +0.0366] bp/day**. The validation daily desk interval was **[+0.0377, +0.1182]**. The validation stress interval was **[−0.0409, +0.0375]**, and exact-minute fills shifted that stress mean to **+$3/day**. Exact-minute fills produced **+$18/day** desk net in development across 608 trades and **+$222/day** in validation across 427 trades. The trade bars leave executable overnight depth and fill prices unverified.

### Concentration

The median session was flat at both costs in both windows. The largest absolute day was **+$12,207 desk net on 2015-06-29** in development and **+$27,772 on 2020-03-09** in validation. Removing the best five days reduced the validation desk mean to **+$170/day** and the stress mean to **−$68/day**.

| Window | Cost | 5% winsorized USD/day | USD/day excluding best five | Best five share of positive P&L | Best five share of total net |
|---|---|---:|---:|---:|---:|
| Development | Desk | +24 | +20 | 9.2% | 57.2% |
| Development | Stress | −177 | −178 | 13.0% | — |
| Validation | Desk | +216 | +170 | 12.2% | 27.9% |
| Validation | Stress | −25 | −68 | 15.6% | — |

### By year

The development sample starts in June 2010 and the rule had zero usable fills that year. Each validation year was positive at desk cost. Stress was positive in two of the four validation years.

| Year | Days | Trades | Trades/day | Desk USD/day | Desk NW t | Desk Sharpe | Stress USD/day | Stress NW t | Stress Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2010 | 132 | 0 | 0.000 | 0 | — | — | 0 | — | — |
| 2011 | 239 | 26 | 0.109 | +65 | +0.99 | +1.19 | +10 | +0.16 | +0.19 |
| 2012 | 214 | 111 | 0.519 | −30 | −0.34 | −0.38 | −283 | −3.20 | −3.52 |
| 2013 | 204 | 92 | 0.451 | −285 | −2.76 | −3.05 | −515 | −4.86 | −5.26 |
| 2014 | 202 | 87 | 0.431 | +69 | +0.90 | +0.97 | −158 | −1.94 | −2.20 |
| 2015 | 223 | 102 | 0.457 | +83 | +0.71 | +0.83 | −153 | −1.30 | −1.53 |
| 2016 | 243 | 104 | 0.428 | +103 | +1.27 | +1.34 | −111 | −1.34 | −1.44 |
| 2017 | 239 | 105 | 0.439 | +197 | +1.99 | +2.01 | −34 | −0.35 | −0.35 |
| 2018 | 230 | 114 | 0.496 | +157 | +1.97 | +1.96 | −119 | −1.50 | −1.49 |
| 2019 | 248 | 125 | 0.504 | +249 | +3.00 | +3.12 | −13 | −0.16 | −0.16 |
| 2020 | 244 | 126 | 0.516 | +332 | +2.39 | +2.06 | +91 | +0.68 | +0.57 |
| 2021 | 249 | 109 | 0.438 | +76 | +0.84 | +0.90 | −137 | −1.54 | −1.61 |
| 2022 | 250 | 106 | 0.424 | +281 | +1.84 | +2.11 | +40 | +0.26 | +0.30 |

### Timing and reproduction

- The prior move uses the preceding weekday CME session in the ZN calendar, including partial sessions. It takes the exact 15:00 open and the completed 16:59 close of today's dated contract, which can have either roll role in the prior session. Missing endpoints or a missing contract keep the filter flat. There were 55 such days in development and 27 in validation for ZN. The large-move rule compares the absolute move with its causal two-thirds quantile over the earlier 60 full ZN sessions, with at least 20 known moves.
- Entry and exit use the stated minute's open or the last completed close within the same session and contract. Development had 137 signaled dates without a fill. Synthetic fixtures check the prior 17:00 boundary, contract matching, and 18:01 entry with a fixed exit. The repository causality check truncated or corrupted future feature rows, and six reopen cutoffs exercised approximately 9.8 million raw-bar perturbations. Development price requests were bounded to 2018 before choosing the rule. The extract ends before the holdout. [Reproduction script](round2.py) · [Window declarations](../../../../configs/holdouts.toml)
- With `USTALPHA_DATA_DIR` pointing to the holdout-stripped extract, run `uv run --locked python research/signals/SEAS-2/codex/round2.py --declare` and then repeat without `--declare`. Round 2 reuses the saved declaration and adds results and ledger rows to the Round 1 artifacts.

# SEAS-2 · Round 1

**Reject H1 and H2.** In 2019–2022, the five-hour ZN book lost **$681 per eligible session** and the ZN overnight fade lost **$506** at desk cost. The one-tick stress losses were **$3,228** and **$1,002** per session. The best development Sharpe from the exploratory search was **2.26**, with **−0.37** in validation. All results use **USD 3,000 DV01 per order**, with the prescribed double weight on fly bellies. [Results](results.json)

## A. Implementation and interpretation

- Development is 2010-06-07 through 2018-12-31 and validation is 2019-01-01 through 2022-12-31. I used the extract's 1,200-bar ZN cutoff and both first- and last-hour flags to select scored sessions. I froze all fitted directions and exploratory finalists using development. The loader reads the root files in bulk and subsets prices by session date before constructing development marks. The holdout contains no price rows in this extract. [Pre-registration](../README.md) · [Window declarations](../../../../configs/holdouts.toml)
- All clocks are New York. H1 computes the 23 gross ZN hour means and Newey–West t-statistics on development, then trades the sign of each mean where |t| ≥ 2. Each selected bucket is a separate round trip. Clock marks use the open at the specified minute or the last completed close in the same session and contract. At 17:00 that means the last pre-halt close. A missing 18:00 open has no earlier in-session mark, so that trade is skipped. H2 uses the last completed close at 08:20 for its signal and the clock marks at 08:20 and 15:00 for its fills.
- The contract is the extract's prior-volume front, with the second substituted on or after first notice. I used the SEAS-1 first-notice calendar and the stipulated fixed durations. For H2 and the previous-session move gate, I applied C1 to the previous **trading** day, defined as a weekday with an own-date ZN bar starting at 14:59 or later. Today's dated contract can be in either role on that day. The previous 15:00 mark is its last completed close strictly before 15:00. The overnight feature spans the halt by design and uses one contract throughout. A missing same-contract mark leaves the strategy flat. Using the previous **full** study session instead gives H2 **+$204 / −$492** per day at desk cost and **−$304 / −$987** under stress, in development and validation respectively. [C1–C4](../../SEAS-1/review_r1.md) · [Roll reference](../../../../src/ustalpha/data/reference.py)
- The continuation changed the saved run's prior-close convention from the previous full session to C1 and based the month-end label on that same trading calendar. The H1 fit and exploratory grid were retained. For the 08:30 conditioner I used the supplied BLS releases. The exploratory first-Friday filter is a calendar proxy for payroll, which can fall on other dates. FOMC trading filters use scheduled dates and the retrospective conditioner uses realized dates. The volatility conditioner compares the preceding 20 full sessions' realized volatility, computed from the sum of squared ZN hour returns, with its earlier expanding median. [FOMC event database](https://www.frbsf.org/research-and-insights/data-and-indicators/us-monetary-policy-event-study-database/) · [BLS release archive](https://www.bls.gov/bls/news-release/empsit.htm)
- Positive bp denotes a long price gain divided by fixed duration. Desk P&L charges two all-in orders per leg. Stress charges one dated minimum tick plus USD 2.50 per contract round trip. DV01 sizing is continuous. Daily P&L sums the trades across each eligible session, including zero on flat days. One multi-leg bucket counts as one trade. Newey–West uses Bartlett weights with lag `floor(4 * (n / 100)**(2 / 9))`. Sharpe annualizes the daily mean divided by its sample standard deviation using 252 sessions. The script reports 95% HAC intervals, hit rates, yearly and hourly results, and exact-minute and clock sensitivities. [Desk evaluation code](../../../../src/ustalpha/eval/desk_cost.py)
- The synthetic fixture checks in-session fallbacks, the 08:20 signal/fill boundary, the halt and prior-day roles. At each sampled cutoff I changed both price fields consumed by the study on every bar starting at or after that cutoff. The actual decision features were unchanged and the perturbed forward marks moved. This covered 79.2 million bar perturbations across roots, cutoffs and stages, with repetition across tests. The repository's `assert_causal` also checked the decision transforms on corrupted and truncated histories with fitted directions fixed. Two offline runs produced byte-identical JSON and CSV on the locked Python 3.13.18, pandas 3.1.1 and NumPy 2.5.5 environment. [Reproduction script](study.py)

## B. Registered results and kill criteria

| Book | Window | Eligible sessions | Trades | Trades/day |
|---|---|---:|---:|---:|
| H1 ZN hours | Development | 1,926 | 9,310 | 4.834 |
| H1 ZN hours | Validation | 991 | 4,955 | 5.000 |
| H2 ZN fade | Development | 1,926 | 1,881 | 0.977 |
| H2 ZN fade | Validation | 991 | 965 | 0.974 |

| Book | Window | P&L basis | bp/trade | bp/day | USD/day | NW t | Annual Sharpe | Trade hit |
|---|---|---|---:|---:|---:|---:|---:|---:|
| H1 | Development | Gross | +0.0522 | +0.2523 | +757 | +5.21 | +1.99 | 44.9% |
| H1 | Development | Desk | −0.0021 | −0.0104 | −31 | −0.21 | −0.08 | 44.9% |
| H1 | Development | Stress | −0.1753 | −0.8476 | −2,543 | −17.44 | −6.67 | 32.0% |
| H1 | Validation | Gross | +0.0089 | +0.0447 | +134 | +0.65 | +0.34 | 44.9% |
| H1 | Validation | Desk | −0.0454 | −0.2270 | −681 | −3.30 | −1.70 | 44.9% |
| H1 | Validation | Stress | −0.2152 | −1.0761 | −3,228 | −15.21 | −8.04 | 32.8% |
| H2 | Development | Gross | +0.1238 | +0.1209 | +363 | +1.34 | +0.48 | 47.7% |
| H2 | Development | Desk | +0.0695 | +0.0679 | +204 | +0.75 | +0.27 | 47.7% |
| H2 | Development | Stress | −0.1039 | −0.1015 | −304 | −1.13 | −0.41 | 45.5% |
| H2 | Validation | Gross | −0.1187 | −0.1156 | −347 | −0.88 | −0.42 | 45.9% |
| H2 | Validation | Desk | −0.1731 | −0.1685 | −506 | −1.28 | −0.62 | 45.9% |
| H2 | Validation | Stress | −0.3429 | −0.3339 | −1,002 | −2.54 | −1.23 | 43.5% |

| Book and window | Desk median / 5%-winsorized / drop best five, USD/day | Stress median / 5%-winsorized / drop best five, USD/day | Best five share of positive P&L, desk / stress |
|---|---:|---:|---:|
| H1 development | −215 / −151 / −148 | −2,773 / −2,661 / −2,660 | 5.5% / 9.4% |
| H1 validation | −784 / −667 / −818 | −3,089 / −3,215 / −3,363 | 6.8% / 11.2% |
| H2 development | −163 / +127 / +58 | −683 / −381 / −450 | 3.3% / 3.4% |
| H2 validation | −163 / −750 / −798 | −703 / −1,243 / −1,294 | 6.9% / 7.2% |

H1 fails gate 1 because desk-net development P&L is negative despite five qualifying hours. H2 fails gate 1 because its desk-net development t is 0.75 against 2.0. Both fail both P&L sign tests in gate 2. Gate 3 stays closed. H1's validation desk 95% interval is [−0.362, −0.092] bp/day and H2's is [−0.427, +0.090]. H2's strongest five development days account for 71% of its positive aggregate net P&L. The largest absolute H1 development day was +$78,606 on 2016-06-24. The largest absolute H2 validation day was −$76,773 on 2022-11-10.

### H1 selected hours

The development t column is for a **long** position. P&L columns apply the frozen direction and show gross / desk / stress USD per eligible session.

| Hour ET | Side | Development gross NW t, long | Development USD/day | Validation USD/day | Validation desk NW t |
|---|---|---:|---:|---:|---:|
| 18:00–19:00 | Long | +2.36 | +113 / −23 / −454 | +281 / +118 / −392 | +1.36 |
| 21:00–22:00 | Long | +3.42 | +151 / −13 / −533 | +70 / −93 / −602 | −0.81 |
| 22:00–23:00 | Long | +2.50 | +130 / −33 / −553 | −23 / −187 / −696 | −2.43 |
| 02:00–03:00 | Short | −2.13 | +133 / −31 / −551 | −50 / −213 / −723 | −2.27 |
| 11:00–12:00 | Long | +2.50 | +230 / +67 / −453 | −143 / −306 / −815 | −2.21 |

The best five 18:00–19:00 days account for 9.3% of the hour's validation desk gains. The hour is the only H1 component with a positive validation desk mean and it loses under stress. Its development sample has 1,606 fills versus 1,926 for the other hours. Per-hour and per-year t, Sharpe, hit rates and concentration are available in the results. [Results](results.json)

### Calendar-year P&L

USD per eligible session, shown as gross / desk / stress. The 2010 row starts in June.

| Year | H1 | H2 |
|---|---:|---:|
| 2010 | −236 / −888 / −3,022 | −76 / −231 / −741 |
| 2011 | +1,251 / +561 / −1,673 | +1,185 / +1,024 / +504 |
| 2012 | +428 / −387 / −2,830 | −50 / −211 / −695 |
| 2013 | +163 / −651 / −3,197 | +1,277 / +1,116 / +611 |
| 2014 | +426 / −388 / −3,011 | +825 / +666 / +154 |
| 2015 | +1,346 / +531 / −2,033 | −1,362 / −1,520 / −2,018 |
| 2016 | +1,419 / +604 / −1,905 | +860 / +702 / +217 |
| 2017 | +1,062 / +247 / −2,382 | +584 / +425 / −88 |
| 2018 | +349 / −465 / −3,246 | −155 / −314 / −859 |
| 2019 | +38 / −777 / −3,375 | −787 / −945 / −1,445 |
| 2020 | +789 / −26 / −2,354 | −116 / −273 / −722 |
| 2021 | +482 / −333 / −2,766 | −613 / −774 / −1,255 |
| 2022 | −756 / −1,572 / −4,397 | +130 / −30 / −584 |

## C. Comparison with the evidence

Boyarchenko, Larsen and Whelan documented equity-index futures returns clustering near the European open. The closest clock selected on ZN, 02:00–03:00 ET, had a negative long mean in development and reversed sign in validation. The firmer gross validation result was at the CME evening reopen. Its stress loss and the change in available entry marks across periods limit the inference about an executable opening flow. [The Overnight Drift, New York Fed Staff Report 917](https://www.newyorkfed.org/research/staff_reports/sr917.html)

Bollerslev, Cai and Song found intraday periodicity and release effects in the **volatility** of 30-year Treasury futures. Here, the 08:30 BLS-day H1 contrast changed sign and no H1 conditioner survived adjustment in either window. A clock can matter for risk and liquidity while offering little repeatable directional P&L. [Bollerslev, Cai and Song, 2000](https://public.econ.duke.edu/~boller/Published_Papers/joef_00.pdf)

GM-018 borrows an overnight-versus-daytime reversal documented for equity strategies. In ZN, the raw gap's Pearson correlation with the 08:20–15:00 long return was **−0.028** in development and **+0.008** in validation. Spearman correlations were **+0.003** and **+0.053**. The fade's gross mean changed from +0.121 to −0.116 bp/day, and the validation sign flip still lost under stress. The Treasury test gives little support for a general overnight reversal. [GM-018 catalog entry](../../../ideas/by_horizon/A_intraday_5_60m.md) · [A Tug of War](https://ideas.repec.org/a/eee/jfinec/v134y2019i1p192-213.html)

## D. Family, conditioners and placebo

The 42 prescribed strategy cells cover 24 hour books and 18 overnight fades. Development produced 23 positive desk cells. The only positive validation cell, also positive in development, shorts **ZF 12:30–13:00 ET**, selected by |t| ≥ 3 on the half-hour grid. At one trade per day it made **+$21 / +$50** per day desk net (t **0.45 / 0.68**, Sharpe **0.16 / 0.35**) and **−$492 / −$464** stressed (t **−10.69 / −6.28**, Sharpe **−3.90 / −3.27**). Its validation desk mean is +$35 winsorized, with 6.6% of positive P&L in its best five days. It had the smallest raw one-sided validation p, 0.249. Every Holm p was 1.00 and all 42 stress means were negative in both windows. The positive-cell desk view and all family concentrations are in the results. [Results](results.json)

Conditioner differences are flagged minus other days. Each tuple gives **flagged sessions, desk bp/day, desk t, desk Holm p, stress bp/day, stress Holm p**. Holm adjusts five two-sided contrasts per window and cost.

| H1 conditioner | Development | Validation |
|---|---|---|
| Realized FOMC | 65, +0.333, +1.10, .819, +0.333, .832 | 37, +0.399, +1.33, .735, +0.406, .712 |
| BLS 08:30 release | 415, +0.249, +2.17, .150, +0.249, .153 | 206, −0.154, −0.96, 1.00, −0.153, 1.00 |
| Last three trading days of month | 265, +0.035, +0.29, .819, +0.037, .832 | 140, +0.394, +1.98, .237, +0.393, .243 |
| Monday | 351, −0.097, −0.83, .819, −0.099, .832 | 187, −0.057, −0.31, 1.00, −0.054, 1.00 |
| Trailing volatility above past median | 531, +0.181, +1.78, .298, +0.187, .263 | 528, −0.023, −0.18, 1.00, −0.089, 1.00 |

Validation FOMC and month-end subsets had desk means of +$471 and +$334 per day. Their stress means were −$2,055 and −$2,215. The volatility comparison had 1,570 known development days and all 991 validation days after warm-up.

For H1, a circular clock rotation preserves the number and spacing of trades on the complete-hour panel. For H2, shuffling existing fade signs across eligible dates preserves long, short and flat counts. Each uses 999 seeded draws per window. The gross one-sided permutation p was **0.001 / 0.233** for H1 and **0.112 / 0.823** for H2 in development / validation. H1's development reference is descriptive because its hours were fitted in that window. The following frozen controls show desk / stress USD per day.

| Control | Development | Validation |
|---|---:|---:|
| H1 clock rotation, one seeded draw | −612 / −3,196 | −767 / −3,315 |
| H1 sign flip | −1,545 / −4,056 | −949 / −3,496 |
| H2 gap shuffle, one seeded draw | +7 / −501 | +142 / −355 |
| H2 sign flip | −522 / −1,030 | +188 / −308 |

## E. Data and execution

- The source has 2,204 development and 1,034 validation date labels. The full-session rule retained **1,926 / 991**, and **2,143 / 1,001** reached the C1 cutoff. The source counts can include multiple contracts or halt prints. **1,004 / 664** admitted dates have a source count above 1,380, while the chosen ZN contract has fewer than 1,200 distinct in-session minutes on **485 / 31** dates. Median chosen ZN trade-bar coverage was **89.8% / 95.7%**. TN starts on 2016-01-12, with **706 / 991** eligible dates and median coverage **66.6% / 85.9%**.
- The ZN tape excluded 258 halt rows over the full extract, and the first-notice guard chose the second on 30 dates through 2022. ZN lacked an exact 18:00 open on **320 / 0** scored dates, concentrated in 2010–2011. Earlier session schedules and thin trading can both affect which clock marks the extract observes. The last close at 17:00 was at least 30 minutes old on **22 / 0** dates. H2 had one missing prior ZN close in development and one stale prior-close mark in validation. Exact-minute fills and exact H2 feature marks give validation desk / stress means of **−$657 / −$3,016** for H1 and **−$523 / −$1,018** for H2.
- The registry flagged **1,192** full development sessions in the MDP 2 era, when trade bars could include spread-leg prints. Freezing H1 and scoring the later 734 development sessions gives **+$167 / −$2,469** at desk / stress. Removing the 7 degraded development dates and 6 degraded validation dates gives H1 **−$36 / −$665** desk and **−$2,547 / −$3,212** stress across the two windows. A one-minute delay gives validation means of **−$825 / −$3,373** for H1 and **−$551 / −$1,047** for H2. [Data quality registry](../../../../configs/data_quality.csv) · [Data layout](../../../../docs/DATA_LAYOUT.md)
- First prints and stale closes are trade-price proxies for executable orders. Closely timed legs in a basket can print at different moments. Trade bars leave quoted depth and overnight fill capacity unverified. The desk model is based largely on US-hours fills, so the gap between desk and stress results matters most where the evidence depends on overnight execution.

## F. EXPLORATORY · How far the signal can be pushed

The existing grid declared **6,731** additional rules, with **4,097** clock books and **2,634** gap strategies. It used six outrights, two same-direction baskets, three curves and two flies. Clock grids used widths from 15 to 240 minutes, multiple offsets, gross t thresholds, net t selection and top-1/3/6 net buckets. Filters used weekdays, scheduled FOMC, first Friday, and the prior session's 08:20-to-15:00 move. Gap books varied the entry and exit, faded or followed the gap, and tested participation by gap magnitude or agreement with that prior move. Magnitude gates used the earlier 60 scored sessions, with at least 20 known observations, to compute a two-thirds absolute-move quantile. Sizing explored binary participation and fixed leg weights at the decision order size. The trial ledger contains **6,777** rows including the 42 registered rules and four seeded controls. Mark, year, and placebo resamples reuse fixed rules. [Trial ledger](trials.csv)

I ranked the **5,682** exploratory rules with finite Sharpe and at least 50 development trade days. Two reached desk Sharpe 2 in development and both lost at stress. The eligible search returned 232 stress-positive development cells. The highest desk mean was $2,622 per day, below the $3,000 daily target.

- **Highest development desk Sharpe.** On TN, trade only after today's dated contract fell from 08:20 to 15:00 on the previous C1 trading day. On those days, the 30-minute gross |t| ≥ 2 rule selected long 18:30–19:00, short 02:00–02:30, short 05:00–05:30 and long 08:00–08:30. It traded 1,308 times on 327 of 706 development days and 1,924 times on 481 of 991 validation days.
- **Highest development desk dollars.** Hold ZT, ZF, ZN and ZB in the same direction in each selected four-hour bucket. The development gross |t| ≥ 1.5 rule selected long 20:00–00:00, short 00:00–04:00 and 04:00–08:00, and long 08:00–12:00. Each basket trade has four leg round trips.
- **Highest development desk Sharpe among stress-positive cells.** The TN Monday book uses the three highest positive desk t buckets in development. It is short 18:00–18:30 and 09:00–09:30 and long 11:30–12:00. It had 129 development trade days and 187 validation trade days.

P&L cells show **USD/day, NW t, annual Sharpe**.

| Finalist | Window | Trades/day | Gross | Desk | Stress |
|---|---|---:|---:|---:|---:|
| TN prior-down | Development | 1.853 | +570, +5.70, +3.67 | +344, +3.49, +2.26 | −324, −3.29, −2.13 |
| TN prior-down | Validation | 1.941 | +154, +1.47, +0.70 | −82, −0.78, −0.37 | −743, −6.81, −3.30 |
| Duration strip | Development | 4.000 | +4,534, +4.92, +1.73 | +2,622, +2.85, +1.00 | −8,038, −8.72, −3.06 |
| Duration strip | Validation | 4.000 | −1,625, −1.00, −0.48 | −3,537, −2.18, −1.04 | −11,793, −7.21, −3.47 |
| TN Mondays | Development | 0.541 | +288, +4.39, +2.51 | +222, +3.41, +1.98 | +27, +0.42, +0.25 |
| TN Mondays | Validation | 0.566 | −5, −0.05, −0.03 | −74, −0.80, −0.41 | −265, −2.83, −1.44 |

| Finalist and window | Desk median / 5%-winsorized / drop best five, USD/day | Stress median / 5%-winsorized / drop best five, USD/day | Best five share of positive P&L, desk / stress |
|---|---:|---:|---:|
| TN prior-down development | 0 / +280 / +257 | 0 / −395 / −406 | 11.2% / 16.0% |
| TN prior-down validation | 0 / −90 / −184 | 0 / −751 / −840 | 12.5% / 17.9% |
| Duration strip development | +2,231 / +2,544 / +2,081 | −8,336 / −8,107 / −8,579 | 3.3% / 4.4% |
| Duration strip validation | +228 / −3,569 / −4,828 | −7,839 / −11,786 / −13,080 | 7.6% / 9.5% |
| TN Mondays development | 0 / +210 / +138 | 0 / +12 / −51 | 21.3% / 26.4% |
| TN Mondays validation | 0 / −47 / −144 | 0 / −234 / −330 | 18.8% / 22.4% |

TN prior-down's validation net was **−$42 per trade** desk and **−$383** stress. With the same directions on every eligible day, its development / validation desk means were **+$34 / −$519** and stress means **−$1,406 / −$1,870**. Moving exits 15 minutes earlier gives desk **−$37 / −$134** and stress **−$705 / −$794**, while moving them later gives desk **+$492 / −$163** and stress **−$177 / −$824**. Exact marks leave validation at **−$89 desk / −$633 stress**. The TN Monday stress gain in development turns into a loss after omitting its five best stress days.

Deflated Sharpe uses the cross-sectional variance of daily desk Sharpes (0.01672 across 5,752 finite estimates) and 6,777 nominal trials. The expected null maximum daily Sharpe is 0.487. Development probabilities are about **5.0 × 10⁻²⁴** for TN prior-down, **6.3 × 10⁻⁷⁹** for the duration strip and **2.6 × 10⁻²⁸** for TN Mondays. These calculations use the full nominal count for a correlated search. The frozen validation outcomes and clock sensitivities also give little reason to advance the finalists. [Bailey and López de Prado, 2014](https://doi.org/10.3905/jpm.2014.40.5.094)

If the desk pursues the reopen lead, I would declare a small set of opening windows in advance and test first-print versus executable quotes with depth and delay. I would require agreement between nearby entry clocks and across recent independent periods under conservative costs. The current evidence is more relevant to timing and execution risk than to a standalone clock or reversal book.

## G. Plain-language conclusion

Buying or selling ZN at the same five times each session looked promising before trading costs in the early sample. Most of that edge faded in the next four years, and both the clock book and the overnight reversal lost after costs. Searching thousands of variations produced a few attractive early backtests, but the three development winners all lost in validation. The evening reopen is worth understanding as an execution window. The evidence supports rejecting both strategies at the desk's decision size.
