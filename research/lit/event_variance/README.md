# Event variance premium in Treasury and STIR options (2026-12-07)

Grok 4.7 read Wright (NBER 28306, 2020; published in the Journal of Time Series Analysis 2025),
Bauer, Lakdawala and Mueller (FRBSF WP 2019-12, Economic Journal 2022), Choi, Mueller and Vedolin
(Review of Finance 2017), Beber and Brandt, Ederington and Lee, Londono and Samadi, two CME weekly
option articles and wire reports of the 2022 CPI days (`grok/cards.md`; every URL in
`grok/sources.md`). Purpose: the evidence for EVP-1 (sell a one-day ATM straddle on the 10-year
weekly option before each payroll Friday and FOMC Wednesday). Claude's reading follows.

## What the evidence says

1. **The "t 4.3" in our queue note is our own arithmetic**, Wright's Table 5 cell for the 10-year on
   employment days (0.077 / 0.018). Wright prints standard errors, not t-statistics, and his paper
   is not a trade: night-before implied variance against five-minute realised variance on the expiry
   day, gross, unhedged, 2011-2020 (FOMC 2017-2020). The 10-year FOMC cell is 0.031 (ratio 2.07).
2. **Sign.** Equation (4.2) in the NBER PDF is written as realised minus implied, which would make a
   positive coefficient a loss to the seller; the prose says the premia are positive and that about
   half of the event-day rise in implied variance is premium, which only fits implied above realised.
   Table 2 / Table 5 ratios (0.47 FOMC, 0.33 employment) match the prose. Claude reads the prose and
   the tables as the paper's claim (sellers earn it) and the equation as a typesetting slip; this is
   unverified until the journal version or the code is read. EVP-1's test is one-sided for the
   seller either way, so the doubt changes the prior, not the test.
3. **Size against cost.** Table 2 says the 10-year employment night carries extra implied variance
   of 0.233 (price variance, percentage points), and Table 5 says about a third of it (0.077) is
   premium. In standard deviation terms the event adds about 0.5% of the futures price (half a point), of which the
   seller keeps a share worth a few ticks of a straddle priced around 30-40 ticks (one 2016 quote:
   the week-1 ATM ZN straddle about 31-33 ticks, pre-payroll straddles averaging about 40). The
   decision cost (`opt-v1`, 2 ticks a leg, 4 on the straddle) is of the same order as the premium; the
   measured width (`opt-m1`, half a tick a leg) is well below it. EVP-1 therefore lives or dies on
   the cost, and must report both.
4. **The strongest trade evidence is in Eurodollar options.** Bauer, Lakdawala and Mueller sell ATM
   Eurodollar straddles from the close before each scheduled FOMC to the close of the day: short
   Sharpe 1.4-2.2 (ED1-ED6, 197 meetings 1994-2020 without 2007-2009, t about 7-11, gross, not
   delta-hedged), but a quoted spread of 0.5-1.0 bp would "eat up most of the returns". This is
   direct support for an FOMC-day short straddle on SOFR options (a VRP-2 variant), where our own
   spread measurement (Codex STIR brief, item 7) decides whether anything is left.
5. **No evidence** for CPI days in Treasury options, for SOFR options, for a delta-hedged event
   straddle net of costs, or for the history of the option bid-ask before 2025. The 2022 CPI days
   (10-year yield +6 bp on 13 September, +14 bp on 13 October) are the known event losses; no option
   P&L of them was found.

## Consequences for the queue

- EVP-1 (ZN weeklies, payroll and FOMC): pre-register with Wright as the source, the seller's sign as
  the hypothesis, `opt-v1` deciding and `opt-m1` reported; about 186 payroll and 59 FOMC events
  2011-2026 with a same-day expiry in the chain. Use still waits on the owner's answer about Treasury
  options.
- VRP-2 (SOFR options; dropped 2026-12-07, options on futures are not tradable): add an FOMC-day short straddle family next to the monthly rule, after the
  STIR chain and the SOFR spread measurement exist. SOFR options are on the desk's tradable list.
