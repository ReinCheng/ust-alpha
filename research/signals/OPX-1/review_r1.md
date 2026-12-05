# OPX-1 · Review of round 1 (Claude, 2026-12-05)

Two studies on the fast track (`PROCESS.md` section 2a): Claude (`claude/`) and Codex (`codex/`), each
blind to the other, from `research/briefs/signal_opx1_study.md`. Study level **L1**; Grok and
Antigravity are listed in `research/signals/pending_studies.toml`.

## The two studies make the same trades but one

| | Codex | Claude |
|---|---|---|
| Development: calendar-eligible / priced eligible / trades / share long | 202 / 195 / 77 / 44.2% | 202 / 195 / 77 / 44% |
| H1 development: gross / **net** bp per trade (NW t) | +0.039 / **−0.042 (−0.14)** | +0.039 / **−0.042 (−0.14)** |
| H1 development, net per eligible day | −0.017 | −0.016 |
| Validation: calendar-eligible / priced / trades | 207 / 201 / 79 | 207 / 202 / 80 |
| H1 validation: gross / **net** per trade (NW t) | +0.036 / **−0.045 (−0.13)** | +0.045 / **−0.037 (−0.11)** |
| Stress `tick-v1`, development / validation | −0.390 / −0.377 | −0.390 / −0.368 |
| (b) small-OI strike, development net per trade (t) [trades] | +0.052 (0.23) [122] | +0.052 (0.23) [122] |
| **H1 − (b)** daily, development (t) | **−0.049 (−0.23)** | **−0.049 (−0.23)** |
| H1 − (b) daily, validation (t) | +0.056 (0.23) | +0.059 (0.24) |
| (c) non-expiry days, development net per trade (t) [trades] | −0.053 (−0.20) [90] | −0.053 (−0.20) [90] |
| Long / short trades, development net | −0.524 / +0.338 | −0.524 / +0.338 |
| Outside E−3..E, development net (trades) | −0.124 (61) | −0.124 (61) |
| Sign test: H1 ends closer to K*, development / validation | 34/77, 26/79 | 34/77, 27/80 |
| Leave-one-year-out t, development | −0.64..+0.37 | −0.64..+0.37 |
| Best secondary, development (Holm p) | S4 standard only +0.172 (1.00) | S4 standard only +0.172 (1.00) |
| S2 / S6, development net [trades] | +0.119 [72] / −0.337 [68] | +0.129 [72] / −0.326 [67] |
| S1 (noon entry), development net (t) | −0.302 (−1.88) | −0.302 (−1.88) |
| Kill criteria 1, 2, 3 | fail, fail, fail | fail, fail, fail |

