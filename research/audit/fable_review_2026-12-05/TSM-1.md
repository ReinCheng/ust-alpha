# TSM-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and I could not break it. I reproduced the Claude study byte for byte,
rebuilt H1 from the bars with separate code (all 651 weeks agree to 0.0005 bp, no position differs)
and found no look-ahead and no cost error. The rule loses before costs in development (−0.40 bp a
week gross, net t −1.60), trails simply holding ZT (t −1.97), and earns nothing over the whole
2010-2022 history (−0.07 bp a week, t −0.21). The validation gain is one episode: three weeks carry
95% of it and it disappears when weeks are scaled by volatility (annual Sharpe 0.09). The test was
not unfair to the idea: the source paper's own appendix says the one-month effect fell after the
financial crisis, says the long/short form is worse than long-only at every maturity, and implies
a Sharpe of about 0.4 for the long/short form at 2 years, the same as buy-and-hold. Every nearby
version has since been tested here and is null (ZF, monthly, long-only, 63 sessions, scaled, the
post-FOMC drift PFD-1, cross-tenor momentum MMOM-1, the 12-month trend inside XMOM-1). What is left
(the SOFR/Eurodollar strip, a 12-month trend sleeve, a regime-conditioned rule) is either the same
factor again or a rule chosen after seeing 2022, and none can be confirmed: a single-market trend
with Sharpe 0.4 needs about 14 years to reach t 1.5. No study is worth running.

## 1. What was tested and the result (short)

Pre-registered 2026-12-04 as an L1 replication of Sihvonen, "Yield Curve Momentum" (Review of
Finance 2024). H1: at the 15:00 New York mark of each week's last session, long ZT at USD 3k DV01 if
the sum of the last 21 daily returns is positive, short if negative, held to the next decision.
Cost `desk-v1` at USD 3k DV01 per order; a reversal is two orders, a roll two. Kill 1: development
mean weekly net ≤ 0 or NW t < 1.5. Five secondaries (ZF, monthly, long only, 63 sessions, scaled).
Windows: development 2010-06..2018-12, validation 2019..2022, holdout 2023-01..2026-11 declared and
never run.

| | Claude (0% of weeks flat) | Codex (52% flat) |
|---|---|---|
| Development net, bp a week (NW t) | −0.412 (−1.60), 443 weeks | −0.231 (−1.32), 378 weeks |
| Development gross | −0.401 | −0.225 |
| H1 minus always long ZT, development | −0.667 (−1.97) | −0.446 (−1.37) |
| Validation net | +0.650 (0.71) | +0.147 (0.45) |
| Best secondary, development t | +0.16 (63 sessions) | −0.19 (ZF) |

Verdict on record: rejected at kill 1 in both studies, use none, stage *in review* (Grok and
Antigravity still owed under the fast track), holdout unspent.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did:

- **Re-run.** A copy of `research/signals/TSM-1/claude/study.py` run against the frozen extract
  reproduces `results.json`, `weeks.csv` and `trials.jsonl` byte for byte, including the causality
  check (741 cutoffs, 1,513,438 values, positive control passes). Outputs in `TSM-1_work/`.
- **Independent recomputation** (`TSM-1_work/verify.py`, separate code: marks, single-contract
  returns, 21-return sum, weekly sign, forward sum). Development gross −0.4009 bp a week (t −1.56),
  validation +0.6603 (t 0.73); 651 of 651 weeks match the study, largest difference 0.0005 bp
  (rounding in the csv), no position differs, no return is missing inside the grid.
- **Sign.** The benchmark confirms it: always long ZT earns +0.26 bp a week in development and
  −0.89 in validation (−5.5 in 2022), and H1 is 76% short in 2022 and makes money there. A sign
  error would matter here (the mirror rule has development t +1.52), so I checked it twice. The
  mirror then loses in validation (−0.67 bp a week): nothing to trade in either direction.
- **Costs.** `claude/study.py:377` charges |Δw| orders, or close plus open at a roll, each at the
  3k per-order cost (`:897`), as registered. Cost is 0.011 bp a week, 3% of the gross loss. No cost
  or convention choice decides this verdict.
- **Kill rule.** Mean ≤ 0 and t < 1.5 both fire. Leave-one-year-out t stays between −2.03 and −1.09.

Errors and weaknesses found (none changes the verdict):

