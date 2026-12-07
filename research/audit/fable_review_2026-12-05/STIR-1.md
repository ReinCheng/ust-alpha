# STIR-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The rejection is correct, and it is stronger than the files say. Three independent studies (Claude,
Codex, Grok) and my own recomputation agree trade by trade: selling funding insurance through the
SR1-ZQ spread earned about +0.25 bp a month before costs in both windows, and the two calendar
shorts earned less than their cost in development and lost in validation. The one error that
touches the numbers makes them worse: the studies charged a quarter-bp tick on contracts that the
exchange trades in half-bp ticks until the last days before their month, so the registered cost is
0.83-1.12 bp for H1 and H2, not 0.62. The idea was tested on the right instrument and over a fair
range of timings. What limits it is the object itself: the contracts settle on a monthly average,
which divides a one-day funding jump by thirty, while the cost is charged in ticks of that average.
The whole premium is a few tenths of a basis point a month (a 2021 paper already measured +0.2 bp
on 2018-2020, and we find the same), its upper confidence bound is worth about USD 120 a day at
USD 3k DV01 before costs, and the position loses 10 bp in a month like September 2019. The only
version with any statistical support that the studies did not run (a value rule from the forecast
regression) nets about +0.2 bp a trade at an unverified cost, seven times a year. The
scarce-reserve version cannot be tested on data we hold. Close STIR-1.

## 1. What was tested and the result (short)

S(m) = 100 x (SR1 - ZQ settlement price) of contract month m, in bp: the month's average EFFR minus
average SOFR, as priced. Three fixed rules, each with its own kill rules (development mean net <= 0
or NW t < 1; validation mean net <= 0; development net at the stress <= 0):

- **H1** long S(m) at the last settlement of month m-1, held to the final value (sell funding
  insurance).
- **H2** short S(m+1) from five business days before the end of month m to the second business day
  of m+1, when the month-end fixing carries into m+1.
- **H3** short S(m) from five business days before 15 March, April, June, September and December to
  the day after.

| | development: n, gross, net at 0.62 (NW t) | validation: n, gross, net |
|---|---|---|
| H1 | 54, +0.255, -0.365 (-1.64) | 24, +0.218, -0.402 |
| H2 | 18, +0.319, -0.301 (-0.93) | 7, -0.321, -0.941 |
| H3 | 22, +0.420, -0.200 (-0.31) | 10, +0.075, -0.545 |

All three fail kill rules 1, 2 and 3. Seventeen secondary cells: Holm p 1.00 everywhere. Round 2
(Claude: one exchange spread order at 0.37 bp, RRP gate, quarter-end months, entry and exit days;
Codex: months ahead with the RRP gate) produced no rule that passes; the RRP-gated variants have no
validation trade. Grok's round 1 (not yet taken in) reaches the same numbers. Antigravity has not
run. The holdout (contract months 2024-12..2026-10) is unread.

## 2. Verification (errors found, with file:line; effect on verdict)

What I checked:

- Re-ran `claude/study.py` and `claude/round2.py` from a scratch copy: `results.json`, `trades.csv`
  and `round2.json` are byte-identical. Re-ran Grok's `study.py`: `results.json` byte-identical.
- Recomputed H1, H2 and H3 with my own code (`STIR-1_work/check1.py`): all 135 trades of Claude's
  ledger match (largest difference 0.00005 bp); same windows, means and t-values. Grok matches on
  135 trades and Codex on 134 (it drops the July 2020 entry in round 1), with one 0.1 bp difference
  explained in item 5.
- Causality: entries use one settlement known on the entry day; the exits are later settlements or
  the month's fixings; the RRP gate uses the previous day. No look-ahead found in any of the three.
- The verdicts follow the registered kill rules.
- I read no row of the holdout window and did not open the main data store.

Errors, in order of weight:

