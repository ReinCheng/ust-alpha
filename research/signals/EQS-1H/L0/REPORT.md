# EQS-1H · EQS-1's frozen rule on 1990-2008 (GSW curve): L0 report

Run by Claude on 2026-12-06 with `eqs1h_l0.py` (results in `results.json`) under the rule fixed in
`README.md` before the run. Amendment 1 (a cell with no benchmark month) was added when the first run
stopped with an error, before any statistic was printed; it applies only in the leave-one-year-out
line (every other line reports zero such tranches). Amendment 2 corrects a mis-added month count.
Inputs and hashes: `data_note.md`.

Units: bp of rate × units, 1 unit = USD 3k DV01; cost `tick-v1` at the 0.005 Eurodollar tick (0.6 bp
per unit of weight). The instrument is a Treasury forward rate for the fixed calendar quarter of
EQS-1's contract, read off the GSW curve at month ends (README definition 7).

Data checks: Svensson yields equal the published SVENY01 and SVENY02 at every mark (largest gap
0.00005 percentage points); three month ends used the previous day's curve (1992-12-31, 1993-04-30,
1999-05-28); DFF equals `effr.csv` on all 2,131 common days; DFEDTAR's hike dates equal the Fed's
table; 193 FOMC event days, 363 sessions excluded from the signal.

## Verdict: FAIL, unsupported (README section 3)

| gate (full window, decisions 1990-01 .. 2008-12) | value | result |
|---|---|---|
| timing contrast mean > 0 | **+0.76 bp a book month** (USD 2.3k) | yes |
| timing contrast NW t ≥ 1.5 | **1.37** (plain t 1.67; permutation p 0.014) | **no** |
| H1 book mean net > 0 | **+1.62 bp** (USD 4.9k), NW t 2.93 | yes |

The contrast is positive but its NW t misses 1.5, so the pre-set rule says **FAIL, unsupported**:
EQS-1 stays `watch` and nothing is promoted on this evidence. The "against" branch (contrast ≤ 0,
close the family) is not triggered: the sign is the published one.

## Primary numbers

| | full 1990-2008 | 1990-1999 | 2000-2008 |
|---|---|---|---|
| decisions / tranches (routed) | 228 / 83 (4) | 120 / 32 (0) | 108 / 51 (4) |
| zero: stocks up / G2 off | 123 / 22 | 66 / 22 | 57 / 0 |
| book months | 230 | 122 | 110 |
| **H1 net per book month** (NW t) | **+1.62 (2.93)** | +0.56 (1.27) | +2.77 (2.79) |
| H1 sd, annual Sharpe | 6.66, 0.84 | 3.82, 0.51 | 8.63, 1.11 |
| matched benchmark (same weight, non-trigger months) | +0.86 | +0.37 | +1.47 |
| **timing contrast** (NW t; plain t) | **+0.76 (1.37; 1.67)** | +0.20 (0.48; 0.60) | +1.30 (1.30; 1.47) |
| contrast permutation p (one-sided) | 0.014 | 0.40 | 0.012 |
| leave-one-year-out contrast NW t | 1.07 .. 2.16 | −0.13 .. 0.92 | 0.87 .. 2.63 |
| H1 per unit-month / unconditional long (b) | 12.8 / 7.7 | 7.2 / 6.1 | 15.5 / 9.1 |
| best tranche; mean without it | 2000-11 +38.9; +1.45 | 1991-06 +19.7; +0.40 | 2000-11 +38.9; +2.41 |
| `tick-1.5` stress, H1 | +1.61 | +0.56 | +2.75 |

- **The halves disagree.** 1990-1999 shows no timing (contrast +0.20, p 0.40); 2000-2008 carries the
  result (+1.30, p 0.012). In the 1990s H1 earned about what its roll-down paid (net minus roll-down
  +0.09 bp a month).
- **About half of H1 is the long premium.** The same weight placed on non-trigger months earned +0.86
  of H1's +1.62. Rates fell through most of 1990-2008, so any long forward earned (benchmark (b)
  t 2.88).
- **NW t and the permutation p disagree** (1.37 against p 0.014). The permutation holds the realised
  forward moves fixed and asks whether H1's weights landed on better months than random weights
  would; the NW t treats the contrast series' own noise, including the benchmark leg's placement, as
  the error. The registered gate is the NW t; the permutation p is reported only and is not a reason
  to pass.

## Reported beside it (not gates)