1. **The prior-exposure statement is wrong.** `research/signals/TSM-1/README.md:68` and
   `configs/holdouts.toml:157-158` say no ZT or ZF trend statistic of 2023-2026 was ever computed.
   FOMC-1's holdout run of 2026-11-30 computed the sign of ZT's 20-session return at T−2 for all 31
   meetings 2023-02..2026-10 (`research/signals/FOMC-1/holdout_fomc1.py:217` and `:317-318`),
   published it per meeting beside ZN's T−2..T+1 return (`holdout_fomc1_events.csv`, column
   `zt_trend_up`) and aggregated ZN by trend sign (`holdout_fomc1.json`, keys
   `refinement_zn_trend`, `zn_when_trend_not_up`). XMOM-1's validation also runs to 2023-03-17
   (`configs/holdouts.toml:145`) and its studies computed a 12-month ZF trend rule there. Effect:
   none on the verdict (the holdout was never run). It matters for any later front-end trend
   question: the 2023-2026 window is *partly exposed* for FOMC windows, not clean.
2. **The power note overstates the literature.** `README.md:88`, `QUEUE.md:76` and
   `review_r1.md:22` use "0.3-0.8" as the strategy's Sharpe. In the paper 0.82 is the Sharpe of
   holding the 2-year bond in months after a positive month; it includes the unconditional premium
   (0.43) and is not a long/short result (section 3 below). Effect: none on the verdict; it changes
   how the result should be read (the test was weaker than stated, and the paper never promised
   that H1 would beat always-long).
3. **Codex is not a replication of the registered rule.** `codex/study.py:317` sums 21 consecutive
   calendar-session returns, so every unmarked holiday session blanks the signal for about a month:
   52% of weeks are flat, S4 has 43 active weeks and S2 16 active months. Already recorded in
   `review_r1.md` (convention C1). Effect: none (same sign), but the evidence is one full study
   plus my recomputation, not two equal studies as `decision.json` lists them.
4. **Roll contract chosen with two hours of look-ahead.** The front for session S+1 is the volume
   leader of the whole session S (`src/ustalpha/data/reference.py:204-216`), while the position
   rolls at 15:00 on S (`claude/study.py:205`). Codex found two ZT dates where the 15:00 leader
   differed. It affects which contract is held, never the direction. Immaterial.
5. **Signal and fill share one print.** The signal ends at the 14:59 close and the trade fills at
   the same price (`claude/study.py:378`; registered in `README.md:43`). Noise in that print enters
   the signal and the next return with opposite signs. I size the bias at about −0.003 bp a week
   (half-tick bounce against a 10 bp monthly move): negligible against −0.40.
6. **FOMC calendar.** `configs/calendars/fomc_dates.csv:167` still dates the 15 March 2020 statement
   2020-03-23. One week of a diagnostic.
7. **Order of registration.** The README commit precedes the first results commit by 20 minutes and
   both intake files record it as the workers' source commit, which supports the order; no dispatch
   time was logged (the class of audit finding M7). Irrelevant to a rejection.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**What the paper says, checked against the December 2021 working-paper version** (67 pages, read
in full where cited; the published text was not readable here, so table numbers refer to the draft):

- Confirmed as registered: US zero-coupon bonds 1-10 years, monthly 1971-08..2019-12; only the
  one-month look-back is significant; the slope falls with maturity (2-year 0.18, t 3.70, R² 3.2%);
  Sharpe after positive months 0.82 at 2 years against 0.04 after negative months and 0.43
  unconditionally; target-rate changes explain 31% of the 2-year effect and 17% of the 5-year.
- **Missed, appendix "Stability Analysis":** ten-year rolling slopes "clearly fall after the
  financial crisis" (Sihvonen, draft section 8.9). The author attributes it to the lower bound and
  adds that momentum returns are higher when rates are falling than when they are rising. Our whole
  sample starts in 2010. The pre-registration wrote "the literature's US effect after 2010 is not
  known"; the paper answers it.
- **Missed, appendix "Investment Performance":** the paper's strategy is long after a positive
  month, otherwise bills: average Sharpe 0.51 against 0.38 for buy-and-hold. It states that adding
  the short side lowers the Sharpe at every maturity, because returns after negative months are
  about zero, not negative. No volatility scaling is used. From its Table 2 (my arithmetic, 56% of
  months positive) the 2-year long/short Sharpe is about 0.39, against 0.43 for buy-and-hold and
  about 0.61 for long-or-bills.

