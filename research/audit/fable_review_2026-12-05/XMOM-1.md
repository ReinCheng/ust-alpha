# XMOM-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct and no version of the twelve-month equity-to-bond idea is worth another
study. Claude's study re-runs to the last digit; my own rebuild from the bars agrees with it on all
141 months to 0.00005 bp and with Codex on every month Codex measured; I found no look-ahead; costs
are 1% of the gross and decide nothing; kill 1 fires for all three rules (H1 development +0.77 bp a
month, NW t 0.68, gate 1.5). The test was not unfair to the paper. The paper never promised this
result: by its own Table 1, one country's bond leg under the agreement rule earns less than simply
holding the bond (implied Sharpe 0.15 against 0.21; 0.05 for the equity-only rule) and no more than
the bond's own trend (0.16). Its 45% gain comes from the equity legs and from twenty countries, and
a Treasury desk can trade neither. In our data the equity sign hardly moves (positive at 122 of 141
decisions; the 19 negative months are five clusters), the one long cluster (2022) went the wrong
way, the equity filter cost 2.4 bp a month against the bond's own trend (t −1.5), and the slopes on
the 3-, 6- and 12-month equity return are zero. Nothing here can be confirmed either: in the unspent
2023-2026 window the trailing-year equity return was negative at no more than the first three of 44
month ends, so a holdout run would measure a constant short position, not the signal. The fast part
of the equity-to-rates idea (stock falls followed by easing) already lives in EQS-1. One by-product
of the checks does deserve its own card, and it is not a reopening of XMOM-1: in the first session
after a month end ZF moves against the equity return of the month just ended (development t 4.1,
found after the fact, absent since 2021). Section 4.3 gives the facts and a sketch.

Grok's L2 study was running while I worked (code but no REPORT or results at 15:00 New York time on
2026-12-06), so nothing from it enters this review. Review written on 2026-12-06.

## 1. What was tested and the result (short)

