# PFD-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_pfd1_study.md`. Study level **L1** (under-powered
by design); Grok and Antigravity are listed in `research/signals/pending_studies.toml`.

## The two studies agree meeting by meeting

| | Codex | Claude |
|---|---|---|
| Scheduled meetings / traded / flat / excluded, development | 69 / 61 / 0 / 8 (burn-in) | 69 / 61 / 0 / 8 |
| Same, validation | 31 / 30 / 0 / 1 (2022-12-14, exit after the extract) | 31 / 30 / 0 / 1 |
| H1 development: gross / cost / **net** bp a meeting (NW t) | −1.80 / 0.046 / **−1.84 (−0.95)** | −1.80 / 0.046 / **−1.84 (−0.95)** |
| H1 development 95% interval; sd; hit rate | [−5.67, +1.98]; 15.7; 46% | —; 15.7; 46% |
| Post-liftoff development (25 trades) | **−1.95 (−0.84)** | **−1.95 (−0.84)** |
| Zero lower bound, development (36) | −1.77 (−0.59) | −1.77 (−0.59) |
| Hawkish (w > 0) / dovish, development | −8.63 (t −2.61, 27) / +3.54 (t 2.14, 34) | the same |
| Target changes, development (9 hikes) | −7.57 (−1.50); 8 of 9 lose | −7.57 (−1.50) |
| Non-FOMC placebo (e), development net per anchor | +0.17 (t 0.34), 1,902 anchors | +0.17 (t 0.34), 1,902 |
| **H1 − (e)**, development (t) | **−2.01 (−0.96)** | **−2.01 (≈ −1.00)** |
| H1 validation: gross / **net** (NW t) | +1.27 / **+1.21 (0.34)** | +1.27 / **+1.21 (0.34)** |
| Stress `tick-v1`, development / validation | −1.99 / +1.03 | −1.99 / +1.03 |
| Benchmarks, development: (b) long ZN; (c) ZN own move; (d) 21-session ZT trend | +6.00 (t 2.33); −2.85; −3.36 (60) | +6.00 (t 2.33); −2.85; −3.28 (61) |
| BKL slope k = 20, development all / target changes; validation all | −0.28 (−0.62) / −1.90; +0.40 (0.71) | −0.28 (−0.62) / −1.90 (−1.90); +0.40 (0.71) |
| Deflated Sharpe, H1 development | 0.0004 (13 candidates) | 0.001 (12) |
| Best S-test (Holm p) | S6 statement window +1.43 (t 0.89; 1.00) | S6 +1.43 (t 0.89; 1.00) |
| Kill criteria 1, 2, 3 / 4 | reject × 3 / pass | reject × 3 / pass |

Matching the two `events.csv`: the same 100 meetings with the same outcome, signal s, scale σ̃,
weight w, roll count, ZN hold move, cost and net, all to 5×10⁻⁵ bp. Claude also checked signs and
fixed durations against the GSW curve (ZN hold vs 7-year zero: correlation 0.993, slope 0.97; s vs
2-year zero: 0.986, 0.95). The scripts share no code.

Where they differ (none touches a gate):

- **H1 − placebo t.** Claude adds the two standard errors as if independent (t ≈ −1.00); Codex
  puts both on the shared ZN entry-session grid with lag-20 influence scores (t −0.96). Kill 3 uses
  only the sign.
- **Benchmark (d).** Codex skips 2011-06-22 (fewer than 21 earlier ZT returns delay its burn-in):
  60 meetings, −3.36; Claude 61, −3.28.
- **Diagnostics.** Latency 30 minutes: Claude uses a 14:00-14:28 fallback when the 14:29 ZT bar is
  missing (61 meetings, −1.86), Codex requires the exact bar and keeps its own scale (52, −1.02).
  Month-end windows removed: −2.21 (Claude's grid) vs −2.24 (EOM-1's calendar). Same sign, same
  reading.
- **Spacing.** Codex finds the closest H1 exit three marked sessions before the next meeting's
  T−2, not the six the pre-registration stated from the roll table. Holds still never touch FOMC-1's
  window; the registration's count was off.

## Critique

Both studies follow definitions 1-13: C1 marks with the 14:00-14:58 fallback (ZT twice, 2017-05-26
and 2018-11-30), the ZN grid as the clock, single-contract returns with the new front's mark as the
second contract on a switch session, s = ΔY_ZT(a, e], σ̃ from the 16 earlier meetings (at least 8),
w = clip(s/σ̃, ±1), desk cost |w| c_ZN (2 + 2 rolls), the exclusion order. Both corrupt every ZT and
ZN price after each entry cutoff (100 meetings) and exit cutoff (91) and find signals, sizes and P&L
unchanged; both check that σ̃ uses only earlier meetings. No look-ahead.

1. **Development points the wrong way, not just weakly.** BKL predict yields keep moving in the
   direction of the surprise, mostly after hawkish surprises at target changes. In 2011-2018 the
   hawkish branch lost −8.63 bp a trade (t −2.61), the nine hikes −7.57 (8 of 9 lose), and the
   20-session slope at target changes is −1.90 against BKL's +0.65. The only "continuation" is after
   dovish moves (+3.54, slope +1.92), which is the decade's rally: being long ZN over the same holds
   earned +6.00 bp (t 2.33). The registered expectation (0 to +1 bp, t below 1) was too kind.