| line | full: H1 net (NW t) | full: contrast (NW t; perm p) | 1990-99 contrast | 2000-08 contrast |
|---|---|---|---|---|
| cell EFFR ≥ 1.00 (79 tranches) | +1.57 (3.07) | **+0.93 (2.06; 0.015)** | +0.20 (0.48) | +1.66 (2.31) |
| cell EFFR < 1.00, routed (4 tranches) | +0.05 (0.47) | −0.17 (−0.72; 0.33) | — | −0.36 (−0.72) |
| S3 one-month hold | +2.42 (2.97) | **+1.79 (2.00; 0.001)** | +1.16 (1.50; 0.044) | +2.24 (1.33; 0.010) |
| no G2 (92 tranches) | +1.84 (3.35) | +0.87 (1.59; 0.006) | +0.41 (1.02) | +1.30 (1.30) |
| latency: signal to the session before d_m | +1.67 (2.80) | +0.75 (1.29; 0.016) | +0.04 (0.11) | +1.41 (1.41) |
| SSS full-month signal (S6) | +1.69 (2.87) | +1.00 (1.74; 0.005) | +0.01 (0.04) | +2.09 (2.07) |
| constant-maturity proxy (1.25 / 2.25-year zero) | +1.08 (2.18) | +0.94 (2.23; 0.003) | +0.21 (0.63) | +1.60 (2.16) |

- **Use regime against the routed cell.** In the regime the rule would trade in (EFFR ≥ 1.00%, 79 of
  83 tranches) the contrast clears 1.5 (t 2.06). The pooled figure is pulled under by the routed cell:
  five decisions (2003-12, 2004-03, 2008-10..12), four of them tranches, so the matched benchmark puts
  the whole 0.71 units of that cell on one month. The frozen rule pools the cells and the gate is read
  pooled; this is a description, not a rescue.
- **First month.** Gross per unit of weight by month of the hold: H1 19.5, 11.0, 8.4 bp; matched
  benchmark 5.5, 7.9, 7.5. The edge sits in the first month, as the Fable review found on 2010-2018.
  The one-month hold (S3) has the strongest timing of any line and is positive in both halves.
- **G2 on data its author did not use:** the nine down months with G2 off (1990-04, 06-09, 1993-04,
  1994-02, 1994-11, 1995-08) would have gained 66 bp per unit of weight in three months, against 39 bp
  for the G2-on down months; in 1990 core CPI was near 5% and rising and the Fed eased anyway.
- **Dose.** Full-unit three-month change by thirds of the fall: 51, 12, 37 bp; no clean
  dose-response.
- **Latency.** Ending the signal one session early leaves the full-window contrast unchanged (+0.75),
  but the 1990s contrast falls to zero.
- **Roll-down.** 0.57 bp of H1's 1.62 a month is curve slope at entry; H1 net of it is +1.05. The
  constant-maturity proxy gives a similar contrast (+0.94, t 2.23) and a smaller H1 (+1.08).
- **Largest tranches** (bp × units, net): 2000-11 +38.9, 2002-04 +33.1, 2008-09 +30.5, 2001-08 +25.4,
  2008-10 +22.1 (routed), 2007-11 +21.8. Worst: 2008-03, 1990-01, 1994-09, 2008-02.
- **Sign risk from the index proxy:** 11 G2-on months had 0 ≤ r < 0.30%, where ES's carry could have
  made them down months.

## What this says

1. The published sign holds on our rule: after equity falls the forward a year out fell more than at
   other times, by about 0.8 bp a book month at EQS-1's sizing, mostly in the first month; about two
   and a half times the Fable review's estimate of the signal's part on 2010-2018 (0.31 bp).
2. It does not clear the registered bar (NW t 1.37 < 1.5), and it rests on 2000-2008: the 1990s show
   no timing. The sample is inside Schmeling, Schrimpf and Steffensen's, so this is a replication of a
   known result, not new evidence.
3. G2 switched off the 1990 easing months and the routed cell is too small for a matched benchmark;
   both were visible only after the run and may not be changed on this sample. The one-month hold
   (S3, registered in EQS-1 before any result) is the strongest line; it can be carried in EQS-1's
   forward ledger beside H1, but cannot replace H1 on this evidence.

**Recommendation to the EQS-1 record:** verdict stays `watch`, use none; the "close" condition
(contrast ≤ 0) is not met; the holdout plan of Amendment 2 stands; the forward ledger records H1 and
S3 side by side. No change to EQS-1's rule.

## Limits

- The proxy is a fitted Treasury forward, not a Eurodollar or SOFR contract: no convexity, no
  LIBOR-OIS basis, no bill flight-to-quality. The constant-maturity line avoids the sub-one-year
  extrapolation and agrees.
- S&P 500 price index instead of ES; the 16:00 close is after the curve's mark (the latency line
  removes it).
- Pre-1994 FOMC days are a convention (README definition 4); latest-vintage core CPI for G2.
- Not blind: the literature covers 1990-2008 and the author knows its policy history.

Reproduce: `uv run --locked python research/signals/EQS-1H/L0/eqs1h_l0.py fetch` then `... run`
(add `--data-root <path to data>` in a worktree without `data/`).
