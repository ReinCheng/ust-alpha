# DR#41 claim check (Grok, 2026-12-07)

Checked against pages opened on 2026-12-07. The object is Claude's note
`research/lit/gemini_app/stir_rules_2026-12-07.md`, the six items named in
the brief. No account was created and no terms page was accepted. A number
is used only if it rendered on a page that opened. Quotes are the source's
words and are under fifteen words.

The Bank of Finland PDF and the Oxford journal PDF for Sihvonen did not
open (a bot wall, and the journal is subscriber-only). The econstor copy of
BoF DP 15/2021 returned a bot check and no article text. Table images in
Schmeling, Schrimpf and Steffensen did not extract as numbers; the prose
around those tables did.

## 1. Kurth, Eisler, Rej and Bouchaud, arXiv 2607.01550

**Verdict: PARTLY.**

The paper exists. The large-tick versus small-tick split, the post-break
large-tick band 1.0–1.2, the pre-break large-tick cluster around 1.4, and
the absence of a single-contract Sharpe are in the text. The paper does not
label that band "pre-cost", and it does not report a rates-only or STIR
Sharpe.

Jutta G. Kurth, Zoltan Eisler, Adam Rej and Jean-Philippe Bouchaud, "Is
Trend Still Your Friend? A Microstructural Account of the Demise of
Short-Term Trend-Following", arXiv:2607.01550v1, 2 July 2026,
https://arxiv.org/abs/2607.01550 and the HTML text
https://arxiv.org/html/2607.01550v1. The HTML banner also prints 24 August
2026; the identifier line is v1, 2 July 2026.

What the paper says:

- Universe and clock. About 100 liquid futures, daily settlement, 1995–2025.
  Four sectors: commodities, equity indices, currencies, and "government
  bonds/yields". Appendix A lists 101 names. Bond futures are in that list
  (2-year, 5-year and 10-year US notes, US bond, ultra bond and ultra note,
  Schatz, Bobl, Bund, Buxl, gilts, JGB, Australian 3-year and 10-year, and
  other government contracts). Eurodollar, SOFR and Fed funds futures are
  not in the list.
- Signal. An EWMA crossover, fast scale τ and slow scale 4τ, with τ in
  {5, 10, 20, 50} days. The position is volatility-scaled. The "equal-risk"
  book is π = s / σ. A second book is liquidity-weighted.
- Pooled book, all contracts. Table 1, Sharpe of EWM-τ-4τ. For τ = 5:
  0.84 in 1995–2009 and 0.12 in 2009–2025 (bootstrap standard errors 0.27
  and 0.24). Slower signals fall by less: τ = 50 is 0.70 then 0.40.
- Tick-size split. Post-2008, small-tick trend PnL "has collapsed" at every
  horizon. Large-tick cumulative PnL "continues to accrue". Figure 11:
  pre-break Sharpes "cluster around 0.8 for ST and 1.4 for LT". Post-break,
  small-tick Sharpes are "essentially zero" and large-tick Sharpes "remain
  in the range 1.0–1.2". That is the equal-risk book. The paper dates the
  break to 2008/09. Table 1's second window is explicitly 2009–2025. Figure
  11 says "post-break" and does not restate those years in the caption text.
- Why "rate futures" is only partly right. Equity indices and FX cluster in
  the small-tick tier. "YLD and most CMD" cluster in the large-tick tier.
  The 1.0–1.2 figure is that mixed large-tick basket, not a rates sleeve.
  By sector, fast trend "has effectively vanished for IDX and FXR, while
  YLD and CMD show no appreciable degradation." No Sharpe is printed for
  the YLD sector alone. One sentence says "interest-rate futures
  electronified early but did not degrade." That is a CME pit-versus-Globex
  comparison, not a Sharpe.
- Single names. No per-contract Sharpe table was in the text. The only
  "per-instrument Sharpe" phrase cites Quantica Capital, not this paper's
  own contracts. No Eurodollar, SOFR or Fed funds result is reported.