2. **Power.** The development sd is 15.7 bp (assumed 19.5), so t 1.5 needed about +2.9 bp. The
   interval [−5.7, +2.0] excludes the top of the mapped literature range and cannot exclude its
   bottom (about +0.4 bp a trade); a development rejection is, as registered, weak evidence against
   BKL in general and strong evidence that no tradable drift of their published size existed here.
3. **Validation +1.21 rests on two meetings.** 2022-03-16 (liftoff, +58.6) and 2020-01-29 (+52.4:
   its hold exits at 15:00 on 2020-03-03, the day of the emergency cut). Without the first −0.77,
   without the second −0.55, without both −2.66. 2019 lost −7.7 a meeting and 2021 −4.1. Validation
   can only veto, and it does not, but it adds no support. The validation slopes point BKL's way
   (all +0.40, target changes +0.65), every t below 1.4, with 2022 at |w| = 1 throughout because σ̃
   lagged the regime.
4. **Unscheduled statements inside holds** (flagged, not excluded, as registered): 2019-09-18
   (contains 2019-10-04: +1.64), 2020-01-29 (2020-03-03: +52.4), 2020-07-29 (2020-08-27: −5.98).
   Without the three validation is −0.43. `fomc_dates.csv` dates the 2019-10-04 action 2019-10-11;
   the calendar is left for the orchestrator to check (see the SPK-1 review).
5. **The signal measures guidance more than the target.** ZN moved 1.42 bp per bp of the ZT signal
   over the meeting in development (front end pinned by guidance) and 0.79 in validation; the
   two-day close-to-close ZT move also carries day-after data. Both effects bias toward a null and
   were registered; they cannot turn a −1.84 into the paper's sign.
6. **Data notes.** No missing or carried-back marks; 96 unmarked sessions (holidays, early closes)
   are spanned by the next return; 2014-10-03 is excluded by `quality.csv`. The MDP 2 era (to
   2015-11-19) can put spread-leg prints in 1-minute bars; not corrected, small against 20-session
   moves.

## Secondary family (development only; Holm over 6)

| test | net bp a meeting over 61 (t) | trades only | Holm p |
|---|---|---|---|
| S1 hawkish only | −3.82 (−2.37) | −8.63 (27) | 1.00 |
| S2 target changes only | −1.12 (−1.40); Codex −7.57 per trade (−1.50, 9) | −7.57 (9) | 1.00 |
| S3 long hold, capped at the next T−2 | −1.40 (−0.63) | | 1.00 |
| S4 ZF | −2.10 (−1.12) | | 1.00 |
| S5 ZT | −1.24 (−1.26) | | 1.00 |
| S6 statement-window surprise (S−5 to S+30 on T*) | +1.43 (0.89) | 57 trades | 1.00 |

Nothing for a separate pre-registration from this family: S6 is the only positive line, t 0.89. The
dovish split (+3.54, t 2.14) is a descriptive cut that coincides with benchmark (b), not a lead.
Both studies name one follow-up worth considering only if the BKL mechanism itself is wanted: a
fed-funds or SR3 surprise measure (not the two-day ZT move), enough target changes for the
hawkish split, and fresh meetings; the 2023-2026 window is a partly exposed holdout and the forward
window from 2026-12 is the clean test. Low priority.

## Kill criteria (both studies, `desk-v1`, USD 3k DV01 per unit)

1. **Development** (mean net ≤ 0 or NW t < 1.5 → reject): −1.84 bp, t −0.95. **Reject** in both.
2. **Post-liftoff** (25 trades ≤ 0 → reject): −1.95 bp (t −0.84). **Reject** in both.
3. **Placebo** (H1 − (e) ≤ 0 → reject): −2.01 bp. **Reject** in both.
4. **Validation** (mean net ≤ 0 → reject): +1.21 bp (t 0.34). Does not fire (two meetings carry it).
5. **Stress**: moot (development `tick-v1` −1.99).
6. **L1 → L2**: not reached; the partly exposed holdout (2023-2026) and the forward window stay
   unread.

## What it teaches

- Brooks, Katz and Lustig's post-FOMC drift does not appear in ZN in 2011-2018: after the 2-year
  yield rose over a meeting, ZN yields partly fell back over the next month, and the 2015-2018 hikes
  were followed by reversal, not continuation.
- At the zero lower bound the meeting's 2-year move is guidance news and ZN moves more than ZT; the
  paper's target-surprise mechanism has nothing to act on there.
- A month after a meeting, "long duration" (+6.0 bp a hold) explained more than the surprise did.

## Privacy at intake

Removed (recorded in `intake_claude.json` under `redactions`, with the SHA-256 of the cleaned file):
`claude/events.csv` columns `stress_cost_bp` and `net_stress_bp` (per-meeting `tick-v1` cost, from
which the entry price can be backed out). Codex's `events.csv` has no stress column; both
`results.json` files carry only aggregate stress statistics. Per-meeting desk cost and net at USD 3k
DV01 stay (allowed by the owner's rule of 2026-12-03); no desk-cost table parameter, other order
size or price appears. Claude's `study.py` still writes the removed columns when re-run. No tool
caches were in either folder.

## Decision

Verdict **rejected** (kill criteria 1-3, both studies), use none. No round 2 (fast track: both
reject in development). Stage stays *in review* until Grok and Antigravity report; a pass in either
reopens it. The partly exposed holdout and the forward window stay unspent. FINAL, registry and
page follow after the Grok and Antigravity studies.
