# SEAS-2: Fable review (2026-12-05)

RECOMMENDATION: PASS

SEAS-2 asked whether Treasury futures drift at fixed clock hours, and whether the overnight move
reverses in the US day. Both rules were rejected correctly, and for a reason that no re-design
fixes: the hour-of-day means are not stable (the 23-hour ZN profile of 2010-2018 correlates 0.09
with that of 2019-2022; the selected book's gross falls from +0.260 to +0.045 bp a day), so the
rejection does not depend on the cost model, the bucket width or the contract. I tested the two
objections that could have saved it. A Tokyo clock sharpens the development result (the two
evening hours selected on the New York clock are largely one Tokyo hour, 11:00-12:00, t 3.8-4.5)
but that hour is zero in validation. The one published time-of-day result for Treasury futures
that the pre-registration missed (day minus night, 1996-2013) is absent after its sample. SEAS-2c
(long UB 18:00-00:00) was mined, failed its one holdout run with a gross return of zero, and spent
the family holdout. The only thread with life, the reversal of late-session selling after the reopen,
is not a time-of-day effect: it is a conditional price-pressure reversal, the one-hour window and
the 18:00 opening print were the wrong form for it, and its right form is already registered as
ONI-1 with an unspent holdout. Nothing under the SEAS-2 name is worth a study; two items are
handed to ONI-1 (section 4).

## 1. What was tested and the result (short)

All numbers are yield bp per session at the desk cost (`desk-v1`, USD 3k DV01 per order) unless
marked gross; development 2010-06..2018-12, validation 2019-2022.

- **H1** (ZN, every hour whose development |t| >= 2, held in the development sign; selected 18:00,
  21:00, 22:00, 11:00 long and 02:00 short): development -0.012 (t -0.23), validation -0.227
  (t -3.30); gross +0.260 (t 5.0) and +0.045 (t 0.65). Kill 1 and kill 2 fire.
- **H2** (ZN, fade the previous 15:00 -> 08:19 move from 08:20 to 15:00): development +0.020
  (t 0.22; +0.016 with same-contract marks), validation -0.178 (t -1.33). Kill 1 and 2 fire.
- Four round-1 studies and an audit agree. 42-book family: Holm p 1.00 everywhere. Exploratory
  searches (about 7,400 logged rules across the studies): every development leader loses in
  validation or at one tick.
- **Round 2** (Amendment 1, reopen hour only, at most 10 declared variants each): three studies
  picked the same rule, long ZN 18:00-19:00 after the previous session fell from 15:00 to 17:00:
  development +0.016 (t 1.41-1.50), validation +0.078 (t 3.8, seen). Gate (development t >= 2.5)
  fails. Rejected; recorded as a lead for a forward test.
- **SEAS-2c** (Amendment 2; long UB 18:00 -> 00:00 every session; mined from the trial ledger after
  validation; relabelled a separate exploratory follow-up by the results audit, M2): holdout
  2023-01-01..2026-11-20, 964 sessions, net -0.050 (t -1.08), gross -0.003, stress -0.151.
  Rejected. The run spent the SEAS-2 family holdout.

## 2. Verification (errors found, with file:line; effect on verdict)

What I ran (scripts and outputs in `SEAS-2_work/`; development and validation only, the extract
has no bar from 2023-01-01 on; the holdout was not touched and not re-run):

- `claude/study.py` re-run unchanged on the extract: 2,536 result fields, zero differences from the
  committed `results.json`. `claude/round2.py` re-run: 303 fields, only the date stamp differs.
- My own grid (`fable_check.py`, not the study code) reproduces to the printed digit: the five
  selected hours and their t (2.36, 3.42, 2.50, -2.13, 2.50), H1 gross and net in both windows,
  the profile correlation (0.092), the unconditional reopen hour (-0.009 / +0.039), the round-2
  pick (+0.0157, t 1.41; +0.0780, t 3.82), and Amendment 2's UB table (+0.088, t 3.50; +0.119,
  t 1.70).
- Code read for causality and costs. H1 signs are fitted on development only; fills are bar opens
  (else the last close before, inside the session); the round-2 condition ends at 17:00, an hour
  before entry; `desk-v1` is charged as two orders at USD 3k a round trip
  (`claude/study.py:274`), the stress is one dated tick plus USD 2.50 (`claude/study.py:150-153`).
  No look-ahead in any deciding number. The kill rules were applied as written in every case.
- The holdout script's verdict logic and arithmetic match `holdout_seas2c.json`.
- My exploratory cuts (about 60 statistics in `fable_check*.json`, all on development and
  validation) are not registered tests; they are not in `research/trials.csv`, which I may not
  edit.

Defects found. None changes a verdict.

