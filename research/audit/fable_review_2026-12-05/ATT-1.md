# ATT-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

Close ATT-1 now, on the two studies in hand, and do not spend Grok or Antigravity quota or the 08:30
holdout on it. Both registered rules fail correctly and the numbers reproduce exactly (H1, fade
after high attention: development +0.28 to +0.66 bp a trade, t 0.2 to 0.5, validation −2.72; H2,
follow after low attention: −2.7 and −0.8 to −1.0). But the study did not test what its lineage paper
claims. Kroner's attention is the share of Bloomberg news about a release over the five trading days
before it, a slow regime variable; ATT-1's "attention" is ZN volume on the release morning, and in
our data that ratio does not predict the size of the reaction (rank correlation +0.12 in development,
−0.05 in validation) and did not rise on CPI mornings in 2022, when CPI reactions were five times
their usual size. The idea still does not deserve a new study: we hold no attention data, the
paper's own estimate leaves at most 1 to 2 bp of 10-year reversal per event at very high attention
against 8 to 14 bp of noise in a multi-day ZN hold, there are about five such trades a year, and the
one clean window holds about eight. One pattern I found while checking the horizon (large CPI-day
reactions fading by T+8 in both windows) is post hoc, sits at p 0.05 once the search is counted, has
no mechanism, and cannot be confirmed with the data that exist; I record it as a lead, not a reason
to reopen.

## 1. What was tested and the result (short)

Pre-registration (2026-12-03, L2 roster, `desk-v1` at USD 3k DV01 per order): on Employment
Situation, CPI and PPI release days 2010-06..2023-12, attention A = ZN front volume 06:00-08:25 over
the median of the previous 20 mornings without a BLS release; reaction S = ZN 08:29 close to 08:35
open. H1: A at or above its expanding 70th percentile and |S| at or above its expanding median: fade
S from 15:00 T+1 to 15:00 T+5. H2: A at or below the 30th percentile and large |S|: follow S from
08:45 T to 15:00 T+5. Gates: development net > 0 with NW t ≥ 1.5; validation net > 0; holdout
2024-01..2025-07 once.

| per trade, bp of yield | Claude | Codex |
|---|---|---|
| H1 development | +0.66 (t 0.48), 42 trades | +0.28 (t 0.21), 43 |
| H1 validation | −2.72 (t −1.45), 29 | −2.72 (t −1.45), 29 |
| H2 development | −2.79 (t −1.90), 35 | −2.65 (t −1.80), 35 |
| H2 validation | −0.96 (t −0.45), 26 | −0.76 (t −0.35), 25 |

Twelve registered secondaries: no Holm p below 1.00. Round 2 (ten declared variants each, fades of
large reactions): Claude's pick, CPI days only, development +1.80 (t 1.88), validation −0.16; Codex's
pick, low attention, development +2.09 (t 2.18), validation −0.28. Both vetoed. The holdout was not
run. Status: in review, 2 of 4 studies, no FINAL, no `decision.json`.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did. I re-ran all four scripts against the extract in scratch copies: Claude round 1 (653
fields and `trades.csv` identical), Claude round 2 (365 fields identical), Codex round 1 (5,148
fields, one differs: the README hash, because Amendment 1 was appended later; Codex's recorded hash
equals the README as first committed), Codex round 2 (1,237 fields, one hash differs for the same
reason). I reconciled the two studies trade by trade: 71 of 72 H1 trades and 60 of 61 H2 trades are
common, reactions agree to 0.00005 bp and gross returns to 0.00005 bp except on two roll trades. Git
order is sound: pre-registration 07:47, round-1 results 11:02 and 11:03, review 13:34. The extract
ends 2023-12-29. The code is causal: signals use bars ending by 08:35, cut points use earlier events
only, the front contract comes from the previous session's volume, and Codex's price-corruption test
passes on signals that equal Claude's. Costs follow PROCESS section 3 (two orders at USD 3k, about
0.05 bp a round trip in both studies). The verdict follows the kill rules. **No error changes the
verdict.**

