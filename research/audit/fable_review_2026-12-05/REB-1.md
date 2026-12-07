# REB-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I would close REB-1 for good. Both studies reproduce exactly (Claude and
Codex, rounds 1 and 2), the code is causal, the desk cost is applied as registered, and kill 1 fires
by a wide margin: +0.067 and +0.071 bp of yield a day in development, Newey-West t 0.63 and 0.70,
against a gate of 2.0. The result is weaker than the reports say. The rule is long ZN on 75% of days,
and its whole development profit is that average long position in a rising bond market
(+0.49 × +0.158 = +0.078 bp a day). What the rebalancing signal adds by timing is −0.000 bp a day
(t −0.00) in development and −0.02 (t −0.1) in validation; the round-2 picks and the best cell of the
family (the 08:20 entry) have timing parts of +0.04 to +0.06 with t 0.5 to 1.0. I also ran the
paper's own regression, with the momentum control the studies left out, on development: the ZN
coefficient on the Threshold signal is 0.012 (t 0.3) against the paper's 0.084, the month-end
interaction has the wrong sign, and a forecast built from the paper's published coefficients has a
slope of 0.3 where 1.0 would mean the paper holds (t against 1.0: −2.8). The equity leg is weak in
2010-2018 as well. No Treasury-only version is left that is motivated by the mechanism and untested,
and a daily ZN rule needs an annual Sharpe near 0.7 to reach t 2.0 in development, which is above
what the paper's bond leg implies even inside its own sample. The errors I found (section 2) do not
touch the verdict.

Grok's L2 study was running while I worked (its worktree held code but no REPORT or results on the
morning of 2026-12-06), so nothing from it enters this review.

## 1. What was tested and the result (short)