1. **The cost is under-charged for H1 and H2 (all three studies).** The registration charges "one
   tick of that contract on the entry date" (`research/signals/STIR-1/README.md:57-58`). Amendment 1
   replaced that with the tick of the instrument definition, "0.0025 for every SR1 month"
   (`README.md:180-181`); the extract's `tick` column is that field, one static value per contract
   (`scripts/study_extract_stir1.py:47,77`; `research/briefs/signal_stir1_study.md:39`), and every
   study charges it (`claude/study.py:67-70,88-89`; `codex/study.py:574`; Grok `study.py:135-137,260`).
   The exchange rule (CME rule 46102.C in the SR1 launch filing; the Fed funds contract has an
   equivalent rule since 2016) is a half-bp tick, falling to a quarter bp only from the trading day after
   the last Sunday before the contract month (or from its first trading day when the month starts
   on a Saturday, Sunday or Monday). The extract confirms it: second-month settlements are off the
   half-bp grid on 0.2-0.3% of days before that switch and on 37-50% after it, for both contracts
   (`STIR-1_work/check2c.out.txt`). With the tick of the entry date, 46% of H1 development entries
   and every H2 entry pay half-bp ticks:

   | | cost | development net (NW t), stress | validation net |
   |---|---|---|---|
   | H1 | 0.85 / 0.83 | -0.596 (-2.70), -0.962 | -0.611 |
   | H2 | 1.12 | -0.801 (-2.49), -1.301 | -1.441 |
   | H3 (front month) | 0.62, unchanged | -0.200 (-0.31), -0.450 | -0.545 |

   Contracts two and three months ahead always pay 1.12, so Codex's round-2 pick (three months
   ahead, RRP gate) falls from +0.538 to about +0.04 and now fails the stress gate as well.
   **Verdict unchanged (worse).** This is the same error the ZQ-1 review found; the `tick` column
   needs a new meaning before any other STIR study uses it.
2. **The 0.37 bp "one spread order" cost of Claude's round 2 is not established, and its evidence
   came from outside the extract.** `review_r1.md:43-47` allowed that cost only if "the extract's
   instrument definitions establish its tick history"; the pre-registration asked for CME notices
   (`README.md:60-61`). The extract holds no spread instrument (`STIR-1_work/check0.out.txt`; Codex
   and Grok both say so and kept the two-leg cost). Claude's evidence
   (`claude/round2_declared.json:4`, `claude/REPORT.md:4-9`, `claude/round2.py:32,38-40`) is the
   main store's definition field plus the share of spread settlements on quarter-bp values "in every
   year 2018-2026". Three problems: (a) the definition field is static, and for the outrights the
   same field says a quarter bp for contracts that traded in half bp for most of their life, so it
   cannot show the tick on an entry date; (b) 2-7% of settlements on quarter-bp values is what two
   legs on a half-bp grid would give, so it does not show that deferred spreads trade in quarter bp;
   (c) the check read SR1-ZQ spread settlements of 2025 and 2026, which lie inside the holdout
   window (their grid position only, no return). (c) is not recorded in `configs/holdouts.toml:106-109`.
   **No effect on the verdict**: all ten variants fail at 0.37 and fail by more at any higher cost.
   The public lines that quote 0.37 bp (`research/trials.csv:58`, `research/signals/QUEUE.md:127`)
   should say "unverified", and the orchestrator should confirm what was read and record it as
   prior exposure.
3. **A holdout record is wrong.** `configs/holdouts.toml:107` and `README.md:101` say a ZQ-1 holdout
   run read outright ZQ settlements of 2023-2026. No ZQ-1 holdout was run (the ZQ-1 folder has no
   HOLDOUT file; the ZQ-1 review found the same). No effect on the verdict.
