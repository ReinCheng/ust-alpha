# SEAS-3 · L0 replication on the GSW curve, 1972-2009: pre-registration

Written by Claude on 2026-12-05, before any return was computed from the curve for this question.
What was looked at: the header and the first two data rows of `data/curves/feds200628.csv` (1961-06),
the year column of the first five years, and `research/data_reports/gsw_curve.md` (coverage). No
yield of 1962 or later was read. Changes after this point go under "Amendments" with a date and a
reason; the original text stays.

Level **L0** (`PROCESS.md` section 1): literature and data only, no backtest on any futures window.
It decides one thing: whether the SEAS-3 futures pre-registration goes ahead (candidate card 38 in
`research/signals/QUEUE_proposal_2026-12-05b.md` and its start-order note: "the futures test runs
only if that replication shows the cycle after 2004").

## Literature (checked 2026-12-05)

- Kamstra, Kramer and Levi, "Seasonal Variation in Treasury Returns", *Critical Finance Review*
  4(1), 45-115, 2015, doi:10.1561/104.00000021
  ([IDEAS](https://ideas.repec.org/a/now/jnlcfr/104.00000021.html)). Abstract: mean monthly
  Treasury returns vary by more than 80 bp from peak to trough; a proxy for seasonal risk aversion
  explains more than 60% of the seasonal variation; auction and debt-supply schedules, the FOMC
  cycle, macro seasonals, cross-hedging, weather and sentiment do not explain it; White's reality
  check is passed. Peak October, trough April
  ([University of Toronto release, 2015-03-16](https://www.utoronto.ca/news/winter-months-sad-us-treasury-securities-study-reveals)).
- The 2007 working paper ("Opposing Seasonalities in Treasury versus Equity Returns") used
  **1952-2004** and averaged mid- and long-term Treasury index returns over 5-, 7-, 10- and 20-year
  maturities, with mean Treasury return about 0.5% a month
  ([CXO Advisory summary](https://cxoadvisory.com/calendar-effects/mirror-image-seasonality-for-stocks-and-treasuries);
  [York University release, 2007-12-11](https://news.yorku.ca/2007/12/11/york-prof-finds-link-between-winter-blues-and-flagging-markets)).
  The published version's exact sample, data vendor and month-by-month table could not be read
  (the publisher, SSRN 2620912 and the TSpace copy refused automated access): **the 1952-2004
  sample is from a secondary summary of the working paper and is unverified for the published
  version.**
- Follow-ups by the same authors: Kamstra, Kramer, Levi and Wermers, "Seasonal Asset Allocation:
  Evidence from Mutual Fund Flows", *JFQA* 52(1), 71-109, 2017, doi:10.1017/S002210901600082X
  (read in full: investors prefer safe funds in autumn and risky funds in spring; equity-fund outflows
  average about USD 13 billion in September; it cites the Treasury paper as higher Treasury returns
  in the fall and lower in the spring); Kamstra and Kramer, "Seasonality in stock returns and
  government bond returns", in *Handbook of Financial Decision Making*, Edward Elgar, 2023, ch. 2,
  pp. 36-62, doi:10.4337/9781802204179.00011 ([IDEAS](https://ideas.repec.org/h/elg/eechap/21126_2.html);
  abstract only: the effect "appears in" US government bond returns; no number or sample read).
- No independent replication or critique of the **Treasury** result was found. The equity version
  (Kamstra, Kramer and Levi, *AER* 2003) was challenged by Kelly and Meschke (2010) and defended by
  Kamstra, Kramer and Levi, *Journal of Banking & Finance* 36(4), 934-956, 2012
  ([EconPapers](https://econpapers.repec.org/RePEc:eee:jbfina:v:36:y:2012:i:4:p:934-956)).

## 1. Data and instrument

- **Source.** `data/curves/feds200628.csv` (Gürkaynak, Sack and Wright; Federal Reserve), read row by
  row in date order; reading **stops at the first row dated 2010-01-01 or later** (the script checks
  that dates rise and never reads a later row's values). The curve is fitted to off-the-run notes and
  bonds; bills are excluded, so the 1-month rate below is an extrapolation of the fitted curve.
- **Valid day.** A weekday row with all six Svensson parameters present (BETA0-BETA3, TAU1, TAU2;
  Nelson-Siegel rows with BETA3 = 0 are valid) and the published SVENY10 present.
- **Month-end mark.** The last valid day of each calendar month.
- **Primary return (10-year zero, excess).** Hold a 10-year zero from the mark of month m−1 (date
  a) to the mark of month m (date b); τ = (b − a) in days / 365.25. With y(n; d) the Svensson zero
  yield (continuously compounded percent, `ustalpha.data.gsw.zero_yield`) of the curve of date d:
  log return r = [10 · y(10; a) − (10 − τ) · y(10 − τ; b)] / 100; financing f = τ · y(τ; a) / 100;
  excess xr = r − f. Units: **bp of price** (× 10^4). A move of 1 bp of yield is about 10 bp of price.
- **Sample.** Holding months 1972-01 .. 2009-12 (456 months; the first hold starts at the 1971-12
  mark; GSW publishes a 10-year yield from 1971-08-16).

## 2. Rule and statistic

- **Rule.** Position s = +1 in September, October and November; −1 in March, April and May; 0
  otherwise. Strategy return per month = s · xr.
- **Annual contrast** A_y = Σ xr over Sep-Nov of calendar year y − Σ xr over Mar-May of year y (bp of
  price a year; 6 active months a year). Per active month = A_y / 6.
- **Primary statistic:** the mean of A_y over the years of a sample and its t = mean / (sd / √N)
  (calendar years treated as independent). Also reported: the mean per active month, and the
  Newey-West t of the 456-month strategy series (zeros included; lag floor(4 (T/100)^(2/9))).
- **Samples:** 1972-2009 (38 years), **1972-2003** (32, inside the paper's sample), **2004-2009** (6,
  after it per the orchestrator's split), and **2005-2009** (5, the split card 38 named).

## 3. Pass rule (fixed now; decides whether the futures pre-registration is written)

**L0 passes if and only if all three hold:**

1. **P1, replication inside the paper's period:** 1972-2003 mean A_y > 0 **and** t ≥ 1.5.
2. **P2, after the paper's sample:** 2004-2009 mean A_y > 0.
3. **P3, the card's own split:** 2005-2009 mean A_y > 0.

P2 and P3 are sign checks on 5-6 years: they can only stop a dead effect, not confirm a live one.
P1 is stricter than the card (which gated only on the post-2004 sign): if the 10-year GSW zero does
not show the cycle inside the paper's own period, a futures test after 2010 has no prior to test.
If L0 fails, the SEAS-3 futures study is not registered and card 38 goes to the reserves.

## 4. Reported beside it (not gates)

1. Mean excess return by calendar month (12 means, with t over years), per sample; October minus
   April.
2. Always-long in the same months: mean xr over Sep-Nov and over Mar-May separately (is the
   contrast a fall gain, a spring loss, or both?).
3. The rule shifted one month earlier (long Aug-Oct, short Feb-Apr; card secondary 2).
4. Placebo: the rule shifted three months (long Dec-Feb, short Jun-Aug). (A six-month shift is
   the negative of the rule, so it is not a placebo.)
5. Month-end flat (the futures rule's analogue): each month's hold ends at the fourth-to-last
   valid day of the month instead of its last; the last three valid days are flat.
6. Raw returns (no financing) and a 7-year zero.
7. A 10-year par bond: at mark a, buy a bond with semiannual coupon equal to the 10-year par yield
   (SVENPY10, coupon-equivalent), priced at par; at mark b, price its remaining cash flows on the
   date-b Svensson discount curve (coupons paid inside the month are reinvested at zero, which is
   negligible); excess over the same financing f.
8. By decade (1972-79, 1980-89, 1990-99, 2000-09) and leave-one-year-out range of the 1972-2003 t.

## 5. Power, written down now

Monthly excess returns on a 10-year zero have sd near 270 bp of price over 1972-2009 (own rough
figure; higher in 1979-1985). A_y sums six months, so its sd is near √6 × 270 ≈ 660 bp. The paper's
80 bp peak-to-trough monthly swing is for an average of 5- to 20-year indexes (duration near 7);
on a 10-year zero (duration 10) and averaged over three-month blocks I expect a fall-minus-spring
difference of about 60 bp a month, A near 360 bp a year. Expected t: 1972-2003 about
360 / 660 × √32 ≈ 3.1; 2004-2009 about 1.3 (P2 passes with probability near 0.9 if the effect is
intact, 0.5 if it is gone). These are back-of-envelope numbers to state what the gates can and
cannot detect, not results.

## 6. Files

`seas3_l0.py` (this folder) computes everything above and writes `results.json`; `REPORT.md`
reads the results against section 3. Run: `uv run --locked python
research/signals/SEAS-3/L0/seas3_l0.py --curve <path to feds200628.csv>` (default: the repository's
`data/curves/feds200628.csv`).

## Amendments
