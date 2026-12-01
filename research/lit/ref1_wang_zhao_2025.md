# Wang and Zhao (2025), pre-refunding gains: details for REF-1 (Grok, 2026-12-01)

Grok's reading of the 16 July 2025 draft (https://chenwang.one/files/pretra.pdf); brief `research/briefs/ref1_paper_details.md`. Key point for any futures test: the TRA is the **Monday 15:00 ET borrowing-estimates release**, the pre-TRA day is the trading day before it (usually Friday), and the effect weakens with end-of-month controls (overlap with EOM-1).

The Treasury Refunding Announcement date in Wang and Zhao (16 July 2025 draft) is the Monday primary release of marketable borrowing estimates, typically at 3:00 p.m. ET. It is not the Wednesday 8:30 a.m. ET financing statement. The pre-TRA result is the full CRSP trading-day return on the previous trading day, usually Friday. Reported basis points in the main tables are price returns, not yield changes.

Source read: the 16 July 2025 PDF at https://chenwang.one/files/pretra.pdf. Printed page numbers are not preserved in the text extraction, so citations below are by section, table, and figure. SSRN 4764295 (https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764295) was opened only for the abstract and the 18 July 2025 revision date. A later 30 August 2026 conference file was not used.

## 1. Which release is the TRA, and what is the pre-TRA day?

Section 2 defines four events in each refunding cycle. The event they study is the third.

The **Primary Release** of marketable borrowing estimates is “typically released on a Monday between the first and second months of a quarter at 3 PM ET.” The authors write: “This announcement is our main focus, and we define the Treasury Refunding Announcement date as the date of the Primary Release for the remainder of this paper” (§2, item 3). Section 3.1 repeats that dates are hand-collected from the press release of each primary release, from Q4 1991 (the earliest “Quarterly Refunding Financing Estimate” on the Treasury site) through Q4 2023: 129 dates, listed in Table 1. They are “typically” on that Monday. The paper does not say every date is a Monday.

The Wednesday release is a different event. The **Secondary Release** is “on the Wednesday at 8:30 AM ET (two days after the primary release)”: TBAC presentations and minutes, a revised auction schedule, and the finalized maturity mix (§2, item 4). The paper never uses 9:00 a.m. The maturity mix is not set until after the Tuesday TBAC meeting, so it is not available in the pre-TRA window (footnote 13).

The pre-TRA day is the trading day before that primary-release date. In equation (1) (§4.1), `1(pre-TRA)`, `1(TRA)`, and `1(post-TRA)` equal one “on the day before, the day of, and the day after a TRA.” Because most TRAs are Mondays, “the pre-TRA day is typically a Friday” (§4.1). The sample is a trading-day panel (Table 3, N = 8,061), so “the day before” is the previous CRSP trading day, not a calendar Sunday. The main coefficient is that day’s full CRSP daily return. The paper does not define it as a close-to-close clock, a futures settlement, or an intraday sub-window.

The intraday exercise is separate (§4.3, Figures 1 and 5). Cumulative returns are built inside New York hours, 07:30–17:00 ET, on the pre-TRA day, the TRA day, and the post-TRA day. The gain is described as starting shortly after New York trading begins and reaching “over 12 basis points” for the 10-year by that day’s close (introduction and Figure 1).

## 2. What returns are these?

Three different objects appear. The headline numbers are the first.

**Main returns (Tables 2–3, 5–12).** CRSP US Treasury Database, Fixed Term Indexes file, maturities 1, 2, 5, 7, 10, 20, and 30 years. Characteristics come from the Issue Descriptions and Daily Time Series file (§3.2). Sample Q4 1991–Q4 2023. These are daily index returns in basis points: equation (1) says `ret_t` is “the daily return on these bonds, measured in basis points.” Table 2 Panel A, pre-TRA means: 10-year 12.62 bps (SD 43.15, N = 129) and 30-year 24.33 bps (SD 84.44, N = 129). Other days: 10-year 1.82 bps (SD 45.59, N = 7,933) and 30-year 2.07 bps (SD 90.28). The paper does not say on-the-run, does not use a Bloomberg bond index for these returns, and does not state the quote time or whether the CRSP close is a bid. It also does not say whether the CRSP return is clean price, dirty price, or coupon-inclusive. Section 4.1.1 treats accrued interest as a reason to check yields separately, which implies the CRSP return is not a pure price change.

