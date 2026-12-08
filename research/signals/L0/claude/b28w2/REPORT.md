# DEBTCEIL-1 W2: Treasury bills maturing just after a debt-limit X-date (information only)

Binding card: W2 in `research/signals/L0/batch_2026-12-08_b28_noise.md`. Run: `run_b28w2.py` (code sha256 `4fc367866734f9a387687871b9d596e38ce89e3cdc280410f4b3c3ad8c408e17`), run_id `claude-r0-20261208`. This study gives no trading verdict. No data from 2025 or later was read; the script checks this.

## Dates and sources

An X-date is the day Treasury is projected to run out of cash and borrowing room. A "kink" is the extra yield on bills that mature just after it.

| episode | limit binding | X-date used (last projection before the fix) | earlier projection (diagnostic) | resolution (law signed) |
|---|---|---|---|---|
| 2019 (development) | limit reset 2019-03-02; extraordinary measures from 2019-03-04 [1] | 2019-09-03. Treasury letter of 2019-07-12: "early September" [2]. We take the first business day after Labor Day. | 2019-10-01. BPC, 2019-07-08: most likely "early October" [3] | 2019-08-02, Bipartisan Budget Act of 2019 [1] |
| 2021-10 (validation) | debt at the limit from 2021-08-01 (Treasury letter of 2021-07-23) [4] | 2021-10-18, Treasury letter of 2021-09-28 [5] | none | 2021-10-14, S. 1301, +USD 480bn [6]. The Senate passed it on 2021-10-07 [7]. |
| 2021-12 (validation) | same | 2021-12-15, Treasury letter of 2021-11-16 [8] | 2021-12-03, Treasury letter of 2021-10-18 [9] | 2021-12-16, S.J.Res. 33 (P.L. 117-73) [10] |
| 2023 (recent) | limit hit 2023-01-19 (Treasury letter of 2023-01-13) [11] | 2023-06-05, Treasury letter of 2023-05-26 [12] | 2023-06-01, Treasury letter of 2023-05-01 ("as early as June 1") [13] | 2023-06-03, Fiscal Responsibility Act [14]. Deal announced late 2023-05-27 [15]. |

On 2019: I could not find a CBO projection with a firm 2019 date. CBO in February 2019 said cash would run out near the end of fiscal 2019 or early in fiscal 2020 [16]. So the 2019 X-date is the softest of the four.

## Method

- **Data.** FedInvest bills (`type_raw` 'MARKET BASED BILL', cash management bills included). We use the 11:30 survey price `buy_px`, with T+0 settlement. EOD prices are not used.
- **Yield.** Money-market yield: MMY = (100/P - 1) x 360/n, where n is calendar days to maturity. Sessions are FedInvest price dates.
- **Target bills.** Bills maturing from X to X+14 calendar days.
- **Reference curve.** Bills maturing between X-30 and X+60 are left out. The curve is a straight line between two anchors:
  - Left anchor: the mean of the up to 3 bills maturing last before X-30.
  - Right anchor: the mean of the 3 bills maturing first after X+60.
- **Kink.** Each target bill's yield minus the line, in bp. The day's kink is the equal-weight mean over the target bills.
- **Window.** From 60 sessions before X to 30 sessions after the resolution. A bill under 7 days has no survey price, so the path ends early.
- **The SOFR fallback, and why it matters.** From about 26 sessions before X, no priced bill matures before X-30. The left anchor then switches to SOFR, using the rate published by 11:30 and treated as a 1-day yield. This switch is the main weakness of the method (see Doubts).
- **Placebo.** The same calculation with X and the resolution moved one year earlier (2018, 2020, 2022).
- **What I looked at before writing the rules.** I looked at raw 2023 bill quotes on three dates to check the data layout.
- **Added after the first run (no registered number changed):**
  - D1: a kink that does not depend on the SOFR switch. It is the target bills minus the right anchor, with no slope.
  - D2: the episode kink minus the placebo kink at the same session relative to X.
  - D3: sessions from the peak until the kink first falls to half the peak.

## Results (registered kink unless stated)

