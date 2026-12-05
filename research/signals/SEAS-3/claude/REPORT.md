# SEAS-3 · Annual Treasury cycle in ZN · round 1 (Claude)

Run `claude-r1-20261205`, `study.py` (sha256 in `results.json`), on the SEAS-3 study extract
(sessions 2010-06-08..2022-12-30). Deliverables: `results.json`, `holds.csv` (one row per scheduled
H1 active month; dates, contracts, positions and derived returns only), `trials.jsonl` (54 records:
9 candidates × 2 windows × 3 metrics). Units: yield bp per unit of USD 3k DV01 per active month;
USD per USD 3k DV01. Desk cost `desk-v1` at USD 3k DV01 per order, two orders a hold; stress
`tick-v1`.

**Verdict, round 1: reject.** Kill criteria 1 and 2 both fail. H1 loses money in development and in
validation. So does every secondary variant, except S1, which is weakly positive in development but
not significant.

## (a) What I did, and every deviation

The pre-registration (`../README.md`) is implemented as written.

- **Grid G.** For ZN (and ZF, ZB for S3/S4), the C1 mark of a contract on a session is the close of
  its 1-minute bar starting at 14:59 New York time. UTC is converted with DST. The fallback is the
  last bar starting 14:00-14:58 on the session's own New York date. G = the sessions on which the
  `rolls()` front has a C1 mark. `is_front` in the bars agrees with `rolls()` on all 3,237
  roll-table sessions. G has 3,141 sessions for each root. **No fallback mark was ever needed**:
  every G mark is a 14:59 bar. The 96 roll-table sessions without a front mark are early closes and
  holidays (Thanksgiving Friday, Christmas Eve, July 3/4, Good Friday, Juneteenth, Hurricane Sandy)
  plus vendor gaps (section d).
- **Holds.** For each month m, entry is at the C1 mark of the last G session of m−1. Exit is at the
  C1 mark of the fourth-to-last G session of m (for S2, the last G session). Both marks are in the
  contract that is front on the exit session (definition 4). 17 of the 75 H1 holds enter in what is
  still the second contract at the entry session (quarterly delivery months). No hold is rolled
  inside. Holds span 17.9 G sessions on average (the pre-registration estimated 18.6 from the roll
  table).
