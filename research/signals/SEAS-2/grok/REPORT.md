# SEAS-2 · Time-of-day drift (Grok)

Pre-registration: `research/signals/SEAS-2/README.md` (2026-12-01, no amendments).
Numbers below are recomputed by `study.py` into `results.json`. P&L is at the desk's
all-in cost, USD 3k DV01 per order, unless a line says gross or one-tick stress.
`mean_net_bp` is daily USD divided by 3,000. Holdout was not run.

## (a) What I did, and every deviation

Full CME sessions only: at least 1,200 ZN one-minute bars and a bar in both 18:00–19:00
and 16:00–17:00 New York. The extract has 3,238 sessions; 2,917 pass. The window opens
on 2010-06-07, and that session has no 18:00 hour, so the first kept session is
2010-06-08. Development has 1,926 sessions and validation 991. The contract is the
front, or the second from the front's first notice day (last business day of the month
before the contract month). One contract is held for the whole session. TN is empty
before 2016-01-12.

The hour mark is the open of that clock minute. If the open is missing, the mark is
the last close in the previous five minutes, and the search never reads the 17:00–18:00
halt. The pre-registration says "the last close before it" and does not cap the
lookback. The five-minute cap is the deviation. It does not bind at 18:00, because the
halt sits immediately before the open and there is no earlier bar in the session.
Elsewhere it can drop a fill that an unbounded lookback would take. The same frozen
signs with exact opens only are reported as a sensitivity.

The return is yield bp per unit long: price change over the entry mark, divided by the
fixed duration (ZT 1.9, ZF 4.1, ZN 6.3, TN 8.4, ZB 13.5, UB 18.5). A decision at the
end of minute t uses only bars that have ended by t. The entry is the open of the bar
that starts at t. Development and validation are never pooled. Hour signs are fit on
development and frozen.

H1 trades every selected ZN hour, every session, sign of the development mean, one
entry and one exit per hour. H2 is ZN, position minus the sign of the move from the
previous session's 15:00 mark to the 08:19 close, held from the 08:20 mark to the
15:00 mark. The previous session is the previous eligible session, on the same
contract. A short or partial session is skipped rather than used as the previous
close. The vendor hole on 2014-10-03, when it sits strictly between two eligible
sessions, breaks the link. The 15:00 mark uses the same rule as every other clock
(15:00 open, else the last close in the prior five minutes).

A session the book chooses to skip is a zero in the daily series. A session it tries
to trade and cannot mark is dropped. Sharpe is sqrt(252) times mean over the sample
standard deviation. Newey-West t uses the Bartlett lag floor(4·(T/100)^(2/9)).
The one-tick stress is one tick plus USD 2.50 per entry-and-exit, converted at that
trade's own entry mark and the tick valid that day. Desk-cost parameters are loaded
and are not written here.

The 42-book family is the pre-registered grid. The exploratory search is 176 further
books, chosen and ranked on development only: highest annual Sharpe among books with
at least 200 traded development sessions and 0.2 trades per session. Placebos and the
exact-minute sensitivity are diagnostics and are not inside the 176. Holm on the 42
uses one-sided normal p-values. The five conditioners have their own two-sided Holm.
Deflated Sharpe uses Bailey and López de Prado (2014) with the cross-sectional
variance of the finite development Sharpes and the full trial count.

Sized books (`t_clip`, H2 `zclip`) report daily USD / 3,000, which is not a pure
yield bp, because the order is not always USD 3k DV01. H1 and H2 are unsized.
A basket's reported daily USD is the mean across legs, each leg ordered at USD 3k;
the trade count pools the legs. For a merged book, `selected` lists the start of
each run and `n_selected` still counts the underlying buckets. On ZN the 21:00 and
22:00 longs become one 21:00–23:00 position, so the label list drops 22:00.

`research/trials.csv` was not updated. That path is outside this brief. The trial
count is `n_variants_evaluated` = 176, plus the 42 family cells.

The causal self-check passed. Wiping every validation bar leaves the development
hour signs unchanged. Wiping bars from 08:20 onward leaves the 08:19 signal.
Wiping the 08:19 close moves the signal on 1,872 of 2,917 sessions. The 11:00 mark
does not use a bar from later in the hour.

## (b) Results and kill verdicts

### Hour selection, development only

Five ZN hours have |Newey-West t| ≥ 2. A Bonferroni cut across 23 hours (two-sided
5 percent) is about |t| ≥ 3.06, and only 21:00 clears it.

