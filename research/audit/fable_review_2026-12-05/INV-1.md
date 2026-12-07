# INV-1: Fable review (2026-12-05)

RECOMMENDATION: PASS

The result is correct and it is a null before costs, not a casualty of cost, timing or convention.
Three implementations (Claude, Codex and my own) agree hold by hold: long ZN for five sessions after
each coupon settlement earned +0.10 bp a hold at unit size in 2011-2018 and −1.29 bp in 2019-2022;
without the 13 holds of 2011 the eleven years 2012-2022 average −0.80 bp (t −1.2, 264 holds). Against
every other session outside month-end the settlement week earned +0.02 bp a hold (t 0.02). The return
does not rise with the dealer allotment (slope t −0.3) or with a larger-than-usual dealer share (t
−1.0, wrong sign), it is not hiding in the sessions between auction and settlement that the rule
skipped (t 0.6), and it is not in the high-volatility state (opposite signs in the two windows). The
source paper, which I read, says the same: its own post-2010 coefficients are a tenth to a fifth of
the pre-crisis ones and insignificant, and it explains why (investment funds replaced dealers at
auction). The primary-dealer share of coupon awards has since fallen from 46% (2010-2012) to 10%
(2025-2026). The effect lives in the level of yields, so no hedge can cut the noise, and outright ZN
has 11.5 bp of noise per hold: the unspent window (98 clusters) can only detect 2.3 bp a hold, and
confirming a 0.5 bp effect would take about 90 years of settlements. No version is worth a study.
Cancel the Grok and Antigravity studies and close.

## 1. What was tested and the result (short)

- **Rule (H1, level L1, fast track).** For every settlement date of fixed-coupon notes and bonds:
  long ZN from the 15:00 mark of the settlement date for five sessions, size w = min(I / median of
  earlier clusters, 1.5) / 1.5 × USD 3k DV01, where I is the primary-dealer allotment settling that
  day in ZN-duration equivalents; exit before EOM-1's window; no overlapping holds. Cost `desk-v1`,
  two orders. Source: Fleming, Nguyen and Rosenberg (JFE 2024; NY Fed Staff Report 299).
- **Round 1, Claude and Codex (net, yield bp per hold at the held size):**

  | sample | holds | mean w | unit gross | net at w (NW t) | kill |
  |---|---|---|---|---|---|
  | development 2010-06..2018 | 182 | 0.57 | +0.10 | +0.009 (0.02) | 1 fires (t < 1.5) |
  | validation 2019..2022 | 95 (Codex 94) | 0.67 | −1.29 | −0.80 (−0.98) | 2 fires (mean ≤ 0) |

  By period at unit size: 2011 +8.3 (13 holds), 2012-2014 −1.0, 2015-2018 −0.1, 2019-2022 −1.3.
  Six secondaries (total accepted, tenor-matched roots, three sessions, mid-month only, month-end
  only, without FOMC holds): no development t above 0.3. Placebo (Wednesday holds in other weeks):
  no difference in development; +1.1 to +2.1 bp in validation (Welch t 0.6 to 1.3).
- **Status.** `rejected`, use none, stage *in review*; Grok and Antigravity pending; the holdout
  (2023-01..2026-11-20) declared and not run.

## 2. Verification (errors found, with file:line; effect on verdict)

What I did (scripts, outputs and the list of checks written before they were run are in
`INV-1_work/`):

- **Re-run.** `claude/study.py` unchanged except the line that locates the repository: 550 result
  fields, one difference (the code hash, because of that line); `holds.csv` byte-identical.
- **Independent implementation** (`independent.py`: my own marks, grid, clusters, sizes, entry, exit,
  overlap, month-end cutoff, cost). The same 277 holds with the same entry and exit dates; unit gross
  equal to the committed ledger to its three-decimal rounding; development net +0.0086 (t 0.018),
  validation −0.803 (t −0.98).
- **Codex's code** read (clusters, sizes, plans, clock, causality checks), not re-run: its H1
  numbers equal mine except for the one hold in item 1.
- **Causality.** A mark uses bars of 14:00-14:59 on its own session; a cluster uses only auctions
  dated before the settlement; the size uses the median of earlier clusters; a hold's return starts
  after the entry mark and never spans two contracts (no hold contains a roll). Both studies'
  future-corruption checks cover prices and auction rows; Claude's has positive controls.
- **Costs and kill rules.** Two orders at the desk's cost at USD 3k DV01 scaled by w, as the
  registration says. Charging each order at its own size moves the means by 0.002 bp. Cost is 0.03 bp
  a hold against a gross of zero: it decides nothing. Kill 1 and kill 2 both fire; `rejected` is the
  right verdict and no holdout is due.
- **Source.** I read the paper's text (March 2024 revision). Table 7: +3.225 bp (s.e. 0.652) of
  next-week 10-year excess return per USD 1bn of issuance-driven inventory, 1990-2020. Table 10,
  panel B (per USD 1bn bought by dealers at auction): 4.64 before the crisis, 7.22 in 2007-2009,
  0.461 (s.e. 1.193) in 2010-2014 and 0.922 (s.e. 1.460) in 2015-2020. The review's reading is right.