Pre-registered 2026-12-03 as L2 from Pitkäjärvi, Suominen and Vaittinen, "Cross-asset signals and
time series momentum" (JFE 2020). At the last Treasury session of each month, from the 14:55 New York
marks: **H1** long ZF if ZF's 12-month return is positive and ES's negative, short in the mirror
case, flat otherwise; **H1b** long ZF if ES's 12-month return is negative, short if positive;
**H1c** long if negative, else flat. Fill at the 15:00 mark, hold one month, USD 3k DV01, cost
`desk-v1` (a reversal two orders, a roll two). Kill 1: development mean ≤ 0 or NW t < 1.5. Ten
secondaries (look-backs 1 to 24 months, ZN, 12-1, weekly, volatility-scaled, 3-month equity only).
Development decisions 2011-06..2018-12, validation 2019-01..2023-02, holdout 2023-03-20..2026-11-20
(REB-1's unused window; never run).

| desk net, bp of yield a month (NW t) | Claude, 91 / 50 months | Codex, months it could measure |
|---|---|---|
| H1 development | +0.769 (0.68) | +0.930 (0.53), 47 |
| H1 validation | +3.470 (1.25) | −0.669 (−1.06), 14, of which 13 flat |
| H1b development / validation | −0.525 (−0.27) / −0.842 (−0.18) | −1.251 (−0.65) / +0.271 (0.05) |
| H1c development / validation | +0.789 (1.32) / −1.321 (−0.54) | +0.280 (1.22) / −1.302 (−0.42) |
| H1 minus own trend (TSMOM) | −1.280 (−0.89) / −4.293 (−1.24) | −2.309 (−1.20) / −6.664 (−1.15) |
| best secondary, development t | 0.64 (volatility-scaled) | 1.30 (1-month look-back, 80 months) |

Verdict on record: all three rules rejected at kill 1 by both studies, stage *in review*, Grok and
Antigravity owed, holdout unspent.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did (scripts and outputs in `XMOM-1_work/`):

- **Re-run.** A copy of `research/signals/XMOM-1/claude/study.py` against the frozen extract gives a
  `results.json` equal to the stored one in every field except the run time, including the
  causality check (141 cut-offs, 214,596 position values unchanged, positive control 13 of 15).
- **Independent rebuild** (`verify.py`: its own marks, roll schedule, piecewise within-contract
  returns, ES chain, month-end decisions). All 141 decision sessions, both 12-month returns, every
  H1, H1b, H1c and TSMOM position and every forward return agree with Claude's monthly table; the
  largest difference is 0.00005 bp (rounding in the json). Gross means reproduce: H1 +0.776 / +3.477,
  H1b −0.510 / −0.825, H1c +0.790 / −1.315.
- **Codex against the rebuild.** On the 124 months where Codex measured a return from the same
  sessions the forward returns agree to 0.0000005 bp; every position Codex formed (61 for H1 and
  TSMOM, 121 for H1b and H1c) equals mine. My H1 on Codex's 47 and 14 months is +0.938 and −0.663,
  its gross figures exactly. The two studies differ only in which months they keep.
- **Costs and kill rule.** `claude/study.py:406-410` charges one order per contract traded, two for
  a roll of an open position, each at the 3k desk cost, as registered. Cost is 0.007 bp a month
  against a gross of 0.776. Mean > 0 but t < 1.5 for H1 and H1c, mean < 0 for H1b: kill 1 applies.
- **Order.** The pre-registration commit (d5ab8d5, 21:46:07) precedes Codex's run folder (21:46:34)
  and both intake files name it as source; results were committed at 00:36 the next day.

Errors and weaknesses (none changes the verdict):

1. **The power note uses the wrong comparator.** `README.md:82-83`, repeated in
   `research/signals/QUEUE.md:97` and `review_r1.md:59`: the detectable Sharpe (0.55) is called
   "near twice the paper's pooled bond Sharpe in the long regime (0.29)". The 0.29 is the Sharpe of
   *holding the bond* in the 27% of index-months when the rule is long. It contains the bond premium
   and says nothing about the rule. From the same table the rule's implied Sharpe is about 0.15
   (section 3), so the gap is nearer four times than two. Effect: none on the verdict; the null is
   even less informative about the paper than the registration said.
2. **The extract cannot deliver the registered ES return.** `README.md:32-37` chains every root at a
   common 15:00 mark; the extract holds one ES contract a session, so both studies drop the move
   between the old contract's last close and the new one's first open (`claude/study.py:235-236`;
   52 links, median 63 hours, s.d. 1.0% each, four in every 12-month return). Claude's bridged
   diagnostic flips 7 of 141 equity signs and moves H1c development from t 1.32 to 1.61, across the
   gate. H1c then fails validation (−1.19) under either link, and H1 stays at t 0.68 to 0.90.
   The verdict holds, but for H1c it rests on kill 2 as much as on kill 1.
3. **Codex is not a second full study.** `codex/study.py:466-476` voids any month with a missing
   mark in its look-back or hold: 44 of 91 development and 36 of 50 validation H1 months, among
   them 16 and 14 active ones and every short of 2021-2022. `review_r1.md:52-53` says Codex reruns
   under C1; no rerun exists (the fast track of 2026-12-04 dropped round 2). The record is one full
   study plus my rebuild, not two studies; `trials.jsonl` lists Codex's 14-month validation
   figure with status "ok" and no caveat.
4. **Month-end clock against the project's own advice.** `research/lit/xmom1_psv_2020.md:153`
   advised a mid-month decision day to keep EOM-1's flow out; `README.md:33` chose the month-end
   15:00 mark. I moved entry and exit three sessions later with the same signals: H1 +0.78 → +0.56
   in development and +3.48 → +3.54 in validation, H1b −0.51 → −1.09, H1c +0.79 → +0.40
   (`diag2_output.txt`). The clock does not decide the verdict. It does hide something else
   (section 4.3).
5. **Roll contract known two hours late.** The front for session S+1 is the volume leader of all of
   session S (`src/ustalpha/data/reference.py:205-216`) while both studies roll at 15:00 on S
   (`claude/study.py:146-166`). It affects which contract is held, never the sign. Immaterial.
6. **Convention C3 was never reported** (`review_r1.md:46`). I checked the flag: at 24 of 51 ZF
   rolls (all before mid-2017) the switch is the first session of the delivery month, so the
   month-end signal mark and the roll link use the old contract on its first notice day; no
   position is carried in it past that 15:00 mark. Immaterial for a monthly sign.
7. **Ledger.** `trials.jsonl` holds the three base rules only; the 20 secondary cells of the two
   studies are in neither the structured ledger nor `research/trials.csv` (one summary row),
   against `PROCESS.md` section 5. There is no `decision.json`, which section 2a asks for once
   Claude and Codex have both rejected. `QUEUE.md:62` still titles the card "(ZN, weekly)".

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

All figures in this section are mine, on development and validation only, and are descriptions,
not new candidates (`diag_output.txt`, `diag2_output.txt`).

**What the paper's own table implies.** `research/lit/xmom1_psv_2020.md` transcribes Table 1 Panel
B from the full text (index-months, mean bond return and Sharpe in each of the four sign regimes,
20 countries pooled, 1980-2016). I did not re-read the paper; the arithmetic below is mine.

| rule on one country's bond leg | mean, % a month | implied annual Sharpe |
|---|---:|---:|
| H1, agreement rule | 0.097 | 0.15 |
| H1b, equity only | 0.048 | 0.05 |
| H1c, long after a negative equity year | 0.120 | 0.18 |
| own trend (TSMOM) | 0.146 | 0.16 |
| buy and hold | 0.193 | 0.21 |

- The table's Sharpe figures imply a bond volatility near 11% a year, twice a five-year bond's own.
  I therefore read them as annual figures on unhedged US-dollar returns (the note says the paper's
  portfolios are in dollars, and a secondary summary says index returns were converted). If they
  were monthly figures on local returns, every Sharpe above is 3.5 times larger. The order does not
  change under either reading, and the order is the point.
- On the bond side the agreement rule does not beat own trend and both trail buy and hold. The
  rule sits out the two regimes where bonds did best (both signs positive, +0.20% a month; both
  negative, +0.36%) and shorts where bonds lost only 0.07%. The paper's headline (Sharpe 0.89
  against 0.61) is the equity legs, the scaling of active weights and the spread over 20 countries.
  The note also records that the US gain is "modest" and that the paper prints no US bond figure.
