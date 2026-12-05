# TAIL-1 round 1 | Codex

**Verdict: reject H1 at L1.** The registered ZN rule lost **1.16 yield bp per month** in
development and **4.74 bp per month** in validation after desk costs at USD 3,000 DV01.
Gross returns had the same sign in both samples. The ATM-volatility rule had slightly
higher net returns in both windows, with a noisy paired difference.

## Protocol and coverage

For each first Treasury session with a C1 mark, I used the previous calendar month's ES
option snapshot if its UTC publication timestamp had passed. The LJV, ATM IV and skew
measures each used their own validity metadata. I accepted the panel's flags for valid
single-expiry estimates under Amendment 1. For H1 I subtracted the mean of earlier valid
snapshots, divided by their sample standard deviation after at least 12 observations, and
clipped the result to ±1. One missing update carried the prior target for one month.
A second consecutive gap flattened the position. The ATM and skew rules used their own
expanding histories and the same carry policy. S4 used the strictly above-median rule
with the same burn-in and carry. Both benchmarks began on H1's first scored decision.
[Pre-registration and Amendment 1](../README.md) · [Panel audit](../../../data_reports/es_option_tail.md)

I summed adjacent same-contract mark returns over each hold and expressed long P&L in
yield bp using fixed durations of 6.3 for ZN and 4.1 for ZF. The roll uses the old and
incoming closes on the same pre-switch session. The desk model charges the full absolute
change in units at each rebalance and two orders per held unit at a roll. Each stress
order paid half the round-trip model of one dated tick plus USD 2.50 per contract, using
that leg's price and duration for its DV01. Continuous rules book a rebalance in the
month that begins at that mark. S2 pays its entry and its flattening order in the same
month and stays flat through the next entry. Exposure and signal history carry across
the development and validation boundary. [Shared marks, roll and cost conventions](../../PROCESS.md)

Development accounts for **103 months = 90 scored + 13 exclusions**. June 2010 lacked
the preceding ES snapshot. July 2010 through June 2011 supplied the burn-in. The first
scored hold began July 1, 2011. Validation accounts for **48 months = 47 scored + 1
exclusion**. December 2022 required a January 2023 exit outside the extract. The last
scored hold ended at the December 1, 2022 mark. After burn-in, carry and flat months
remain in the denominator. These exclusions apply to the benchmarks as well.

## Results and gates

Mean returns are yield bp per month unless labeled USD. The Sharpe uses √12 and hit
rate is the share of all scored months with strictly positive desk net. Newey-West (NW)
uses Bartlett weights and the registered lag formula, giving three months in both
main windows. Subgroup and year-omission calculations preserve calendar distances
between observations. Confidence intervals use the asymptotic normal approximation.

| H1 window | Months | Gross | Desk net | Stress net | USD/mo | NW t | NW 95% interval | Annual Sharpe | Hit rate | Mean \|w\| | Long / short / flat |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
| Development | 90 | −1.14 | −1.16 | −1.23 | −3,494 | −0.84 | [−3.89, +1.56] | −0.28 | 42.2% | 0.609 | 14.4% / 84.4% / 1.1% |
| Validation | 47 | −4.73 | −4.74 | −4.79 | −14,225 | −1.76 | [−10.03, +0.54] | −1.00 | 48.9% | 0.542 | 57.4% / 36.2% / 6.4% |

| H1 concentration | Best decision month (bp) | Mean without best | Worst decision month (bp) | Mean without worst | Leave-one-year-out NW t |
| --- | --- | ---: | --- | ---: | --- |
| Development | Aug 2011 (+55.52) | −1.80 | Jul 2011 (−44.37) | −0.68 | −1.29 to −0.39 |
| Validation | Jul 2021 (+12.95) | −5.13 | Mar 2022 (−81.44) | −3.07 | −1.79 to −1.27 |

| Decision year | Months | H1 desk net | Decision year | Months | H1 desk net |
| --- | ---: | ---: | --- | ---: | ---: |
| 2011 | 6 | +3.17 | 2019 | 12 | −1.71 |
| 2012 | 12 | −4.23 | 2020 | 12 | −0.63 |
| 2013 | 12 | +3.27 | 2021 | 12 | −6.58 |
| 2014 | 12 | −4.79 | 2022 | 11 | −10.53 |
| 2015 | 12 | −1.57 | | | |
| 2016 | 12 | −2.98 | | | |
| 2017 | 12 | +0.56 | | | |
| 2018 | 12 | −0.58 | | | |