Errors and weak points (paths under `research/signals/INV-1/`). None changes the verdict.

1. `review_r1.md:16-17`: the one validation hold on which the studies differ is not the test
   auction of 2021-12-06 (both skip it as an overlap). It is the 2020-06-30 cluster. The vendor's
   bars stop at 10:10 that day; Claude's calendar (`claude/study.py:268`, a trading day must trade to
   13:00) makes 2020-06-29 the month's last trading day and trades from its mark; Codex's
   (`codex/study.py:290`, more than 300 bars) keeps 06-30 as the last day and lists the cluster as too
   short. Validation −0.803 against −0.800.
2. `review_r1.md:31`: "With AUC-1 on watch" is stale; AUC-1 has been `rejected` since 2026-12-05.
3. Secondary 2 (tenor-matched roots) is +0.113 (t 0.27) in Claude and −0.089 (t −0.28) in Codex: leg
   shares by DV01 (`claude/study.py:370`) against shares by par (`codex/study.py:377`). The
   registration (`README.md:95`) allows both. The review's "no t above 0.3" holds.
4. The placebo differs between the studies (+0.04 against +0.28 in development, −2.93 against −1.86
   in validation) because `README.md:52` leaves the week rule open; Codex's placebo holds share
   return intervals with H1 in 109 of 166 development cases. The validation gap in favour of H1 is
   noise in the placebo (2022): my daily control in section 3.3 puts it at −0.02 bp.
5. `README.md:17-22`: "the week after coupon settlement" is this project's translation. The paper
   dates issuance by auction date and its position data include when-issued positions, so its
   "following week" starts after the auction week. Neither report says so. Tested in section 3.3
   (D2): nothing was lost.
6. Order of registration: the README commit and the first results commit are 14 minutes apart (the
   same class as results-audit M7; INV-1 is not in its list). The local run folder shows Codex was
   dispatched seven seconds after the registration commit; nothing in git shows it. A rejected study
   raises no incentive question.

## 3. Was the idea tested in its best form? (mechanism, literature, missed versions)

### 3.1 What killed it

Not cost (0.03 bp), not the size rule (unit size gives the same answer), not one window. The gross
mean over 277 holds is −0.37 bp at unit size with a standard error of 0.71, so the 95% interval is
−1.8 to +1.0 bp. At the paper's post-2010 point estimates a cluster of the 2011-2022 size (about USD
30bn to dealers) would earn 1.6-3.3 bp; as a return to the trade the futures data exclude that
range (measured against other sessions the interval is wider, ±2.1 bp). They do not exclude an
effect below 1 bp, and nothing we could run would (section 3.5).

### 3.2 What the paper says that the studies did not use

- **The effect is a level effect.** The coefficients scale with duration (0.65, 2.08 and 3.23 price bp
  for the 2-, 5- and 10-year: roughly 0.35-0.45 bp of yield each). Outright duration is the right
  instrument; a curve or butterfly hedge removes the effect with the noise. Tenor-matched roots
  (secondary 2) add nothing, and AUC-2's long-end spread found no tenor-specific part after 2011
  that cleared its bar.
- **Dealers' own compensation is gone, and the paper says why.** Table 11: a higher investment-fund
  share at an auction lowers the five-day post-auction appreciation; funds took the place of dealers.
  Our calendar: the primary-dealer share of nominal coupon awards was 46% in 2010-2012, 34% in
  2013-2018, 21% in 2019-2022, 14% in 2023-2024 and 10% in 2025-2026; the average dealer award per
  settlement fell from USD 40bn to 17bn while issuance grew.
- **Published dealer positions add no signal.** The non-issuance part of position changes moves
  prices in the same week only (the lagged coefficient is −0.25, s.e. 0.34), and the data appear
  with a one-week lag. A study on the weekly position release has nothing to predict with.
- **The paper's own daily table places the 10-year effect where INV-1 looked.** Table 8 (adjusted
  for day of month): the 10-year yield is higher one to three days after its auction and lower from
  day six, which for a mid-month auction is roughly the week after settlement. For the 2- and
  5-year the post-auction days are the turn of the month, which EOM-1 owns.

### 3.3 Four checks (five specifications) declared before they were run (seen windows; unit size, gross)

Bar fixed beforehand for "worth a registration": pooled 2011-2022 NW t ≥ 2.0 and the predicted sign
in both windows. Logged in `INV-1_work/trials_review.jsonl`.

