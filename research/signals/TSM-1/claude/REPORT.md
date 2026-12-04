# TSM-1 · Claude study, round 1: front-end time-series momentum in ZT

Run `claude-r1-20261204`; code `study.py` (its SHA-256 is in `results.json` and every
`trials.jsonl` record). Data: the CARRY-1 extract through `ustalpha.studies.tsm1` (sessions
2010-06-07 .. 2022-12-30; no bar after 2022-12-31 exists). Decision cost `desk-v1` at USD 3k DV01
per order; stress `tick-v1`. Units: yield bp per unit DV01 per decision period (x 3,000 = USD at
USD 3k DV01). Reproduce from the worktree root:
`USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/TSM-1/claude/study.py` (about 3.5
minutes, most of it the causality check).

**Verdict: H1 rejected at kill criterion 1.** Development mean weekly net −0.41 bp, NW t −1.60. The
sign is wrong as well as the size: in 2010-2018 a 21-session ZT trend was followed by a weak
reversal. No secondary variant comes near significance (all Holm p = 1.00).

## (a) What I did, and every deviation or interpretation

Implemented the pre-registration as written:

1. **Marks.** For each session and contract: the close of the last one-minute bar that starts
   between 14:00 and 14:59 New York on the session's own calendar day. This is normally the 14:59
   bar, which completes at 15:00. A session whose front has no such bar has no mark and is listed.
2. **Returns.** Grid = sessions whose front (`is_front`) has a mark. The return of grid session d
   is `1e4 (P_d / P_prev − 1) / D` in d's front contract, from the previous grid mark to d's mark,
   with D = 1.9 for ZT and 4.1 for ZF. On the switch session the return therefore uses the new
   contract from the previous session's 15:00 mark, which is the roll mark. No return spans two
   contracts: both prices always come from the same symbol, by construction.
3. **Signal and H1.** S_t is the sum of the last 21 grid returns ending at t. The decision is the
   last marked session of each ISO week. The position is long or short USD 3k DV01 of ZT on
   sign(S), flat if S = 0 or undefined, and held to the next decision. It trades only when the
   target changes.
4. **Orders and costs.** A change trades |w_new − w_old| units. At a roll mark it trades |w_old| (to
   close the old contract) + |w_new| (to open the new one). Each unit pays the desk's per-order
   cost at USD 3k DV01. Stress: one tick + USD 2.50 per contract per round trip, half of it per
   order. The tick comes from the contract's definition on the trade date, the price from the mark.
5. **Statistics.** Per week (per month for S2); NW lag max(floor(4(T/100)^(2/9)), 2); development
   and validation reported separately, never pooled; benchmark; diagnostics; the five secondary
   tests (development only, one-sided p from the NW t, Holm); deflated Sharpe over the six
   candidates.
6. **Causality self-check.** At each of 741 cutoffs (every weekly and monthly decision of ZT and
   ZF), the close of every ZT and ZF bar starting at or after 15:00 New York on the cutoff session
   was replaced by random numbers. The whole pipeline (marks, grid, returns, signals, weights) was
   then rerun. Every variant's S and target weight at every decision on or before the cutoff was
   identical: 1,513,438 values compared, check passed. A positive control (corrupting from the
   14:59 bar, which forms the mark itself) changed S at all 11 tested cutoffs, so the check is
   able to fail.

Interpretations the pre-registration left open (none was chosen after seeing results):

- **Unmarked sessions** (97 for ZT; mostly US holidays and early closes) are skipped. The next
  return spans them: 84 returns cover two or more sessions, and each counts as one of the 21.
- **Decision session.** The decision falls on the last *marked* session of the week. 37 of 656
  decisions are not on a Friday (Good Friday, Thanksgiving Friday, Christmas and New Year's Eve
  early closes, and a 2020-02-27/28 vendor gap). No calendar week lacks a marked session.
- **Warm-up.** The first four weeks (decisions 2010-06-11 .. 2010-07-02) have fewer than 21
  returns. They are listed and not scored, rather than scored as flat at zero P&L. The first
  scored decision is 2010-07-09. After it, S is always defined and never exactly zero, so no week
  is flat.