**Yield changes, a check, not the main return.** Gürkaynak, Sack, and Wright (2007) constant-maturity zero-coupon yields from the Federal Reserve Board. Table 2 Panel B is “Daily Yield Changes (bps)”: pre-TRA 10-year −1.54 (SD 5.75) and 30-year −1.71 (SD 5.88). These are yield changes in yield basis points. Kim and Wright (2005) term premia are a third series (§3.2, Table 4 Panel B).

**Intraday prices.** Tradeweb Market Data from Datascope, minute-level dealer bid and ask quotes for 2-, 5-, 10-, and 30-year Treasurys, 2006–2023 (§3.2). Not transactions. Price is the mid-quote, “the midpoint of the closing bid and ask” each minute. “The return [is] the percentage change in prices.” Figures 1 and 5 plot that percentage price change, scaled so that the text can call a move of about 0.12 percent “over 12 basis points.” Window: 07:30–17:00 ET (§4.3, following Fleming 1997 and Adrian, Fleming, and Vogt 2023). Figure 1 is the 10-year only. Figure 5 is the 5-, 10-, and 30-year.

ETFs (SHY, IEI, IEF, TLH, TLT, TIP, and some credit ETFs, plus SPY) are a tradability check from CRSP (§3.2, §4.1.2, Table 5). They are not the main sample.

## 3. Table 2 and the main regression

Table 2 has no regression and no t-statistics. It is means, standard deviations, and ranges. The t-statistics of those pre-TRA means are printed later, in brackets, in Table 6: full sample 10-year 12.62 [3.32] and 30-year 24.33 [3.27], both marked ***.

The main regression is equation (1) in §4.1, estimated in Table 3, separately by maturity:

`ret_t = α + β1 1(pre-TRA) + β2 1(TRA) + β3 1(post-TRA) + ε_t`

Dependent variable: CRSP daily return in return basis points. Sample 1991Q4–2023, N = 8,061.

The Table 3 caption, as extracted, says quantities “based on Newey-West t-statistics with optimal length are reported in parenthesis.” The parentheses behave as Newey–West standard errors, not as t-statistics: the stars line up with coefficient divided by the parenthesis, and the constant 1.82 (0.49) on the 10-year is marked ***. The paper does not print a separate t-statistic column in Table 3. Implied t-statistics below are coefficient / printed standard error.

Panel A, no fixed effects. Pre-TRA coefficient:

| Maturity | Coefficient (return bps) | Newey–West SE | Implied t | Stars as printed |
|---|---:|---:|---:|---|
| 10-year | 10.80 | 3.81 | 2.83 | *** |
| 30-year | 22.25 | 7.45 | 2.99 | *** |

The 10.80 equals the Table 2 gap 12.62 − 1.82. The 22.25 equals 24.33 − 2.08, against the regression constant 2.08 rather than the Table 2 other-day mean 2.07.

Same panel, the other two days, all unstarred. TRA day: 10-year −3.00 (3.58), implied t = −0.84; 30-year −5.80 (7.57), implied t = −0.77. Post-TRA: 10-year 2.46 (4.36), implied t = 0.56; 30-year 4.88 (8.74), implied t = 0.56.

Controls, still Table 3:

- Panel A: only the three event dummies and a constant.
- Panel B: day-of-week fixed effects. Pre-TRA 10-year 12.63 (3.95), implied t = 3.20, ***. Pre-TRA 30-year 21.21 (7.73), implied t = 2.74, ***.
- Panel C: day-of-week and end-of-month fixed effects. The end-of-month indicator is the last five trading days of the month (§4.1). Pre-TRA 10-year 9.40 (4.03), implied t = 2.33. Pre-TRA 30-year 14.78 (7.86), implied t = 1.88. Star marks on this row did not survive extraction. The text says the coefficient is “slightly attenuated” but “remains positive and statistically significant for all maturities.”