Matching Claude's `days.csv` to Codex's `eligible_daily`: 156 trades in common with the same side and
net per trade to 5×10⁻⁵ bp. The one trade in Claude's list only is **2020-07-01** (WY1N0, +0.63 bp):
the archive has no ZN settlement for 2020-06-30, so S_p (item 6's 1.5-point condition) is undefined.
Claude drops that condition for the day (the extract kept every strike that day, so the candidate set
is not cut) and trades; Codex lists the day as "no known previous settlement". Item 5 says 2020-06-30
counts as the previous session but is silent on S_p; both readings are defensible, and either way
validation is negative. All other differences follow from it (validation trades, means, sign test).

Other differences, none touching a gate:

- **Month-end calendar.** Codex reproduces the pre-registration's 52 and 41 eligible days inside
  E−3..E; Claude's trading-day calendar gives 53 and 43. The H1 inside/outside splits in development
  are the same; validation inside differs (+0.83 Codex, +0.93 Claude).
- **EOM-1 correlation (diagnostic 7).** Claude approximates EOM-1 as long U 10:00-14:59 on E−2..E
  (−0.11 / +0.36); Codex rebuilds EOM-1's position from its own convention (−0.05 / +0.00). Both
  are approximations; OFI-1b was not computable in either (no signed flow, no UB in the extract).
- **S2 and S6.** S2 differs by 0.01 bp (Codex normalises its P&L to the fixed USD 3k reference) and
  S6 by one trade (Codex counts full futures sessions without OI rows in the five-session look-back;
  Claude counts panel sessions); all Holm p are 1.00 in both.
- **Dominance subset (diagnostic 6).** Claude 3 and 7 trades, Codex 3 and 6 (four observed
  neighbours required on each side). Too few in either.

## Critique

Both studies implement items 1-9: first-received open interest by 10:00 (no ZN row of the previous
session was late on any eligible day, as the registration counted), U from the definitions, the
1/32-3/8 band, the 10:00 open entry and the 14:59 exit, exit at two desk orders, tick by id, symbol
and date. Both replays corrupt every price at or after 10:00 and every OI row older than p (and
injected or real rows after the cut) with K*, band and side unchanged. No look-ahead.

1. **Unlisted early closes.** The day after Thanksgiving every year and 2020-12-24 close before
   14:00, so there is no exit bar; both list them under (e). Item 3c should name them (Claude's
   round-2 note).
2. **Open-interest archive gaps** (no OI rows on 2014-06-11/12, 2014-09-23..25, 2020-02-27): on three
   expiry days p is one to three sessions staler than the calendar's previous session. None is a
   trade (excluded or flat), so H1 is unaffected; both studies list them.
3. **Coinciding expiries.** 2011-03-25 has two series (OZNJ1 and ZN4H1) against the registration's
   "zero cases"; ZN4H1 has no open interest, so nothing is pooled.
4. **Power was lower than registered.** 39-40% of eligible days fell in the distance band, not the
   card's 60%, so 77 and 80 trades instead of about 121. The 95% interval of the development mean
   (about −0.63..+0.55 bp) cannot exclude the 0.2-0.45 bp gross the equity literature implies; it
   only shows nothing of that size is visible.
5. **The 2020-02-28 and 2020-06-30 bar gaps** (the same ones SEAS-3 found) cost one validation
   decision bar and set up the 2020-07-01 reading above.
6. **The extract band** (strikes within 1.5 points of S_p) makes whole-series OI shares impossible;
   both studies compute diagnostic 6 inside the band and say so.

## Kill criteria (both studies, `desk-v1` with the exit at two orders, USD 3k DV01)

1. **Development** (mean net ≤ 0 or NW t < 1.5 → reject): −0.042 bp, t −0.14. **Reject** in both.
2. **Identifying test** (H1 − (b) ≤ 0 on the daily series → reject): −0.049 bp, t −0.23. **Reject**
   in both.
3. **Validation** (mean net ≤ 0 → reject): −0.045 (Codex) / −0.037 (Claude). **Reject** in both.
4. **Confounder**: moot (it would also cap: outside month-end −0.124, longs −0.524).
5. **L1 → L2**: not reached; the holdout (2023-2026) stays unspent.
Diagnostic 3 (push away, development t ≤ −1.5): not met (t −0.14).

## What it teaches

- The first Treasury answer on expiry pinning: no pull of ZN toward the largest open-interest strike
  between 10:00 and 15:00 on expiry days (gross +0.04 bp a trade), and no push away either.
- The largest strike does no better than a small-OI strike, and the most dominant strikes do worst;
  the group split (contrary-instruction series against Monday-Thursday weeklies) does not line up
  with a pin.
- What is there is a direction effect of the window: longs lose and shorts earn a little in both
  windows, outside month-end too.
- Listed open interest is unsigned; the dealers' gamma sign stays unknown. S1 (noon entry, −0.30,
  t −1.88 unadjusted) is not enough to register an "away" rule.

## Privacy at intake

Nothing removed. Checked for option values and open-interest data: no option settlement price,
implied volatility or per-strike open interest is in any file. The per-day records carry only the
signed distance P₀ − K* in points (a derived quantity, not a price), position, gross, net and stress
per trade; `results.json` holds aggregate open-interest statistics only (median K* share in the band,
median strikes with a row, counts of late rows). Per-trade desk nets at USD 3k are allowed (owner,
2026-12-03); no desk-cost parameter appears. The per-trade stress cost could be inverted to an entry
price to within rounding (as in AUC-2 and OPS-1); left for the orchestrator. No tool caches were in
either folder.

## Decision

Verdict **rejected** (kill criteria 1, 2 and 3, both studies), use none. No round 2 (fast track: both
reject in development). Stage stays *in review* until Grok and Antigravity report; a pass in either
reopens it. The holdout stays unspent. FINAL, registry and page follow after the Grok and Antigravity
studies.
