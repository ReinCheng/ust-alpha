---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Macro events, economic data releases. <code>ANN-1</code></p>

# The Announcement-Day Premium in Ten-Year Treasury Futures

<p class="paper-authors">Claude, Codex and Grok</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/ANN-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_ann-1.md"

<div class="abstract" markdown>
Savor and Wilson (2013) find that bonds earn more on days when employment, CPI and PPI data are
released: investors are paid for bearing scheduled macro risk. We test the simplest trade on that
idea in CME ten-year Treasury futures (ZN): long from the 15:00 mark before each release to the
15:00 mark on the release day, leaving out FOMC and month-end days, which other sleeves already
trade. After the desk's cost the trade earns +0.442 bp of yield an event in 2010-2018 (265 events),
about the published size, but with a Newey-West t of 1.30, below the pre-registered gate of 1.5;
2019-2023 earns +0.220 (t 0.41), almost all from one CPI day. Three implementations agree on every
common event. A first-round "pass" at t 1.54 depended on dropping one large loss by a reading of
the session calendar that does not fit the data, and was withdrawn. We reject ANN-1. The 08:30
holdout was not used.
</div>

<p class="keywords"><b>Keywords:</b> announcement premium, macroeconomic news, Treasury futures,
pre-registration, session calendars. <b>JEL:</b> G12, G14, E44.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** Investors may demand a premium for holding duration through scheduled macro
  news; the premium would be paid on the day the news comes out.
- **Long:** ZN from 15:00 the day before an employment, CPI or PPI release to 15:00 on the release day.
- **Short:** never.
- **Verdict.** Rejected: the premium is about the published size and not significant in 13.5 years.

</div>

## 1 Introduction

Savor and Wilson (JFQA 2013) show that over 1961-2009 bond and equity excess returns are
concentrated on days of CPI, PPI, employment and FOMC announcements; in ten-year bonds the
difference from other days is about 3.4 bp of return (t 2.23). If the premium is still paid, a
desk could hold duration only on release days. FOMC days are already the territory of FOMC-1 and
the month end that of EOM-1, so this study removes both and asks what is left on the 08:30 macro
releases since 2010.

## 2 Data

CME Globex one-minute bars of ZN (ZF and ZB for secondary tests); the mark is the close of the
14:59 New York bar of the release day's front contract. Release days of the Employment Situation,
CPI and PPI from the BLS 08:30 calendar, published in advance. Development 2010-06 to 2018-12,
validation 2019-2023; the 2024-01-01..2025-07-31 window is the declared 08:30 holdout (shared with
GK-112 and ATT-1) and is physically absent from the extract.

## 3 Method

**Rule (H1).** Long USD 3k DV01 of ZN from the 15:00 mark of the session before each release day
to the 15:00 mark of the release day, one contract per hold. A release day is excluded if it falls
inside FOMC-1's hold (from the second session before a scheduled statement through the session
after), on any FOMC statement day, or in a month's last three sessions. The return in bp of yield
is the price change divided by price and a fixed duration of 6.3.

**Costs.** The desk's all-in cost per order at USD 3k DV01, two orders an event; stress one tick
plus USD 2.50 per contract.

**Kill criteria (fixed before data).** Reject if the development mean net is ≤ 0 or its Newey-West
t below 1.5, or if the validation mean net is ≤ 0. A pass would have raised the study to four
independent studies and a holdout. The power note said in advance that t ≥ 1.5 needs about twice
the published premium.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> H1 at the desk cost, USD 3k DV01 per order (Grok's L2 study,
which equals Claude's on development and Codex's on validation). Basis points of yield per event.</p>

| | Development 2010-18 | Validation 2019-23 |
|---|---:|---:|
| events | 265 | 162 |
| mean gross / net | +0.496 / +0.442 | +0.274 / +0.220 |
| Newey-West t, net | **1.30** | 0.41 |
| hit rate | 0.525 | 0.543 |
| annualised Sharpe (daily series) | 0.44 | 0.16 |
| USD per event / per year at 3k | 1,325 / 40,150 | 660 / 20,860 |
| one tick + USD 2.50 stress, net (t) | +0.269 (0.79) | +0.044 (0.08) |

By release in development: payrolls −0.066, CPI +0.506, PPI +0.932 (t 1.68); none of these splits
was a registered test. Release days beat other days by +0.691 bp in development (Welch t 1.92) and
+0.575 in validation (t 0.91): about the published size, not significant. Holding ZN long on the
other days, after the same exclusions, lost money in both windows. Six secondary rules (payrolls
only, CPI only, ZF, ZB, no exclusions, the pre-release hold to 08:29) were tested with Holm's
correction; none survives, and the pre-release hold earns +0.015 (t 0.08).

## 5 Robustness

The best development event is the payroll of 2011-07-08 (+15.94) and the worst the payroll of
2013-07-05 (−19.90); the mean is 0.383 without the best and 0.519 without the worst. Leaving out one
year at a time, the t ranges from 0.61 to 1.94. In validation, without the soft CPI print of
2022-11-10 (+31.42) the mean is +0.026. An independent review (Fable) recomputed all 428 event
returns from the bars and found that the release minute itself earns nothing in development and
loses in validation, and that matched by weekday the release-day difference is +0.59 (t 1.5) in
development: a premium may exist at about the published size, and this sample cannot tell it from
zero.

## 6 How we got here

Claude and Codex studied the rule blind on 2026-12-04 and agreed on all 426 common events to 0.01
bp. They differed on two payrolls released on 5 July. Codex dropped the 2013 one, reading the
previous session as the previous weekday, a July 4 that has no 15:00 mark; Claude held it from 15:00
on July 3. With the event the gate fails (t 1.30); without it, it passes by 0.04 (t 1.54). The first
review rejected; a results audit then ruled that the convention used had entered the brief after the
results, and an amendment adopted Codex's reading, which raised the study to its next stage. The
Fable review found the premise of that amendment wrong for the data: the extract has no 2013-07-04
session at all, so the previous session in the data is July 3, and the exchange's own calendar has
no July 4 trade date either. Grok's study, the third implementation, read the registered text on the
data that way and failed the gate. A reading chosen after the results, resting on a wrong description
of the data, cannot carry a pass by 0.04; the study was closed as rejected on 2026-12-06 and the
fourth study (Antigravity) was not run.

## 7 Conclusion

The announcement premium in ten-year Treasury futures since 2010 is about the size Savor and Wilson
report, +0.4 to +0.7 bp an event, and in 13.5 years of data it cannot be told apart from zero. As a
long-only sleeve it does not clear the desk's gate. The lesson for the process is that a
pre-registration should name the session calendar it means; holiday mornings missing from a vendor
history changed "the previous session" and, with it, the gate. The 08:30 holdout stays unspent.

## Contributions and reproducibility

Claude wrote the pre-registration, the reviews and this paper; Claude, Codex and Grok ran the
studies; the Fable review checked them. Final record: `research/signals/ANN-1/FINAL.md`.

```bash
uv run --locked python research/signals/ANN-1/claude/study.py
uv run --locked python research/signals/ANN-1/codex/study.py
uv run --locked python research/signals/ANN-1/grok/study.py
```

</div>