| clock | sign | dev mean bp | dev t | dev net bp | val net bp | val t | val Sharpe | val stress bp |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 18:00 | long | +0.045 | +2.32 | −0.010 | +0.039 | +1.36 | +0.69 | −0.131 |
| 21:00 | long | +0.050 | +3.37 | −0.004 | −0.031 | −0.82 | −0.51 | −0.201 |
| 22:00 | long | +0.043 | +2.41 | −0.012 | −0.063 | −2.43 | −1.31 | −0.232 |
| 02:00 | short | −0.044 | −2.12 | −0.010 | −0.071 | −2.27 | −1.04 | −0.241 |
| 11:00 | long | +0.077 | +2.50 | +0.023 | −0.102 | −2.21 | −1.19 | −0.272 |

The near miss is 20:00, mean +0.033, t +1.95. The clocks the pre-registration
thought most likely to persist were not selected: 08:00 t +0.56, 09:00 t +1.26,
15:00 t −1.53. 14:00 t is +0.31.

### H1 book

Development, 1,926 sessions, 9,229 trades, 4.79 trades a day. Gross +0.249 bp/day
(gross Sharpe 1.96). Desk net −0.011 bp/day, USD −34 a day, t −0.24, Sharpe −0.09,
day hit rate 0.48. One-tick stress −0.841 bp/day, t −17.3. Median day −0.072 bp.
The largest day is 2016-06-24 at +26.2 bp; without it the mean is −0.025 and the t
is −0.54. Years 2011, 2015, 2016 and 2017 are positive; the other five are negative.

Validation, 991 sessions, 4,945 trades, 4.99 trades a day. Gross +0.044 bp/day
(gross Sharpe 0.33). Desk net −0.228 bp/day, USD −683 a day, t −3.31, Sharpe −1.71,
day hit rate 0.47. Stress −1.075 bp/day, t −15.2. Median −0.095 bp. Without the
largest day (2022-02-24, +12.1 bp) the t is −3.63. Every validation year is negative,
and 2022 is −0.524 bp/day (t −2.68).

Kill: reject. Development net is not positive. Validation net is not positive at the
desk cost or at the one-tick stress. Holdout: not run. The selected set includes
11:00, which sits inside the 11:00–12:00 window already read by the SEAS-1 holdout.
14:00 was not selected, so the 14:00–15:00 overlap is empty.

Exact opens, same signs: development net +0.001 bp/day (t +0.03, 3.95 trades a day)
and validation net −0.219 (t −3.20). The stress is negative in both windows. The
sensitivity does not change the verdict.

Through 2015-11-19 the development net is −0.053 (t −0.89, 1,192 days). After that
date it is +0.057 (t +0.71, 734 days). Validation is entirely after that date and
is negative. Mondays are worse than other days in development (−0.094 versus +0.007)
and are also negative in validation.

### H2

Development, 1,873 traded sessions out of 1,926 (0.97 trades a day). Gross +0.109
bp/day. Desk net +0.055 bp/day, USD +165 a day, t +0.60, Sharpe 0.22, hit rate 0.48.
Stress −0.118 bp/day, t −1.30. The median day is −0.054 bp. The largest day is
2011-08-09 at +22.0 bp; without it the t is +0.47. Five of nine development years
are positive. 2015 is −0.479 bp/day.

Validation, 962 traded sessions. Gross −0.122 bp/day. Desk net −0.176 bp/day,
USD −529 a day, t −1.30, Sharpe −0.64, hit rate 0.46. Stress −0.346 bp/day, t −2.55.
All four years are negative. Without the largest day the t is −1.47.

Kill: reject. Development t is below 2, and validation net is negative at the desk
cost and at the stress. A previous 15:00 mark on the same contract was found for
2,914 of 2,917 sessions.

## (c) Comparison with the evidence

The pre-registration expected most of the 23 hours to be zero, one or two to pass
|t| ≥ 2 by chance, and any persistent clock to be the European open, the US open,
or the 15:00 settlement. Five hours pass the development screen. Only 21:00 would
survive a Bonferroni cut, and that hour is negative in validation after cost. The
US open and the 15:00 hour do not pass the development screen. 02:00 does, as a
short, and its validation gross mean is negative.