No other controls enter equation (1). Macro surprises are Table 7. Volatility changes are Table 9. Borrowing-estimate surprises are Table 8.

## 4. Subsamples and robustness

**1991–2001 vs 2002–2023.** Table 6 Panel B reports average pre-TRA returns, with t-statistics of the mean in brackets. Not the Table 3 regression.

| | N | 10-year | 30-year |
|---|---:|---|---|
| Pre-2002 | 41 | 6.48 [1.03] | 17.44 [1.61] |
| 2002–2023 | 88 | 15.48 [3.27], *** | 27.55 [2.85], *** |

Section 4.4 says returns are positive in both periods and “generally higher” after 2002. The early-period means are not starred. Also in §4.4: 5-year pre-TRA return rises from 4.6 bps to 10.0 bps. Table 6 prints 4.55 [1.10] and 9.97 [3.66].

**Post-2015 returns.** Not stated. No post-2015 return split. The only 2015 cutoff is Bloomberg News Trends attention, 2015–2023 (Figure 8 note).

**FOMC overlap.** They do not drop overlapping days from the main regression. Section 6.1 and Table 11 Panel A interact the pre-TRA day with FOMC timing. “Near” means an FOMC announcement within five business days. Day-of-week and end-of-month fixed effects are in every column. Newey–West standard errors in parentheses.

| Pre-TRA × | 10-year | Implied t | 30-year | Implied t |
|---|---:|---:|---:|---:|
| FOMC Far | 4.40 (6.50) | 0.68 | 8.89 (11.87) | 0.75 |
| FOMC Later (FOMC after the TRA) | 3.60 (6.74) | 0.53 | 5.53 (13.96) | 0.40 |
| FOMC Earlier (FOMC before the TRA) | 23.65*** (6.15) | 3.85 | 34.63*** (12.75) | 2.72 |

The prose calls 23.7 and 34.6 bps “excess returns” and says the positive pre-TRA return is “present almost exclusively” when the FOMC falls in the preceding five business days (§6.1). Section 2.1’s “within one week” count (81 of 129 TRAs; TRA before FOMC on 45, after on 36) is a different window from Table 11’s five business days.

**Month-end.** They do not exclude month-end days. They include an end-of-month fixed effect (Table 3 Panel C, described above). Figure A.3 is cited as showing pre-TRA returns above other month-end days (§4.1). The figure’s numbers are not in the extracted text.

**TRA day, the day after, and reversal.** Section 4.1: “these excess returns do not reverse on the announcement day or the day after; the coefficients on the TRA and post-TRA indicators are statistically insignificant across all maturities.” That matches Table 3 Panel A above. Intraday, prices “remain at this elevated level” on the TRA day and the next day, “displaying no significant fluctuations around the typical 15:00 announcement time on Day 0” (§4.3). On yields, Table 4 Panel A TRA-day coefficients are positive (10-year +0.76, SE 0.46; 30-year +0.76, SE 0.48) and unstarred. On term premia, §4.1.1 says there is “no reversal on TRA days.” The extracted Table 4 Panel B TRA row is about +0.02 to +0.12 across 1- to 10-year premia, with standard errors of similar size.

**Treasury futures returns.** Not stated. No TY, US, WN, or other futures return series. The only futures object is the Choi, Mueller, and Vedolin (2017) Treasury implied volatility from at-the-money options on 10-year Treasury futures, 40-day maturity, October 1991–December 2023 (§3.2, footnote 7). Mean decline in that implied volatility is 6.8 bps on pre-TRA days versus −0.1 bps on other days, different at the 1 percent level (§5.2.1).