- Development matches this order: Sharpe 0.22 for H1, 0.38 for own trend, 0.39 for buy and hold,
  −0.10 for H1b. Development ends inside the paper's sample (to 2016). The study did not kill a
  live published effect; it measured the small one the paper contains. H1's development mean is
  +0.77 bp a month with a standard error of 1.1, so it neither confirms nor excludes an effect of
  1 to 2 bp.

**The signal hardly varies in our sample.** The 12-month ES return is negative at 6 of 91
development decisions and 13 of 50 validation ones: 2015-08/09, 2015-12..2016-02, 2018-12..2019-01,
2020-03 and 2022-04..2023-02. That is five episodes, one of them long.

| long ZF next month, bp | after a negative equity year | after a positive one | difference (Welch t) |
|---|---:|---:|---:|
| development | +11.98 (6 months) | +1.39 (85) | +10.59 (1.17) |
| validation | −5.06 (13) | −0.66 (37) | −4.40 (−0.35) |
| both | +0.32 (19) | +0.77 (122) | −0.45 (−0.05) |

H1b is therefore a short position on 87% of months and H1 is the short side of own trend plus five
long months. H1's validation profit (+174 bp in all) is 74% three months, January to March 2022,
when the bond's own trend was short and equities had not yet turned.

**The mechanism has two regimes, and 2022 was the other one.** The sign the paper finds is the
recession pattern: stocks fall, the central bank eases, bonds rally. The same sign is in older
work: Ilmanen (JF 1995, abstract read today, https://ideas.repec.org/a/bla/jfinan/v50y1995i2p481-506.html)
finds expected bond returns high when relative wealth is low, and Brooks, "A Half Century of Macro
Momentum" (AQR 2017, https://www.aqr.com/Insights/Research/White-Papers/A-Half-Century-of-Macro-Momentum;
summary exhibit as quoted in search results, the paper itself not read) uses the one-year equity
return as "risk sentiment" with a negative sign for government bonds. Both use it as one input
among several across many markets; neither claims a stand-alone single-market rule. In 2022 stocks
fell because rates rose, and a long after the negative equity year lost. A rule that needs to know
which kind of equity fall it is facing is EQS-1 with its inflation gate, at a faster horizon and in
the instrument the mechanism points to.

**The usual excuses, checked.**

| excuse | check | result |
|---|---|---|
| A sign is too coarse | slope of next-month ZF return on the trailing ES return, per 10%, both windows | 12 months −0.6 bp (t −0.4); 6 months 0.0 (t 0.0); 3 months −1.5 (t −0.6) |
| Wrong look-back | registered secondaries (Claude, full coverage) | t between −1.85 and +0.07 for 1, 3, 6, 9, 24 months and 12-1 |
| Wrong instrument or frequency | ZN, weekly decisions | +0.23 (t 0.22); +0.21 (t 0.24) |
| Fixed size hides it | volatility-scaled | +0.70 (t 0.64) |
| Month-end clock spoils it | entry three sessions later | no change (error 4) |
| Costs | gross | 0.776; cost 0.007 |
| Pooling the windows would pass | 141 months, gross | H1 +1.73 (t 1.32); H1b −0.62 (t −0.29); H1c +0.04 (t 0.05); own trend +4.09 (t 2.13); H1 minus own trend −2.36 (t −1.51) |