| # | Where | What | Effect |
|---|---|---|---|
| 1 | `holdout_seas2c.py:62` with `claude/study.py:137-142` | Amendment 2 (`README.md:144`) fixes the entry as the 18:00 open "else the first trade before 18:05". The code has no fallback: a session without an 18:00 bar is not traded. 7 of 964 holdout sessions are booked as zero (`n_traded` 957). | None: seven trades cannot move a mean of -0.050 (gross -0.003) above zero. |
| 2 | `README.md:133` | The table says "days 1,237 / 981" but its means and t are over all 1,926 / 991 eligible sessions with untraded sessions at zero. Per traded day the development gross is +0.184 (t 4.83), not +0.118. | Labelling only. |
| 3 | `claude/study.py:191` | H1 drops every session in which any selected hour has no price: all 320 development sessions before the 18:00 open (October 2011). Scored 1,606 of 1,926. Known from the audit. | None (other studies score 1,926 and agree). |
| 4 | `claude/study.py:205-209` | H2 takes the previous 15:00 price from the previous session's contract: 31 development and 14 validation trades cross a roll. Known; recomputed in `research/peer_review/recompute/`. | None (+0.016 / -0.182). |
| 5 | `claude/study.py:76-81`, `README.md` section 1.1 | The session screen uses the whole session's bar count, known only after the close, and counts every ZN maturity (22 early closes pass; 514 screened-in sessions have fewer than 1,200 bars in the traded contract, per Antigravity). A flaw of the pre-registration, not of the code. | None for a rejection; a live rule would need a scheduled-session calendar. |
| 6 | `claude/study.py:35`, `holdout_seas2c.py:63` | Fixed durations (UB 18.5) convert price to yield bp, while the desk cost is already in yield bp. At 2023-2026 yield levels the UB duration is probably lower, which scales the gross return slightly. | None: the holdout gross is -0.003. |
| 7 | commits `1585f78`, `d77cbe7`, `0acfddb` | The holdout script was edited between its commit (07:51) and the run (13:41). I read the diff: it only filters the instrument table to the root before the tick lookup. That the first launch "was stopped before any result" cannot be checked from git. | None visible. |
| 8 | `FINAL.md:10`, `FINAL.md:53` | "The holdout (2023-2026) was not used" and "Holdout untouched" still stand beside `FINAL.md:55-80` (spent). | Record only. |
| 9 | `research/CONCLUSIONS.md:72-73`, `website/signals/seas-2.md:147` against `README.md:158`, `configs/holdouts.toml:89-90`, `website/signals/seas-2.md:137` | The forward test of the lead starts "from December 2026" in two places and "from 2027" in three. | Record only (and see section 4: I recommend not running it). |
| 10 | `research/signals/SEAS-2/` | No `HOLDOUT.md` receipt for the SEAS-2c run (`PROCESS.md` step 7); no `decision.json`. | Record only. |

Already recorded by the results audit and confirmed here: M2 (the family holdout was spent on a rule
whose deflated Sharpe the amendment itself put at about zero) and M7 (the order of registration and
first results cannot be audited from git).

One caution about my own work: a first version of my halt-gap check mixed contracts on roll days
and produced a spurious negative gap; the corrected check (same contract on both sides) is the one
in `fable_check4.json`, and I draw no conclusion from the gap.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

**Not killed by cost or convention.** Every registered rule fails before costs out of sample: H1
gross +0.260 -> +0.045, H2 gross +0.07 -> -0.12, SEAS-2c gross +0.118 / +0.166 -> -0.003. Hour
width (15 to 360 minutes), offsets, six contracts, baskets, curves and flies were all searched.

**Power was adequate.** The standard error of one ZN hour over the 991 validation sessions is about
0.036 bp, so validation alone detects 0.07 bp an hour at t 2, about 1.3 times the ZN round trip at
the desk cost (0.054 bp). The development gross of the H1 book is 3.8 validation standard errors
(about 1.9 if selection inflated it twofold). The SEAS-2c holdout (standard error 0.047) rejects a
gross drift of the development size at 2.6 standard errors and of the validation size at 3.6.

**Wrong clock? Tested here; it does not rescue the idea.** Asian flows follow Tokyo time, and Japan
has no daylight saving, so a New York hour mixes two Tokyo hours. On a Tokyo clock
(`fable_check.json`, block E) the development effect is cleaner than the study saw: 11:00-12:00
Tokyo earns +0.064 bp in ZN (t 3.80) and +0.055 in UB (t 4.45), in summer and in winter alike; the
study's two selected evening hours (21:00 New York in winter, 22:00 in summer) are largely this
one hour. In validation the same hour is -0.011 (t -0.40) in ZN and -0.019 (t -0.79) in UB. The
effect existed in 2010-2018 and ended; the New York clock is not why it failed. No other Tokyo hour
clears the cost in both windows.