| | 2019 | 2021-10 | 2021-12 | 2023 |
|---|---:|---:|---:|---:|
| baseline, sessions -60..-41 (bp) | 3.5 | 0.7 | -0.2 | 11.4 |
| peak kink (bp) | 10.1 | 8.0 | 5.5 | **128.6** |
| peak date (sessions from X) | 2019-06-27 (-46) | 2021-10-05 (-8) | 2021-11-19 (-17) | 2023-05-25 (-6) |
| first session at 50% of peak (from X) | -52 | -9 | -46 | -29 |
| D3: sessions from peak to half; date | 1; 06-28 | 2; 10-07 | 2; 11-23 | 1; 05-26 |
| kink on the first session after the signing (bp) | -9.6 | -4.1 | -2.7 | -9.2 |
| sessions to close after the signing (half / placebo p90) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| D1 peak (bp) | 11.3 (2019-08-19, after the signing) | 9.3 | 5.8 | 123.3 |
| placebo peak / p90 / sd (bp) | 5.6 / 2.4 / 3.9 | 1.1 / 0.5 / 0.7 | 1.3 / 0.3 / 1.0 | 6.6 / 2.6 / 15.8 |
| D2: mean / max excess over placebo (bp) | -1.2 / 10.0 | 1.1 / 9.1 | 1.7 / 7.8 | 38.0 / 165.8 |
| SOFR switch bias, SOFR-anchored minus bill-anchored (bp) | -16.6 | -0.9 | -0.6 | -39.5 |
| mean number of target bills per day | 3.8 | 4.3 | 4.2 | 3.8 |

- **2023.** This is the only large kink.
  - Between the 2023-05-01 and 2023-05-02 surveys, D1 jumped by about 50 bp, from -26 to +24. That is the day the "as early as June 1" letter came out.
  - The kink rose to 110 bp on 05-24 and 129 bp on 05-25.
  - It halved on 05-26, and was about 5 bp on 05-30. That was the first session after the deal of 05-27.
  - The registered kink was already below zero on 06-02, before the signing. The peaks with the earlier X-date (06-01) are almost the same (126.8 bp).
- **2021-10.** The kink was small but clearly above its placebo: 8 bp against a placebo p90 of 0.5 bp. It built only in the last 9 sessions. It halved by 10-07, the day of the Senate vote, a week before the signing.
- **2021-12.** About 5 bp, three sessions after the 11-16 letter. A second rise to 4.8 bp came on 12-02. The kink was below zero from 12-10, before the signing. With the earlier X-date (12-03), the peak is 4.5 bp.
- **2019.** No kink that can be tied to the X-date.
  - The bill-anchored peak (10 bp in June) came before the 07-12 letter, and the placebo is also noisy (sd 3.9 bp).
  - After the SOFR switch the kink goes to -36 bp. That reflects July 2019 repo pressure and the expected rate cut, not the debt limit.
  - With the earlier X-date (10-01), the peak is 17.6 bp on 08-22, after the signing.
- **Closing after the signing.** Every count is 0 sessions. In each episode the kink closed on deal news or the Senate vote, 4 to 5 sessions before the law was signed. Measured from the peak, it halved within 1 to 2 sessions.

Figures: `fig1_kink_vs_x.png` and `fig2_kink_vs_resolution.png`. Each shows the registered kink on the left and D1 on the right; placebos are dashed.

## Doubts

1. **The SOFR switch is large and changes with the rate regime.** It is -40 bp in 2023 and -17 bp in 2019, and the 2022 placebo falls to -40 bp during the hiking cycle. The registered kink is only clean when the left anchor is bills. Two things survive every anchor: the 2023 peak (128.6 / 128.6 / 130.5 bp for the primary, SOFR-only and one-bill versions) and the timing in 2021. D1 removes the switch but has its own slope bias (2022 placebo near -45 bp).
2. **Few bills, and a survey price.** There are only 2 to 5 target bills a day, and the price is a dealer-poll mid, not a trade. Bills under 7 days have no price, so we see only 1 to 4 sessions after the signing.
3. **Small sample.** There is one large episode out of four. The 2021 kinks (5 to 8 bp) are close to the survey noise seen in other work (about 1 to 4 bp).
4. **Dating.** The 2019 X-date is soft. In 2021-12 the public X-date was 12-03 until 11-16.
5. **Sample labels.** Placebo metrics carry their episode's sample label, so the 2022 placebo is filed under "recent".

