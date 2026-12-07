# Gemini Deep Research #26: forced, rule-driven trading on known clocks (2010-2026)

Read 2026-12-06 in the Gemini app (Neon High, Deep Research). Summary by Claude. Every number
below is the report's claim and is **unverified**: check the primary source before a card relies on
it. No project data or cost figures were sent to Gemini.

## Question asked

Which forced or rule-driven flows in US Treasury futures happen on clocks known in advance, how
big are they against futures depth, and which can be tested with CME one-minute bars (2010+) and
free public data, with exact entry and exit times.

## Ranking in the report

Top five, by evidence and size:

1. **Month-end index duration extension at the 4:00 pm ET close.** Bloomberg moved the index
   strike to 4:00 pm on 2021-01-14; the report puts the month-end close at about 20% of month-end
   ADV in 2025.
2. **Pension and target-date 60/40 rebalancing**, both calendar (last 4-5 business days of a month
   or quarter) and threshold (when stock-bond drift breaches a band).
3. **Quarterly calendar roll** before First Notice Day.
4. **Primary-dealer coupon auction underwriting** (concession before, recovery after).
5. **Weekday weekly Treasury options expiring at the 3:00 pm ET settlement**, with dealer gamma
   hedging. The report finds no peer-reviewed study of pinning in Treasuries.

Lower ranks: settlement-day and quarter-end repo funding (coupon settlement on the 15th and at
month-end, about 24 days a year), TAS (from 2021-11-15), leveraged long-bond ETFs, buybacks,
rate locks, Tokyo and London fixing flows, risk-parity and vol-target deleveraging (episodic, 2-5
shocks a year), CTA flips and MBS convexity hedging (no calendar clock; revived in 2025-26 as about
a third of MBS sits near par).

## The ten "testable" rules (report's table, condensed)

| # | Rule | Entry → exit (ET) | Report's expected sign and size | Events a year |
|---|---|---|---|---|
| 1 | Month-end index extension (ZN, TN, ZB) | EOM 2:00 → 4:00 pm (1:00 → 3:00 pm before 2021-01-14) | long; a few bp of price on refunding/heavy-coupon months | about 11 |
| 2 | Calendar 60/40 rebalancing (ZN, ZB) | last 4-5 business days, 4:00 pm hold to EOM | sign of month-to-date stock-minus-bond return; about 0.3 bp a day of yield | 12 windows |
| 3 | Threshold 60/40 rebalancing (ZN) | day t+1 4:00 pm, hold 1-3 days | sign of drift beyond a band; about 0.6 bp yield, t about 3.1 (Harvey et al.) | about 25-45 breaches |
| 4 | Coupon auction inverted-V (ZF, ZN, TN) | leg A short 180 min before the auction to 12:59; leg B long 1:02 pm to +180 min | about 0.4-0.8 bp yield per leg (2015-24) | 24-72 |
| 5 | Pre-refunding announcement drift (ZN, ZB, UB) | pre-QRA day 7:30 am → 4:55 pm | long; noisy | 4 |
| 6 | Quarterly calendar roll spread (ZN, ZF, ZB) | FND-5 8:30 am → FND-1 2:55 pm | fade extreme roll cheapening; 0.5-2 ticks | 4 quarters × roots |
| 7 | Leveraged long-bond ETF close (UB, ZB) | 3:30 → 4:00 pm on non-month-end shock days | momentum in the day's direction; untested in futures | about 20-35 shock days |
| 8 | Scarce-reserve settlement funding stress (ZT, ZF, ZN basis) | mid-month and quarter-end settlement | basis cheapening on stress days; inactive in abundant-reserve regimes | about 6-12 |
| 9 | Long-end buyback window (UB, ZB, ZF) | 11:05 am → 2:05 pm, or T to T+3 | long; about 0.15-1.7 bp, May 2024+ only | about 32 operations |
| 10 | Weekly option expiry pin (ZN) | 2:30 → 3:00 pm settlement | toward the nearest quarter or half point on quiet days; chase on breakouts | about 40-80 gated days |

The report's own caveat: rules 7-10 are conditional or post-2023 regimes and need tight gating;
rule 10 needs archived CME option open interest to infer dealer gamma.

## What it means for us

- **Already tested here** (do not re-open without a new angle): month-end (EOM-1, alive on watch),
  threshold rebalancing (THR-2, rejected at L0), auction concession and recovery (AUC-1/AUC-2),
  pre-refunding drift (PRE-1), roll-window spreads (ROLL-2, RREV-1), buybacks (OPS-1, alive).
- **New and high-N** (best fit for the power lesson from L0): rule 7 (leveraged ETF close on shock
  days, 20-35 a year, testable with UB/ZB one-minute bars and a public shock rule) and rule 10
  (weekly expiry pin, 40-80 gated days a year since 2025; needs strike grid only, open interest
  optional as a filter).
- **Low N** (rules 5, 6, 8): little power on their own; at most features inside a combination.

Candidate cards for L0 batch 5: LETF-1 (rule 7) and PIN-1 (rule 10), each with a non-event control.
