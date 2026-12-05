# VOL-1 · Review of round 1 (Claude, 2026-12-05)

Written after the results audit of 2026-12-05 (finding M10), which found that the three round-1
studies had no written review. Three studies from `research/briefs/signal_vol1_study.md`: Claude
(`claude/`), Codex (`codex/`) and claude-b (`claude-b/`, a separate Claude agent with fresh context,
run as a stand-in third researcher while Grok and Antigravity were out of quota). Grok and
Antigravity are pending in `research/signals/pending_studies.toml`. All figures are desk net at
USD 3k DV01 per order, bp of yield per trade, Newey-West t.

## Development agrees; validation does not

| | Claude | Codex | claude-b |
|---|---|---|---|
| H1 development, net (NW t) [trades] | +3.20 (1.23) [39] | +2.32 (0.82) [36 of 39 priced] | +3.23 (1.25) [39] |
| H1 validation, net (NW t) [trades] | +2.24 (0.47) [17] | +2.32 (0.55) [10 of 17 priced] | −3.06 (−0.85) [15 of 17 priced] |
| Kill criterion 1 (development net ≤ 0 or t < 1.5) | fires | fires | fires |
| Kill criterion 2 (validation net ≤ 0) | does not fire | does not fire (priced trades only) | fires |
| S4 (ISK residualised on ATM IV), development net (t), Holm p | +8.31 (3.23), 0.004 | +2.96 (1.22), 0.56 | +2.60 (1.58), 0.31 |

The three studies trade the same 39 development signals (31 long, 8 short) and agree on the size of
the development edge where every trade is priced (+3.20 and +3.23). Codex could not price three
development trades (missing 15:00 marks at contract changes), which lowers its mean and t.

**Validation disagreement.** The three validation figures differ in sign, and the difference is
which trades each study could price, not the signal:

- Claude priced all 17 signals, rolling at 15:00 on the last session before the extract's front
  switch (the old contract has no bars on the switch day).
- Codex priced 10 of 17 and left 7 unpriced (missing marks at contract changes). The 7 unpriced
  trades would need to average only −3.32 bp to bring its mean to zero.
- claude-b excluded two vendor-degraded months (2020-01 and 2020-02 entries, both long; the
  2020-02-28 session has no bars 09:00-14:59) and rolled five trades through an earlier common day.
  Its strict primary is −3.06 on 15 trades; its degraded-day substitute, which prices all 17, gives
  +2.26 (t 0.48), close to Claude's +2.24.

So validation is positive when all 17 months are priced and negative when the two degraded months
are left out. Either way validation does not decide the verdict, because kill criterion 1 has
already fired in all three studies. The positive validation figures rest on one trade (2022-03,
about +48 bp): without it Claude's validation mean is −0.64 and Codex's −2.77.

## Secondary validation was seen

Section 5 of the pre-registration makes the secondary family development-only. Claude's script
printed and saved the secondary cells' validation numbers, and Claude read them (S4 validation +7.25,
t 2.01; disclosed in the postscript of `claude/REPORT.md`). **The 2019-2022 validation window is
therefore not blind for residualised-skew (S4-type) rules.** Any later rule built on residualised
skew must carry its evidence on the holdout or a forward window, not on validation.

S4 is also fragile: the in-sample residual (Claude) and the out-of-sample residual (Codex, claude-b)
give z-scores correlated 0.98 in development but different ±0.84 crossings, and the strong number
(Claude's t 3.23) does not survive in the two out-of-sample constructions (t 1.22 and 1.58, neither
survives Holm). It is a threshold artefact, not a robust effect, and it does not change H1's status.

## What the studies show

- The sign matches Bauer and Chernov (high yield skew, lower bond returns), but the correlation of the
  signal with the next month's long-ZN return is small (−0.13 and −0.23 in Claude's study; −0.09 and
  −0.06 Spearman in claude-b's).
- Development carries one trade: 2014-12 (+52.6 bp); without it the mean falls to about +1.9.
- Correlation with EOM-1 changes sign between windows (Codex +0.38 and −0.41; claude-b +0.35 and
  −0.37): H1 is long most development months and short most validation months, while EOM-1 is always
  long.
- Data: the extract keeps only the front and second contracts, so rolls and some month-end marks need
  a stated rule; the three studies chose differently (above). The pre-registration is silent on
  vendor-degraded days.

## Decision

Verdict **rejected** (kill criterion 1 fires in all three studies; development t 0.82-1.25 against
1.5), use none, decided at `desk-v1`, USD 3k DV01 per order. The validation disagreement does not
change it. No round 2: S4 was the only candidate and it is threshold-fragile with validation already
seen. The holdout (2023-01..2026-10) stays unspent. Stage stays *in review* until Grok and
Antigravity report; a Grok or Antigravity pass in development would reopen it, judged on the holdout
because validation is no longer blind for S4-type rules.