So the literature, read fully, predicts for H1 a Sharpe of about 0.4 at best in the full sample,
no gain over always-long, and less after 2008. Development observed −0.53 with a standard error of
0.34: about 2.7 standard errors below the paper's full-sample figure. The paper's own form is
secondary 3 (long only): −0.08 bp a week against +0.26 for always-long. After a rising month ZT
earned less than average, not more.

**Was the test too narrow or badly instrumented?** I checked the usual excuses on the study's own
output (descriptive, post hoc, `TSM-1_work/verify_output.txt` and `regime_cut_output.txt`):

| excuse | check | result |
|---|---|---|
| ZT was pinned at zero | ZF (secondary 1), which moved throughout | development −0.55 (t −1.20); negative in 2011, 2012, 2014, 2015 too |
| The zero-bound years spoil development | development after liftoff, 2015-12-16..2018 (159 weeks) | −0.08 bp a week (t −0.17), Sharpe −0.09, in the one hiking cycle |
| The rule needs rates off the floor | all weeks off the floor, 2015-12..2020-03 and 2022-03 on (263) | +0.20 (t 0.28), Sharpe 0.14; before 2020 alone −0.37 (Sharpe −0.39) |
| Fixed DV01 under-weights quiet years | weekly P&L divided by trailing 26-week volatility | development Sharpe −0.54 (t −1.65), validation +0.09 (t 0.15); ZF −0.51 and −0.01 |
| Weekly is the wrong horizon | the paper's regression on 21-session blocks | ZT slope −0.08 (se 0.10) in development against the paper's +0.18; ZF +0.01 |
| Costs killed it | gross | −0.40; cost is 0.011 |
| Validation shows it works | concentration | median week −0.37, hit rate 45%; three weeks are 95% of the total; 2019-2021 +0.08 (t 0.11) |

One fact points the other way and I report it: the 21-session block slope in validation is +0.18
for ZT and +0.17 for ZF, the paper's size (se 0.145, 47 blocks, t about 1.2). It comes from 2022
and February-March 2020. It cannot separate "the effect is back off the floor" from "one inflation
shock that the market under-forecast", and the four years off the floor before 2020 say the latter.

**Mechanism.** The 2016-2018 hikes show why the story fails in futures: the 2-year yield rose
about 150 bp, but ZT's cumulative excess return was only 43 bp of yield against the holder. The
path was priced in the forwards, so a short earned almost nothing. Under-forecasting happened once,
in 2022 (282 bp), and that year is the whole validation profit.

**Versions not tested, and why none is worth a study:**