1. **Development rejects.** Mean desk net is negative and NW t is below 1.5.
2. **Validation rejects.** Mean desk net is negative, including after omitting its worst
   month. All four reported decision years have negative means.
3. **L1 → L2 is inapplicable.** Both pre-holdout gates must pass. The holdout remains
   unused. With 90 development months, the registration estimated a detection threshold
   of about 0.16 monthly IC or 0.55 annual Sharpe. The wide intervals limit what this
   study can say about smaller effects.

### Benchmarks

| Benchmark | Development net / NW t | Validation net / NW t | Development leave-one-year-out t | Validation leave-one-year-out t |
| --- | ---: | ---: | --- | --- |
| Always long ZN | +2.87 / +1.34 | −1.28 / −0.28 | +0.78 to +1.75 | −1.07 to +0.90 |
| ATM IV rule | −0.88 / −0.56 | −4.53 / −1.61 | −1.06 to −0.01 | −2.55 to −1.00 |
| H1 minus ATM IV, paired | −0.29 / −0.40 | −0.21 / −0.10 | −1.10 to +0.97 | −0.48 to +0.46 |

The paired 95% NW intervals were [−1.69, +1.11] bp in development and [−4.57, +4.15] bp in
validation. Removing the worst paired month makes the point estimate slightly positive
in either window. Best and worst months, the mean without each, and year-level statistics
for every headline series are in the machine-readable results. [Results](results.json)

### Registered secondary tests

| Development rule | Months | Desk net | NW t | One-sided p | Holm p | Leave-one-year-out t |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| S1 ZF | 90 | −0.99 | −0.86 | 0.804 | 1.000 | −1.31 to −0.51 |
| S2 through fourth-last marked session | 90 | −0.91 | −0.80 | 0.787 | 1.000 | −1.29 to −0.54 |
| S3 put skew | 90 | −1.54 | −0.99 | 0.838 | 1.000 | −1.57 to −0.54 |
| S4 sign above earlier median | 90 | −1.39 | −0.63 | 0.735 | 1.000 | −0.95 to −0.29 |
| S5 ES–ZN safe-haven regime | 0 | — | — | — | — | — |

Holm retained five slots and assigned the unavailable S5 slot a computational p of 1.
S5 has no empirical p-value. There were five scored signal variants including H1, two
scored benchmarks, and one unavailable variant. The deflated Sharpe calculation used
all eight registered IDs as the multiplicity count, with dispersion estimated from the
seven observed development monthly Sharpes. H1's deflated Sharpe probability was 0.0305
in development and 0.0000258 in validation using the same development-derived hurdle.
This is a moment-based diagnostic under the Sharpe test assumptions. The registered
decision uses the NW gates above. [Trial records](trials.jsonl)

### Tenor diagnostics

A bracketed estimate takes the input maturity closest to 30 days, with ties going to
the shorter maturity. Tercile cutoffs use the valid scored observations within each
window, with ties assigned to the lower bin. The cuts condition realized H1 returns
on tenor and retain the original positions and costs. Months with carried or flat
targets and no current tenor remain in H1 and have their own row below.

| H1 subset | Dev. months | Dev. net / NW t | Val. months | Val. net / NW t |
| --- | ---: | ---: | ---: | ---: |
| Chosen tenor 8–45 days | 71 | −0.94 / −0.57 | 14 | −8.46 / −1.46 |
| Low tercile | 32 | −1.00 / −0.37 | 13 | −9.22 / −1.48 |
| Middle tercile | 34 | +0.01 / +0.00 | 10 | −1.36 / −0.35 |
| High tercile | 18 | −2.05 / −0.97 | 12 | −6.40 / −1.31 |
| No current LJV tenor | 6 | −6.02 / −1.41 | 12 | −1.06 / −0.54 |

The development cutoffs were 17 and 21 days. The validation cutoffs were 21 and 49⅔ days.
All 35 validation months with a fresh LJV used single-expiry extrapolation. Twenty-seven
of the 84 development months with a fresh value did so. The shorter-tenor result offers
little support for a clean positive effect, with only 14 such observations in validation.

## Data and clock limitations

- The rate and option extract contains 151 ES month ends. LJV is valid at 132, ATM IV at
  148 and skew at 148. The American-style options use the registered Black-76 treatment.
  After the legacy serial options disappeared from this archive, quarterlies dominate.
  The panel depends on indicative settlement prices, which can be stale or tick-bound,
  and a single expiry assumes constant LJV per day out to the target tenor. The data audit
  measures historical settlement and early-exercise quality. [ES option data audit](../../../data_reports/es_option_tail.md)