4. **The RRP gate is not a scarce-reserve state.** RRP balances were below USD 100 billion on every
   day of 2018 and 2019, on 97% of days in 2020 and on 30% in 2021 (`STIR-1_work/check5c.out.txt`).
   The gate (`README.md:127-128`; Claude V03, V05, V07-V10; Codex's pick) therefore keeps April 2020
   to March 2021, when reserves were at a record high, and means little more than "before April
   2021". `claude/REPORT.md:27-32` reads the gated cells as a scarce-reserve test; they are not one.
   No effect on the verdict (the cells fail).
5. **The difference in the H1 mean that Codex calls unresolved** (`codex/REPORT.md:47-49`) is one
   trade, the April 2019 final (0.1 bp on the trade, 0.002 bp on the mean). On Good Friday
   2019-04-19 EFFR was published (1 bp higher) and SOFR was not. Claude and I
   average each rate over its own publication dates (`claude/study.py:111-120`); Codex and Grok
   carry the Thursday EFFR, following the literal "business days are SOFR publication dates"
   (`README.md:52-54`). The exchange settles on the published EFFR, so Claude's value is the
   contract's; the extract has no exchange final for that month to confirm it. No effect.
6. **Literature statements.** `README.md:13` repeats Gemini's "no published backtest of SR1-ZQ
   futures returns". Skov and Skovmand (2021), Table IV, report the mean excess return of
   one-month SOFR and Fed funds futures side by side on May 2018 to December 2020; their
   difference is H1 (section 3). `README.md:15-16` quotes Anbil, Anderson and Senyuz correctly in
   size (+15.1 and +6.2 bp, their Table 1), but these are the daily changes of SOFR minus IOER on
   those days, on a sample that ends on 13 September 2019, before the spike.
7. **Smaller points** (no effect): Amendment 2 was written after its trade was seen (stated in the
   README; the verdict is the same with the row kept). The store has no ZQ settlement rows on
   2020-02-27 and 2020-06-30 (one H1 entry moved by convention C1). `in_study.toml:297-303` and
   `pending_studies.toml:61-66` still list Grok as pending. Grok's worktree history contains the
   round-1 folders of Claude and Codex (removed from the working tree only); a scan of its three run
   logs shows no read of them, and the intake check should confirm that.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**Instrument and timing: yes.** The same-month one-to-one SR1-ZQ spread is the cleanest instrument
for the mechanism: the two legs share the month, the averaging rule and the contract value, so the
policy path cancels and only the SOFR-EFFR gap is left. The family covered contracts one to three
months ahead, entries 3, 5 and 10 days before the date and exits one and three days after.

**Not killed by a cost convention.** H1 crosses the market once and settles in cash, so a full tick
per leg is harsh. The cheapest cost I can defend is one exchange spread order crossed at half a
quarter-bp tick plus fees, 0.245 bp (it assumes the spread trades in quarter bp, which is not
established). At that cost H1 earns +0.01 bp a trade in development and -0.03 in validation. The
gross itself is not different from zero: +0.255 bp, standard deviation 2.68, t 0.7 in development;
+0.218, t 1.1 in validation (`STIR-1_work/check3.out.txt`).

**What the literature says.** Sources read on 2026-12-06 unless marked.

- Skov and Skovmand, "Dynamic term structure models for SOFR futures" (arXiv 2103.11180, March
  2021 version read; Table IV and its text). Mean excess return, month-end entries, May 2018 to
  December 2020, contracts 1, 2 and 3 months ahead: SOFR futures 2.5, 7.4, 12.6 bp; Fed funds
  futures 2.3, 6.7, 11.8 bp. The difference, +0.2, +0.7 and +0.8 bp, is the H1 premium. The authors
  call it a slightly higher premium in SOFR contracts, perhaps from the SOFR spikes, with a
  statistical uncertainty much too great for any inference. Our gross on the same span is +0.24 bp
  at one month, and +0.61 and +0.83 bp at two and three months in development
  (`STIR-1_work/check6.out.txt`). The study rediscovered a published number; a premium of this size
  could not pass a cost of 0.6-1.1 bp, and the power note could have said so.
- Anbil, Anderson and Senyuz (FEDS 2021-028, Table 1 read): SOFR minus IOER rises 15.1 bp on
  month-ends (t 4.71) and 6.2 bp on mid-month settlement days (t 9.79), April 2018 to 13 September
  2019, the scarcest-reserve stretch in our sample. Divide by the averaging: a month-end jump adds
  0.5 bp to a 30-day average for each day that inherits it (1.5 bp with three inherited days); a
  mid-month jump adds 0.2 bp (0.6 bp on a Friday). So even if the futures had priced none of the
  average calendar effect, H3 would gross 0.2-0.6 bp and H2 0.5-1.5 bp in the best regime, against
  costs of 0.62 and 1.12 bp. H3 could pay only through a tail event, and its whole development
  profit is the single September 2019 short (+14.4 bp; the mean without it is -0.89).
- Bostrom, Bowman, Rose and Xia (FEDS Notes, 2025-06-06; page fetch): quarter-end effects grew
  again from 2023 and may intensify as reserves fall. It says nothing on futures pricing.
- Klingler and Syrstad (JFE 141(2), 2021) and Copeland, Duffie and Yang (QJE 140(1), 2025):
  existence and reference checked at listing level only; I rely on neither for a number.
- I found no study of SR1-ZQ returns after costs. The 2025-2026 statements in the Gemini note
  remain unverified, and I use none of them.

**What the studies did not run: the forecast regression.** The registered question was whether the
spread is an unbiased forecast, but only the mean was tested. Diagnostics on development and
validation (counted: two regressions, one autocorrelation, three rule variants declared before
scoring; none is a candidate; `STIR-1_work/check3.py`, `check4.py`):

- S_final on S_entry: slope 0.84 in development (t against one -1.3; 0.75 and -2.8 without
  September 2019) and 0.70 in validation (-3.9). The priced spread is too dispersed: about a
  quarter of its distance from roughly +2 bp is not realized.
- A value rule from it (long when the entry spread is below the mean of the six latest realized
  finals, short when above): gross +0.36 bp in development (t 1.0) and +0.34 in validation (t 2.1).
  With a one-bp band: 37 and 13 trades, gross +0.59 (t 1.3) and +0.56 (t 2.9). Net at the
  unverified 0.37 bp: +0.22 (t 0.5) and +0.19 (t 1.0). Net at the registered cost: -0.26 and -0.25.
  A carry rule (next month against the expiring month): +0.37 and +0.09 gross.
- These gross figures are upper bounds. Before the switch both legs settle on a half-bp grid, so
  the entry spread carries rounding noise of 0.04 bp squared, and a rule that buys a low settlement
  profits from it mechanically: rounding alone explains about -0.16 of the -0.43 carry slope in
  validation.

So the forecast bias is probably real and is worth about +0.2 bp a trade, seven trades a year, in
the most favourable accounting: about USD 4,000 a year at USD 3k DV01 per leg. It is not a study.

**The scarce-reserve version was not tested, and cannot be.** The mechanism says the premium and
the calendar pressure matter when reserves are scarce. Our sample has one such episode in
development (2018 to early 2020; the 19 H1 trades of 2018-2019 gross +0.33 bp with a standard
deviation of 4.1, +0.90 without September 2019), none in validation, and one in the holdout window
(2025). Two
episodes with fat tails cannot separate a premium from fair insurance pricing. The holdout episode
is also not blind: the funding history of 2025-2026 is public and is described in the project's own
notes, and the choices that would decide the result (the scarcity measure, its threshold, which
side to take) cannot be made without that knowledge. The pre-registration says this itself.

**Other versions.** The SR3 against a Fed funds strip (Gemini rule 2) is the same object averaged
over three months with more legs and a free threshold. Year-end tandems and debt-limit trades have
a handful of events. A reaction to the 08:00 SOFR print is a thirtieth of the print's surprise,
below one tick. None earns a study.

## 4. Recommendation in detail (PASS reason)

1. **The registered rules are dead.** Kill rules 1, 2 and 3 fire for H1, H2 and H3 in three
   implementations and in mine; the corrected cost makes every number worse.
2. **The premium is small, and that was knowable.** +0.25 bp a month gross (the paper: +0.2). At
   USD 3k DV01 per leg that is about USD 36 a day; the one-sided 95% upper bound of the development
   gross (+0.86 bp) is about USD 120 a day, before any cost. The target is USD 3,000 a day.
3. **The limit is structural, not a matter of design.** Monthly averaging shrinks the funding
   signal thirtyfold; the tick of the contract does not shrink with it. In calm years the monthly
   surprise averages 0.8-1.0 bp in absolute size (2020-2024), about the size of the cost.
4. **Size does not rescue it.** Twenty times the size would be needed for a tenth of the target.
   The second-month SR1 contract traded a few thousand lots a day until 2021, the desk has no cost
   table for these contracts, and a September 2019 costs 10 bp on the whole position: about USD
   30,000 at USD 3k DV01 against an expected gross of about USD 9,000 a year.
5. **Portfolio fit is poor.** Long the spread loses when repo rates spike, which is when a Treasury
   desk's own financing is under stress. The other side (short the spread) is a hedge with a small
   negative expected return. The spread is useful as a funding-stress gauge, not as a sleeve.
6. **No clean test remains.** Development and validation are used; the holdout window is unread but
   not blind for the only version worth asking about; a forward test would need several years of
   scarce reserves and would deliver about a dozen fat-tailed observations a year.

What I recommend instead of a study:

- Close STIR-1: take in Grok's study, write FINAL and `decision.json` (rejected, use none). A fourth
  run of the same arithmetic by Antigravity cannot change the verdict; whether the L2 roster must
  be completed for form is the owner's call.
- Leave the holdout unread. Do not run it for information, and plan no use for it.
- Restate the costs with the tick of the entry date in FINAL, the page and `trials.csv`; mark the
  0.37 bp spread-order line as unverified; fix the `tick` column and the brief text for later STIR
  studies.
- Correct the holdout records (item 2c and item 3 of section 2), the "no published backtest" line
  (cite Skov and Skovmand, Table IV) and the reading of the RRP gate.
- Log this review's six diagnostics as exploratory if the trial ledger is to stay complete.

## 5. Confidence and what would change my mind

- **That H1, H2 and H3 as registered are correctly rejected: about 97%.** Reproduced four ways; every
  error found leaves the verdict where it is or makes it worse.
- **That no version is worth a study on data we hold: about 90%.** The residual is a scarce-reserve
  premium large enough to matter. I think a small one exists; the data cannot show it and the size
  argument holds even if it does.

What would change my mind:

- Executable quotes of the exchange's SR1-ZQ spread showing an all-in cost near 0.1 bp at many
  times the decision size, together with a desk cost table for SR1 and ZQ. Without both, a premium
  of a few tenths of a basis point cannot be harvested.
- Several more years of scarce reserves in which the forecast bias keeps its sign and the value
  rule earns well above 0.5 bp a trade net at a verified cost.
- A change in what the desk wants: as a hedge of its own financing risk, the short side of this
  spread is a reasonable instrument. That is a risk decision, not an alpha study.

Sources: CME filing for the SOFR futures launch, rule 46102.C (CFTC submission 18-069,
https://www.cftc.gov/filings/ptc/ptc041918cmedcm002.pdf; read in text); the CME notice on the Fed
funds tick (https://www.cmegroup.com/tools-information/lookups/advisories/ser/SER-7594.html; search
summary only, the page did not load, the rule is confirmed on the settlement grid); Skov and
Skovmand (https://arxiv.org/abs/2103.11180); Anbil, Anderson and Senyuz
(https://www.federalreserve.gov/econres/feds/are-repo-markets-fragile-evidence-from-september-2019.htm);
Bostrom, Bowman, Rose and Xia
(https://www.federalreserve.gov/econres/notes/feds-notes/what-happens-on-quarter-ends-in-the-repo-market-20250606.html);
Klingler and Syrstad (https://econpapers.repec.org/RePEc:eee:jfinec:v:141:y:2021:i:2:p:783-801);
Copeland, Duffie and Yang (https://www.nber.org/papers/w29090). I could not confirm the tick of
the exchange's SR1-ZQ spread from any source.

Work files (derived values only): `STIR-1_work/check0.py` to `check6.py` with their outputs,
`own_trades.csv`, `own_trades_ticks.csv`, `claude_rerun/` and `grok_rerun/` (the re-runs).
