# PRE-1 · Claude, round 1: ZN drift before 10:00 ET releases

Run `claude-r1-20261204`; code `study.py` (its sha256 is in `results.json` and `trials.jsonl`).
All P&L is yield bp per event per unit of USD 3k DV01 at the decision cost `desk-v1` (entry 1×,
exit 4× the desk cost per order); USD figures are per unit. Verdict: **reject** (kill criteria 1
and 2 both fail).

## (a) What I did, and every deviation

`study.py` implements `research/signals/PRE-1/README.md` as written, reading only
`ustalpha.studies.pre1`.

- **Events.** 468 calendar rows: 26 January ISM rows (`january_uncertain`) and 15 rows before the
  first data session (2010-01..2010-05) are excluded and listed; 427 candidates remain, with no day
  holding two events. Of these, 24 are sigma burn-in (2010-06..2011-02), 4 have no front-contract
  bar (listed in `results.json` → `data.listed_not_scored`), and 399 are scored: 263 in development
  (2011-03-03..2018-12-31) and 136 in validation. The script asserts calendar rows = candidates +
  exclusions and candidates = scored + listed.
- **Contract.** The ZN front is `is_front` of the CARRY-1 1-minute bars at 09:30 (chosen by the
  previous session's volume, so it is causal). Every price comes from that contract's 1-second
  bars; calendar-spread bars in the 1-second table are dropped by instrument id.
- **Prices, signal, positions, costs.** As in sections 1.3-1.7: the last 1-second close starting by
  09:29:59 / 09:57:59 (5 minutes back at most), the entry is the open of the first bar in
  09:58:00..09:59:00, and the exit is the close of the last bar starting by 10:04:59. sigma is the
  median |r_pre| of the previous 24 events with a defined r_pre. z = clip(r_pre / sigma, ±2) and
  w = z/2. Gross = w · r_post / 6.3. The desk cost is |w| orders on entry plus 4|w| on exit. The
  stress is |w| · (2 ticks + USD 2.50 per contract) per round trip, with ticks looked up by id,
  symbol and date (ZN is 1/64 on every event day).
- **Statistics.** These cover the event series, development and validation separately: NW lag
  max(floor(4(T/100)^(2/9)), 2), one-sided p from the NW t against a normal, Holm over S1-S6, and a
  deflated Sharpe over all 8 development variants (H1, B, S1-S6).
- **Benchmark (b).** The same rule (same costs) on every weekday session with no calendar row of any
  status: 2,790 days, 2,787 with both signal marks. sigma comes from the previous 24 such days.
- **Causality check.** I scrambled the open and close of every ZN/ZF 1-second and ES 1-minute bar
  starting at or after 09:58:00 New York. Every z chain (H1, S2, S3, S5, B) and the H1 positions
  are unchanged, while the gross P&L does change, which shows the check has power. The extract has
  no bar after 10:35, so there is no price after the 15:00 mark to corrupt.
- **Interpretations (not deviations from the text, but choices where it is silent):**
  1. Entry "at most 60 seconds later" includes a bar starting at exactly 09:59:00.
  2. S4 is the subset of the H1 rows on ISM days; sigma stays the H1 chain over all releases.
  3. S1 keeps the 1× entry cost and charges a 1× exit.
  4. S2 uses the ES front chosen by that day's 09:25-10:35 volume (as the brief says). This uses
     volume after the decision: on 1 of 3,228 days the pre-09:58 volume alone would have picked
     another contract. Two development events lack an ES mark, so S2 has 261 events.
  5. In `trials.jsonl`, each variant and window gets two rows, one per metric.
  6. The hit rate is computed over traded events (w ≠ 0).
  7. The annualisation uses scored events per year of the window's scored span.
  8. "H1 minus (b)" is a Welch two-sample t on the per-event net.

## (b) Results and verdict

| H1 (desk-v1, per event) | development | validation |
|---|---|---|
| events / trades | 263 / 223 | 136 / 128 |
| mean \|w\| ; long share | 0.52 ; 0.53 | 0.59 ; 0.55 |
| mean gross bp (NW t) | 0.0945 (1.86) | 0.0622 (0.53) |
| **mean net bp (NW t)** | **0.0237 (0.47)** | **−0.0175 (−0.15)** |
| USD per event, net | 71 | −53 |
| annual Sharpe, net | 0.16 | −0.07 |
| hit rate (traded) | 0.52 | 0.55 |
| stress net bp (NW t) | −0.126 (−2.47) | −0.184 (−1.53) |
| best / worst event (bp) | 3.41 / −6.15 | 6.20 / −6.73 |
| mean without best / worst | 0.011 / 0.047 | −0.064 / 0.032 |
| leave-one-year-out NW t range | −0.47 .. 0.97 | −0.71 .. 0.19 |
| corr(r_pre, r_post), Pearson / Spearman | 0.15 / 0.17 | 0.04 / 0.15 |

**By year (development, mean net bp):**

| year | 2011 | 2012 | 2013 | 2014 | 2015 | 2016 | 2017 | 2018 |
|---|---|---|---|---|---|---|---|---|
| mean net bp | +0.39 | −0.11 | −0.01 | +0.04 | +0.03 | −0.03 | +0.11 | −0.19 |

**By year (validation, mean net bp):**

| year | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|
| mean net bp | +0.16 | +0.01 | −0.10 | −0.14 |

**By release (mean net bp):**

| release | development | validation |
|---|---|---|
| CB Confidence | +0.077 | +0.030 |
| ISM Manufacturing | −0.091 | −0.212 |
| ISM Services | +0.083 | +0.125 |

**Diagnostic halves (development):**

| half | events | mean gross bp (NW t) | mean net bp (NW t) |
|---|---|---|---|
| 2011-03..2014-03 | 103 | 0.131 (1.28) | 0.064 (0.63) |
| 2014-04..2018-12 | 160 | 0.071 (1.40) | −0.002 (−0.04) |

**Benchmark (b), non-release days:**

| | development | validation |
|---|---|---|
| days | 1,868 | 886 |
| mean gross bp | +0.003 | −0.008 |
| mean net bp (NW t) | −0.070 (−7.1) | −0.081 (−3.9) |
| H1 minus (b), net bp | +0.094 | +0.063 |
| Welch t (one-sided p) | 1.76 (0.040) | 0.52 (0.30) |

**Secondary family (development; Holm one-sided):**

| test | mean net bp | NW t | p | Holm p |
|---|---|---|---|---|
| S1 exit 10:30 (1× exit cost) | 0.089 | 1.10 | 0.135 | 0.81 |
| S2 ES drift → ZN | −0.001 | −0.03 | 0.51 | 1.00 |
| S3 drift 09:45-09:58 | −0.091 | −1.85 | 0.97 | 1.00 |
| S4 ISM only | −0.005 | −0.06 | 0.53 | 1.00 |
| S5 ZF | 0.013 | 0.25 | 0.40 | 1.00 |
| S6 \|z\| ≥ 1 | 0.049 | 1.04 | 0.15 | 0.81 |

The deflated Sharpe of H1 in development is 0.07 (per-event SR 0.028 against a hurdle of 0.121
over 8 trials).

**Kill criteria:**

1. **Development: fail.** The mean net is +0.024 bp (> 0), but the NW t is 0.47 (< 1.5) and the
   2014-04..2018-12 half nets −0.002 bp (≤ 0). → reject.
2. **Validation: fail.** The mean net is −0.018 bp (≤ 0). → reject.
3. **Benchmark: moot.** H1 does exceed (b) in development (+0.094 bp, t 1.76), but criteria 1 and 2
   already reject.
4. **Holdout:** not run (Claude, after four studies).

**Round-1 verdict: reject.**

The gross continuation is real but small. In development, release days beat non-release days by
about 0.09 bp gross, and r_pre correlates with r_post at about 0.15 on release days against about
0.01 on other days. However, the event-time exit cost takes most of a 0.09 bp gross, and the
edge halves after 2014 and is gone by validation.

## (c) Comparison with Kurov, Sancetta, Strasser and Wolfe (2019)

The paper finds a pre-release drift in T-note futures in 2008-2014 for these releases, starting
about 30 minutes before the release and carrying a large share of the total adjustment. My test is
narrower: does the 09:30-09:58 move continue over 09:58-10:05, net of cost?

- **Inside the paper's sample** (2011-03..2014-03, my scored part of it), the continuation exists
  but is weak: gross 0.13 bp per event at a half-unit average position, corr(r_pre, r_post) of 0.20,
  NW t 1.28. That is below the pre-registration's 0.25-0.35 bp reading of the paper.
- **After publication** (2014-04..2018-12), gross falls to 0.07 bp, and in 2019-2022 to 0.06 bp
  with no statistical support. This is the decay the pre-registration anticipated (section 6).
- **The S3 result agrees with a drift that starts around 09:30.** The 09:45-09:58 window has no
  signal (gross −0.02 bp), so the information is in the earlier part of the half hour, not in the
  last minutes.
- **S2: ES is not a substitute.** The ES drift does not carry the ZN information (net ≈ 0, gross
  0.07 bp, t 1.35).
- **Caveat.** The paper uses order imbalance and announcement surprises, and I do neither. The
  surprise-sign link is the paper's core evidence and is not tested here.

## (d) Data problems

- **2014-10-03 (ISM Services, also a payrolls day):** the extract has no ZN session at all (no 1-
  and no 1-second bars). This is a vendor gap; the event is listed, not traded.
- **2018-12-05 (ISM Services):** markets were closed (national day of mourning). The rule calendar
  still places the release on that day.
- **2012-12-25 and 2018-12-25:** the rule places the CB release on Christmas Day, when it was
  actually published on another day. The rule calendar has no holiday adjustment for CB, so other
  CB or ISM dates may also be off by a day where the publisher deviated from the rule. That adds
  noise, not bias, as the pre-registration states.
- **Entry fills:** on 46 event days the first 1-second trade after 09:58:00 came more than 5 s late
  (median delay 0 s). The 09:30 and 09:58 marks are never more than 60 s stale.
- **No outliers:** no |r_pre| or |r_post| exceeds 50 price bp.
- **ES front choice:** it uses volume after the decision (brief), and differs from a pre-09:58
  choice on 1 day.

## (e) What I would change in round 2

- **Keep any revision to one variant**, judged on development only. The data do not justify a
  search.
- **The cost, not the signal, is the binding problem.** Costs take about 75% of the development
  gross, four fifths of that on the 4× exit. The natural single revision is S1's slower exit (10:30, normal depth), or a passive
  exit. S1 nets 0.089 bp at t 1.10, still under the 1.5 gate, and Holm p 0.81.
- **Test the surprise link the paper relies on**, using a consensus-surprise series if one becomes
  available. Does r_pre predict the sign of the surprise? That separates leakage from the ordinary
  10:00 volatility pattern.
- **Fix the CB holiday dates** in the rule calendar (Christmas Tuesday), if a verified source
  exists.
- **I would not pursue ISM Services and CB alone**, despite their positive release means. That
  would be selection after seeing the by-release table.

## (f) Plain language

Some studies found that before certain 10:00 economic reports, Treasury futures start moving 30
minutes early in the direction the report later pushes them. We tested whether a desk could follow
that early move for seven minutes around the release and make money after costs. Before costs
there is a small effect. It is clearest in 2011-2014 and is stronger on release days than on
ordinary days. But it is tiny, about a tenth of a basis point per event. Trading right at a release
is expensive because the order book is thin, and that cost eats almost all of it. After 2014 the
effect fades, and in 2019-2022 it loses money. The rule fails its pre-set tests and is rejected.
