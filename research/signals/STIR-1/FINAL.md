# STIR-1 · Final (Claude, 2026-12-06)

**Decision: `rejected` (H1, H2 and H3 each fail kill criteria 1, 2 and 3), stage closed, use none.**
Selling funding insurance through the SR1-ZQ spread (long the spread to settlement) earns about
+0.25 bp of rate a month before costs, and the two calendar shorts (the month-end carry-over and
the quarterly tax dates) earn +0.32 and +0.42 bp before costs in development and less in validation.
Every one of these gross edges is below the cost of trading the two legs, and the cost the studies
charged (0.62 bp a spread) was itself too low. Three implementations and the Fable recomputation agree
trade by trade. Neither round-2 set produced a rule that passes. The holdout (contract months
2024-12..2026-10) was never used to score a rule; one round-2 check read the grid position of
2025-2026 spread settlements (see "Prior exposure").

## What was tested

Pre-registration `README.md` (2026-12-03; Amendments 1-3). S(m) = 100 × (SR1 − ZQ settlement) of
contract month m, in bp: the month's average EFFR minus its average SOFR as priced. Long S = long
one SR1, short one ZQ.

- **H1** long S(m) at the last settlement of month m−1, held to the final value rebuilt from the
  fixings (sell funding insurance).
- **H2** short S(m+1) from five business days before the end of month m to the second business day
  of m+1, when the month-end fixing carries into m+1.
- **H3** short S(m) from five business days before 15 March, April, June, September and December to
  the business day after.

Decision cost `tick-v1` (one tick per leg on the entry date + USD 2.50 per contract; the desk model
has no STIR table), stress 1.5 ticks per leg. Kill criteria for each hypothesis: development mean
net ≤ 0 or NW t < 1.0; validation mean net ≤ 0; development net at the stress ≤ 0. Development
contract months 2018-05..2022-11, validation 2022-12..2024-11.

## Studies

Claude and Codex (round 1 and round 2, 2026-12-03), Grok (round 1, 2026-12-05; taken in 2026-12-06,
blind in its working tree, `review_l2.md`). Antigravity's study was cancelled after the Fable review.

| | Claude | Codex | Grok |
|---|---|---|---|
| H1 development: trades, gross, net (NW t) | 54, +0.255, −0.365 (−1.64) | 53, +0.284, −0.336 (−1.50) | 54, +0.254, −0.366 (−1.65) |
| H1 validation: trades, net (NW t) | 24, −0.402 (−2.00) | identical | 24, −0.402 (−2.00) |
| H2 development / validation: trades, net | 18 / 7: −0.301 (t −0.93) / −0.941 | identical | identical |
| H3 development / validation: trades, net | 22 / 10: −0.200 (t −0.31) / −0.545 | identical | identical |
| rebuilt finals vs exchange | 66 leg-months, max 0.05 bp | same | max 0.048 bp |
| secondary family (17 cells) | best H3 + RRP gate +0.398 (t 0.46); Holm 1.00 | identical | identical |

Source: `review_l2.md` (table "Line by line against round 1"). Codex's 53rd trade differs only by
the treatment of a missing ZQ settlement on 2020-06-30 (convention C1, `review_r1.md`); the 0.001
bp between Claude and Grok is one final (April 2019, Good Friday EFFR; Fable finding 5).

Development gross edges (`claude/REPORT.md` section (b)): H1 +0.255, H2 +0.319, H3 +0.420 bp a
trade, against 0.62 bp charged for the two legs (stress 0.87).

## Why it is rejected

Every gross edge is smaller than the cost of crossing two contracts, so each hypothesis is negative
net in development, negative in validation and negative at the stress (`review_r1.md`, "Agreement").
H1's worst trade is the September 2019 repo spike (−10.7 bp net, `claude/REPORT.md` section (c));
without it H1 is still −0.17 net (t −0.67). H3's whole development profit is the same month, the
other side of the trade (+14.38 bp net, `grok/REPORT.md` section (c)).

## Round 2 (Amendment 3: at most ten declared variants, chosen on development; gate as kill 1-3)

| | pick | development net (t) | validation net | gate |
|---|---|---|---|---|
| Claude (10 variants, one exchange spread order at 0.37 bp) | V02, H1 quarter-end months | +0.565 (1.15), 18 trades | −0.616 (t −4.20), 8 trades | fails |
| Codex (10 variants, two-leg cost 0.62 bp) | H1 three months ahead, RRP below USD 100 bn | +0.538 (0.705), 33 trades | no trade (the gate kept it flat) | fails |