One slope is not zero: on the 1-month ES return it is −7.7 bp per 10% (t −1.7; development −9.8,
t −2.1). It is not momentum of any horizon. All of it sits in the first session after the month
end and it vanishes when entry is moved three sessions (−1.5, t −0.3). That is section 4.3.

**Versions not tested, and why none is worth a study.**

- *The paper's real result (bond and equity legs, 20 countries).* The desk trades neither equities
  nor foreign bond futures, and we hold no such data.
- *A regime gate (stock-bond correlation, inflation).* Chosen after seeing 2022, with five episodes
  to fit it on. It is EQS-1's gate applied to a slower and weaker signal.
- *A long US history from public data (the Fed's fitted curve from 1961 plus an equity series we do
  not hold).* It could say whether the US bond leg ever paid. It could not make the rule
  confirmable: at the implied Sharpe of 0.15 to 0.3 a single market needs 25 to 100 years for t
  1.5. The EQS-1 review already asks for the historical study that has power, on the fast signal.
- *The 12-month own trend on ZF* (the benchmark; pooled t 2.1). TSM-1's review closed it:
  development equals buy and hold, validation is 2022, one market on one factor. I agree.
- *ZT or the STIR strip.* EQS-1.
- *Continuous or z-scored 12-month signal.* The slope above is zero.

## 4. Recommendation in detail (PASS reason)

### 4.1 Why PASS

1. **The registered question is answered as far as this data can answer it.** Three code paths
   agree on the months. H1's development t is 0.68 (0.90 with the other ES link); no convention
   moves it near 1.5. H1b loses in both windows. H1c has 6 development months.
2. **The literature does not promise more.** The source implies a bond-leg Sharpe of 0.15 to 0.3,
   below buy and hold, with no gain from the equity filter over own trend on the bond side.
3. **The equity filter subtracts value here.** H1 trails own trend in both windows and by 2.4 bp a
   month pooled (t −1.5). The paper's headline is reversed on the only leg the desk can trade.
4. **It cannot be confirmed.** From public index levels (my own knowledge, not project data, and no
   Treasury price read): the S&P 500 stood above its level of a year earlier at every month end
   from June 2023 for as far as I know (mid-2026); after the futures' financing drag perhaps the
   first three holdout decisions (March to May 2023) had a negative trailing year. On 41 or more of
   44 months H1b is a constant short, H1c is flat, and H1 is the short half of own trend. The
   registration foresaw this (`xmom1_psv_2020.md`, "Pitfalls"). A forward test waits for the next
   equity bear market and then has one episode.
5. **It would not move the book.** A Sharpe 0.2 directional sleeve with single months of 40 to 75
   bp either way is a duration view, not a signal.

### 4.2 Housekeeping I suggest to the orchestrator (I edited nothing)

- Close XMOM-1: FINAL, `decision.json` (rejected at kill 1, use none), registry. Take Grok's study
  in if it finishes (it cannot change H1; if its ES link passes H1c in development, validation
  rejects it); drop the Antigravity study from `pending_studies.toml`. Do not run the holdout.
- Add a dated amendment correcting the power comparator (error 1) and recording that the ES return
  as registered is not measurable in this extract (error 2).
- Log the secondary cells in `trials.jsonl` and mark Codex's validation figure as 14 months, 13
  flat (errors 3 and 7).
- Release the 2023-03-20..2026-11-20 window: it remains unread for any equity-conditioned Treasury
  statistic. Section 4.3 is the one use I would make of it.

### 4.3 By-product, not XMOM-1: the first session after a month end

**What I saw** (`diag3` to `diag7` in the work folder; found after the fact, on development and
validation only, about 25 statistics along one search path; two separate code paths give the same
numbers). Rule as described: at the month-end 15:00 mark, ZF position −sign(ES return of the
calendar month just ended, 14:55 marks), closed at the next session's 15:00 mark.

| ZF, gross bp a trade | development (91 months) | validation (50 months) |
|---|---:|---:|
| mean (NW t) | +1.72 (4.09) | +1.27 (1.16) |
| hit rate; s.d. of a trade | 63%; 4.4 bp | 56%; 8.5 bp |
| without the best trade | +1.61 | +0.76 |

- Every calendar year from 2011 to 2022 is positive. ZN gives the same (+1.82, t 4.5; +1.12, t 1.1 on
  102 and 50 months).
- As a slope: −1.6 bp per one standard deviation of the month's ES return (t −3.7 pooled; −2.5
  development; −2.9 validation). The bond's own month adds nothing beside it (t 0.9).