| check | development | validation | pooled | bar |
|---|---|---|---|---|
| D1a slope on I / median (bp per s.d.) | −0.12 (t −0.15) | +0.10 (0.07) | −0.21 (−0.31) | fails |
| D1b slope on the dealer-share surprise (bp per s.d.) | −0.63 (−0.87) | −0.78 (−0.67) | −0.62 (−1.02) | fails, wrong sign |
| D2 mid-month: last auction to exit, minus drift (139 holds, 7.6 sessions) | +0.55 (0.45) | +0.92 (0.41) | +0.68 (0.61) | fails |
| D3 holds entered in high realised volatility, minus drift (100 holds) | +2.25 (1.79) | −2.62 (−1.19) | −0.09 (−0.07) | fails |
| D4 hold sessions against all other sessions, × 5 (HAC, month-end controlled) | +0.04 (0.03) | −0.02 (−0.01) | +0.02 (0.02) | fails |

- D1 is the paper's own test (a slope, not a level): no relation; by tercile of the size ratio the
  means are −1.2, +1.0 and −0.9 bp.
- D2 answers the timing objection. The sessions between the last auction and settlement earn +0.46
  bp (t 0.64) for mid-month clusters. For month-end clusters they earn +1.69 bp (t 3.0, positive in
  both windows), but those are the last two or three sessions of the month: once a month-end
  indicator is in the daily regression, the whole auction-to-exit hold is worth −0.7 bp (t −0.5).
  It is EOM-1 again, as REF-1 was, and adds no session EOM-1 does not already hold.
- D4 replaces both placebos with every other session: zero in both windows.

### 3.4 Versions considered and set aside

- **Entry at the auction** (the paper's clock; Lou, Yan and Zhang's rebound): D2 above; AUC-1
  (intraday) and AUC-2 (multi-day, with the rebound as secondary 1) cover the rest; both were
  reviewed as PASS in this round.
- **Conditioning on the auction result**: D1b; AUC-1's registered conditioner (dealer share above
  the previous six) held in development and vanished in validation.
- **A stress state**: D3. Any narrower state (quarter ends, crisis months) leaves a handful of
  events a year.
- **A hedged or relative-value form in futures**: removes a level effect (3.2).
- **The issue itself in cash or when-issued against futures**: the paper's instrument. We hold no
  cash data by security; it would be a different family (on-the-run premium, financing), not INV-1.
- **Bills**: dealers still take about 60%, but the paper's post-2010 bill coefficients are at most
  0.01 bp per USD 1bn and no future carries the exposure.

### 3.5 Power of the only clean window

The 2023-01..2026-11-20 window is unspent for this family (other holdouts read some of its ZN
prices for other questions). It holds 98 clusters. With 11.5 bp of noise per unit hold the standard
error is 1.16 bp: 2.3 bp is the smallest effect detectable at t = 2, and under no effect at all a
t ≥ 1.0 gate is reached about one time in six. A 0.5 bp effect, near the top of what the seen data
leave room for, would be worth about USD 36k a year at USD 3k DV01 (USD 145 a day, annual Sharpe
0.2) and needs about 2,100 holds to confirm.

## 4. Recommendation in detail (PASS reason)

1. **No gross effect in eleven and a half years of futures data**, by level, by slope, by timing,
   by state and against every other session. Three implementations agree.
2. **The source predicts exactly this** and names the cause; the cause has grown since the paper's
   sample ended (dealer share 10%).
3. **No better instrument exists in what we trade.** The effect is a level effect; outright noise
   cannot be hedged away; the paper's instrument (the auctioned security) is not held.
4. **No clean test could confirm what remains possible.** Section 3.5.
5. **The prize is small**: at best a Sharpe-0.2 sleeve that is long ZN on about half of all
   sessions, the same direction as EOM-1 and FOMC-1.

What follows:

- Remove INV-1 from `pending_studies.toml`: no Grok or Antigravity study. A fourth and fifth copy of
  a gross null cannot change it.
- Close it: `FINAL.md`, `decision.json` (stage closed, verdict rejected by kills 1 and 2, use
  none), registry and page. Record the holdout as declared and never run; it stays unspent.
- Correct `review_r1.md` (section 2, items 1 and 2); add the five review trials to the ledger.
- With AUC-1, AUC-2 and REF-1, the auction and settlement supply family is closed in futures at
  every horizon tested. OPS-1 (official purchases, the demand side) and SUP-1 (duration supply at a
  monthly horizon) are different questions and are not touched by this.

## 5. Confidence and what would change my mind

About 95% that the effect today is below the 1 bp a hold the rule's gates were built to detect, and
about 85% that it is below 0.5 bp; above 95% that no study on data we hold would establish an effect
of the size still possible. The PASS rests on the null, the documented cause and the missing power
together, not on proof that the effect is exactly zero.

I would look again if:

- the primary-dealer share of coupon awards returned above about 35% for several quarters, or
  auctions were visibly hard to place in a period of stress, **and** the next 50 or more settlement
  holds averaged above 2 bp;
- daily prices by security (on-the-run, when-issued) arrived: the compensation of the issue itself
  against futures is a different and less noisy trade, to be registered under its own family;
- an error were found in my implementation. It matches two independent studies hold by hold, so I
  think this unlikely.