- "Pre-cost". The 1.0–1.2 sentence does not say pre-cost. Sections 3 and 5
  report Sharpe ratios of the settlement-price portfolios. A separate
  square-root impact calculation, at a 1% participation rate, gives a
  Sharpe drag of "roughly 0.1". The zero-lag check says fast performance
  "still remains flat" "even without costs". That sentence is about the
  pooled fast book, not a label on the large-tick 1.0–1.2.

## 2. Sihvonen, yield curve momentum

**Verdict: PARTLY.**

The article and the discussion paper exist. The t statistics 3.01, 3.70 and
1.99, the conditional Sharpes 0.83 and 0.82, and the 1971–2019 sample are
in an author draft of this project that opened. The Review of Finance PDF
and Bank of Finland DP 15/2021 PDF did not open, so those two files were
not read line by line.

Markus Sihvonen, "Yield curve momentum", *Review of Finance* 28(3), May
2024, pages 805–830, published 10 February 2024,
https://doi.org/10.1093/rof/rfae003. The journal's public companion page,
https://revfin.org/yield-curve-momentum/, states the figure sample "is from
August 1971 to December 2019." Bank of Finland Research Discussion Paper
15/2021 is the working-paper version
(https://publications.bof.fi/handle/10024/48148). The handle page says a
revised file was uploaded on 12 December 2022 and that the paper was
published in the Review of Finance in 2024.

Numbers below are from Markus Sihvonen, "Yield Curve Momentum", conference
draft dated 12 April 2022, FoFI 2022,
https://wp.lancs.ac.uk/fofi2022/files/2022/08/FoFI-2022-018-Markus-Sihvonen.pdf.
It is the same project. It is not the typeset journal.

What that draft says:

- Sample and instrument. End-of-month zero-coupon US Treasury yields from
  Liu and Wu (2020), August 1971 to December 2019. Maturities are 1 to 10
  years, plus the 1-month bill. Excess returns hold maturity constant by
  rolling the bond each month. This is not a futures backtest. The draft
  says it ignores the volatility scaling used by Moskowitz, Ooi and
  Pedersen.
- One-month lag, Table 1. Regression of next month's excess return on the
  same bond's past excess return. Newey-West t statistics. One-month
  lookback slopes: 1-year β 0.19, t 3.01; 2-year β 0.18, t 3.70; 10-year
  β 0.09, t 1.99. The 3-month, 6-month and 12-month lookbacks in the same
  table have t statistics below 2 at every maturity printed (the largest
  12-month t in the extract is 1.54, on the 3-year).
- Where the return sits. Table 2, mean excess return in percent per month,
  and the annualised Sharpe of that sample. After a positive past month,
  the 1-year Sharpe is 0.83 and the 2-year Sharpe is 0.82. After a negative
  past month those Sharpes are 0.26 and 0.04. Means after a positive month
  are 0.09, 0.17 and 0.26 percent at 1, 2 and 3 years. Means after a
  negative month are 0.04, 0.01 and 0.00. The 1-year negative-month mean is
  not zero. The draft says the ratios "are substantially higher following
  positive rather than negative" months, and that short-maturity Sharpes
  are "over 0.8" after a positive month. The conditioning variable is the
  sign of the past excess return. The draft attributes the pattern mainly
  to autocorrelation in yield changes, so a positive bond month is, in that
  account, a falling-yield month. The table itself is cut on the return,
  not on the yield change.
- These Sharpes are full-sample moments of excess returns. No commission or
  futures slippage is subtracted. The companion page says the pattern "can
  be profitably exploited e.g. using futures contracts." No futures P&L
  table was in the draft pages that rendered.

A related figure in Claude's note, about 8.5–9 rate bp a month on 1–3 year
bonds, is not how Table 2 is printed. The positive-month means are 9, 17
and 26 bp of excess return per month at 1, 2 and 3 years.

## 3. BIS Working Paper 1195 (2024)

**Verdict: VERIFIED.**

The reversal claim matches the paper's post-GFC window and its own
description of tightening shocks. The object is Treasury yields in a weekly
local projection, not a futures trading rule.

Tobias Adrian, Gaston Gelos, Nora Lamersdorf and Emanuel Moench, "The
asymmetric and persistent effects of Fed policy on global bond yields",
BIS Working Papers No 1195, July 2024 (draft date 26 June 2024),
https://www.bis.org/publ/work1195.htm and
https://www.bis.org/publications/working-paper-1195-asymmetric-and-persistent-effects-fed-policy-global-bond-yields.pdf.

What the paper says:

- It extends Brooks, Katz and Lustig (2020), which it names as the
  "Post-FOMC announcement drift". Pre-GFC, using Kuttner target surprises,
  June 1989 to November 2007, yields rise in a hump and peak "after about
  ten weeks or 50 trading days." The paper says that pre-GFC persistence
  "is driven entirely by tightening shocks."
- Split used for the break. Pre-GFC is January 1995 to November 2007.
  Post-GFC is "January 2010 until November 2021". The 2008–09 window is
  left out on purpose. The baseline sample stops in November 2021 so that
  a 50-week horizon uses the same surprises; the Nakamura-Steinsson series,
  updated by Acosta, runs through September 2022.
- Post-GFC tightening. "Following a brief initial increase, yields and term
  premiums persistently fall following tightening shocks in the post-GFC
  sample." The abstract says post-GFC tightening shocks "only have
  transitory positive effects on yields, which reverse later." The same
  sign flip is reported for advanced-economy and emerging-market sovereign
  yields. Emerging-market yields are estimated only on January 2010 to
  November 2021.
- Design. Weekly local projections of 2-year and 10-year Treasury yields,
  and of an expected-rate and term-premium split from Adrian, Crump and
  Moench. The shock in the long sample is the Nakamura-Steinsson factor:
  the first principal component of changes, from 10 minutes before to 20
  minutes after a scheduled FOMC announcement, in fed funds and Eurodollar
  futures. Horizons run to 50 weeks. Newey-West standard errors. This is
  not a Sharpe, and it is not a holding-period return on SR3, SR1 or ZQ.

## 4. Winton Capital, December 2013

**Verdict: VERIFIED.**

Jonathan Duke, David Harding and Kate Land, "Historical Performance of
Trend Following", Winton Capital Management working paper, December 2013.
Opened at https://www.trendfollowing.com/whitepaper/d.pdf. The file is a
copy hosted by Trend Following; the title page says Winton Capital
Management, December 2013. Seven pages.

What the paper says:

- Book. Front contract of 20 futures, equal risk, 1 January 1984 to 31
  October 2013. Eurodollar is one of the twenty, together with the 10-year
  note, Bunds and JGBs. The printed Sharpe is the portfolio, not
  Eurodollar alone.
- Rule. An EWMA crossover. Fast, medium and slow have turnover of 1, 6 and
  13 weeks. Positions are scaled by a 20-day volatility estimate. They
  trade every day.
- Table 2, "Ten year gross SR". Fast: 1.85 in 1984–93, 0.85 in 1994–2003,
  0.00 in 2004–13. Medium: 1.54, 1.18, 0.70. Slow: 0.95, 0.94, 0.57. The
  fast change has t 4.2 and p below 0.01%. Over the full thirty years the
  Sharpes are 0.87, 1.12 and 0.81, volatility about 10.5%. The paper says
  the fast book is "flat since 2004".
- Gross. "In this study we focus on gross performance." The simulations
  omit "transaction costs", fees and interest, and they use no risk-free
  benchmark in the Sharpe. A sign-of-past-return variant gives a fast
  Sharpe of 1.38, 0.39 and 0.01 over the same three decades. That check is
  not the 1.85 figure.

## 5. Schmeling, Schrimpf and Steffensen

**Verdict: PARTLY.**

The paper is real, the asymmetry is in the text, and the sample stops in
September 2021. The coefficient −1.77 did not appear in the extracted
text. Nothing opened re-estimates the relation on 2022–23.

Maik Schmeling, Andreas Schrimpf and Sigurd A. M. Steffensen, "Monetary
policy expectation errors", *Journal of Financial Economics* 146(3),
December 2022, pages 841–858, https://doi.org/10.1016/j.jfineco.2022.09.005.
The same paper is BIS Working Paper 996, January 2022 (version 24 January
2022), https://www.bis.org/publ/work996.htm. Text opened:
https://www.bis.org/publications/working-paper-996-monetary-policy-expectation-errors.pdf
and the City repository copy
https://openaccess.city.ac.uk/id/eprint/30048/8/MPE_SSS_JFE.pdf.

What the paper says:

- Instrument and sample. Fed funds futures and US overnight index swaps.
  Futures prices from Bloomberg back to 1990; the contract has traded since
  October 1988 and the first two years are dropped. OIS from December 2001.
  Both series end September 2021. Fed funds results use horizons of 3 and 6
  months. OIS uses 3, 6, 9 and 12 months. Monthly, end of month. The excess
  return is the futures or swap rate minus the realised short rate, so the
  unit is a rate, not a price.
- Equity predictor. Future excess returns are regressed on the current
  S&P 500 excess return. "A monthly ten-percent drop in stock returns
  predicts excess returns" on these contracts "of up to 19 basis points",
  "across all contract horizons." That sentence is the largest magnitude
  printed in the prose. It is 1.9 bp of excess return per 1 percent drop if
  read linearly, and it says "up to", so it is not pinned to the 3-month
  contract. The slope tables are marked "TABLE 4 ABOUT HERE" and did not
  extract as cells. The string 1.77 was not in the text layer.
- Asymmetry. "Rising stock returns do not contain any predictive power."
  The split regression: "positive stock market movements have no relation
  with future excess returns", while negative stock returns do. The slope
  on negative stock returns is negative: when stocks fall, subsequent
  excess returns rise, because the funds rate comes out below the rate
  locked in the futures. That is the paper's sign. A printed slope of
  −1.77 was not found.
- 2022–23. The sample ends September 2021. The paper contains the 2008 and
  March 2020 episodes. It does not contain the 2022–23 hiking cycle. No
  later page opened in this check re-estimates this regression on 2022–23.

## 6. Time-series momentum on Eurodollar or SOFR futures after 2009, by pack

**Verdict: NOT FOUND.**

No page opened reports a time-series momentum result on Eurodollar or SOFR
futures after 2009, split by contract position (whites, reds, greens), with
a Sharpe, a t statistic or a return.

What was opened, and why it does not fill the gap:

- Kurth, Eisler, Rej and Bouchaud (2026), Appendix A. The 101-name list
  includes government bond futures and does not include Eurodollar, SOFR or
  Fed funds. The post-break 1.0–1.2 Sharpe is a large-tick basket, not a
  STIR pack.
- Sihvonen (draft 12 April 2022; journal 2024). Monthly zero-coupon
  Treasuries, 1971–2019, not futures packs.
- Winton (December 2013). Eurodollar is one of twenty futures in a
  portfolio Sharpe through October 2013. No Eurodollar line, and no white,
  red or green split.
- Schmeling, Schrimpf and Steffensen (2022). Fed funds futures excess
  returns predicted by the S&P 500, horizons of 3 and 6 months, sample
  through September 2021. That is a predictive regression for policy-rate
  expectation errors, not a trend rule and not a pack.

Searches for Eurodollar or SOFR time-series momentum by whites, reds or
greens did not return a paper whose abstract stated that design. Moskowitz,
Ooi and Pedersen, "Time series momentum", *Journal of Financial Economics*
(2012), showed up in search snippets as a 58-futures study through December
2009. That full text was not opened here, and a sample that ends in
December 2009 is outside the requested window.