- The frozen extract has no ES price series for the S5 return-correlation gate, the monthly
  position correlation with XMOM-1's ES sign, or the 63-session ES–ZN correlations by year.
  The CYCLE-1 correlation requires core CPI history for its trend-inflation fit. That history
  is absent from this extract. All four outputs are marked unavailable.
- ZN and ZF each had 3,141 C1 marks out of 3,238 sessions, with zero intrahour fallbacks and
  50 paired roll marks. Five nominal first-session marks moved to the next eligible session,
  including June 2010 before signal history existed. I interpreted S2's fourth-last session
  as the fourth-last **marked** session. This moves 21 nominal dates over the full calendar,
  including eight in validation where S2 was unscored.
- The prescribed front mapping comes from the previous session's **completed** volume.
  Placing its roll at 15:00 that session assumes advance knowledge of the published mapping.
  At seven ZN rolls and eight ZF rolls the incoming contract had no cumulative volume lead
  over the outgoing one as of the roll mark. This is a point-in-time execution limitation of
  the mandated schedule. The price and signal checks condition on that schedule.
- The replay checked all 151 monthly cutoffs for each root. It replaced the unpublished
  option payloads and corrupted all OHLC from bars completing after each mark. Across both
  roots this covered 2,702,588,052 OHLC-cell/cutoff pairs and 22,952 option-row/cutoff pairs.
  The signals, daily returns through the cutoffs and held weights were unchanged. A synthetic
  fixture checked exclusion of the bar starting at 15:00, the fallback and unmarked-session
  cases, and dated tick lookup. A separate replay reconciled all 137 H1 weights and monthly
  desk-net P&Ls, the two gross and stress means, and both NW t statistics.

## Relation to the papers

Rubin and Ruzzi report that monthly S&P 500 left-tail risk predicts higher Treasury
excess returns across one- to ten-year maturities over 1996–2018, with positive
out-of-sample forecast gains from 2007–2018. Their predictor takes the square root of
annualized LJV and comes from SPX option mids. TAIL-1 uses 30-day integrated LJV in
variance units from American ES settlements, an expanding clipped position, and rolled
ZN returns at the specified 15:00 clock with desk costs. Development overlaps the
paper's sample only from 2011 to 2018. Validation is later. The futures rule lost money
in both windows and had no measured advantage over its ATM benchmark. The paper's
regression and incremental forecast claims and this strategy's net P&L ask different
questions. [Rubin and Ruzzi (2020), Bank of Italy working paper](https://www.bancaditalia.it/pubblicazioni/temi-discussione/2020/2020-1311/en_Tema_1311.pdf)

Bollerslev, Todorov and Xu supply the deep-OTM put tail fit and integrated jump-variation
formula used by the panel. Their paper studies tail-risk premia and equity return
predictability. The ES panel fits shape and level by individual expiry from settlements,
uses the dated futures settlement directly for the forward, and discounts with EFFR.
Rubin and Ruzzi instead fit the shape weekly and level daily across maturities, estimate
the forward with put-call parity, and use a yield curve for discounting. Those differences
affect what the two LJV series can measure, especially when a long expiry must stand in
for 30 days. [Bollerslev, Todorov and Xu (2015), JFE](https://public.econ.duke.edu/~boller/Published_Papers/jfe_15.pdf)

## Round 2

The frozen H1 result warrants rejection in this lane. For a separately registered
replication, I would first establish usable European-style options in the paper's 8–45-day
range and obtain same-clock ES return coverage for S5. I would freeze a Treasury roll
rule whose inputs are known by 15:00 and compare the option measure against ATM IV on
matched dates. The design question is whether a closer measurement of the paper's
predictor survives the same futures test.

## Plain language

The rule used the price of protection against a stock-market crash to decide how much
Treasury futures exposure to hold the following month. It lost money before and after
trading costs in both periods. A rule based on ordinary option volatility also lost
money, by slightly less. This study gives no reason to use the crash-protection signal
for the registered Treasury trade.

From the repository root with `USTALPHA_DATA_DIR` set to the frozen TAIL-1 extract, run
`uv run --locked python research/signals/TAIL-1/codex/study.py`. The script runs its
self-checks and writes `results.json` and `trials.jsonl` beside itself.
