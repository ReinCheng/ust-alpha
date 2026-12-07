# Fable 5.2 reviews of every studied signal (2026-12-05)

One independent review per signal, written by Fable 5.2 under [`BRIEF.md`](BRIEF.md): re-run the
study, rebuild the key result in its own code, check causality, costs and the verdict, and recommend
PASS (the verdict stands; close), KEEP (the signal stays alive, with corrections) or REOPEN (the
verdict is wrong). No review recommended REOPEN. Corrections from these reviews were applied to the
signal files, pages, `registry.toml`, `research/CONCLUSIONS.md` and the Findings page on 2026-12-06.

| Signal | Recommendation | Reason, in one sentence |
|---|---|---|
| [ANN-1](ANN-1.md) | PASS | The round-1 pass rests on dropping one payrolls event for a reason the amendment misdescribes; close without the L2 studies or a holdout. |
| [ATT-1](ATT-1.md) | PASS | Both registered rules fail and reproduce exactly; not worth more studies or the 08:30 holdout. |
| [AUC-1](AUC-1.md) | PASS | The auction pattern was real before costs in 2010-2023, but its one out-of-sample test found a gross effect of +0.03 bp (t 0.12). |
| [AUC-2](AUC-2.md) | PASS | The numbers are right, but the development result is 15 auctions in 2010-2011, not a lasting effect. |
| [CARRY-1](CARRY-1.md) | PASS | The rejection reproduces exactly in two independent codes; the replications still owed are not worth running. |
| [CRV-1](CRV-1.md) | PASS | The rejection reproduces exactly and kill 1 fires by a wide margin. |
| [EOM-1](EOM-1.md) | KEEP | Positive after costs in all three windows (+14.0 price bps a month pooled, t 4.0); fix the "no reversal" wording, add a retirement rule, drop EOM-2. |
| [EQS-1](EQS-1.md) | KEEP | Round 1 reproduces (development t 2.43) and `watch`, use none, is right; the forward ledger decides. |
| [FLY-1](FLY-1.md) | PASS | The rejection reproduces exactly in both studies; close, including the replications still owed. |
| [FOMC-1](FOMC-1.md) | KEEP (H1); PASS (H2) | H1 is correct and alive but is a small, low-Sharpe event premium (pooled t 2.10, NW 1.75); plan on pooled numbers. |
| [GK-112](GK-112.md) | PASS | The fade loses before costs as the literature predicts, and the ride (GK-112C) had gross continuation only in 2010-2015; close both. |
| [HLW-1](HLW-1.md) | PASS | Both studies reproduce exactly and an independent rebuild agrees month by month; close. |
| [INV-1](INV-1.md) | PASS | Three implementations agree hold by hold: the effect is null before costs. |
| [OFI-1](OFI-1.md) | PASS | H1 is dead; OFI-1b earned +0.006 bp of yield a day (t 0.3) over 1,892 sessions after development, so its use becomes none. |
| [ONI-1](ONI-1.md) | KEEP | Round 1 reproduced and the `watch` cap followed the rules; the holdout run on 2026-12-06 later rejected it. |
| [OPS-1](OPS-1.md) | KEEP | Round 1 is correct and causal, but almost all evidence is UB against ZB; round 2 and the buyback holdout should test that pair. |
| [REB-1](REB-1.md) | PASS | Both studies reproduce and kill 1 fires (+0.07 bp a day in development, t 0.7). |
| [REF-1](REF-1.md) | PASS | The pre-refunding gain was there in 2010-2018 (34 events, t 2.65) and gone in 2019-2022, so the reason is kill 2, not cost. |
| [SEAS-1](SEAS-1.md) | PASS | ZN failed development, the Ultra bond follow-up failed its holdout and the exploratory rule missed its bar. |
| [SEAS-2](SEAS-2.md) | PASS | Hour-of-day means are not stable across eras, so no re-design fixes the rules. |
| [STIR-1](STIR-1.md) | PASS | Four computations agree trade by trade; the gross is about +0.25 bp a month, far below cost. |
| [TSM-1](TSM-1.md) | PASS | Reproduced byte for byte and rebuilt from bars; the rule loses before costs. |
| [VOL-1](VOL-1.md) | PASS | Development earned about what the source paper implies (t 1.23 against a gate of 1.5); no further study is worth running. |
| [XA-1](XA-1.md) | PASS | Reproduced exactly; the gross edge is ZN's own reversal, not an equity lead, and costs remove it. |
| [XMOM-1](XMOM-1.md) | PASS | An independent rebuild agrees on all 141 months; no form of the idea is worth another study. |
| [ZQ-1](ZQ-1.md) | PASS | The rule earned nothing before costs in 2010-2018; the six-month tick is 0.005, and no holdout was ever run. |

Notes on this folder:

- FLY-1 is complete (all five sections, confidence and sources).
- The CYCLE-1 review was paused before a report was written; there is no CYCLE-1 report.
- The reviews cite working folders (`<ID>_work/`) with re-run scripts and tables. Those folders are
  kept privately by the orchestrator and are not published.
- Redactions for publication (2026-12-06): one local path in `BRIEF.md` (the study-extract folder)
  replaced by the repository-relative `data/studies/<key>/`. No price levels, keys or private cost
  parameters were found in the reports; desk costs at a stated order size are quoted as the owner
  allows (2026-12-03).