**Intraday figure.** Figure 1: average cumulative intraday return of the 10-year, New York hours 07:30–17:00 ET, three-day window starting the pre-TRA day, 95 percent confidence bands, 2006–2023, Tradeweb mids. Non-event days are the red line and average about zero. Figure 5 is the same design for the 5-, 10-, and 30-year. Section 4.3: the 10-year rises “over 10 bps” in the morning of the pre-TRA day and only “marginally” after that; the 30-year is “over 20 bps” by the end of the pre-TRA day. Data are minute dealer quotes, not trades (§3.2). The formal liquidity test (Table A.2) aggregates those quotes to 10-minute bid–ask spreads and quote counts, same 2006–2023 Tradeweb sample, compared with days outside the three-day TRA window.

## 5. Mechanism, and when the effect is larger

The mechanism they adopt is resolution of Treasury-market uncertainty, “particularly fiscal-related uncertainty,” before the announcement (abstract; §5.2). It is not a claim that the Treasury systematically announces less issuance than expected.

They reject leakage in §5.1. A leakage story for a positive drift would require systematically lower-than-expected borrowing. Seasonally adjusted, GDP-scaled marketable-borrowing measures have means near zero: 0.15, 0.22, and 0.17 percent of GDP (§5.1.1). Table 8 regresses the pre-TRA return on (i) the lagged estimate, known before the pre-TRA day, (ii) the forecast revision, known only at the announcement, and (iii) the current-quarter estimate. Sample 1997Q1–2023. “Nearly all beta coefficients are statistically insignificant, and all constant terms remain positive and significant.” For the forecast revision (Panel B), the 10-year slope is −0.67 (SE 2.19) and the 30-year slope is +0.46 (SE 5.66). Primary-dealer meetings, which often fall on the Thursday and/or Friday before the Monday release, do not line up with the return: the Friday before the TRA is high “regardless of whether a PD meeting is taking place” (§5.1.2, Figure A.6; meeting dates from Q1 2003).

What they do find:

- **Implied volatility.** Equation (3), Table 9 Panel A: the pre-TRA × decline-in-TIV interaction is positive. A one-standard-deviation larger TIV drop is associated with +12.7 return bps on the 10-year and +24.8 on the 30-year (§5.2.1). On pre-TRA days only (Panel B), the 10-year slope on ΔTIV is 0.70 (SE 0.20) and the 30-year slope is 1.36 (SE 0.40), both ***, after controlling for the VIX change and the Baker–Bloom–Davis EPU change. The VIX slope is negative.
- **Debt ceiling.** Debt within 1 percent of the limit, or the limit suspended (“close to ceiling,” N = 55); a ceiling change within 30 trading days after the TRA (“close to change,” N = 19); both (N = 16); neither (N = 64). Table 6 Panel D, “both”: 10-year 28.69 [2.76], 30-year 59.90 [2.77]. “Neither”: 10-year 11.92 [2.01], 30-year 22.06 [1.89]. The introduction’s “60 basis points” and “nearly triple” matches 59.9 versus 22.1 (§5.2.2, Figure 7).
- **Budget-forecast dispersion.** Bloomberg ECFC survey of the federal budget balance, interquartile range, 2007–2023 (Table 10). The pre-TRA interaction with the drop in dispersion is strongest at the long end. For the change from the day before the pre-TRA day to that day, the 30-year interaction is 251.76 (SE 94.88), ***; the 10-year interaction is 98.77 (SE 48.03) and is not starred in the extract.
- **Other states in Table 6, not a regression.** Larger in deficit years than surplus years (30-year 28.26 [3.54] vs −3.40 [−0.17]), at the zero lower bound (30-year 47.77 [2.15] vs 17.84 [2.49]), when the GSW 10-year minus 2-year curve is upward sloping, and in Q1 (30-year 45.93 [3.74]). Weaker in recessions (30-year −16.67 [−0.45], N = 10), when the curve is downward sloping (N = 10), and in Q2 (30-year −7.83 [−0.51]).
- **FOMC sequence.** Stronger when the FOMC has already spoken within the prior five business days (Table 11, section 4 above). Within monetary-policy stance (Table 11 Panel B), the pre-TRA coefficient when the latest decision was no change is 13.95 (SE 4.64) for the 10-year and 22.13 (SE 9.56) for the 30-year. Interactions with a hike or a cut are negative and unstarred; after a cut the net pre-TRA effect is negative (§6.1).
- **Issuance surprises.** Not a positive result. Table 8 does not show a larger pre-TRA return when the borrowing estimate, or its revision, is larger. The constants stay positive, which is the authors’ point: the drift does not depend on the sign of the supply news.

