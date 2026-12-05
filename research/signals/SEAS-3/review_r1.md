# SEAS-3 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_seas3_study.md`. Study level **L1** (after the L0
GSW replication in `L0/`); Grok and Antigravity are listed in `research/signals/pending_studies.toml`.
The holdout is the forward window 2026-12..2028-11 and is not in any extract.

## The two studies agree hold by hold

| | Codex | Claude |
|---|---|---|
| Grid G (ZN front C1 sessions) | 3,141 | 3,141 |
| H1 development: holds kept / scheduled (long / short) | 51 / 51 (27 / 24) | 51 / 51 (27 / 24) |
| H1 development: gross / **net** bp per active month (NW t) | −1.77 / **−1.83 (−0.78)** | −1.77 / **−1.83 (−0.78)** |
| H1 validation: holds | 24 / 24 | 24 / 24 |
| H1 validation: gross / **net** (NW t) | −7.19 / **−7.24 (−1.23)** | −7.19 / **−7.24 (−1.23)** |
| Desk cost per hold (two orders at USD 3k) | 0.054 | 0.054 |
| Stress `tick-v1`, development / validation | −2.00 / −7.41 | −2.00 / −7.41 |
| Autumn leg / spring leg, development | −2.03 / −1.60 | −2.03 / −1.60 |
| Autumn leg / spring leg, validation | −12.93 / −1.55 | −12.93 / −1.55 |
| Annual contrast, development (t over 9 years) / validation (t over 4) | −10.36 (−1.03) / −43.45 (−1.75) | −10.4 (−1.03) / −43.4 (−1.75) |
| Best / worst month, development | 2013-05 +35.10 / 2016-11 −52.47 | 2013-05 +35.1 / 2016-11 −52.5 |
| Leave-one-year-out t, development / validation | −1.51..−0.41 / −3.28..−0.63 | −1.51..−0.41 / −3.28..−0.63 |
| (b) long in the same months / (c) placebo / (d) every month long, development | −0.37 / −3.47 / +0.40 | −0.37 / −3.47 / +0.40 |
| S1 one month earlier, development / validation | +1.69 (0.83) / −4.63 | +1.69 (0.83) / −4.63 |
| All secondaries, Holm p | 1.00 | 1.00 |
| Deflated Sharpe, H1 development | 0.030 (9 rules), 0.036 (6) | 0.03 (9), 0.04 (6) |
| Kill criteria 1, 2 | reject, reject | reject, reject |

Matching the two `holds.csv`: the same 75 months, entry and exit sessions and contracts in every
hold, and net per hold to 5×10⁻⁵ bp. 17 holds enter in what is still the second contract on the
entry session in both (definition 4: the exit-session front at both marks). The scripts share no
code; Codex re-ran an independent reconciliation of all 18 rule-window results.

Where they differ (none touches a gate):

- **Holm.** Claude uses Student t tails, Codex normal tails; every Holm p is 1.00 in both.
- **S2 month-end diagnostic.** Both give the correlation of S2 with the signed month-end return
  (+0.36 development, +0.09 validation) and the unsigned one (−0.13 / −0.15 Codex, −0.14 / −0.15
  Claude); Codex follows EOM-1's amended contract rule for the month-end leg.
- **Per-hold stress.** Claude's `holds.csv` carries the stress net per hold; Codex reports the stress
  only at window level, on purpose, because a per-hold tick cost reveals the entry mark (see Privacy).

## Critique

Both studies follow definitions 1-8: grid, C1 marks (no fallback needed: every mark is a 14:59 bar),
entry at the last G session of the month before, exit at the fourth-to-last G session, the
exit-front contract, two desk orders, the dated tick for the stress. Positions come from the
calendar alone; both replays perturb every price after each exit (Codex 376 root-specific cutoffs)
and leave positions and holds unchanged. No look-ahead in prices.