Source: Harvey, Mazzoleni and Melone, "The Unintended Consequences of Rebalancing", NBER WP 33554
(https://doi.org/10.3386/w33554). Simulated 60/40 books in S&P 500 and 10-year note futures give a
Threshold signal (average equity overweight across 26 rebalancing bands, 0 to 2.5%) and a Calendar
signal (overweight of a book rebalanced at month end, used in the last five business days). The
paper trades ES against ZN with weight w = ½(−Threshold/1.5% + month-end sign).

Registered rule (H1): ZN position −sign(w) from the 15:00 New York price of session t to the 15:00
price of t+1, signal from prices through the 14:58 bar, `desk-v1` at USD 3k DV01 per order (a flip
or a roll is two orders). Development 2010-06-07 to 2018-12-31, validation 2019-01-01 to 2023-03-17,
holdout 2023-03-20 to 2026-11-20 (never run). Kill 1: development net ≤ 0 or NW t < 2.0.

| desk net, bp of yield a day (NW t) | Claude | Codex |
|---|---:|---:|
| H1 development | +0.067 (0.63) | +0.071 (0.70) |
| H1 validation | −0.055 (−0.32) | +0.028 (0.17); +0.005 (0.03) under C1 |
| round-2 pick, development | ZB, Threshold only: +0.126 (1.29) | UB, \|w\| above median: +0.071 (1.17) |
| round-2 pick, validation | +0.085 (0.56) | −0.033 (−0.28) |
| paper's ES-minus-ZN book, gross price bp a day | +0.85 (1.12) dev, +0.98 (0.74) val | +1.03 (1.41) dev, +0.53 (0.43) val |

Forty-one cells were scored in all (Claude 1 + 9 + 10, Codex 1 + 10 + 10); the best development t is
1.33 (Codex, 08:20 entry), Holm p 0.92. Status: rejected by two of four studies, stage in review,
Grok and Antigravity owed.

## 2. Verification (errors found, with file:line; effect on verdict)

**Re-runs** (copies of the study code run against the REB-1 extract, outputs in `REB-1_work/`):
Claude round 1 `results.json` 457 fields with no difference and `days.csv` identical; Claude
`round2.json`, Codex `results.json` and Codex `round2.json` byte-identical.

**Pre-registration, causality, costs, kill rules.** Both studies implement the registered signal
(books updated with the previous session's 15:00 return, today's drift from the 14:58 close, entry at
the 15:00 open). Claude's check corrupts later returns; Codex perturbs raw minutes after five
cut-offs. I found no look-ahead. Orders are charged per order at USD 3k (flip two, roll two) in both.
Kill 1 fires in both; the verdict follows the rules, and the holdout was correctly left unspent.

**Signal fidelity.** The January 2026 revision of the paper adds an Appendix B whose equation B.1,
read literally, resets a band book one day after the breach; the studies reset on the breach day.
I built both. The registered timing gives a Threshold AR(1) of 0.69 and weights of 0.24, 0.13, 0.10
on the last three daily excess returns (2010-2023); the literal B.1 reading gives 0.78 and 0.24,
0.21, 0.12; the paper reports 0.61 and (from its Table D.1) 0.24, 0.09, 0.07 for 1997-2023. The
registered timing is the closer one, so the signal is the paper's. Under the other reading H1 is
weaker (development +0.012, t 0.12).

**Errors and gaps.** None changes the verdict.

| # | where | what | effect |
|---|---|---|---|
| 1 | `claude/REPORT.md:20-21`; `review_r1.md:37`; `in_study.toml` REB-1 note | "the bond leg of the rebalancing flow is real in sign and about a tenth of a basis point a day". Not supported: the development mean is the rule's average long position times the bond market's drift; timing is −0.000 (section 3.1). | Wording only; the result is weaker than stated. |
| 2 | `claude/REPORT.md:65-80`; `review_r1.md:14-16` | The +0.7 price bp per s.d. (t 0.9) is a univariate regression pooled over 2010-2023, compared with the paper's +4.1, which comes from a regression that controls for momentum. Like was not compared with like. | Run properly (section 3.2) the gap is wider, not narrower. |
| 3 | `review_r1.md:24-25` | The validation sign difference (−0.055 against +0.028) is put down to roll handling. It is mostly one day: on 2022-11-09 w was +0.036 in Claude's books and negative in Codex's, the two took opposite sides, and ZN moved 31 bp the next day (CPI), a 62 bp swing or 0.059 bp a day over 1,051 days. | Kill 2 is not a robust fact either way; kill 1 decides. |
| 4 | extract (`scripts/study_extract_reb1.py`, one ES contract a day); `claude/study.py:87-95,118-119`; `codex/study.py:413-431,450-461` | The ES return cannot be computed on the 52 contract-switch days. Claude feeds the books a zero equity return and still trades; Codex freezes the books and goes flat. The days include 2020-03-16 and 2022-09-13 (15:00-to-15:00 moves of 3.6% and 3.1%). | With a zero-basis bridge (diagnostic) the sign of w changes on 160 of 3,180 days; H1 development +0.068 (t 0.63), validation +0.001. Verdict unchanged. |
| 5 | `claude/study.py:62-84,309-310` | The TN cell reads bars of an older product listed under the TN root in 2010-2012 (contract months G, K, Q, X; 255 sessions). About 120 of the cell's 861 development days come from it; the Ultra 10-year launched in January 2016. | Claude's TN cell (−0.349, t −1.84) is wrong; Codex's (−0.130, t −0.91) stands. Secondary cell only. |
| 6 | `claude/study.py:66` | Uses the extract's volume front flag without the registered switch "from the front's first notice day": about 30 development sessions (none in validation) are priced in a contract at or past first notice. Codex applies the rule (`codex/study.py:292-306`). | Immaterial (the two studies agree to 0.004 bp in development). |
| 7 | `claude/study.py:101-107` | Month-end flags rank sessions from the end of each month, so the truncated last month marks 2023-03-13..17 as "last five days" and 03-17 as month end. | No position changes as run; with the bridge of row 4 validation moves from +0.001 to +0.043. |
| 8 | `claude/study.py:161-162,283` | Thirteen ZN sessions without an ES mark (six 3 July half-days, six ES gaps in 2014, one in 2012) are dropped from the day list and the P&L held over each is not booked. | Immaterial. |
| 9 | `claude/REPORT.md:47` | The registered 08:20-entry cell was not run by Claude (stated as a deviation). Codex ran it: +0.107, t 1.33. | None; see 3.1 for what that cell is. |
| 10 | `claude/round2.py:61` | The \|w\| cut is the 75th percentile of the whole development sample, applied inside development. | In-sample by design; both filtered variants fail anyway. |
| 11 | `README.md:13`; `README.md:92-97` | The lineage names the January 2026 revision but cites the March 2025 numbering (sections 2.2 and 5, Table 7; now 1.2 and 4, Table 6). The power note assumes a sign rule earns 0.1 bp a day; the paper's coefficient implies more for timing alone (roughly 0.15 to 0.35), so the test had more power against the paper's claim than the note says. | None on the verdict; the null is more informative than stated. |
| 12 | process | Results were committed 6 minutes after the pre-registration and the round-2 results 75 seconds after its declaration (results audit M7, already recorded). No `decision.json` yet, although `PROCESS.md` section 2a asks for one once Claude and Codex have both rejected. | Order not auditable from git; a rejection does not depend on it. |

The validation mean of H1 across conventions is −0.055, +0.028, +0.005, +0.001 and +0.043: noise
around zero. My sensitivity script printed validation means for these correction variants (they are
data and definition corrections of registered or round-2 cells, not new rules); none was used to
choose anything.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

### 3.1 The registered rule is mostly a long bond position

The Threshold signal has a positive mean (stocks drift up against bonds), so −sign(w) is long ZN on
75% of days. Split the gross mean into what a constant position of the same average size earns and
what timing adds: mean(x·r) = mean(x)·mean(r) + cov(x, r). Gross, bp of yield a day:

| rule | window | mean position | gross (NW t) | constant part | timing part (NW t) |
|---|---|---:|---:|---:|---:|
| H1 (ZN, −sign w) | development | +0.49 | +0.078 (0.73) | +0.078 | −0.000 (−0.00) |
| H1 | validation | +0.51 | −0.044 (−0.25) | −0.023 | −0.021 (−0.11) |
| ZN, Threshold only | development | +0.61 | +0.140 (1.33) | +0.097 | +0.043 (0.49) |
| ZB, Threshold only (Claude's round-2 pick) | development | +0.61 | +0.130 (1.33) | +0.078 | +0.051 (0.63) |
| UB, combined | development | +0.49 | +0.099 (1.06) | +0.055 | +0.044 (0.53) |
| UB, \|w\| above its first-year median (Codex's round-2 pick, my approximation) | development | +0.16 | +0.076 (1.24) | +0.018 | +0.058 (0.97) |
| ZN, 08:20 entry to 15:00 (best cell of the family) | development | +0.49 | +0.150 (1.77) | +0.094 | +0.056 (0.70) |
| always long ZN, 15:00 to 15:00 | development | 1 | +0.158 (1.55) | | |
| always long ZN, 08:20 to 15:00 | development | 1 | +0.191 (2.41) | | |

A constant long earned twice what H1 earned. "All ten variants positive in both windows" is largely
this long bias in a bond bull market, not ten confirmations of the flow; the one rule that is flat
more than half the time (the \|w\| filter) keeps a timing part of +0.06 with t 1.0. The candidate
card asks for the simplest benchmark; for a daily sign rule with a non-zero average position it is
the constant position, and it was not used. (The EQS-1 review found the same kind of confound.)

### 3.2 The paper's own specification, on development

I read both versions of the paper (March 2025 and the January 2026 revision). Its bond-leg evidence
is Table 3: next-day 10-year futures return on Threshold (0.0842, s.e. 0.0269), Calendar × last-week
dummy (0.0362, s.e. 0.0128), the last-week dummy itself (0.0004, s.e. 0.0001), and a momentum control
(−0.0005, s.e. 0.0001), 1997-09-10 to 2023-03-17, adjusted R² 0.8%. Threshold and momentum correlate
0.68 and carry opposite signs, so a regression without momentum understates the Threshold
coefficient. The studies never ran this specification. On development (return dates 2011-06 to
2018-12 because momentum needs 252 days; 1,877 days; HC1 errors as in the paper):

| ZN next-day return on | paper, 1997-2023 | development | development, ES switch days bridged |
|---|---:|---:|---:|
| Threshold | +0.084 (t 3.1) | +0.012 (t 0.29) | −0.004 (t −0.10) |
| Calendar × last week | +0.036 (t 2.8) | −0.013 (t −0.61) | −0.016 (t −0.75) |
| last-week dummy | +0.0004 (t about 4) | +0.0002 (t 1.45) | +0.0002 (t 1.44) |
| momentum | −0.0005 (t about −5) | −0.0002 (t −0.89) | −0.0001 (t −0.63) |
| slope on the paper's fitted forecast (1 = paper holds) | 1 | 0.33 (s.e. 0.24; t vs 1: −2.8) | 0.27 (s.e. 0.24; t vs 1: −3.1) |

Other development checks taken from the paper's own tables:

- **Large deviations** (Table D.8, where the paper says the effect sits): Threshold above its median
  absolute size, ZN coefficient +0.019 (t 0.96) alone, +0.035 (t 1.10) with momentum.
- **Month end.** ZN earned +0.38 bp a day in the last five business days when the Calendar signal
  said rebalancers buy bonds (331 days) and +0.57 when it said they sell (183 days); difference
  −0.19 (t −0.41). The month-end bid is unconditional (+0.45 a day, t 2.1, against +0.07 on other
  days): it is EOM-1, and the rebalancing direction adds nothing to it. This also closes the idea of
  using the signal to size or switch EOM-1.
- **Equity leg.** In the paper's specification the ES coefficient on Threshold is −0.062 (t −0.40)
  in development against the paper's −0.330. Univariate, per one s.d.: ES −2.4 price bp (t −0.90)
  in development and −12.8 (t −1.98) in validation; ZN +0.7 (t 0.94) and +1.1 (t 0.74). The
  pooled equity figure in the review (−6.6, t −2.2) comes from the 2019-2023 window (2020). In
  2010-2018 the paper's effect is weak in both legs.

### 3.3 What the paper says that bears on missed versions

- **Regime.** The paper's book has skewness 5.2 and earns 16.5% a year in the high-VIX half against
  3.9% in the low half (Table 6); without September 2008 to March 2009 and March 2020 its Sharpe is
  0.90. Our development window is the calm decade. The \|w\| filters of round 2 are the registered
  proxy for "trade only large dislocations": t 0.45 to 1.17 as reported, and a timing t of about
  1.0 for the strongest of them (3.1).
- **Clock.** Footnote 28 says the results are much the same with 15:30 prices instead of the
  close. There is no time-of-day evidence that points to a better window than 15:00 to 15:00.
- **Horizon.** The price effect bottoms after four days (Threshold) or two (Calendar) and reverts
  within two weeks (Figure 4). The two-session holds were tested (t 0.5 to 0.95).
- **Period.** The effect is absent in 1961-1997 and turns significant only from the early 2000s
  (Table 4). The paper has no sub-sample after 2010 and no bond-only strategy. Footnote 32 says the
  results are stronger still when the sample runs through 2025; that is the authors' statement
  about the equity-minus-bond regression, and it is public information about our holdout years.

### 3.4 Versions not tested, and why none is worth a study

1. **The paper's regression as a ZN rule (Threshold net of momentum).** The only version with a
   clear literature motive that the studies missed. Its development evidence is the table in 3.2:
   nothing. Even in the paper's own sample the bond coefficient's t of 3.1 over 25.5 years is an
   annual Sharpe of about 0.6 for the best linear rule, gross and in sample.
2. **A volatility or quarter-end gate.** Motivated by the paper (Table 6 panel C; Table 2 panel B),
   but it is a subset of an effect whose development timing is zero, it cuts the sample by two or
   three, and it would be cell 42 or later in a family whose best Holm p is 0.92.
3. **The 08:20 entry as its own study.** It is the best of 41 cells, chosen after the fact, and
   three fifths of its gross is the day-session drift of a long position (3.1).
4. **ES against ZN as one book.** The desk does not trade ES. If it did, the book's development t is
   1.1 to 1.4 and its validation mean rests on one day (Codex: +0.06 without 2020-03-23), so it
   would fail the same gate.
5. **Flow data instead of return proxies** (CFTC positions, fund flows). Weekly and lagged; the
   paper uses them only to show who trades, with correlations no larger than about 0.2 (its Figure 5).

**Power.** ZN's daily s.d. in development is 4.86 bp of yield, so the mean has a standard error of
0.105 bp over 2,128 days. NW t 2.0 needs +0.21 bp a day net (annual Sharpe 0.69); 80% power needs
+0.30 (Sharpe 0.98). The timing actually measured is 0.00 to 0.06. The holdout (about 920 days)
could reach its t 1.5 only at a Sharpe near 0.8.

## 4. Recommendation in detail (PASS reason)

Close REB-1 as rejected, use none, and run no further study in the family
`flows.balanced_rebalancing` on Treasury futures.

1. The registered rule fails its development gate in two independent, exactly reproducible studies
   (t 0.63 and 0.70 against 2.0), and under every data or definition correction I tried (t 0.1 to
   1.3 across ES bridging, the alternative signal timing, ZN, ZB, UB, Threshold only).
2. Its positive mean is a long bond position. Timing, the only part that is the signal, is zero in
   development and slightly negative in validation.
3. The paper's bond-leg coefficients do not appear in 2010-2018 in the paper's own specification,
   and the month-end interaction points the wrong way.
4. Every lever the mechanism offers (long end, large deviations only, Threshold only, month end
   only, day session, two-day hold, event days out) is already among the 41 scored cells.
5. The size the paper claims for bonds is below what a daily rule needs to pass, so a pass would
   require the effect to be larger after 2010 than in 1997-2023, and the data say it is smaller.
6. The effect that does exist is in equities, outside the desk's instruments.

Consequences for the plan:

- The two owed L2 studies cannot change this verdict. Antigravity's can be cancelled. Grok's run was
  already in progress; file it when it reports. A development t ≥ 2.0 for the registered H1 from
  Grok would contradict two byte-reproduced implementations and should be treated as a bug to find,
  not as a reopening.
- Write `FINAL.md` and `decision.json` (rejected, kill 1, `desk-v1`, 3k). Correct the record on
  rows 1-3 and 5 of the table in section 2: say that the development mean is the average long
  position, quote the equity result by window, and mark Claude's TN cell as invalid.
- The holdout 2023-03-20 to 2026-11-20 stays unspent. ES bars after 2023-03-17 were never read. It
  remains available to a different equity-conditioned question, with footnote 32 of the paper noted
  as prior exposure.
- For later daily sign rules: report timing against a constant position of the same average size
  beside the registered mean, and bridge or carry both ES contracts on switch days in any new
  extract.

## 5. Confidence and what would change my mind

High, about 95%, that no Treasury-only version of this signal would pass development and validation
at the registered gates on the data we hold. The verdict rests on a wide margin, exact reproduction
of both studies, and three independent readings that agree (registered rule, timing decomposition,
the paper's regression).

Limits of this review. The paper-specification regression, the large-deviation split, the month-end
split and the decompositions are my own diagnostics on development (plus re-computations of
registered cells and the univariate regression on validation); they were not pre-registered and add
to the family's trial count.
The ES bridge assumes a zero calendar basis (error up to about 0.5% on 52 days). The first-notice
count in row 6 uses a plain business-day calendar. Development is a calm decade, and the paper says
the effect lives in stressed markets; 2020 and 2022 are in validation, where the ZN timing is still
not there.

What would change my mind:

- A published, replicable post-2010 bond-leg result with a daily Sharpe above about 0.7 net, on a
  window that includes 2023-2026.
- A mandate change that lets the desk trade ES against ZN, together with new evidence that the
  two-leg book clears t 2.0 on data after 2010; that would be a new family and a new registration.
- A forward record: if the registered H1, logged from December 2026, showed positive timing against
  a constant position over several years, the question could be asked again. I would not spend
  fleet time on it now.