Attention is offered as the channel for the uncertainty drop: Bloomberg News Trends for “Treasury Quarterly Refunding,” 2015–2023, and Google search volume (introduction; §5.2; Figure 8). The figure is a 21-day window centered on the TRA.

## 6. What a futures desk would have to copy, and what the paper does not give

The paper contains no CME futures backtest. Matching it with TY, US, and WN 1-minute bars means copying the cash design and then converting units. The following is only what the paper itself specifies.

**Calendar.** Use the primary-release date, Table 1, not the Wednesday 8:30 a.m. statement and not a fixed “second Monday” rule. The pre-TRA position is held on the previous trading day. In the 1991–2023 sample that day is usually Friday because the release is usually Monday (§4.1). Footnote 5 says these windows do not coincide with auction dates. The paper does not discuss holidays beyond publishing the actual dates.

**Daily result the tables report.** Equation (1) is long the bond for the whole CRSP trading day before the release, then flat. There is no entry minute inside that day for Tables 2–3. TRA-day and post-TRA coefficients are indistinguishable from zero, and §4.3 says the cash price stays up through the 15:00 release and the next New York session. The paper does not test an exit at the futures settlement.

**Intraday result the figures report.** Build the cumulative percentage change in the mid-quote from the start of the 07:30–17:00 ET window on the pre-TRA day, and carry the same cumulative series across the TRA day and the post-TRA day (Figures 1 and 5, §4.3). For the 10-year, the text locates most of the move in the morning of the pre-TRA day (“over 10 bps”), with only a marginal further rise into 17:00 ET. It does not name a minute to enter. Tradeweb is quotes. A 1-minute futures trade print is not the same object. Their liquidity regression uses 10-minute bins (Table A.2), even though the quotes are minute-level.

**Units.** Main-table basis points are return basis points: 12.62 means a CRSP fixed-term return of 0.126 percent, not a 12.62 basis-point rally in yield. The matching yield object is Table 2 Panel B, about −1.54 yield basis points for the 10-year zero and −1.71 for the 30-year zero. To put a futures price change in the paper’s return units, convert the futures quote to a decimal price and compute `10,000 × (F_exit / F_entry − 1)`. The paper never states that formula, and it never converts returns into ticks, thirty-seconds, or DV01. Dividing the Table 2 10-year return by the Table 2 10-year yield change gives 12.62 / 1.54 ≈ 8.2. That ratio is my arithmetic from the two columns. The authors do not report a duration or a futures hedge ratio.

**Instrument map, which the paper also does not make.** The 10-year CRSP index and the Tradeweb 10-year quote are the natural counterpart of TY. The 30-year series is a 30-year bond return (Table 2, 24.33 return bps). The paper does not mention the ultra-long futures contract, the cheapest-to-deliver, or a roll. US is the closer name for a 30-year bond future. WN is not in the study. Two-year and five-year cash results exist if a desk wants TU or FV, but the headline claims are the 10-year and 30-year.

**Costs.** Table 5’s Sharpe ratios above 4 are before costs. The only cost number is a citation of Lou, Yan, and Zhang (2013): about 4 return basis points per day for financing a cash bond in repo and crossing the bid–ask (§4.2). No futures commission, no exchange fee, and no futures bid–ask.

**Two windows a futures replication will not match unless it chooses one on purpose.** The published regression is one CRSP trading day. The published path is 07:30–17:00 ET cash mid-quotes. CME Treasury futures settle at 14:00 Central time, which is 15:00 ET, two hours before the cash window the figures end at. The paper does not discuss that gap.

URLs opened: https://chenwang.one/files/pretra.pdf, https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4764295, and https://chenwang.one/publication/pretra/.