Errors and deviations:

1. **Stress cost understated in Claude's studies.** `ATT-1/claude/study.py:140-141` and
   `ATT-1/claude/round2.py:60-62` take the tick as the median `min_price_increment` over every
   instrument of the root, calendar spreads included. For ZN that is 1/128 of a point, not 1/64 (for
   ZB 1/128, not 1/32; ZF is right). Claude's ZN stress is 0.13 bp a round trip against Codex's
   correct 0.23. The stress column only; no gate uses it. The same expression is in
   `REB-1/claude/study.py:280`, `REB-1/claude/round2.py:47` and `VOL-1/claude/study.py:373`.
2. **"Large" cut point in Claude's study skips three events.** `ATT-1/claude/study.py:104-118`
   drops events without a 20-morning attention baseline before computing the expanding median of
   |S|, so 2010-06-16, 2010-06-17 and 2010-07-02 are missing from its history. README 1.3 says "all
   earlier events"; Codex's reading is the literal one. It moves two trades: 2011-09-14 (−15.6 bp)
   leaves H1 and 2020-12-04 (−6.0) enters H2. The H1 development number of record is Codex's +0.28
   (t 0.21).
3. **`review_r1.md:14-15` misattributes that difference** to "Codex's attention baseline". Attention
   on 2011-09-14 is identical in both studies (1.306 against a cut of 1.246); the cause is item 2.
   Convention C1 therefore changed nothing, and Codex's round-2 report was right to call the
   difference "open".
4. **Two contract rules not implemented by Claude.** (a) `study.py:94,133`: the volume front is used
   on the 30 first-notice sessions where the README (line 39) asks for the second contract; disclosed
   in Claude's report; it shifts 30 attention values by up to 0.15. (b) `study.py:165-171`: a
   position is held in the entry contract through a front switch while that contract still has
   bars, where README 1.6 closes it at the last 15:00 before the roll; not disclosed; it changes two
   H2 development trades (2015-02-26: +3.85 against +5.59; 2015-05-22: −11.09 against −7.79).
5. **Unverifiable citation.** "Zhou (IMF WP 26/247)" (README line 15, Claude's report section (c),
   the literature note) could not be found by search. Kroner and Benamar, Foucault and Vega are
   real and I read both (section 3).
6. **Round 2 was a new direction after validation was read.** `review_r1.md` ("Round 2") allowed
   fades regardless of attention after both windows of round 1 were seen; PROCESS section 2 step 6
   makes that a follow-up with its own registration. Codex's pick is H2 with the sign turned and a
   later entry, so its development t of +2.18 was implied by H2's −1.80. Codex's declaration and
   results are in one commit (177b6fa), so "declared before scoring" rests on the hash in the
   script. No harm done: validation vetoed both picks and the holdout is untouched.
7. **Wording and bookkeeping.** "2022-2024" (`claude/REPORT.md:59,88`, `review_r1.md:16`,
   `trials.csv:60`) should read 2022-03..2023-12: the extract has no 2024. No `decision.json`
   (PROCESS 2a asks for one), and one `trials.csv` row stands for 48 scored cells.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

No. The test was wrongly instrumented and mis-timed, and it was under-powered by its own
admission. None of that rescues the idea.