1. **Unlisted vendor gaps (Claude found them; Codex's coverage table agrees).** ZN, ZF and ZB have
   no bars from about 13:20 to 16:29 New York on 2020-02-27, only 03:00-08:59 and 15:00-16:59 on 2020-02-28, and
   none after 10:10 on 2020-06-30 (Databento's `dataset_condition` marks all three days
   "degraded"). Neither session is in G, so under C1 (`PROCESS.md` 2b) the March 2020 short enters at
   the 2020-02-26 mark and carries the late-February rally (−53.9 bp). Both follow the registered
   rule; without that hold validation is still −5.21 (Claude's 15:00-bar sensitivity: −6.48, t
   −1.14). Verified at intake from bar timestamps in the SEAS-3 extract and added to
   `configs/data_quality.csv` as `note` rows (no past result changes).
2. **The 2014-10-03 `exclude` row** cannot fire: the day has no bars, so it is not a G session, and
   October 2014 spans it inside one contract (both studies). Without that hold development is −2.45
   (t −1.02). Same reading as AUC-2; the brief for any later study should state it.
3. **Calendar look-ahead.** The hold dates use the realised grid; an unexpected gap near month-end
   moves an entry back a session (the March 2020 case). The forward window needs an as-of rule for
   gaps (Codex's round-2 note).
4. **Power.** The pre-registration put the chance of passing at 20-40% for an effect of the paper's
   era; the development interval (−6.4..+2.8 bp) excludes the 2004-2009 size (7.6 bp) and nearly the
   1972-2003 month-end-flat size (3.1 bp, probability of a mean this low about 1.8%), but not a 1-2
   bp effect.
5. **Concentration.** No single year carries the loss: every leave-one-year-out t is negative;
   without the best year (2013) the development contrast is −18.3 (t −2.63). Validation's sd (29.6
   bp) is twice development's; a few 2020-2022 holds dominate it.
6. Claude printed the whole `configs/data_quality.csv` while inspecting it, including the 2025-11-28
   row (a CME incident note, no price, after the extract's cut); it was not used. Disclosed in its
   REPORT; recorded here.

## Kill criteria (both studies, `desk-v1`, USD 3k DV01 per order)

1. **Development** (mean net ≤ 0 or NW t < 1.5 → reject): −1.83 bp, t −0.78. **Reject** in both.
2. **Validation** (mean net ≤ 0 → reject): −7.24 bp. **Reject** in both.
3. **Stress**: moot (development stress −2.00).
4. **Placebo**: moot ((c) −3.47 is below H1, so it would not cap).
5. **Holdout** (forward window): not reached; L1, not raised.

## What it teaches

- The annual cycle the paper and the L0 found (long autumn, short spring) is absent from ZN futures
  2010-2022 in sign as well as size. October, the paper's peak, is negative in both windows (−2.0
  development, −12.0 validation); April, the paper's trough, is a positive month for a long in
  development (+5.3). In validation the autumn leg carries 89% of the loss.
- The L0 had warned: after 2004 the autumn gain came from November 2008 alone. In 2010-2022 the
  spring trough goes too.
- Costs play no part (0.054 bp a hold against a 16.5 bp sd). No month of the year is significant in
  development (|t| ≤ 1.6); reading August or January as a new pattern would be mining.

## Privacy at intake

Nothing removed. No desk-cost parameter appears: both studies write only the per-hold cost at USD 3k
(0.054 bp for two orders), allowed by the owner's rule of 2026-12-03. No file holds a price. Claude's
`holds.csv` has gross and stress net per hold, so the per-hold tick cost (one tick over the entry
price and duration) could be inverted to the 15:00 entry mark within rounding (four decimals: about
±0.05 point); Codex avoided this by design. The same exposure exists in OPS-1 (committed) and in
AUC-2, OPX-1 and MMOM-1 (this intake); left for the orchestrator to decide once for all studies.
No tool caches were in either folder.

## Decision

Verdict **rejected** (kill criteria 1 and 2, both studies), use none. No round 2 (fast track: both
reject in development). Stage stays *in review* until Grok and Antigravity report; a pass in either
reopens it. The forward holdout stays unspent (it runs only if the study is ever raised to L2).
FINAL, registry and page follow after the Grok and Antigravity studies.
