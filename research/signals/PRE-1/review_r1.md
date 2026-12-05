# PRE-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Codex (`codex/`) and Claude (`claude/`), each
blind to the other, from `research/briefs/signal_pre1_study.md`. The study level is L2 by
registration; Grok and Antigravity are pending in `research/signals/pending_studies.toml`.

## The two studies agree to the fourth decimal

| | Codex | Claude |
|---|---|---|
| H1 development, events / trades | 263 / 223 | 263 / 223 |
| H1 development, gross / net bp/event (NW t of net) | +0.0945 / +0.0237 (0.47) | +0.0945 / +0.0237 (0.47) |
| H1 validation, events / trades | 136 / 128 | 136 / 128 |
| H1 validation, gross / net bp/event (NW t of net) | +0.0622 / −0.0175 (−0.15) | +0.0622 / −0.0175 (−0.15) |
| Development 2010-06..2014-03 net (NW t) [events] | +0.0636 (0.63) [103] | +0.064 (0.63) [103] |
| Development 2014-04..2018-12 net (NW t) [events] | −0.0019 (−0.04) [160] | −0.002 (−0.04) [160] |
| Stress `tick-v1`, development / validation | −0.126 / −0.184 | −0.126 / −0.184 |
| Benchmark (b) non-release days, development net (NW t) [days] | −0.070 (−7.09) [1,865] | −0.070 (−7.1) [1,868] |
| H1 − (b), development (Welch t) | +0.0935 (1.76) | +0.094 (1.76) |
| Best secondary (Holm p) | S1 10:30 exit +0.0885 (0.81) | S1 10:30 exit +0.089 (0.81) |
| Deflated Sharpe, H1 development | 0.19 (7 rules) | 0.07 (8 trials) |
| Kill criteria 1, 2 | reject, reject | reject, reject |

Neither `results.json` carries a per-event list, so the match is on aggregates: event and trade
counts, means, t statistics, by-year and by-release tables, concentration (best 2011-08-01 +3.41,
worst 2013-09-03 −6.15 in both) and the leave-one-year-out ranges (−0.47..0.97) are the same. The
scripts share no code (three generic long lines of about 370).

Where they differ (none touches H1 or a kill criterion):

- **S4 (ISM only).** Claude takes the H1 rows on ISM days with H1's σ̃ chain (171 events, −0.005 bp,
  t −0.06); Codex builds σ̃ from ISM dates only, with its own 24-event burn-in (162 events, −0.033,
  t −0.49). The registration does not say which; both fail.
- **Benchmark (b) day count.** 1,868 / 886 (Claude) against 1,865 / 885 (Codex) development and
  validation control days, from the treatment of days without a timely entry bar; the means agree.
- **ES front for S2.** Claude follows the brief (volume over 09:25-10:35, after the decision; it
  differs from a pre-09:58 choice on 1 of 3,228 days); Codex ranks only minutes completed by 09:58
  (stricter, identical contract on every covered development date). S2 is the same in both.
- **Deflated Sharpe count.** Claude counts H1, B and S1-S6; Codex the seven trading rules. Neither is
  near 0.95.

## The calendar fix (759bff4) does not affect either study

Both studies ran on the calendar before 759bff4, which only relabels the Conference Board rows of
2012-12-25 and 2018-12-25 from `rule` to `holiday_moved`. Both studies list those two dates as having
no ZN session (with 2014-10-03, a vendor gap, and 2018-12-05, the national day of mourning): none was
traded, none enters the σ̃ chain (it uses only events with a defined drift), and benchmark (b)
excludes any day with a calendar row of any status before and after the fix. The true Conference
Board release days of those two months are in no calendar, so they count as non-release days in
(b): two of about 1,866 days, immaterial.

## Critique

Both studies implement sections 1-7 as written: front contract by `is_front` at 09:30, 1-second
marks with the registered look-backs, entry 09:58:00-09:59:00, exit by 10:04:59, σ̃ from the previous
24 defined drifts, exit cost four times entry. Both replay checks scramble every price from 09:58 on
and leave every z and position unchanged; no look-ahead found. Codex reproduced H1, both halves,
the control and S1 with a separate DuckDB and statsmodels reconstruction.

- The rule calendar comes from published rules, not from timestamped release records; both say so.
  A misdated release adds noise, not bias.
- Neither study tests the surprise link the paper rests on (no consensus surprises in the extract);
  this is a limit of the question, not of the studies.
- Claude's interpretation of the entry window (a bar starting exactly at 09:59:00 counts) and Codex's
  are the same; the longest entry delay is 30 seconds.

## Kill criteria (both studies)

1. **Development** (mean net ≤ 0, or NW t < 1.5, or the 2014-04..2018-12 half nets ≤ 0 → reject): net
   +0.024 bp but t 0.47, and the post-publication half nets −0.002. **Reject** in both, on two counts.
2. **Validation** (mean net ≤ 0 → reject): −0.018 bp. **Reject** in both.
3. **Benchmark**: moot (H1 does beat (b) in development, +0.094 bp, Welch t 1.76).
4. **Holdout**: not run; the 2023-2026 window stays unspent.

## What it teaches

- **A gross continuation exists and fades.** On release days the 09:30-09:58 move continues into
  10:05 (gross +0.13 bp an event through 2014-03, +0.07 after, +0.06 in 2019-2022; correlation of the
  drift with the later move about 0.15 against about 0.01 on other days). That is the decay the
  pre-registration expected after the paper.
- **The cost decides.** The event-time exit (four times the desk cost, `PROCESS.md` section 3) takes
  about three quarters of the development gross. The slower exit (S1, 10:30 at normal cost) nets
  +0.089 bp, t 1.10, Holm p 0.81: still under the gate.
- The early part of the half hour carries the information (S3, 09:45-09:58: no signal); ES drift is
  no substitute (S2 ≈ 0).

## Privacy at intake

Nothing removed. Neither file has a per-event cost or net column; the gross and net means are the
pre-registered aggregate statistics at USD 3k DV01 per order, as in every earlier study. No REPORT
states a per-order cost.

## Decision

Verdict **rejected** (kill criteria 1 and 2, both studies), use none. No round 2 (fast track: both
reject in development). Stage stays *in review* until Grok and Antigravity report; a pass in either
reopens it. The holdout stays unspent. FINAL, registry and page follow after the Grok and Antigravity
studies.