## Is a rule for the next episode worth writing?

Yes, but as one narrow rule for the next episode only, with the 2023 path as the only real evidence.

The rule I would write:
- **Watch.** When a Treasury letter names an X-date 35 days or less ahead, track the D1 kink of bills maturing X to X+14 every day.
- **Entry.** Buy those bills and sell bills maturing X+60 to X+90 at the same DV01, at the first 11:30 survey where D1 is at least 25 bp and the registered kink (bill or SOFR anchor) agrees within 10 bp.
- **Exit.** At the first survey after a deal is announced or a chamber passes a bill. Never hold past X-3 sessions.
- **Report.** Mark-to-market every day, including the default-tail scenario.

Three warnings belong with it:
- In 2023 the kink went from about 30 bp to 129 bp before it closed.
- 3k DV01 in a 20-day bill is about USD 0.5bn face in only a few CUSIPs.
- The rule cannot be tested before it runs.

A kink of 2021 size (under 10 bp) does not justify a rule.

## Sources

[1] [CRS R43389, The Debt Limit Since 2011 (2019-08-29)](https://www.everycrsreport.com/files/20190829_R43389_3d3eb69dc963751b0f8a0c161cbb15ad577e6d55.html) · [2] [Treasury letter 2019-07-12](https://home.treasury.gov:443/system/files/136/DL%20Letter%20to%20Congress%202019_07_12%20Pelosi.pdf) · [3] [BPC 2019-07-08](https://bipartisanpolicy.org/press-release/new-projection-debt-limit-x-date-could-arrive-in-september) · [4] [Treasury jy0290, 2021-07-23](https://home.treasury.gov/news/press-releases/jy0290) · [5] [Treasury jy0377, 2021-09-28](https://home.treasury.gov/news/press-releases/jy0377) · [6] [White House, S. 1301 signed 2021-10-14](https://bidenwhitehouse.archives.gov/briefing-room/legislation/2021/10/14/bill-signed-s-1301) · [7] [Roll Call 2021-10-07](https://www.rollcall.com/2021/10/07/short-term-debt-limit-vote-teed-up-for-thursday-night/) · [8] [Treasury jy0488, 2021-11-16](https://home.treasury.gov/news/press-releases/jy0488) · [9] [Treasury jy0412, 2021-10-18](https://home.treasury.gov/news/press-releases/jy0412) · [10] [P.L. 117-73](https://www.congress.gov/117/plaws/publ73/PLAW-117publ73.htm), [White House 2021-12-16](https://bidenwhitehouse.archives.gov/briefing-room/legislation/2021/12/16/bills-signed-h-r-5142-and-s-j-res-33) · [11] [Treasury jy1188, 2023-01-13](https://home.treasury.gov/news/press-releases/jy1188) · [12] [Treasury jy1506, 2023-05-26](https://home.treasury.gov/news/press-releases/jy1506) · [13] [Treasury jy1454, 2023-05-01](https://home.treasury.gov/news/press-releases/jy1454) · [14] [NBC News, FRA signed 2023-06-03](https://nbcnews.com/politics/white-house/biden-signs-bipartisan-debt-ceiling-bill-avert-government-default-rcna87516) · [15] [NPR 2023-05-27](https://www.npr.org/2023/05/27/1177688226/debt-ceiling-deal-biden-mccarthy-latest) · [16] [CBO, Federal Debt and the Statutory Limit, February 2019](https://cbo.gov/publication/54987)

Files: `<local path>` contains `run_b28w2.py`, `results.json`, `trials.jsonl` (443 rows) and the two figures. The script passes ruff check and ruff format --check. Nothing was committed, and REPORT.md was not written to disk.