**Literature the study missed; checked; no case.** Hendershott, Livdan and Rösch, "Asset pricing: A
tale of night and day", *Journal of Financial Economics* 138 (2020) 635-662, Table 12 (table and
its text read in the published PDF): front 5- and 10-year Treasury futures, 1996-2013, earn +0.010% and +0.009% a day during
stock-market hours (t 3.59 and 2.25) and zero or less at night; the 10-year day-minus-night spread
has t 1.65. On our extract (09:30 -> 16:00 against 18:00 -> 09:30): ZN day +0.118 bp (t 1.51) in
development and -0.091 (t -0.74) in validation; day minus night +0.104 (t 0.89) and -0.087
(t -0.46); ZF the same shape. In the nine years after the paper's sample (2014-2022) the ZN spread
averages about +0.01 bp a day. Not worth a registration. The equity anchor of the pre-registration
has itself faded: Boyarchenko, Larsen and Whelan, "The Overnight Drift", *Review of Financial
Studies* 36(9), 2023, 3502-3547 (record verified), and the same authors' Liberty Street Economics
post of July 2026 (read as a search summary only) reporting a flat European-open hour in 2021-2025.

**The unconditional evening long (SEAS-2c) was one episode.** UB 18:00 -> 00:00 gross per traded
day, by year: 2011 -0.08, 2012 -0.02, 2013 +0.03, 2014 +0.17, 2015 +0.37, 2016 +0.40, 2017 +0.01,
2018 +0.14, 2019 +0.15, 2020 +0.62, 2021 -0.05, 2022 -0.04; then the holdout (net) 2023 +0.015,
2024 -0.025, 2025 -0.098, 2026 -0.100. It ran from 2014 to 2020 and had already stopped in the
last two validation years before the holdout was spent on it. No state variable for it was named
before the results, and one episode in sixteen years cannot test one named afterwards.

**Other hours.** Besides the reopen (below), the only ZN hour with the same sign and |t| above 1.5
in each window is 12:00-13:00, where a long loses 0.040 bp (t -1.71) and 0.118 (t -3.95). That is
the pre-auction concession; a short there earns less than the desk round trip in development, and
the pattern belongs to AUC-1 (rejected) and AUC-2.

**The reopen-hour lead, taken apart** (`fable_check.json` block B, `round2.json`):

- Unconditional long 18:00-19:00: the validation gain is gone with a five-minute-later entry
  (variant V04: -0.003) and is concentrated in the summer months in both windows. The spent
  holdout speaks to it indirectly: UB 18:00-00:00 earned -0.003 gross and UB 18:30-00:30 +0.053,
  and the 00:00-00:30 half hour was about zero in both earlier windows; if it stayed there, the first half
  hour after the reopen earned about -0.06 bp a day in 2023-2026, against +0.074 (t 2.33) in
  validation.
- After a falling close: the first minute (18:00 open print to 18:01) earns -0.011 bp a trade in
  development (t -0.94) and +0.088 in validation (t 2.70), which is 40% of the validation gross.
  Trade bars cannot show that the opening print was a price one could buy. Without that minute
  (18:01 -> 19:00) the gross per trade is stable, +0.103 (t 4.19) and +0.130 (t 2.75), but it nets
  +0.020 (t 2.07) and +0.036 (t 1.71) bp a session at the desk cost, about USD 60-110 a day at
  USD 3k DV01, and loses at one tick.
- So the pattern is real-looking, small, and mis-framed. It is a partial reversal of the
  late-session move, and one hour cuts it short. The same signal (minus the sign of the previous
  15:00 -> 17:00 move), held over ONI-1's registered window (18:30 -> 03:00), with no parameter
  chosen by me (`fable_check2.json`): gross +0.200 bp a trade in development (t 4.21) and +0.158 in
  validation (t 2.00); desk net +0.129 a session (t 3.07) and +0.094 (t 1.31); one tick: -0.025 and
  -0.061; ten of twelve years positive. On ONI-1's own extract, calendar and fill rules
  (`fable_check3.json`): +0.096 (t 2.40) and +0.067 (t 0.98). The overnight return regressed on the
  late move has a slope of -0.14 (t -3.1) in development and -0.21 (t -3.0) in validation.
- It overlaps ONI-1 without duplicating it (`fable_check3.json`; ONI-1's H1 reproduces there,
  +0.033, t 2.18 and +0.035, t 1.78). In a joint regression both the flow imbalance and the late
  move predict the overnight return (development t -2.6 and -2.0; validation -1.5 and -2.5). ONI-1's
  H1 earns its money where the late price move has the same sign as the flow: +0.298 bp gross a
  trade (t 3.36, 246 trades) in development and +0.360 (t 2.71, 115) in validation, against +0.048
  (106 trades) and -0.045 (42) where they disagree.