- **End of data.** The last decision (2022-12-30) has no next mark inside the extract, so it is
  listed. The order that closes the previous position at its mark is charged to the previous week.
- **Week identity** (asserted in code): 656 calendar weeks = 338 long + 313 short + 0 flat + 5
  listed.
- **Each secondary rule is scored from its own first defined decision.** S4 needs 63 returns and
  starts 2010-09-10. S5 needs two earlier decisions for its expanding standard deviation and starts
  2010-07-23. S2 starts 2010-07-30.
- **S5 scaling.** w = clip(S / sd(S over strictly earlier weekly decisions), ±1), so the scale is
  ZT's own history only. A roll of a scaled position pays 2|w| orders.
- **Benchmark.** Always long ZT from H1's first scored decision, held through both windows, rolls
  only. It therefore has no entry order in validation.
- **FOMC diagnostic.** Statement and unscheduled-statement dates from
  `configs/calendars/fomc_dates.csv`. A week is flagged when a date X falls in
  (D_k, D_k+1]: statements come before the 15:00 mark.
- **USD per day** = USD per week / calendar sessions in the week.
- **Deflated Sharpe.** The trials are H1 and S1-S5, on weekly-equivalent Sharpe (S2's monthly
  Sharpe ÷ √(52/12)). The benchmark is not a trial.

## (b) Results and verdict on each kill criterion

Weekly, net at `desk-v1`, USD 3k DV01 per order.

| | development (2010-07-09 .. 2018-12-28) | validation (2019 .. 2022) |
|---|---|---|
| weeks | 443 | 208 |
| position changes (reversals) | 109 (108) | 46 (46) |
| share long / short / flat | 0.54 / 0.46 / 0 | 0.48 / 0.52 / 0 |
| mean gross, bp (NW t) | −0.401 (−1.56) | +0.660 (0.73) |
| **mean net, bp (NW t)** | **−0.412 (−1.60)** | **+0.650 (0.71)** |
| NW lag | 5 | 4 |
| annual Sharpe, net | −0.53 | +0.42 |
| hit rate | 0.51 | 0.46 |
| stress net, bp (NW t) | −0.540 (−2.06) | +0.586 (0.64) |
| USD per week / per day at 3k | −1,237 / −251 | +1,949 / +393 |
| best week, bp (mean without it) | +15.0 (−0.447) | +56.1 (+0.382) |
| worst week, bp (mean without it) | −21.4 (−0.365) | −40.1 (+0.847) |
| leave-one-year-out NW t range | −2.03 .. −1.09 | +0.11 .. +1.14 |
| long weeks: n, mean net (t) | 239, −0.14 (−0.41) | 99, −0.25 (−0.22) |
| short weeks: n, mean net (t) | 204, −0.73 (−1.90) | 109, +1.47 (1.13) |

By year, mean weekly net in bp (share of weeks long): 2010 +0.28 (0.65), 2011 −0.65 (0.77), 2012
−0.78 (0.50), 2013 +0.31 (0.50), 2014 −1.06 (0.58), 2015 −1.32 (0.60), 2016 −0.78 (0.44), 2017
+0.71 (0.44), 2018 −0.06 (0.42); 2019 −1.26 (0.52), 2020 +1.72 (0.70), 2021 −0.26 (0.44), 2022
+2.42 (0.24). Six of nine development years are negative.

**Benchmark: always long ZT** (rolls only). Development +0.255 bp/week (NW t 1.02, Sharpe 0.33).
Validation −0.890 (NW t −1.05). **H1 minus always long:** development −0.667 bp/week (NW t −1.97);
validation +1.540 (NW t 1.12). The weekly correlation with the benchmark is +0.08 in development and
−0.12 in validation.

**Diagnostics** (reported, not tests).

- *FOMC weeks.* Development has 68 FOMC weeks. Without them H1 makes −0.503 bp/week (t −1.84); in
  them alone, +0.089 (t 0.14). Validation has 34 FOMC weeks. Without them H1 makes −0.143 (t −0.16);
  in them alone, +4.71 (t 1.46). The validation profit comes entirely from FOMC weeks of the 2020
  and 2022 policy shocks. That fits post-FOMC drift, not a steady trend.
