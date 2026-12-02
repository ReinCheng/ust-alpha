# REF-1 · Pre-refunding gains in Treasury futures

**Reject H1 at the validation gate.** Long ZB earned **$6,542 per event** at the desk cost in development (34 events, t **2.65**, annualized Sharpe **0.91**) and lost **$1,253 per event** in validation (16 events, t **−0.58**, Sharpe **−0.29**). The development gain came from the last three trading days of the month. The development-selected ZN rule also lost money in validation. The event-level P&L and concentration statistics are in [results.json](results.json).

## Registered H1

The TRA is the borrowing-estimates release on `estimates_date`. D is the preceding regular trading day. All 50 D dates were Fridays, with Thursday entries. H1 buys ZB at the 15:00 ET mark on D−1 and sells at the 15:00 mark on D. A 15:00 mark is the close of the last minute starting strictly before 15:00. All 100 H1 marks came from the 14:59 minute. The long-side yield-equivalent return is `10,000 × (exit / entry − 1) / 13.5`, so a rally earns positive P&L. [REF-1 pre-registration](../README.md) · [Treasury quarterly refunding archive](https://home.treasury.gov/policy-issues/financing-the-government/quarterly-refunding)

All orders used USD 3,000 DV01 per leg. Dollar P&L sums the legs and yield-equivalent bp divides by gross leg DV01. All-in desk pricing charges both orders. The stress is one dated outright tick plus $2.50 per contract for the round trip, converted at the entry mark. The intervals are 95% percentile intervals from 20,000 whole-event bootstrap draws. The t-statistic uses the sample standard deviation across events and Sharpe is annualized at four quarterly opportunities per year. Dollar averages below are per event. [Study implementation](study.py)

| Window / cost | Events | Mean bp | Mean USD | t | 95% interval in bp | Hit | Median bp | Annual Sharpe |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development / desk | 34 | +2.181 | +$6,542 | 2.65 | [0.499, 3.718] | 79.4% | +2.910 | 0.91 |
| Development / stress | 34 | +2.036 | +$6,107 | 2.48 | [0.356, 3.570] | 79.4% | +2.781 | 0.85 |
| Validation / desk | 16 | −0.418 | −$1,253 | −0.58 | [−1.826, 0.936] | 56.3% | +0.109 | −0.29 |
| Validation / stress | 16 | −0.549 | −$1,646 | −0.76 | [−1.960, 0.806] | 43.8% | −0.011 | −0.38 |

| Window / cost | Largest absolute event on D | P&L | Mean without that event |
|---|---|---:|---:|
| Development / desk | 2011-07-29 | +$36,820 | +$5,624 |
| Development / stress | 2012-07-27 | −$36,466 | +$7,397 |
| Validation / desk | 2022-10-28 | −$19,392 | −$44 |
| Validation / stress | 2022-10-28 | −$19,917 | −$428 |

Development gross averaged **+2.210 bp** (t 2.69) and validation gross averaged **−0.388 bp** (t −0.54). The largest validation gain was +$12,524 at the desk cost on 2022-07-29. Removing it lowers the validation mean to −$2,172. The yearly desk means were strongest in 2010 and 2011. Both 2019 and 2022 lost money, while 2020 and 2021 were slightly positive. All dates, gross and net P&L, largest gains, and calendar-year statistics are in [results.json](results.json).

| Registered gate | Decision | Evidence |
|---|---|---|
| 1. Development net positive and t ≥ 1.5 | Pass | +2.181 bp, t 2.65 |
| 2. Validation net positive | Stop | −0.418 bp, t −0.58 |
| 3. Owner holdout | Ineligible | 16 calendar releases and zero holdout bars in the extract |

## Placebo and EOM-1 overlap

The placebo uses all other calendar Mondays in the same estimates months, with the same preceding-regular-day trade. The paired comparison subtracts the average control return in each release month and resamples those monthly differences. A second pairing also requires the same EOM flag. The month-end split uses the EOM-1 convention of the last three trading days of D’s month. [EOM-1 pre-registration](../../EOM-1/README.md)

| Window / sample | n | Desk mean bp / t | Stress mean bp / t | Desk largest absolute bp / mean excluding it |
|---|---:|---:|---:|---:|
| Development, placebo | 128 | −0.290 / −0.69 | −0.433 / −1.03 | −15.24 / −0.17 |
| Validation, placebo | 59 | −1.219 / −1.99 | −1.350 / −2.21 | −12.91 / −1.02 |
| Development, H1 in EOM | 26 | +3.157 / 3.68 | +3.013 / 3.52 | +12.27 / +2.79 |
| Development, H1 outside EOM | 8 | −0.993 / −0.56 | −1.141 / −0.65 | −9.02 / +0.15 |
| Validation, H1 in EOM | 12 | +0.046 / 0.05 | −0.086 / −0.10 | −6.46 / +0.64 |
| Validation, H1 outside EOM | 4 | −1.808 / −2.19 | −1.936 / −2.34 | −3.52 / −1.24 |

| H1 less paired controls | Window / n | Desk mean bp / t | Desk 95% interval in bp | Desk Holm p | Stress mean bp / t |
|---|---|---:|---:|---:|---:|
| Same release month | Development / 34 | +2.422 / 2.55 | [0.489, 4.188] | 0.031 | +2.421 / 2.55 |
| Same release month | Validation / 16 | +0.831 / 1.23 | [−0.293, 2.244] | 0.477 | +0.831 / 1.23 |
| Also same EOM flag | Development / 28 | +3.312 / 2.83 | [1.145, 5.657] | 0.026 | +3.311 / 2.83 |
| Also same EOM flag | Validation / 12 | −0.048 / −0.07 | [−1.309, 1.179] | 0.944 | −0.049 / −0.07 |

The EOM-minus-other H1 contrast was +4.15 bp in development (Welch t 2.11, two-sided Holm p 0.060) and +1.85 bp in validation (t 1.52, Holm p 0.477). The EOM-matched development premium persisted after removing its largest event (+2.58 bp after excluding 2010-07-30). The matched validation mean rose to +0.36 bp after excluding its largest absolute event, 2022-04-29. The positive development P&L belongs with the desk’s **EOM-1 exposure**. The EOM-matched contrast suggests room for a refunding premium in the early sample. The estimate approaches zero in validation, and the EOM flag lets different days inside the three-day window share a match. [Pair membership, bootstrap intervals and tails](results.json)

## Registered 30-cell family and Wang–Zhao comparison

The family crosses ZN, TN, ZB, UB and their equal-DV01 basket with the three registered time windows, retaining or excluding month-end days. Development supplies all 30 one-sided tests. TN and the four-leg basket use the post-launch TN history and require every leg to be priced. One cell passes 5% registered Holm at the desk cost. ZN settlement to settlement had **+2.947 bp** (t **3.20**, annual Sharpe **1.10**, Holm p **0.0456**). It earned **+2.774 bp** at stress (t **3.01**, Sharpe **1.03**, stress Holm p **0.0743**). Removing the largest desk-net gain on 2011-07-29 (+$46,452) leaves **+2.567 bp**. H1’s registered Holm p was **0.135**. [All 30 cells](results.json) · [Trial ledger](trials.csv)

ZN from 07:30 to 15:00 on D had the highest registered opportunity Sharpe (**1.10**, slightly above settlement to settlement before rounding). Its 32 priced events averaged **+2.261 bp**, t **3.12**, Holm p **0.056**. Stress was **+2.088 bp**, t **2.88**. Removing the largest desk-net gain on 2011-07-29 (+$33,212) leaves **+1.977 bp**. Its family-only deflated Sharpe probability was **0.494**. [Bailey and López de Prado (2014)](https://doi.org/10.3905/jpm.2014.40.5.094)

Wang and Zhao report 129 cash Treasury events from 1991Q4 through 2023. The 30-year and 10-year cash index means were **+24.33** and **+12.62 price bp**. Their zero yields fell **1.71** and **1.54 yield bp**. Development futures had the same sign, with ZB gross **+29.84 price bp** and ZN **+18.91 price bp** on the settlement-to-settlement clock. ZB validation gross was **−5.24 price bp**. The study uses futures trade marks and fixed durations, whereas their daily returns are CRSP index returns and their intraday study uses Tradeweb midquotes through 17:00 ET. Their 30-year t was 2.99 before controls and 2.74 with weekday effects. Adding a five-day EOM indicator lowered it to 1.88. Both futures windows lie inside the paper’s sample. [Wang and Zhao, 16 July 2025 draft, Tables 2–3 and §4.3](https://chenwang.one/files/pretra.pdf)

## Exploratory search

The development grid tested 11 structures and 15 clock windows, then crossed five selected structures and four clocks with nine calendar or issuance filters. Removing five duplicates of registered cells left **340 exploratory variants**. Of these, 197 had at least 12 priced trades, 90% opportunity coverage and a defined Sharpe. I selected the highest development desk-net Sharpe with deliberate flats included at zero, then froze the rule for validation. The three post-selection clock checks bring the full count to **373** including the 30 registered cells. The minimum full-study Holm p was **0.168**. [Trial ledger](trials.csv)

The winner was **long ZN from the 15:00 opening print on D−1 to the pre-15:00 close on D, only when D was scheduled in the last three trading days of its month**. Both marks were exact on all its trips. The rule used the full decision order on qualifying dates. Its development full-study Holm p was **0.194**, and its deflated Sharpe probability using the cross-sectional per-event Sharpe variance was **0.095**. These selection diagnostics use the nominal search count despite correlated rules and differing traded samples. [Selection, exact-minute sensitivity and every event](results.json)

| Window / cost | Events / trades | Mean bp | Mean USD | t | 95% interval in bp | Annual Sharpe | Largest absolute USD on D / mean without it |
|---|---:|---:|---:|---:|---:|---:|---:|
| Development / desk | 34 / 25 | +2.731 | +$8,194 | 3.60 | [1.263, 4.202] | 1.23 | 2011-07-29 +$45,849 / +$7,053 |
| Development / stress | 34 / 25 | +2.604 | +$7,812 | 3.45 | [1.145, 4.065] | 1.18 | 2011-07-29 +$45,318 / +$6,676 |
| Validation / desk | 16 / 12 | −0.015 | −$46 | −0.02 | [−1.685, 1.430] | −0.01 | 2022-10-28 −$28,147 / +$1,828 |
| Validation / stress | 16 / 12 | −0.143 | −$428 | −0.17 | [−1.817, 1.301] | −0.09 | 2022-10-28 −$28,757 / +$1,461 |

The desk-net per-trade mean was +$11,143 (t 3.86) in development and −$61 (t −0.02) in validation. Under stress those means were +$10,625 and −$570. The validation sign depends on the largest loss, and its interval remains wide around zero even with 12 trips. The selected rule averaged **$129 per 252-session day** in development and **−$1** in validation. The desk’s annual Sharpe of 2–3 and $3,000 per day were out of reach at the decision order size. [Event-level and annualized results](results.json)

| Development comparison | Trades | Desk mean USD / t / Sharpe | Stress mean USD / t / Sharpe | Largest absolute desk event / mean without it |
|---|---:|---:|---:|---:|
| ZN parent with all dates | 34 | +$8,888 / 3.24 / 1.11 | +$8,368 / 3.05 / 1.05 | +$45,849 / +$7,768 |
| Selected rule, exit 14:50 | 25 | +$6,935 / 3.15 / 1.08 | +$6,554 / 2.99 / 1.03 | +$41,068 / +$5,901 |
| Selected rule, exit 15:10 | 25 | +$8,015 / 3.50 / 1.20 | +$7,633 / 3.35 / 1.15 | +$44,654 / +$6,904 |
| Selected rule, entry 15:01 | 25 | +$8,249 / 3.65 / 1.25 | +$7,868 / 3.50 / 1.20 | +$45,245 / +$7,128 |
| Best unfiltered, ZN on D 08:20–11:30 | 34 | +$5,899 / 3.59 / 1.23 | +$5,379 / 3.28 / 1.12 | +$27,936 / +$5,231 |
| Best weekend only, long ZB / short ZN | 33 | +$166 / 0.44 / 0.15 | −$785 / −2.07 / −0.72 | −$4,742 / +$319 |
| Best through release, ZT D−1 15:00 to TRA 15:30 | 32 | +$4,973 / 3.25 / 1.15 | +$3,769 / 2.46 / 0.87 | +$20,187 / +$4,482 |

The winner held up around both marks in development. The unfiltered ZN morning trade nearly tied it by Sharpe, and the weekend-only and duration-neutral leaders were the same weak curve trade. The prior-offering filter used the sign of the change in total original 10- and 30-year announced offering amounts from two refundings back to the previous refunding. The implementation dates the information conservatively from the day after the auctions. Only three development cycles had an increase and two had a decrease. Nine were inside the debt-pressure proxy, built from publicly dated activations or reinstatements and relief actions already known before D−1. These small positive, negative and debt-pressure groups fell below the 12-trade selection floor. The measure is a lagged supply proxy, with limited coverage of actual expectations or distance to the debt limit. [Treasury auction records](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/) · [Treasury debt-limit archive](https://home.treasury.gov/policy-issues/financial-markets-financial-institutions-and-fiscal-service/debt-limit) · [GAO review of 2011–2012](https://www.gao.gov/products/gao-12-701) · [GAO review of recent impasses](https://www.gao.gov/products/gao-15-476)

## Implementation choices and data limits

- **Session calendar.** I reconstructed regular dates from ZN front sessions with more than 300 own-date bars and a print at or after 14:59 ET. The EOM-1 dating convention uses 13:00 instead. All 50 D and D−1 dates agreed with the weekday calendar excluding US federal holidays and Good Friday. Sandy’s shortened 2012-10-29 session changes the retrospective flag for D on 2012-10-26. Exploratory gates use the projected calendar, which places that Friday outside EOM. The registered TRA-15:00 window uses the last pre-clock bar even on the shortened Monday, with the exact-minute sensitivity available separately. [Treasury estimates on 2012-10-29](https://home.treasury.gov/news/press-releases/tg1752) · [Data audit and exact-mark results](results.json)
- **First notice.** The front is determined by the previous session’s traded volume. The overnight and weekend holds span scheduled session breaks on one contract. If the planned exit reaches the front’s first notice, I use the second at entry. One placebo required the advance switch, the May 31, 2021 pseudo-release, whose preceding Friday was first notice. All 50 H1 trades used the entry-session front. [Contract selection and boundary fixture](study.py)
- **Trade marks.** Timed entries require the exact opening bar. Some 07:30 legs have missing prints, and extended exploratory windows require an exit print within two minutes of the clock. Exits after the presumed release also require a post-release bar. The calendar records no estimates clock for these 50 historical dates, so through-release tests use the registered 15:00 convention. Available trade prints leave execution and depth at decision size unverified. [Data audit and missing dates](results.json)
- **Feed history.** The extract flags possible system-priced spread-leg prints through 2015-11-19 and a 2014-10-03 outage outside H1. The H1 mark dates all passed the vendor degradation screen. The post-MDP 2 development sensitivity retained 12 events and returned +2.253 bp at the desk cost (t 3.14) and +2.118 bp at stress (t 2.96). The desk-net mean without the largest event was +2.013 bp. The old TN symbol is excluded before the Ultra 10-year launch. [Data audit and quality sensitivity](results.json)

Reproduce the event results and ledger with `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python research/signals/REF-1/codex/study.py` from the repository root with the SEAS-2 extract available. The script checks the strict minute boundary, contract identity through a roll, first notice, DST, and causal histories before scoring. The scoped trial ledger includes excluded and unpriceable cells.

## In plain language

Buying Treasury futures before the borrowing announcement paid in the earlier years, mainly when the trade also fell near month-end. That gain disappeared in 2019–2022. Trying different Treasury contracts, hours and filters produced a stronger-looking historical rule, but its later trades averaged a small loss. At four opportunities a year, even the earlier gains added only about $100–$130 per trading day, well below the desk’s target.