**What the papers say (read, not taken from the Gemini note).** Kroner (FEDS 2025-022,
https://doi.org/10.17016/FEDS.2025.022, section 5.4, figures 10-11): a daily local projection on
consensus CPI surprises from 1996, pooled over 1- to 30-year yields, shows a stronger response over
the first two days at the 95th percentile of attention, which then "converges to that under low
attention" within 8 trading days; the bands shown are 68% and 90%, and the author stops at 8 days
because the errors grow too wide beyond. Weak signs of underreaction at low attention are reported
for payrolls and FOMC, not for CPI. His attention measure (equation 7) is the share of Bloomberg
Terminal news on the topic over the **five trading days before** the release; his volume evidence
uses 60-minute windows **around** the release. Benamar, Foucault and Vega (RFS 34(7), 2021,
https://econpapers.repec.org/RePEc:oup:rfinst:v:34:y:2021:i:7:p:3403-3455.; I read the 2019
working-paper text, equation 18 and tables 10-11) interact 30 daily leads and lags of the payroll
surprise with pre-release clicks and find no drift and no reversal.

**The proxy is not attention.** The robust finding in both papers is that attention enlarges the
reaction. ATT-1's volume ratio fails that check on the study's own data
(`ATT-1_work/d1_proxy_validity.py`): Spearman(A, |S|) is +0.12 in development (p 0.03) and −0.05 in
validation (p 0.50; −0.16 on CPI days); mean |S| in the high and low groups is 2.65 and 1.93 bp in
development, 2.36 and 2.69 in validation. On CPI mornings of 2022 the mean reaction was 8.5 bp
against 0.5 to 2.5 in 2010-2021, yet A was 1.16, below 2012's 1.45. A has no persistence from one
release to the next of the same type (−0.09 for CPI, −0.01 for payrolls), while Kroner's series is a
regime. So ATT-1 answered "do busy and quiet pre-release mornings separate reversal from
continuation?" The answer is no. That says little about Kroner.

**The hold did not match the lineage.** The README's own lineage line says "reversal on days 2-8";
H1 exits at T+5 and round 2 allowed exits T+3 to T+5 only. I scored the registered groups with the
paper's horizon, same code path (`d6_lineage_timing.py`; net, NW t):

| fade 15:00 T+2 → 15:00 T+8 | development | validation |
|---|---|---|
| H1 group (high attention, large) | −0.77 (−0.44), 42 | −1.04 (−0.38), 29 |
| all large reactions | +0.77 (1.33), 130 | −0.71 (−0.49), 94 |
| payroll days, large | +0.91 (1.20), 75 | −2.90 (−1.12), 41 |
| CPI days, large | +2.34 (3.07), 37 | +4.41 (1.95), 35 |

The registered rule fails at the paper's horizon too. The CPI row is discussed below.

**Power and effect size.** A T+1→T+5 hold after a large reaction has a standard deviation of 7.9 bp
in development and 12.2 in validation (14.5 in 2022-2023). With about five trades a year per
hypothesis, t = 1.5 in development needs a mean of 2.1 bp and 80% power needs 3.4 bp; the holdout's
eight or so trades need 3.5 bp for t = 1.0. Kroner's table 5 puts the 10-year response at 0.85 bp
per one-s.d. CPI surprise plus 0.67 bp per s.d. of attention (payrolls 3.06 plus 0.81). Even two
s.d. of attention adds about 1.5 bp, and that increment is all a fade can earn if every bit of it
comes back. A perfect attention measure would therefore have given a per-trade Sharpe near 0.1 to
0.15 and an expected development t below 1.

**The post hoc CPI pattern, stated plainly.** While checking the horizon I looked at the signed
path after large reactions by group and day (`d2`, `d3`), about 130 cell-by-window means in all.
Large CPI-day reactions were faded profitably to T+7/T+8 in both windows (table above; hit rates
62% and 63%; the T+1→T+8 fade is positive in 2011-2015, 2016-2018, 2019-2021 and 2022-2023). I do
not give it weight:
- *Search.* A randomization test that flips each event's sign and takes the best same-sign cell
  over 108 group-by-hold cells gives p = 0.052 (`d4_selection_adjusted.py`). The NW t of 3.07
  flatters it; the plain t is 1.81.
- *No mechanism.* It appears in 2011-2018, when CPI attention was low and Kroner predicts no
  reversal; the reversal (2 to 4 bp) is as large as the whole reaction, which no overreaction story
  gives; payroll days show the opposite sign in validation; large PPI-only reactions continued in
  both windows (−2.9 and −5.4 for the same fade). The 2022-2023 part is Kroner's own sample.
- *Fragile to definition.* Signed and sized by the whole release-day move instead of the
  five-minute reaction, it falls to +2.2 (plain t 1.35, hit 48%) and +2.4 (t 1.02, hit 56%) (`d5`).
- *Not confirmable.* About six such trades a year. The clean window 2024-01..2025-07 would hold
  eight or nine: a true 3 bp effect reaches t ≥ 1.0 about 43% of the time and a zero effect 16%.
  Eighty percent power needs about 80 trades, some 15 years forward.

**Other versions considered and rejected.** Option-implied volatility as the conditioner: it
measures uncertainty, which Kroner separates from attention, and it predicts the size of the jump,
not a direction. A regime proxy from trailing reaction sizes: the only faithful stand-in we can
build, but its high state is essentially 2022-2023, where the registered H1 fade lost 4.7 bp a
trade, and it would be chosen after seeing that. ZT or SOFR futures, where Kroner's effect is largest: ZF already
gives the same signs as ZN, and the power problem is unchanged. Consensus surprises: not held, and
the five-minute reaction already carries the sign.

## 4. Recommendation in detail (PASS reason)

1. **Close ATT-1 as rejected, use none, on two studies.** The validation number is identical in two
   independent implementations and no reading of the pre-registration brings H1 above t 0.5 in
   development. A third and fourth replication of a rule whose input is not attention cannot change
   the verdict; remove ATT-1 from `pending_studies.toml` and write `decision.json`.
2. **Do not run a follow-up study and do not spend the 08:30 holdout.** The family's tradable claim
   rests on one working paper's 68/90% bands, needs data we do not hold, is contradicted by a
   peer-reviewed paper for payrolls, and is too small against multi-day noise to be established or
   to matter (at best Sharpe 0.3 to 0.4 a year on five to ten trades). The 2024-01..2025-07 window
   stays unread for any multi-day post-release statistic. Windows already read for this family:
   development 2010-06..2018-12 and validation 2019-01..2023-12, by both studies in both rounds (48
   scored cells) and by this review's diagnostics.
3. **Record the CPI pattern as a lead, not a result.** If the owner wants to keep anything, the only
   defensible form is the forward paper log, which costs nothing and spends no holdout. Frozen rule:
   CPI release days; S and "large" exactly as in `claude/study.py`; position −sign(S) in ZN from
   15:00 T+2 to 15:00 T+8, same contract, two orders at USD 3k. No variants, no holdout run, no
   verdict before about 20 forward trades. I put the chance that it is real at about one in five.
   My recommendation does not depend on it.
4. **Corrections to make at close.** The website page should say what was actually tested (morning
   volume, which is not attention) and what Kroner measures. Fix `review_r1.md:14-15`, the
   "2022-2024" wording, the Zhou citation (mark unverified or remove), and the stress tick in the
   three Claude studies of item 1. State Codex's +0.28 as the H1 development number of record.

## 5. Confidence and what would change my mind

High confidence (about 95%) that the registered rules have no edge: two exact reproductions, the
same signs in ZF and ZB, and a wrong-signed result in the regime where the paper's effect should be
largest. High confidence (about 85%) that no version of the family is worth a study on data we hold
or can soon hold. Lower confidence in my dismissal of the CPI pattern: one in five that it is real,
which is why it goes to the forward log and not to the bin.

What would change my mind: (a) the desk obtaining a point-in-time topic-news series (Bloomberg or
Dow Jones counts by day) **and** a new high-attention regime, with a power calculation showing 80%
power for 2 bp, which today's event counts cannot give; (b) the forward log of the frozen CPI rule
reaching about 20 trades with a plain t of 2 or more; (c) a published out-of-sample confirmation of
Kroner's multi-day reversal after 2023. None of these exists today.
