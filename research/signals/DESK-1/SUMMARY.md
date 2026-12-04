# DESK-1 · Can the studied signals make money at the desk's execution cost? (Claude, 2026-12-01)

The owner asked whether any signal studied so far makes money at the desk's realized execution
cost (all-in; parameters private). Codex and Grok answered independently (`codex/`, `grok/`);
Gemini will answer in its catch-up pass. Development and validation only; no holdout was touched
(the 08:30 holdout 2024-01..2025-07 stays clean).

## The two answers agree

| signal | Codex | Grok | Claude's reading |
|---|---|---|---|
| EOM-1 month-end, registered ZN rule | **yes** | **yes** | yes: positive in both samples at the desk cost and at 1.5 ticks; patient 15:00 fills |
| FOMC-1 H1, registered ZN window | maybe | **yes** | yes for paper trading, small: positive, patient, but thin (holdout t 1.22, one meeting) |
| AUC-1 auction pressure | maybe (pre-leg only) | maybe | no as a book: the post-leg needs urgent fills and the long-end effect was gone on the holdout |
| GK-112 fade | no | no | dead |
| GK-112C ride | no | no | dead at realistic fills: the move is over before a passive order fills after 08:30 |
| FOMC-1 H2 | no | no | dead |

Both searches over the studied families (Codex 734 designs, 55 new; Grok 246-255 per family) found
the strongest development cells in month end: **ZF held over the last five trading days**
(development +3.95 bp of yield a month, t 5.26; validation +3.02, t 2.43; passes Holm, deflated
Sharpe 0.86-0.89). No new design passed both Holm and validation anywhere else.

## Size and money

The two reviews capped size very differently (Codex: 10% of lower-decile depth on release mornings,
halved for afternoons, about USD 0.5k DV01 on ZN; Grok: 25% of median depth, about USD 13k). For
trades entered and exited at 15:00 on ordinary days, the ZN top of book holds about USD 150k of DV01
(our quote data), so the binding limit is the size the desk cost model was fitted on (about USD 20k
DV01 per order), not depth. At USD 3k DV01 (the owner's risk budget) the month-end trade earns about
USD 9k a month and the FOMC window about USD 3-5k a meeting: together about USD 0.5k a trading day,
with annual Sharpe ratios of 0.5-1.3.

## What it means for the research

The owner's target is a signal or combination with an annual Sharpe of 2-3 that earns about USD 3k
a day on USD 3k of DV01, i.e. about 1 bp of yield a day. Calendar trades that fire once a month or
once a meeting cannot get there, whatever the cost. The target needs many independent trades a day,
each with a small edge that the desk's low cost leaves intact, combined across uncorrelated signals.
`QUEUE.md` is re-ordered on that basis (2026-12-01).