- *Correlation of weekly net with ZT's weekly yield-change proxy.* −0.08 in development, +0.12 in
  validation.

**Secondary family** (development only, desk net, Holm one-sided across the five):

| test | periods | mean net, bp | NW t | p one-sided | Holm p |
|---|---|---|---|---|---|
| S1 ZF instead of ZT | 443 wk | −0.550 | −1.20 | 0.885 | 1.00 |
| S2 monthly decisions | 102 mo | −1.136 per month | −1.20 | 0.884 | 1.00 |
| S3 long only | 443 wk | −0.077 | −0.41 | 0.660 | 1.00 |
| S4 lookback 63 | 434 wk | +0.042 | 0.16 | 0.435 | 1.00 |
| S5 scaled | 441 wk | −0.311 | −1.62 | 0.948 | 1.00 |

None passes. **Deflated Sharpe** of H1 in development (6 trials): weekly SR −0.073 against a
selection benchmark SR0 of 0.053, DSR = 0.004.

**Kill criteria** (pre-registered):

1. **Development: mean weekly net ≤ 0 or NW t < 1.5 → reject. REJECT.** The mean is −0.412 bp and
   the NW t is −1.60, so both conditions trigger. The leave-one-year-out range of the t (−2.03 to
   −1.09) shows that no single year causes it.
2. **Validation: mean weekly net ≤ 0 → reject. Not triggered, but moot.** The mean is +0.650 bp
   (t 0.71). It is concentrated in FOMC weeks of 2020 and 2022, and without the best week it falls
   to +0.38.
3. **L1 → L2: not reached.** Criterion 1 fails, so no round 2 and no holdout.

**Power, as written down in advance.** The NW standard error of the development mean is
0.258 bp/week. The one-sided 95% upper bound of the mean is therefore +0.012 bp/week: an annual
Sharpe of about 0.02. The data rule out the literature's 0.3-0.8 for this rule in 2010-2018. This
is a negative result with power, not merely an absent positive.

## (c) Comparison with Sihvonen (2024) and Huang, Li, Wang and Zhou (2020)

**Sihvonen** finds that a bond's past one-month excess return predicts its next month. The sample
is US 1-10 year bonds, monthly, 1971-2019. The effect is strongest at short maturities and after
positive months, with Sharpe above 0.8. None of this appears in front-end futures after 2010:

- The paper's own horizon (S2, monthly) is negative: −1.14 bp/month, t −1.20.
- ZF (S1), one step out the curve, is negative too.
- After a positive 21-session return, ZT earned −0.13 bp/week gross (H1 long weeks), below the
  unconditional +0.26. After a negative one it earned +0.71 bp/week: H1's short weeks lost 0.71
  gross. That is mild reversal, not momentum.
- The asymmetric rule (S3, long only after rises) earns −0.08 bp/week, which is worse than
  simply staying long.

Three things may explain the gap, and I cannot separate them.

- *Regime.* 2010-2015 sat at the zero bound with forward guidance, so the "under-forecast gradual
  cycle" mechanism had little to act on. The 2016-2018 hikes were well telegraphed (2017 +0.71,
  2018 −0.06).
- *Instrument.* Futures returns are excess returns over the repo-implied carry. Cash portfolio
  returns are not.
- *Sample.* The paper's significance leans on the 1970s-1990s.

Validation (2019-2022) shows positive numbers, as section 6 of the pre-registration expected, but
the profit sits in FOMC weeks. This agrees with Sihvonen's finding that Fed target changes explain
a large part of the effect at 2 years. It does not show a trend beyond those changes.

**Huang et al.** argue that time-series momentum t-statistics fail once you account for the
sample-mean effect: a rule that is simply long when the asset's mean return is positive earns the
same. Our evidence agrees, and is stronger in development, where H1 *underperforms* always long by
0.67 bp/week (t −1.97). In validation H1 beats always long by 1.54 bp/week (t 1.12). But that only
reflects 2022, the year the always-long rule lost 5.5 bp/week, and the difference is not
significant. Neither window shows sign timing adding money reliably beyond the unconditional
premium.