- **Positions** come from the calendar month only (+1 Sep-Nov, −1 Mar-May). Gross g = −s·Δy, with
  Δy = −10⁴ (P_b − P_a) / P_a / D and D = 6.3 (ZF 4.1, ZB 13.5). Net = g − 2 × the desk cost per
  order at USD 3k DV01 (`ustalpha.eval.desk_cost`, the extract's `desk_cost.toml`). Only the
  per-hold cost at 3k is written: in `holds.csv` and as `mean_cost_bp_per_hold`. The stress is one
  tick plus USD 2.50 per contract per round trip. The tick is matched on instrument id, raw symbol
  and the entry date. The stress is taken in price bps at the entry mark and divided by D. The face
  value is USD 100,000, checked against `unit_of_measure_qty`.
- **Exclusions.** (i) `configs/data_quality.csv` rows with action `exclude`, root `*` or the root,
  and schema `*` or `ohlcv-1m`, covering a G session in (a, b]. (ii) No C1 mark of the hold's
  contract at a or at b. The script asserts scheduled = traded + excluded for every variant and
  window. **H1: 51 of 51 development holds and 24 of 24 validation holds traded; none excluded.**
  This matches the pre-registered 51 and 24. The only exclusion anywhere is June 2010 in benchmarks
  (c) and (d): its entry is at end-May 2010, before the extract (reason "no C1 mark at entry").
- **Statistics** use the active-month series in date order, development and validation separately:
  - NW t with lag max(floor(4(T/100)^(2/9)), 2): 3 in development, 2 in validation.
  - A 95% interval from the NW standard error.
  - Sharpe = √(active months a year) × mean / sd (√6 for H1).
  - The annual contrast (sum of a year's active-month net) with its t over years.
  - Best and worst month, leave-one-year-out t range, by year, by leg, and the stress.
- **Secondary family** (S1-S5): the one-sided p comes from the NW t with a Student t of n−1 degrees
  of freedom. Holm is applied within each window.
- **Deflated Sharpe** of H1 in development, with N = 9 (every candidate in `trials.jsonl`, benchmarks
  included) and N = 6 (H1 + S1-S5). It uses the cross-trial sd of the development per-hold Sharpes.
- **Causality self-check** (`causality` in `results.json`):
  1. Replacing every ZN price with noise leaves G unchanged, along with every hold's sessions,
     contract, position and kept/excluded status. No price enters the rule.
  2. For each of the 75 H1 holds, every price after its exit bar was corrupted and the whole
     pipeline rebuilt. That hold's return, and every position and hold, were unchanged (0 of 75
     changed).
  3. Both marks of a hold are always in the same contract.

Choices the pre-registration left open (not deviations):

- p-values from the Student t.
- Holm applied within each window.
- Sharpe annualised by each variant's own number of active months a year.
- The tick looked up on the entry date.
- The S2 month-end correlation, defined below.
- Benchmarks (c) and (d) run on the same hold rule.

Disclosure: while inspecting the config I printed all of `configs/data_quality.csv`. It contains
one row dated 2025-11-28 (a CME incident note, no price). That row was not used: the script drops
every row dated 2023-01-01 or later before use.

## (b) Results

### H1 (desk cost, USD 3k DV01 per order)

| | development | validation |
|---|---:|---:|
| holds (long / short) | 51 (27 / 24) | 24 (12 / 12) |
| mean gross, bp | −1.77 | −7.19 |
| mean net, bp | **−1.83** | **−7.24** |
| median net, bp | −3.99 | −11.29 |
| sd net, bp | 16.5 | 29.6 |
| hit rate | 45% | 38% |
| NW t (net) | **−0.78** | **−1.23** |
| 95% interval (NW), bp | −6.4 .. +2.8 | −18.8 .. +4.3 |
| Sharpe (annual, √6) | −0.27 | −0.60 |
| USD per hold / per year | −5,483 / −32,899 | −21,723 / −130,335 |
| stress `tick-v1` net, bp (t) | −2.00 (−0.85) | −7.41 (−1.26) |
| autumn leg net, bp (t) | −2.03 (−0.61), n 27 | −12.93 (−2.10), n 12 |
| spring leg net, bp (t) | −1.60 (−0.49), n 24 | −1.55 (−0.17), n 12 |
| best month (mean without) | 2013-05 +35.1 (−2.57) | 2022-03 +72.5 (−10.71) |
| worst month (mean without) | 2016-11 −52.5 (−0.81) | 2022-09 −81.7 (−4.00) |
| leave-one-year-out NW t | −1.51 .. −0.41 | −3.28 .. −0.63 |
| annual contrast, bp a year (t over years) | −10.4 (−1.03), 9 years, 3 positive | −43.4 (−1.75), 4 years, 1 positive |

By year (sum of active-month net, bp):

| year | 2010 (autumn only) | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| net | −11.7 | −34.1 | −46.9 | +53.3 | +3.2 | −4.2 | −24.3 | −35.2 | +6.7 |

| year | 2019 | 2020 | 2021 | 2022 |
|---|---:|---:|---:|---:|
| net | −89.3 | −55.7 | −55.9 | +27.1 |

With full cycles only (2011-2018), the development contrast is −10.2 (t −0.89).

**How much rests on one or two years.** The loss does not come from one bad year:

- Without the worst year (2012), the development contrast is still −5.8 (t −0.57).
- The only clearly positive year is 2013 (the May 2013 taper-tantrum short). It keeps the result
  from being worse: without 2013 the contrast is −18.3 (t −2.63); without 2013 and 2018, −21.9.
- Every leave-one-year-out t is negative in both windows.

**Uncertainty and power.**

- The development 95% interval (−6.4, +2.8) excludes the L0-implied effect at the 2004-2009 size
  (7.6 bp; the probability of a mean this low is about 0).
- It lies just below the 1972-2003 size with month-ends flat (3.1 bp). If that were the true
  effect, a mean this low would have a probability of about 1.8% (normal approximation).
- It cannot exclude a small positive effect of 1-2 bp, which this sample could never have detected
  (the minimum detectable mean is about 3.9 bp at t 1.5).
- Validation is only a sign check (sd 29.6 bp, 24 holds).

### Benchmarks (net, bp per active month; NW t)

| | development | validation |
|---|---:|---:|
| (a) zero | 0 | 0 |
| (b) long in the same six months | −0.37 (−0.18), n 51 | −5.75 (−0.99), n 24 |
| (c) placebo: long Dec-Feb, short Jun-Aug | −3.47 (−1.20), n 51 | −4.03 (−1.19), n 24 |
| (d) every month long | +0.40 (+0.20), n 102 | −5.05 (−1.19), n 48 |

H1 equals (b) in autumn and −(b) in spring; the script checks this hold by hold. Over these holds
the long ZN drift is about zero in development and negative in validation (the 2021-2022 selloff).

### Secondary family (one-sided, Holm, 5 tests)

| test | development net (t) | p | Holm p | validation net (t) |
|---|---:|---:|---:|---:|
| S1 shift one month earlier (Aug-Oct / Feb-Apr) | +1.69 (+0.83) | 0.21 | 1.00 | −4.63 (−0.67) |
| S2 month-end included | −4.08 (−1.62) | 0.94 | 1.00 | −5.85 (−0.95) |
| S3 ZF (D 4.1) | −0.92 (−0.41) | 0.66 | 1.00 | −8.67 (−1.34) |
| S4 ZB (D 13.5) | −2.23 (−1.01) | 0.84 | 1.00 | −4.94 (−1.00) |
| S5 long autumn only | −2.03 (−0.61) | 0.73 | 1.00 | −12.93 (−2.10) |

None is significant. Only S1 is positive in development, and it is negative in validation.

**S2 and the month-end.** The month-end return is a long ZN position from the fourth-to-last to the
last G session's mark, in the S2 contract, signed by the H1 position.

- It averages −2.20 bp in development (NW t −2.59) and +1.43 bp in validation (t +0.87). Adding the
  month-end makes development worse.
- S2 net correlates with this signed month-end return at +0.36 in development and +0.09 in
  validation. With the unsigned long month-end return, the correlations are −0.14 and −0.15.
- H1 net correlates with the signed month-end return at −0.04 and −0.22. H1 is close to independent
  of EOM-1's window, as designed.

**Deflated Sharpe** of H1 in development: per-hold Sharpe −0.11, SR0 0.15 with N = 9, so DSR 0.03
(0.04 with N = 6). PSR against zero is 0.22. Variants evaluated: 9.

### Kill criteria

| criterion | value | outcome |
|---|---|---|
| 1 development: mean net > 0 and NW t ≥ 1.5 | −1.83 bp, t −0.78 | **fail → reject** |
| 2 validation: mean net > 0 | −7.24 bp | **fail → reject** |
| 3 stress (only if 1-2 pass) | development stress net −2.00 bp | would fail; not applicable |
| 4 placebo (only if 1-2 pass) | (c) −3.47 < H1 −1.83 | would pass; not applicable |
| 5 forward holdout | | not run (L2 only) |

**Round-1 verdict: reject.**

## (c) Comparison with Kamstra, Kramer and Levi (2015) and the L0

Mean long ZN return by hold month: bp of yield gained by a long, H1 exit rule. Development covers 8
or 9 years per month, validation 4.

| | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| development | +8.7 | −3.0 | −3.7 | +5.3 | +3.1 | −2.8 | +4.8 | +10.9 | −0.3 | −2.0 | −3.7 | −11.3 |
| validation | −5.0 | −10.7 | +0.2 | −8.7 | +12.9 | −5.1 | +9.1 | −4.9 | −29.6 | −12.0 | +3.0 | −9.2 |

- **The October peak is not visible.**
  - October is negative in development (−2.0, t −0.37) and in every validation year (−12.0, t −7.9
    over 4 years).
  - The whole autumn leg is negative in both windows. In development, September, October and
    November are all at or below zero.
  - The paper uses whole months. With month-end days included, October is −2.3 in development and
    −11.5 in validation, so the picture is the same.
- **The April trough is not visible in development.**
  - April is +5.3 and May +3.1, both positive: the opposite of the paper. Only March is negative
    (−3.7).
  - In validation April is negative (−8.7, carried by one of the four years), but May is the
    strongest month (+12.9).
- **The L0 had already warned about this.** After 2004 the autumn gain came from November 2008,
  with September and October negative, and the spring trough held in April and May. In 2010-2022
  the spring trough is gone too.
- **No new pattern should be read into these numbers.** The largest development month means are
  August (+10.9) and January (+8.7), and the weakest is December (−11.3). None is significant
  (|t| ≤ 1.6), and treating them as a new pattern would be data mining.
- **Conclusion.** In ZN futures after 2010, neither the paper's shape nor its sign appears. Three
  explanations fit: the effect faded after publication or after 2009; it is much smaller than the
  futures sample can see; or the earlier pattern was specific to its sample. This study cannot
  tell these apart.

## (d) Data problems

1. **Vendor gaps not listed in `data_quality.csv`.** ZN, ZF and ZB have:
   - no bars from 14:00 to 15:59 New York time on session 2020-02-27;
   - bars only from 03:00-08:59 and 15:00-16:59 on 2020-02-28;
   - no bars after 10:10 on 2020-06-30.

   Under the rule (and `PROCESS.md` 2b), these sessions are not in G and the hold return spans them.
   - Consequence: the **March 2020** short enters at the 2020-02-26 mark instead of 2020-02-28. It
     therefore carries the late-February 2020 rally: −53.9 bp under the registered rule.
   - Sensitivity (not registered): entering at the open of the first bar at or after 15:00 on
     2020-02-28 gives −35.6 bp. The validation mean becomes −6.48 (t −1.14). Without March 2020 it
     is −5.21.
   - The verdict does not depend on it. The 2020-06-30 gap only moves the entry of July 2020, which
     is a flat month.
2. **The 2014-10-03 exclude row** (vendor gap, payrolls day).
   - The session is missing from the extract entirely, so it is not a G session. The literal rule
     (i) therefore excludes nothing, and October 2014 is kept. Its return spans 2014-10-02 to
     2014-10-06 in one contract.
   - Sensitivity without October 2014: development −2.45 bp (t −1.02).
3. The roll table has a one-bar "session" on Sunday 2018-08-05. It has no mark and is not in G, so
   it does no harm.
4. 2010-06 to 2015-11 is flagged, not excluded, because MDP-2 spread-leg prints can enter OHLCV
   bars. A 14:59 close could be such a print. I did not check bar by bar; one bad mark would move
   one hold.
5. `instruments.contract_multiplier` is a placeholder (2³¹−1), and `unit_of_measure_qty` is missing
   for the first contracts. The fee conversion uses the CME face value of 100,000. The script
   asserts this equals `unit_of_measure_qty` wherever that field is present.

## (e) What I would change in round 2

The rule failed both gates with a negative sign. Round 2 should not search for a variant that turns
it positive: any January or August pattern above is post hoc. If round 2 runs, I would spend it on
explaining the result, not rescuing it, with at most these:

1. **Volatility-scaled holds.** Scale the risk of each hold by trailing 60-session ZN volatility,
   with the setting chosen on development. Validation's sd is twice development's, so a few
   2020-2022 holds dominate.
2. **The same rule on the GSW 10-year zero for 2010-2022.** The curve rows are already in the
   extract. This shows whether the futures result matches the cash curve and rules out an artefact
   of how the futures returns are built.
3. **Whole calendar months** (KKL's definition) with the EOM-1 month-end return regressed out, to
   compare with the paper on its own definition.
4. **The forward window** (2026-12 to 2028-11) stays the only further test of the registered H1,
   and only if the study is ever raised to L2. On this evidence I would not raise it.

## (f) Plain language

The idea was that investors grow more cautious in autumn and buy safe Treasuries, then take more
risk in spring and sell them. A desk could then buy 10-year futures from September to November and
sell them from March to May. Older data (1972-2009) showed something like this.

In 2010-2018 the rule lost about 1.8 bp a month, about USD 5,500 a hold at USD 3k DV01. In
2019-2022 it lost about 7 bp a month. October, the paper's best month, was negative; April, its
worst month, was positive. Trading costs are tiny and make no difference here: the pattern is
simply not in recent futures prices. The sample is small, so a very small real effect cannot be
ruled out. Still, there is no case for trading it, and the rule is rejected.