- Support outside our data: Baltussen, Da, Lammers and Martens, "Hedging demand and market intraday
  momentum", *Journal of Financial Economics* 142(1), 2021, 377-403 (abstract verified): the
  end-of-day price pressure "reverts over the next days". SEAS-1 tested the momentum leg; nobody
  tested the reversal leg until ONI-1.

Everything in the last three bullets is exploratory arithmetic on windows that were already seen,
done after the results: a lead for ONI-1, not evidence for SEAS-2.

## 4. Recommendation in detail (PASS)

**Close SEAS-2 and SEAS-2c for good.** No study under the family `intraday.hour_of_day_drift` is
worth running:

1. There is no stable unconditional clock effect to test. The registered form, the Tokyo-clock
   form, the day-night form and the evening long all fail out of sample before costs.
2. There is no clean window. Development and validation carry about 7,400 logged rules; the family
   holdout is spent; a forward window from 2027 gives a standard error of about 0.07 bp per hour per
   year of data, so a drift twice the desk round trip needs about two years for t 2.
3. The economics are poor even in sample: the hours chosen on development earn about 0.05 bp a
   trade gross, the desk round trip; overnight fills will cost more than the desk model.

**Do not run the forward test of the reopen hour** (`CONCLUSIONS.md` section 4 item 1; `FINAL.md`
"What we learned" 2; the page's conclusion). Its validation strength leans on the opening print,
its development Sharpe (0.6) gives an expected t of about 0.6 after a year, and the mechanism is
tested in ONI-1 with a larger edge per trade (development +0.164 bp net a trade against +0.04),
without the opening print, and on a holdout that exists today.

**Hand to ONI-1** (for its reviewer and the orchestrator to decide; ONI-1's H1 alone still decides
ONI-1's verdict):

- Before ONI-1's single holdout run, declare in a dated, pushed amendment two riders to be read in
  that same run, labelled exploratory and written by this review with development and validation
  both seen: (i) H1 only on sessions where the 15:00 -> 17:00 ZN move has the sign of the flow
  imbalance; (ii) the price-sign fade (minus the sign of the 15:00 -> 17:00 move, every session,
  18:30 -> 03:00) as a second price benchmark beside ONI-1's benchmark (b). Holm across H1 and the
  riders. If they are not declared before the run, they can only be judged forward. Under the
  conservative reading of the audit's M2 correction (any rule that descends from SEAS-2 is
  forward-only) rider (ii) should be reported as a benchmark and never promoted on that run.
- Power, so nobody over-reads the outcome: about 850 rider-(ii) trades in 960 holdout sessions, a
  standard error near 0.075 bp a trade; at the seen effect (0.13-0.20 gross) the expected t is
  1.7-2.7 gross and 0.4-1.3 after a 0.1 bp round trip. Rider (i): about 110 trades, standard error
  near 0.13; at the seen effect (0.30-0.36 gross) t 2.2-2.7 gross, and less in truth, because the
  split was found on data already seen. These are sign checks.
- Overnight cost is the deciding unknown for the whole mechanism (ONI-1's H1 and rider (ii) both
  lose at one tick in development). The project holds one-second top-of-book data for 2025-08..2026-11:
  measure the quoted spread and size at 18:30 and 03:00 from it, quotes only and no returns, record
  the read as prior exposure in `configs/holdouts.toml`, and use it as the overnight cost floor.

**Records to correct** (no verdict changes): defects 1, 2 and 8-10 of section 2; remove the
forward-test lead from `CONCLUSIONS.md`, the page and `causal_map.toml`, pointing to ONI-1 instead.

## 5. Confidence and what would change my mind

- That no unconditional time-of-day rule in Treasury futures deserves a study: high (about 90%).
  The failure is before costs, replicated by four studies, an audit, a referee recomputation and my
  own grid, and the two best objections (clock, missed literature) were tested and fail.
- That SEAS-2c is dead: high. I could not re-run the holdout, but the code is short, the fallback
  defect is immaterial, and the result agrees with 2021-2022.
- That the late-move reversal is real: moderate (about 50-60%) before costs, low after realistic
  overnight costs. It is a matter for ONI-1.

What would change my mind:

- A flow or positioning variable for Asian-hours demand, named from the literature before any look
  at our data, that switched state several times in 2010-2026. That would be a conditional-demand
  study with its own family, not a reopening of SEAS-2.
- Executable quotes showing that the 18:00 opening print can be bought at size after a falling
  close and that the first-minute gain of 2019-2022 continued after 2022. That would open an
  execution study of the reopen, forward only.
- If ONI-1's holdout shows the reversal holding at a measured overnight cost, the hour-by-hour
  shape of the reversal becomes a legitimate question inside ONI-1; it still would not reopen
  fixed-clock drift.
