# ES option tail panel data audit

The 8–100-day window supplies a listed quarterly at all 198 month ends. The 30-day
panel has valid LJV at **145 of 198** month ends (73.23%), ATM IV at **194 of 198**
(97.98%) and 25-delta put skew at **186 of 198** (93.94%).

The held Databento GLBX files in `databento/E/cross_opt_main` and `cross_opt_main_split`
include the legacy `ES.OPT` parent. European weeklies and month-end options use separate
parents. The revision 1 inventory found zero European outright definitions or matching
settlements in the archive. The amended builder selects American-style `ES` outright calls
and puts. [CME historical contract specifications](https://www.cmegroup.com/content/dam/cmegroup/education/modules/files/EQ240_EQ_for_AIT.pdf#page=3),
[Databento parent symbology](https://databento.com/docs/examples/futures/futures-product-options).

## Universe and clocks

- Legacy `ES` options are American-style. March, June, September and December series are
  quarterly. The other months are serials. CME began replacing the serials with European
  `EW3` on February 22, 2016. The last legacy serials expired in May 2016.
  [CME Globex notice on the serial-to-EW3 transition](https://www.cmegroup.com/tools-information/lookups/advisories/electronic-trading/20160215.html),
  [CME Clearing listing schedule](https://www.cmegroup.com/tools-information/lookups/advisories/clearing/files/Chadv16-025A.pdf).
- The builder reads the local v1 GLBX `definition` and `statistics` tables. A definition
  must be published and activated by the valuation clock. Its stated underlying symbol
  and ID must both match a dated `ES.FUT` settlement on the same CME trade date. Calendar
  tenors use local expiry date minus trade date. TAIL-1 Amendment 1 extends the inclusive
  range from 8–45 to **8–100 days** so that a later quarterly can enter when the nearest
  quarterly is over 45 days away. Under the old window, 77 of 198 month ends had no listed
  expiry and 87 lacked valid LJV. The builder accepts `--min-days` and `--max-days`. The
  archive's `ohlcv-1d` close is a trade-bar value, so the price input is the `statistics`
  settlement. Open interest is kept if the message has the same reference date and is
  available by the snapshot cutoff. It does not enter the measure.
  [TAIL-1 Amendment 1](../signals/TAIL-1/README.md#amendment-1-2026-12-04-before-any-study-no-statistic-against-treasury-returns-was-computed),
  [Databento GLBX feed specification](https://databento.com/docs/datasets/glbx-mdp3).
- Month ends come from the ES futures session calendar, independent of option coverage.
  At month end the nominal ES settlement is 15:00 Chicago (16:00 New York). Before
  2020-10-26 regular days use 15:15 Chicago. The fixed `available_at` cutoff is 17:00
  Chicago on the valuation date. Use that timestamp for as-of joins. It allows time for
  dissemination and is later than the 15:00 New York Treasury mark in the TAIL-1 card.
  The valuation clock is nominal on early-close days. Settlement rows use the exchange's
  `ts_ref` date and the vendor's receipt time. The latest eligible final is preferred
  within actual marks, with a timely preliminary allowed. After the move to MDP 3 the
  intraday flag is excluded and theoretical option marks are flagged and screened out.
  Before 2015-11-20, the older flag convention applies and Sunday replays cannot revise
  the preceding Friday snapshot.
  [CME month-end fixing](https://www.cmegroup.com/trading/equity-index/fairvaluefaq.html),
  [CME settlement clock change](https://www.cmegroup.com/notices/ser/2020/09/SER-8591.pdf),
  [Databento MDP 2 and MDP 3 flags](https://databento.com/docs/datasets/glbx-mdp3).
- Discounting uses the latest available **EFFR**, from the local FRED `EFFR` series, as a
  flat annual continuous-rate proxy. Assign each observation a 14:30 New York timestamp
  on the next modeled Fed business day, allowing for same-day revisions. Use the latest
  stamp by ES valuation time, with a seven-day tolerance. The FRED file represents its
  current vintage, and the holiday schedule and release times are modeled.
  [FRED EFFR](https://fred.stlouisfed.org/series/EFFR),
  [New York Fed publication and revision policy](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates).

## Screening and estimator

A settlement is stale after five unchanged consecutive session marks for the same option
and future if the five-session futures settlement range is at least 0.25% of the first
futures settlement. Zero premiums and positive premiums at or below the 0.05-point reduced
tick are separate flags. For paired strikes, flag both legs if the absolute residual of
`C − P − exp(−rτ)(F − K)` exceeds 0.50 index points. A missing leg leaves parity unchecked.
Settlement-only files cannot establish whether a put had an executable positive bid.
Black-76 IVs are retained for diagnostics when the bounds permit inversion. Surface
calculations screen unavailable, stale, tick-floor, parity-breaking, theoretical and
nonpositive-IV marks. [CME reduced option tick](https://www.cmegroup.com/rulebook/CME/IV/350/358A/358A.pdf).

For American quotes the parity residual is a quality screen. An early-exercise premium on
either paired leg can contribute to it. The audit below measures the premium for the puts
that pass the existing screens and enter LJV. It covers settlement-based estimates.

Expiry ATM IV interpolates between the nearest usable OTM put and call strikes around the
forward, averaging the two at an exact ATM strike. The put IV at 25 delta interpolates the
first crossing outward from the forward in absolute undiscounted Black-76 put delta.

For LJV, let `k = log(K/F)`, `τ = days/365`, and let `b = 3 σ_ATM sqrt(τ)`. Use puts
strictly below `F exp(−b)`. Moving outward, retain successively lower premiums and require
at least five distinct usable strikes. Equations (3.3) and (3.4) of Bollerslev, Todorov and
Xu give the following absolute-deviation fits for the left-tail shape and level. Equation
(3.2) gives the integrated jump variation, in squared decimal log-return units.

```text
alpha   = median[(log P_i − log P_(i−1)) / (k_i − k_(i−1))] − 1
log phi = median[log P_i + rτ − log(τF) − (1 + alpha) k_i] + log(alpha(alpha + 1))
LJV(τ)  = τ phi exp(−alpha b) [(alpha b)^2 + 2 alpha b + 2] / alpha^3
```

The fit requires positive `alpha` and finite positive LJV. Rubin and Ruzzi use the same
absolute-deviation equations (2)–(3), then take the square root of annualized LJV in
Equation (4). Their implementation pools SPX bid-ask mids across maturities, fits the
shape weekly and the level daily, derives the forward from put-call parity and discounts
using a yield curve. They screen candidate puts at −2.5 maturity-normalized IVs and use a
three-sigma cutoff for the final 30-day integral. This implementation estimates both
parameters for each ES settlement expiry and date, takes the futures settlement directly,
uses EFFR, and uses the expiry's three-sigma cutoff for both strike selection and the
integral. The five-strike requirement applies to fit puts. The papers' paired-strike
requirement serves their forward estimation. [Bollerslev, Todorov and Xu (2015), pp. 119–120](https://public.econ.duke.edu/~boller/Published_Papers/jfe_15.pdf#page=7),
[Rubin and Ruzzi (2020), §2.2](https://www.bancaditalia.it/pubblicazioni/temi-discussione/2020/2020-1311/en_Tema_1311.pdf).

## Early exercise

The builder inverts Black-76 on the published American option settlement. At each
month end it evaluates the Barone-Adesi and Whaley quadratic approximation at the fitted
IV of every put retained in a valid American expiry-level LJV fit. The model uses the same
dated futures mark, ACT/365 tenor and discount rate, with zero cost of carry for the futures
price. The premium is the approximate American value minus the Black-76 value at that IV.
The IV reduction is the original IV minus the Black-76 IV after subtracting that premium
from the settlement. One vol point is 0.01 in annual decimal IV. Each yearly percentile
pools the puts across that year's month ends and is checked against the 0.5-vol-point
threshold. The panel uses the published settlements throughout.
[Black (1976)](https://doi.org/10.1016/0304-405X(76)90024-6),
[Barone-Adesi and Whaley (1987), Eqs. (20)–(25) and futures specialization](https://www.whaley.info/_files/ugd/1362e1_c5a5f61ff2a64007aaaa5822056a0726.pdf).

All 9,506 audited fit puts could be reinverted (100%). The yearly 95th-percentile
check exceeded the threshold in 0 of 17 years (0%).

## The 30-day measures

For each measure, a valid exact 30-day expiry takes precedence. Otherwise the nearest
valid expiry on each side supplies the interpolation. Within each tenor, prefer the
chain with more usable strikes for that measure, followed by series and underlying
identifiers. LJV interpolates cumulative variation. The IV components interpolate total
variance and convert back to annual IV. Skew subtracts ATM IV from 25-delta put IV using
the same two expiries for both components.

When valid expiries lie on one side of 30 days, use the nearest even if several are
available. Hold LJV per calendar day constant, giving `ljv_30d = ljv × 30 / days`.
Hold ATM IV and 25-delta put skew flat at the selected expiry's own values. The
Rubin–Ruzzi-scale volatility is `sqrt(ljv_30d × 365/30)`. A measure stays null when no
valid expiry is available in that month's snapshot.

The monthly table records `*_tenor_low_days` and `*_tenor_high_days` for `atm`, `ljv`
and `put25`. Both days equal the selected tenor for a single expiry and are null for a
gap. The `*_extrapolated` flag marks a single tenor other than 30 days. `no_*_bracket`
is true for a gap or extrapolation. `*_strikes_used` and `*_expiries_used` record counts,
with `put25_atm_strikes_used` recording the ATM anchors for the skew calculation.

## Quality and coverage

The ES futures calendar has 4,245 weekday CME sessions from 2010-06-07 through
2026-11-30. The window contains 7,479 daily expiry snapshots, of which 4,361 are
quarterly and 3,118 are serial. Valid expiry-level LJV is available for 3,038
quarterly and 2,991 serial snapshots. Quality checks can overlap.

| Check | Count | Share |
| --- | ---: | ---: |
| Sessions with no eligible EFFR observation | 0 / 4,245 | 0.00% |
| Sessions with no expiry in the window | 9 / 4,245 | 0.21% |
| Missing option settlements | 79,632 / 3,404,252 listed marks | 2.34% |
| Stale option settlements | 104,867 / 3,324,620 observed marks | 3.15% |
| Theoretical marks flagged in the MDP 3 era | 14,734 / 3,324,620 observed marks | 0.44% |
| Preliminary settlements | 3,321,811 / 3,324,620 observed marks | 99.92% |
| Zero settlements on deep OTM puts | 24,783 / 621,722 marked tail puts | 3.99% |
| Minimum-tick settlements on deep OTM puts | 149,669 / 621,722 marked tail puts | 24.07% |
| Put-call parity breaks | 317,437 / 1,662,307 checked strike pairs | 19.10% |
| Expiries missing the matching futures settlement | 155 / 7,479 listed expiries | 2.07% |
| Expiries with fewer than five usable tail strikes | 1,450 / 7,479 listed expiries | 19.39% |
| Expiries with an invalid fit after the five-strike screen | 0 / 7,479 listed expiries | 0.00% |
| Sessions with no valid expiry-level LJV | 1,268 / 4,245 | 29.87% |
| Month ends with missing 30-day LJV | 53 / 198 | 26.77% |
| Month ends with missing 30-day ATM IV | 4 / 198 | 2.02% |
| Month ends with missing 30-day put skew | 12 / 198 | 6.06% |

Each measure has 69 bracketed month ends and zero exact 30-day inputs. A single
expiry supplies 76 LJV, 125 ATM IV and 117 put skew values. The annual means below
use the available month ends for each measure. LJV is in squared decimal log-return
units over 30 days.

| Year | CME sessions | Sessions with expiry | Sessions with valid LJV | Month ends | Valid LJV | Valid ATM IV | Valid put skew | Mean ATM IV (annual %) | Mean LJV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2010 | 149 | 149 | 145 | 7 | 7 | 7 | 7 | 21.97% | 0.001812 |
| 2011 | 258 | 258 | 252 | 12 | 12 | 12 | 12 | 20.81% | 0.00207 |
| 2012 | 258 | 258 | 253 | 12 | 12 | 12 | 12 | 15.85% | 0.001043 |
| 2013 | 252 | 252 | 252 | 12 | 12 | 12 | 12 | 13.10% | 0.0007277 |
| 2014 | 250 | 250 | 244 | 12 | 11 | 11 | 11 | 12.11% | 0.0007484 |
| 2015 | 259 | 259 | 248 | 12 | 12 | 12 | 12 | 15.52% | 0.001114 |
| 2016 | 258 | 258 | 245 | 12 | 11 | 11 | 11 | 13.13% | 0.0008106 |
| 2017 | 257 | 257 | 248 | 12 | 12 | 12 | 12 | 9.11% | 0.0005812 |
| 2018 | 258 | 255 | 167 | 12 | 7 | 12 | 12 | 14.06% | 0.0008917 |
| 2019 | 258 | 255 | 114 | 12 | 7 | 12 | 12 | 13.25% | 0.0008042 |
| 2020 | 259 | 259 | 240 | 12 | 11 | 12 | 12 | 25.92% | 0.003761 |
| 2021 | 259 | 259 | 252 | 12 | 11 | 11 | 11 | 17.16% | 0.002501 |
| 2022 | 258 | 258 | 143 | 12 | 7 | 12 | 12 | 23.35% | 0.002384 |
| 2023 | 258 | 258 | 40 | 12 | 4 | 12 | 10 | 14.06% | 0.000614 |
| 2024 | 259 | 256 | 45 | 12 | 3 | 12 | 9 | 12.55% | 0.0004831 |
| 2025 | 258 | 258 | 50 | 12 | 3 | 12 | 10 | 14.84% | 0.0008979 |
| 2026 through Nov | 237 | 237 | 39 | 11 | 3 | 10 | 9 | 14.59% | 0.0008546 |
| **Total** | 4,245 | 4,236 | 2,977 | 198 | 145 | 194 | 186 | — | — |

### Chosen tenor by year

Each valid monthly estimate counts once in the table below. For a bracketed estimate,
use the input tenor closest to 30 days to assign the bin, taking the shorter tenor
on a tie. Both input tenors are available in the panel.

| Year | LJV 8–45 | LJV 46–75 | LJV 76–100 | ATM IV 8–45 | ATM IV 46–75 | ATM IV 76–100 | Skew 8–45 | Skew 46–75 | Skew 76–100 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2010 | 7 | 0 | 0 | 7 | 0 | 0 | 7 | 0 | 0 |
| 2011 | 12 | 0 | 0 | 12 | 0 | 0 | 12 | 0 | 0 |
| 2012 | 12 | 0 | 0 | 12 | 0 | 0 | 12 | 0 | 0 |
| 2013 | 12 | 0 | 0 | 12 | 0 | 0 | 12 | 0 | 0 |
| 2014 | 11 | 0 | 0 | 11 | 0 | 0 | 11 | 0 | 0 |
| 2015 | 12 | 0 | 0 | 12 | 0 | 0 | 12 | 0 | 0 |
| 2016 | 6 | 2 | 3 | 6 | 2 | 3 | 6 | 2 | 3 |
| 2017 | 6 | 2 | 4 | 6 | 2 | 4 | 6 | 2 | 4 |
| 2018 | 5 | 2 | 0 | 5 | 4 | 3 | 5 | 4 | 3 |
| 2019 | 5 | 2 | 0 | 5 | 3 | 4 | 5 | 3 | 4 |
| 2020 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 4 |
| 2021 | 3 | 4 | 4 | 3 | 4 | 4 | 3 | 4 | 4 |
| 2022 | 4 | 2 | 1 | 4 | 4 | 4 | 4 | 4 | 4 |
| 2023 | 4 | 0 | 0 | 6 | 2 | 4 | 6 | 2 | 2 |
| 2024 | 3 | 0 | 0 | 5 | 3 | 4 | 5 | 3 | 1 |
| 2025 | 3 | 0 | 0 | 4 | 4 | 4 | 4 | 4 | 2 |
| 2026 through Nov | 3 | 0 | 0 | 3 | 4 | 3 | 3 | 4 | 2 |
| **Total** | 111 | 18 | 16 | 117 | 36 | 41 | 117 | 36 | 33 |

## Local outputs and study boundary

`build_es_option_tail.py` writes `instruments.parquet`, yearly `strikes` and `expiries`,
`sessions.parquet` and `monthly.parquet` under `data/features/v1/es_option_tail`.
`study_extract_tail1.py` copies the pre-holdout CARRY-1 tables to `data/studies/tail1`
and adds `es_tail/monthly.parquet` and a TAIL-1 manifest. The desk cost entry links
to the existing private CARRY-1 table. Both the ES trade date and availability must be
before 2023-01-01. The CARRY-1 source manifest matches the TAIL-1 date windows.

Both scripts ran with default arguments against a temporary data root linked to the
read-only archive. The extract contains 151 pre-holdout month ends, including 132 with
LJV and 148 each with ATM IV and put skew. Of the 132 LJV values, 69 use a bracket and
63 use a single expiry.

The panel measures how the exchange marks protection against large S&P 500 declines.
With only one valid expiry, the 30-day LJV estimate assumes a constant amount of tail
variation per day across tenors. This assumption matters most at the longest tenors.
From 2023 through November 2026, the LJV screen leaves 34 of 47 month ends without a
value even with the wider window.