- Placebo (trailing 21-session ES return): on every other session of the month the slope is +0.16
  bp per 10% (t 0.6, 2,976 days) against −3.4 (t −3.0) at the month end; pooled, none of the
  five sessions before it or the five after it reaches |t| 1.5.
- It is over in one session: the cumulative slope is −3.9, −4.8, −4.7 bp per 10% after one, two
  and three sessions and does not grow; by five sessions noise has taken the t to −1.3.
- **Against it:** the mean is −0.08 bp over the 26 months from January 2021, and January and
  February 2023 lost 23 bp together. Development t 4.1 survives a 25-fold correction; validation
  alone does not.

**Why it may be real.** Harvey, Mazzoleni and Melone (NBER WP 33554, abstract re-read today,
https://www.nber.org/papers/w33554) say funds that rebalance at month end buy bonds after equity
gains and that the pressure reverts within two weeks. REB-1's review looked at the five sessions
*before* the month end (no conditional effect, t −0.4) and EOM-1 at the unconditional first days
of the next month (no reversal). The conditional session after was never examined. **Why it may
not be:** it was found by search; it stopped when Bloomberg moved its index snap from 15:00 to
16:00 (14 January 2021, `research/lit/eom_refinements_2026-12-01.md`), or when the stock-bond
correlation turned, or it has decayed. The data read so far cannot say which.

**Sketch for a new card** (family calendar and flows, with REB-1 and EOM-1; own ID and
registration, as `PROCESS.md` step 6 requires for a direction proposed after results were seen):

- *Hypothesis.* Month-end rebalancing buys bonds after an equity gain and sells after a loss, at
  the index mark; Treasury futures give the move back in the next session.
- *Rule.* Last Treasury session of the month; x = ES return from the previous month-end 14:55 mark
  to this one; ZF position −sign(x), USD 3k DV01, entered at the index mark (15:00 to 2020-12,
  16:00 from 2021-01, the date fixed by the documented snap move as in EOM-2) and closed at the
  same clock in the next session. Two orders a month: about 0.1 bp against 1.3 to 1.7 gross.
- *Windows.* Spent, seen in this review: 2010-07..2023-02 at the 15:00 clock. Never computed by
  anyone: 2021-01..2023-02 at the 16:00 clock (26 months), usable as a validation veto (mean > 0).
  Clean: 2023-03-20..2026-11-20, 44 month ends. ES bars from 2023-03-18 were never read and no
  equity-conditioned Treasury statistic exists there; EOM-1's holdout read ZN prices around month
  ends from 2022-07, including the unconditional first days. Then forward from 2026-12.
- *Power.* S.d. 6.2 bp a trade. On 44 months the smallest mean detectable at t 1.5 is 1.4 bp;
  expected t is 1.7 at the pooled estimate (1.56) and 0.8 at half of it, which is my allowance for
  selection. The holdout can reject it or leave it on watch; `validated` is about a coin flip even
  if the effect is real.
- *Guards.* Freeze the simplest form (sign, one session, ZF), not the best cell. Count my 25 looks
  as trials. Workers replicate blind from the registration, not from this file. No development
  number counts as evidence. Report the stock-bond correlation sign and a split of the first
  session at 10:00 (the ISM release) as descriptions, to tell a flow reversal from a data-day
  effect, never as filters.
- *Fit.* It enters at the mark where EOM-1 exits, so after an up month it nets against EOM-1's
  sale; about 12 trades a year, about USD 4,700 a month at the pooled mean if it holds.

## 5. Confidence and what would change my mind

- **PASS for XMOM-1: high (about 95%).** The numbers are reproduced three ways, the source's own
  table explains the null, and the confirmatory window has no variation in the signal.
- What would change it: (a) a desk mandate for foreign bond futures or equities, which would make
  the paper's actual result (the diversified book) testable; (b) a long US history showing a
  bond-leg Sharpe above 0.5 together with a regime gate fixed before 2022 was seen. I expect
  neither. A Grok or Antigravity study cannot change it: the rule is deterministic and the only
  cell near a gate (H1c under a different ES link) fails validation under every link.
- **By-product in 4.3: moderate (about even odds that something real is there, less that it still
  pays at a 15:00 or 16:00 mark after 2021).** It is a lead, not a result. If the owner prefers not
  to spend the last clean equity-conditioned window on a rule found by search, a forward-only
  ledger from December 2026 costs nothing and reaches t 1.5 in about three years at the pooled
  mean.
- Limits of this review: I did not re-read the paper's PDF (figures come from the project's
  full-text note); the reading of Table 1 as dollar returns is my inference from its implied
  volatility; the statement about 2023-2026 equity levels is public knowledge, not a computation.
