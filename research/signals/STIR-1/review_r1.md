# STIR-1 · Review of round 1 (Claude, 2026-12-03)

Two of four studies are in (Claude, Codex); Grok (weekly credit until 2026-12-04 23:52) and
Antigravity (quota until about 2026-12-08) run round 1 when their quotas return, from the same brief.

## Agreement

| | Claude | Codex |
|---|---|---|
| H1 development | 54 trades, gross +0.255, net −0.365 (t −1.64) | 53, +0.284, −0.336 (t −1.50) |
| H1 validation | 24, +0.218, −0.402 (t −2.00) | identical |
| H2 development / validation | 18 / 7: −0.301 (t −0.93) / −0.941 | identical |
| H3 development / validation | 22 / 10: −0.200 (t −0.31) / −0.545 | identical |
| Rebuilt finals vs exchange | 66 leg-months, max 0.05 bp | same |
| Secondary family | best H3 + RRP gate +0.398 (t 0.46); Holm 1.00 everywhere | identical |

All three hypotheses fail kill criteria 1-3 in both studies. The gross edges are real-looking but
small: +0.26 to +0.42 bp a trade in development against a two-leg cost of 0.62 bp (stress 0.87).

## The one difference (convention C1)

The 2020-06 H1 entry: the ZQ settlement on 2020-06-30 is missing. Claude entered at the last common
settlement before it; Codex dropped the trade. **C1 (adopted):** an entry or exit uses the scheduled
session; if a leg did not settle that day, use the last common settlement within the previous three
business days (entries) or the first within the next three (exits), and report the count of such
substitutions. Both studies report H1 both ways in round 2.

## Other conventions

- **C2** Report every primary row also at the stress, and the skew, worst and best trade (both did).
- **C3** USD at USD 3k DV01 per leg only. STIR-1 has no desk view (the desk model covers Treasury
  futures only), so no other size appears anywhere.
- **C4** Count every evaluated variant; Holm one-sided for strategy cells; deflated Sharpe across all
  trials of both rounds.

## Round 2 (Amendment 3, fixed now)

Each researcher may declare **at most ten variants before scoring any of them**, chosen and selected
on development only, and then reports the pick on validation. A pick may use the holdout only if its
development mean net is positive with NW t ≥ 1.0, its validation mean net is positive, and its
development net at the stress is positive (the STIR-1 gates). Directions worth testing:

1. **Cost as one exchange spread order.** CME lists an SR1-ZQ intercommodity spread; if the extract's
   instrument definitions establish its tick history (a spread instrument and its
   `min_price_increment` by date), a variant may charge one spread tick + USD 2.50 per contract per
   leg instead of a tick on each leg. If the tick history cannot be established from data we hold,
   this direction is not allowed (Gemini's claim of a 2026 tick change is unverified).
2. **Conditioning that is known at entry:** RRP below a level, quarter-end months only, k ≥ 2,
   reserve or RRP changes over the previous month; at most two cut points each.
3. **Timing:** H2 and H3 entries 3 or 10 business days before the date; H3 exits 1-3 days after.
4. **Months ahead for H1** (n = 2, 3) were in the secondary family already; they may be combined with
   one condition from item 2.

Not allowed: anything that needs data not in the extract, the SR3-ZQ strip (its own
pre-registration if pursued), or sizes other than one spread per USD 3k DV01 per leg.

## Expectation (written now)

The gross edge would have to rise by about half for a two-leg rule to pay; only a cheaper execution
(item 1) or a strong condition can do that, and conditions cut the 18-22 development events further.
A rejection after round 2 is the likely outcome; its value is the first published SR1-ZQ backtest.