## (d) Data problems

- **Instrument ids and symbols are reused.** Databento reuses instrument ids, and CME reuses
  symbols a decade apart (ZTU0 is both the 2010 and the 2020 contract). My first draft looked up
  the tick by instrument id alone and got wrong ticks, which roughly doubled the stress. The study
  now matches id, symbol and definition date. The ticks it uses are ZT 1/4 of 1/32 through 2018
  and 1/8 of 1/32 from late 2018; ZF 1/4 of 1/32 throughout (`data_checks.ticks_used_by_year_32nds`).
  Desk-cost and gross numbers were unaffected. *Reviewer note:* CARRY-1's Claude study script
  uses the same id-only lookup (`load_ticks`), so its stress figures may be affected. I did not
  read its results.
- **Vendor gaps.**
  - 2020-02-27: no ZT bars between about 13:20 and 16:00 New York.
  - 2020-02-28: only the new contract trades, from 03:00, with no bar in the 14:00 hour.
  - 2020-06-30: ZT bars stop at 10:10.
  - 2018-08-05: a single stray bar.

  These sessions have no mark. Returns span them: from 2020-02-26 to 2020-03-02 one 3-session
  return in the new contract includes the 2 March 2020 rally.
- **97 unmarked ZT sessions** (holidays and early closes; listed in `results.json`). Two decision
  marks fall before 14:59 (2017-05-26, 2018-11-30).
- **Roll timing.** The extract switches the front on the first session of the delivery month, and
  the old contract has no bars that day. So the position rolls at 15:00 on the last session of the
  prior month. That is after first intention day, so a real long would roll a few days earlier.
  ZT's median absolute return on switch sessions is 1.87 bp against 1.49 bp on other sessions
  (ZF: 3.51 against 2.66). The likely reason is that switch sessions sit on month starts with ISM
  and payroll releases, not a pricing error: no new-contract mark at a roll was earlier than 14:59.
- **FOMC calendar.** The file dates the Sunday 15 March 2020 emergency statement as 2020-03-23
  ("March 15 (unscheduled) Meeting"). The week of 15 March 2020 is therefore not flagged as an
  FOMC week. This affects one validation week of a diagnostic only.
- **Duration.** D is the fixed proxy (1.9 ZT, 4.1 ZF), so the USD figures are approximate. This
  is the pre-registered convention.

## (e) What I would change in round 2

Under `PROCESS.md` there is no round 2 for TSM-1, because no rule passes development. If Codex's
study (or the later Grok and Antigravity studies) passes development, I would keep H1 exactly as
it is and change only the implementation:

- Roll a few sessions before first intention day, as a desk would.
- Use the same id + symbol + date tick lookup.

Ideas that need their own registration, because they come after seeing these results:

- The queue proposal's H2: the same rule on the SR3/GE strip 4-8 quarters out. It still moves when
  ZT is pinned at zero, which is the most likely reason development is flat to negative.
- A test of the FOMC-week concentration, i.e. momentum conditioned on a policy event, measured
  against FOMC-1 H1 rather than as a stand-alone trend.
- The reversal seen in development is too weak to trade: S3 and H1's short weeks have t below 2.

I would not test more lookbacks or scalings. Five variants already give nothing.

## (f) Plain-language summary

The idea was simple. If two-year Treasury futures have risen over the last month, bet that they
keep rising for another week; if they have fallen, bet on further falls. Published research on
bonds since the 1970s says this works, especially for short maturities. We tested it on ZT
futures, trading once a week at the desk's real cost.

In 2010-2018 it lost money: about 0.4 bp of yield a week, about USD 1,200 a week per USD 3k of
DV01. It also did worse than simply staying long the whole time. Trading cost is not the problem:
the losses are the same before costs. Recent trends in two-year yields simply did not persist; if
anything they slightly reversed. In 2019-2022 the rule made money, but almost all of it in the
weeks of the big Fed moves of 2020 and 2022, and it is not statistically reliable.

Monthly instead of weekly decisions, the five-year contract, a long-only version, a three-month
look-back and a scaled version all fail too. The rule is rejected under the test fixed before the
study.