H2 is the catalog transfer of Lou, Polk and Skouras, "A tug of war: Overnight versus
intraday expected returns," *Journal of Financial Economics* 2019
(https://ideas.repec.org/a/eee/jfinec/v134y2019i1p192-213.html), idea GM-018. On ZN
the development drift is small, the t is 0.60, and the validation gross mean has
the other sign. The paper's clientele reversal is not a ZN book after 2018.

Boyarchenko, Larsen and Whelan document an equity-index overnight drift around the
European open in NY Fed staff report 917, later the *Review of Financial Studies*
(https://www.newyorkfed.org/research/staff_reports/sr917.html). A later NY Fed note
says that equity drift faded after 2021
(https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/).
This study's 02:00 Treasury hour was selected in development and lost money in
validation. 03:00 was not selected (t +0.53). Nothing here is a Treasury version of
that equity clock.

The power note in the pre-registration said a stable 0.1 bp an hour would give a
validation t near 2. The book fails because the validation means moved, including
through zero on three of the five hours. 18:00 is the one selected hour still
positive after the desk cost (t +1.36) and it loses at one tick. Its open exists
on 2,597 of 2,917 sessions.

## (d) Family, conditioners, placebo

The 42 validation books have a minimum Holm p-value of 1.0. Two have a positive
validation desk net, and both lose at one tick. ZF, 30-minute, |t| ≥ 3, keeps only
12:30: validation +0.017 bp/day, t +0.68, Sharpe 0.35, development t of the book
+0.45. UB overnight reversal from 08:20 to 10:00: validation +0.011 bp/day, t +0.13,
and the development net is negative (t −2.04). H1 and H2 themselves have Holm p = 1.

Conditioners are HAC contrasts on the H1 daily net. Two-sided. The validation Holm
is across these five only.

| split | window | n high | diff bp | t | p | Holm |
|---|---|---:|---:|---:|---:|---:|
| FOMC, realised | dev | 65 | +0.336 | +1.10 | 0.27 | |
| 08:30 release | dev | 415 | +0.242 | +2.10 | 0.035 | |
| last three sessions of the month | dev | 309 | +0.070 | +0.63 | 0.53 | |
| Monday | dev | 351 | −0.101 | −0.86 | 0.39 | |
| trailing vol above the development median | dev | 799 of 1,599 | +0.154 | +1.55 | 0.12 | |
| FOMC, realised | val | 37 | +0.398 | +1.32 | 0.19 | 0.70 |
| 08:30 release | val | 206 | −0.153 | −0.96 | 0.34 | 0.70 |
| last three sessions of the month | val | 144 | +0.353 | +1.77 | 0.076 | 0.38 |
| Monday | val | 187 | −0.056 | −0.30 | 0.76 | 0.76 |
| trailing vol above the development median | val | 467 | −0.188 | −1.35 | 0.18 | 0.70 |

The 08:30 difference is the only development contrast with p below 0.05, and it
changes sign in validation. FOMC days are less negative than other days in both
windows; 37 validation FOMC days do not make a book. The vol median is fixed on
development. Sessions without ten prior session returns are left out of that
contrast. The FOMC filter inside the search uses scheduled dates. The contrast
above uses realised dates.

The null hour is 19:00, the development hour with the smallest |t| (mean +0.004,
t +0.31). Trading its sign loses 0.050 bp/day in development (t −3.57) because the
gross drift is about zero. Validation net is −0.016 (t −0.59); gross is +0.038.

Rotating the five signs by twelve hours trades 00:00, 06:00, 09:00, 10:00 and 14:00.
Development net is −0.258 bp/day (t −3.94) on a gross of +0.012. Validation net is
+0.021 (t +0.19, Sharpe 0.10) and the stress is −0.827. A book with no development
content can print a small positive validation mean. The eleven validation-positive
cells below should be read the same way.

## (e) Data problems

- 18:00 has an exact open on 2,597 of 2,917 sessions, and the same count after the
  fallback, because the halt blocks any earlier close. Development trades that hour
  on 1,592 of 1,926 sessions. Validation coverage is 989 of 991.
- The 17:00 open exists on 236 sessions. The 16:00 hour, which was not selected,
  exits on the last close before 17:00 (a mark on 2,895 sessions).
- 19:00 has an exact open on 2,503 sessions and a mark on 2,900. From 02:00 through
  the US afternoon the mark is essentially complete. 08:19, 08:20, 14:59 and 15:00
  are present on all, or all but one, eligible sessions.
- TN is missing on 1,220 sessions before 2016-01-12. The other roots have no missing
  sessions. The second contract is used on 9 to 29 sessions depending on the root.
  Tick gaps are zero. Expiry conflicts are zero.
- Thirteen dates flagged degraded in `dataset_condition` overlap the sample and stay
  in the primary book. The split at 2015-11-19 is in section (b).
- The vendor gap on 2014-10-03 is excluded by the extract's own quality note and
  also breaks the previous-session link when it falls between two eligible sessions.
- H2 has no trade on 53 development sessions and 29 validation sessions. The settle
  lookup itself fails on 3 of 2,917 sessions.
- `quality.csv` rows are stored in `results.json` without a source path. No raw
  prices are written.

## (f) How far this can be pushed

It cannot reach an annual Sharpe of 2–3, or about USD 3k a day on USD 3k of DV01.
The development gross Sharpe of 1.96 is five small drifts stacked on 4.8
entries-and-exits a day. After the desk cost the stack is flat. After one tick it
loses 0.84 bp a day. In validation the gross Sharpe is 0.33 and the net t is −3.3.

Merging adjacent hours of the same sign, which is inside the 176, turns the ZN book
into 3.81 trades a day. Development net becomes +0.043 bp/day (t +0.88, Sharpe 0.34,
USD +128). Validation is −0.173 (t −2.51) and the stress is −0.85. Saving the
21:00–22:00 entry-and-exit does not save the book.

Requiring each development mean to clear the desk cost keeps only 11:00. That hour
earns +0.023 bp/day in development (t +0.73, USD +68) and −0.102 in validation
(t −2.21). It also loses at one tick in development.

The development-Sharpe winner among the 176 is TN, 180-minute buckets, |t| ≥ 2,
clocks 21:00 and 00:00 (holds 21:00–00:00 and 00:00–03:00). TN exists only from
2016-01-12, so development is 549 traded sessions in 2016–2018, not the 1,926-session
window. Development net +0.227 bp/day, USD +680, t +2.84, Sharpe 1.84, gross Sharpe
2.48, 0.55 trades per session, hit rate 0.53. The one-tick stress is already
−0.007 bp/day (t −0.08). The largest day is 2016-11-09 at +25.8 bp; without it the
t is still +2.76. Skew is 5.7 and Pearson kurtosis is 67. Validation, 937 sessions:
net −0.092 bp/day, USD −276, t −1.40, Sharpe −0.71, gross −0.011, stress −0.316
(t −4.74). 2020 is positive (Sharpe 1.52); 2019, 2021 and 2022 are negative.
Deflated Sharpe probability is 0.045 (z −1.69) on 176 trials, and 0.079 (z −1.41)
if the 42 family Sharpes are added. The expected maximum under the null sits above
the observed Sharpe. This is not a book.

Eleven cells in the family plus the search have a positive validation desk net.
Every one of them has a negative stress Sharpe. The highest validation Sharpe is
0.64, on UB 180-minute buckets (USD +254 a day, t +1.16, stress −0.020). The |t| ≥ 2
and |t| ≥ 3 copies are the same book counted twice. That cell was not the
development winner (development Sharpe 1.17). None of the eleven is close to the
desk's Sharpe or its dollar target.

I would not send H1, H2, or the TN 180-minute book to the holdout. A later clock
study would have to demand a development mean that clears cost, trade fewer clocks,
and treat 18:00 as a coverage problem. Those cuts were already inside the 176, and
they did not produce a validation book that survives one tick.

The 176, none of which copies a family cell: 15-minute grids on six roots at four
thresholds (24); 30- and 60-minute grids at |t| ≥ 1.5 and 2.5 (24); ZN and UB
60-minute offsets of 5, 10 and 15 minutes (12); 120- and 180-minute grids (24);
ZN top-1/2/3, long-only, short-only, and a 0.05 bp mean floor (6); nine day filters
on the frozen ZN hours and six re-selections; six previous-session gates; t-clip
sizing on ZN and UB (4); a cost hurdle on ZN, UB and ZB at 60 and 120 minutes (6);
merged runs on six roots at 60 minutes plus ZN at 30 and 15 (8); H2 with later
entries and earlier exits (16), a volatility clip (2), an 08:50 entry (2), day
filters (6) and a large-move gate (1); four baskets on five grids (20).

## (g) Plain language

Treasury futures do show a few clock hours that drifted in one direction from 2010
to 2018. The drift is a few hundredths of a basis point an hour. Trading all five
hours, every day, pays the desk's cost and then some, and in 2019–2022 the same
positions lose money with a t-statistic of about −3. Fading the overnight move
during the US day is a small positive in the early sample and a loss afterwards.
Searching 176 other versions, including other contracts, wider buckets and fewer
trades, finds one book that looks strong from 2016 to 2018 on the ultra 10-year
and then loses money out of sample, including at a one-tick cost. Nothing here is
a strategy that earns a few thousand dollars a day on a few thousand dollars of risk.