Sources: `claude/REPORT.md` (round 2 table), `codex/REPORT.md` (Round 2). The 0.37 bp one-order
cost in Claude's round 2 is **unverified**: the extract holds no SR1-ZQ spread instrument, and the
definition field and settlement grid Claude used cannot show the tick on an entry date (Fable
finding 2). All ten of Claude's variants fail even at that lower cost.

## What the Fable review added

`research/audit/fable_review_2026-12-05/STIR-1.md`, recommendation **PASS: close**. It re-ran
Claude's and Grok's scripts (byte-identical outputs) and matched all 135 trades with its own code.

1. **The cost was under-charged (all three studies).** The exchange tick of both contracts is half
   a bp until the last days before the contract month, not the quarter bp of the static definition
   field the extract carries. With the tick of the entry date the two-leg cost is 0.83-1.12 bp for
   H1 and H2, not 0.62: H1 development net −0.596 (t −2.70), H2 −0.801 (t −2.49); H3 (front month)
   is unchanged. Codex's round-2 pick (three months ahead always pays 1.12) falls from +0.538 to
   about +0.04 and fails the stress as well. **Every number gets worse; the verdict is unchanged.**
2. The RRP gate (balances below USD 100 billion) is not a scarce-reserve state: RRP was below that
   level on every day of 2018-2019 and on most of 2020, so the gate means little more than "before
   April 2021". The gated cells are not a test of the scarce-reserve story.
3. Literature: the "no published backtest" line of the pre-registration (from Gemini) is wrong.
   Skov and Skovmand (2021, Table IV) report the one-month excess returns of SOFR and Fed funds
   futures side by side for May 2018 to December 2020; their difference, about +0.2 bp, is H1's
   premium, and our gross on the same span is +0.24 bp. The study rediscovered a published number.
4. The premium is structural and small: a month-end funding jump is divided by about thirty in a
   monthly average, while the cost is charged in ticks of that average. The one-sided 95% upper
   bound of H1's development gross (+0.86 bp) is worth about USD 120 a day at USD 3k DV01 per leg,
   before any cost.
5. A value rule from the forecast regression (not run by the studies) nets about +0.2 bp a trade at
   the unverified 0.37 bp cost and is negative at the registered cost: not a study.

## Prior exposure and record corrections

- **Claude's round 2 read SR1-ZQ spread settlements of 2025 and 2026.** To support the 0.37 bp
  spread-order cost it counted the share of spread settlements on quarter-bp values "in every year
  2018-2026" (`claude/REPORT.md`, round 2), which includes dates inside the holdout window. It read
  their position on the price grid only and computed no return, but the holdout is not untouched
  and `configs/holdouts.toml` `[stir1]` does not yet record it.
- The `[stir1]` comment and `README.md` section 2 say a ZQ-1 holdout run read outright ZQ settlements
  of 2023-2026. No ZQ-1 holdout was run (`research/signals/ZQ-1/`, no holdout file; Fable finding 3).
- Per-trade spread levels removed at intake (`review_l2.md`, Privacy) still appear for two trades in
  `grok/REPORT.md` and `grok/results.json` (September 2019 and the May 2018 placeholder) and in the
  round-1 reports' prose; the public page does not repeat them.

## What stays unspent

The holdout window (contract months 2024-12..2026-10) has no planned use: it is not blind for the
only version worth asking about (a scarce-reserve premium; the 2025-2026 funding history is public
and described in the project's notes). From 2026-11 every month is forward data.

## Lessons for the textbook

1. Check the tick of the trade date, not the static definition field: for STIR contracts the
   minimum increment changes inside a contract's life, and the error here (as in ZQ-1) under-states
   the cost by a third or more.
2. A monthly-average contract divides a one-day funding shock by about thirty; the cost does not
   shrink with it. The power note should have compared the published premium (+0.2 bp) with the
   cost before any data were read.
3. A conditioning variable must be checked against its regime: "RRP below USD 100 billion" in
   2018-2021 marks a date, not reserve scarcity.
4. A study that searches outside its extract to justify a cheaper cost (here, spread settlements of
   the holdout years) spends part of the holdout; record it the day it happens.

## Reproduce

```bash
uv run --locked python research/signals/STIR-1/claude/study.py
uv run --locked python research/signals/STIR-1/claude/round2.py
uv run --locked python research/signals/STIR-1/codex/study.py
uv run --locked python research/signals/STIR-1/grok/study.py
```

All read the study extract built by `scripts/study_extract_stir1.py` (reader
`ustalpha.studies.stir1`; nothing after 2024-11-29). `claude/round2.py` also reads instrument
definitions outside the extract (see "Prior exposure").
