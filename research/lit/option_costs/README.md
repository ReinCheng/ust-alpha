# Treasury futures option costs (2026-12-07)

Grok (grok-4.7, xhigh) read the CBOT rulebook (chapters 19A `OZN` and 20A `OZF`), the cabinet
advisory RA 2101-1, the CBOT fee workbook effective 2026-12-01, the NFA assessment FAQ, one large
FCM's published commission page, CME's 11 November 2026 Treasury market overview and the 2025
volume press release. No account, trial, terms gate or purchase. Cards:
[grok/cards.md](grok/cards.md); every URL opened: [grok/sources.md](grok/sources.md). Checked by
Claude for leaks and unsupported claims before intake.

What it says, in short:

- **Tick.** `OZN` 1/64 of a point (USD 15.625 a contract). `OZF` half of 1/64 (USD 7.8125) today;
  it was 1/64 in 2007 and the date of the cut was not found. A 25 November 2026 settlement-precision
  notice halves the `OZN` settlement step; whether trading in half ticks has started is not verified.
- **Bid-ask width of an at-the-money option: not found** anywhere public, for any expiry, year or
  time of day. This is the one number that sets the cost, and it is an assumption until the desk or
  a quote sample supplies it.
- **Fees per contract per fill** (non-member, no volume tier): exchange USD 0.85 (matched column,
  not a labelled cell) + NFA USD 0.01 + one FCM's published USD 0.85 = **USD 1.71**; exercise or
  assignment adds USD 0.55. An equity-member path would charge USD 0.23 instead of 0.85.
- **Exercise.** American style; premium paid in full. Quarterly, serial and Friday weeklies are
  classified on the 14:00 Chicago futures settlement of the last trading day (strictly in the money
  is exercised); Monday-Thursday weeklies stop at that settlement and exercise at-the-money calls.
  Early-exercise frequency at the money was not found.
- **Margin** for a short ATM straddle: not found on a public page (needs the SPAN array).
- **Size.** The 10-year option complex traded about 971k contracts a day in 2025; on 2026-11-11 one
  front strike held 120-140k contracts of open interest. A position of a few hundred contracts is
  small next to that. Vega per contract was not found, so a vega size is not yet a contract count.

## Proposed cost ID for option studies (to be fixed in `PROCESS.md` by the first pre-registration)

`opt-v1` (decision): per option contract per crossing, **two ticks of that option at the trade
date's tick** plus USD 1.71 in fees; an option held to expiry pays no exit crossing but pays the
exercise line (USD 0.55) when it finishes in the money, and the futures that exercise delivers are
closed at `desk-v1`. Delta hedges in futures pay `desk-v1` per order. Because the `OZF` tick cut
date is unknown, `OZF` uses 1/64 for every year (the conservative reading). Stress `opt-v1.5`: three
ticks per crossing. Both are suggestions from a minimum legal tick, not a measured width: a study on
them is a research result until the desk confirms the at-the-money width.

Open questions for the owner and desk: Treasury futures options are not on the tradable list in
`AGENTS.md` (SOFR options are); the desk's at-the-money width in `OZN` and `OZF` by expiry; the
desk's fee tier.