- *SOFR or Eurodollar strip 4-8 quarters out* (the scout proposal's H2, dropped at registration).
  Its stated reason was that the strip still moved at the zero bound. ZF did too and failed with
  the same sign; the strip sits between ZT and ZF on the same level factor; the paper's break
  after 2008 covers all maturities. A splice of Eurodollar and SOFR contracts adds a credit basis.
  Expected result: S1 again.
- *The paper's exact form, monthly long-or-flat.* Spanned by secondaries 2 and 3 and by the
  long-week numbers above. It is mostly the unconditional premium, which Huang et al. (JFE 2020)
  warn about and which our benchmark already measures.
- *FOMC-conditioned drift.* Registered and studied as PFD-1 after the TSM-1 review asked for it:
  −1.84 bp a meeting in development (t −0.95), hikes followed by reversal, 8 of 9 lose. Its
  non-FOMC placebo (a ZN position following 2-day ZT moves, 1,902 anchors) earned +0.17 (t 0.34).
- *12-month trend (Moskowitz, Ooi and Pedersen).* Already computed on ZF inside XMOM-1 as a
  benchmark: development +2.05 bp a month (t 1.17), identical to buy-and-hold (+2.08); validation
  +7.76 (t 1.90) from 2022. It fails the standard development gate, it has been seen in both
  windows, and it is one market on one factor.
- *Cross-tenor momentum:* MMOM-1, +0.06 bp a month (t 0.05). *Reversal of 2-year impulses:* HLW-1,
  rejected.
- *Other look-backs, a "Fed is moving" filter, an "off the floor" filter.* These come from the
  failed results (the FOMC-week and 2022 concentration). They are data mining by the brief's test,
  and the off-the-floor cut above is already flat.

## 4. Recommendation in detail (PASS reason)

1. **The registered question is answered with power.** The one-sided 95% upper bound of the
   development mean is +0.01 bp a week (Sharpe 0.02), and the pooled 2010-2022 mean is −0.07 (t
   −0.21). A deterministic rule that two separate code paths agree on to 0.0005 bp will not change
   when Grok and Antigravity implement it under convention C1.
2. **The best form was tested or is spanned.** Instrument, horizon, long-only, look-back, scaling,
   volatility weighting, the regime split and the event-conditioned version are all null or negative.
3. **The source literature agrees with the result.** It reports the break after 2008, the
   uselessness of the short side, and a full-sample timing gain of about 0.1-0.2 Sharpe over
   buy-and-hold. The study did not kill a live published effect by a narrow test.
4. **No version can be confirmed.** One market and one factor: a true Sharpe of 0.4 gives t 1.2 in
   development and needs about 14 years for t 1.5; a forward test from 2026-12 would show t 0.6
   after two years. The 2023-2026 window is no clean holdout for this family (error 1), and its
   broad path is public: any rule written now is written knowing that March 2023 was the worst
   week in decades for a short front-end trend position.
5. **It would not move the book.** Even if true, a Sharpe 0.2-0.4 directional sleeve with single
   weeks between −40 and +56 bp does not help a target that needs sleeves near Sharpe 1. Wanting a position
   that is short in hiking years is a hedging choice for COMBO-1's risk rules, not a signal to
   validate.

Housekeeping I suggest to the orchestrator (I edited nothing):

- Close TSM-1 now: FINAL and registry on the existing evidence plus this review. The two owed
  studies (Grok, Antigravity) cannot change the verdict; dropping them from
  `pending_studies.toml` is the owner's call, since `PROCESS.md` 2a asks for them.
- Add a dated amendment to the README correcting prior exposure (error 1), and change the
  `[tsm1]` comment in `configs/holdouts.toml`. Leave the holdout unrun and mark it partly exposed
  for the family `momentum.tsmom_front_end`.
- In FINAL, quote the paper's stability and long/short findings and replace "0.3-0.8" by the
  figures in section 3.
- Fix `configs/calendars/fomc_dates.csv:167`.

## 5. Confidence and what would change my mind

Confidence that the rejection of H1 is correct: very high (reproduced two ways). Confidence that no
untested version deserves a study: high, about 90%. The residual is the regime reading: I cannot
rule out that one-month front-end momentum returns when policy is off the floor and moving, because
our sample holds one such episode (2022) and the validation block slope matches the paper's.

What would change my mind:

- A published out-of-sample study, or data from several other countries' 2-year markets off the
  lower bound after 2015, showing the one-month effect with a pooled t above 3 net of costs. One
  market cannot show it; a panel could. The desk does not hold such a panel today.
- An implementation error common to the Claude study and my recomputation (both read the same
  extract and the same `is_front` flag). I looked for one in marks, rolls, sign and costs and found
  none.
- Forward evidence only: if a trend overlay is ever run for hedging reasons, its record from
  2026-12 would be the first clean data on this question. It would take many years to mean anything.

Sources: Sihvonen, "Yield Curve Momentum", Review of Finance 28(3), 2024, 805-830
(https://econpapers.repec.org/RePEc:oup:revfin:v:28:y:2024:i:3:p:805-830.); the working-paper
version dated 2021-12-22 read here (https://www.aeaweb.org/conference/2022/preliminary/paper/zGaBAAG8:
Tables 1, 2 and 12, sections 8.7 and 8.9). Other citations are the project's own, as verified in
`QUEUE_proposal_2026-12-03.md` section 16 and the PFD-1, MMOM-1 and XMOM-1 files; I did not re-read
Huang et al. (2020) or Moskowitz et al. (2012).

Limits of this review: the paper was read in its 2021 working-paper version, not the published
one; the post hoc cuts in section 3 are descriptive looks at windows already seen and are not
candidates; I did not read or run anything from 2023 on.

Scratch files (`TSM-1_work/`): `claude_study_copy.py` with its outputs and `rerun_claude.log`;
`verify.py`, `verify_output.txt`; `regime_cut.py`, `regime_cut_output.txt`.
