# 25 ranked trading rules (Gemini Deep Research #4, unverified)

Source: Gemini Deep Research "Quantitative US Treasury Futures Strategies" (Gemini app, Neon High,
2026-12-01), follow-up asking for every testable rule ranked by how likely it is to make money after
a round trip of a few hundredths of a basis point of yield. Transcribed from the app's one-line
version (rank. name | contract | entry ET -> exit ET | expected edge, trades a year | source |
evidence after 2015). **Every number and citation is Gemini's and unverified**; Gemini has invented
citations before. "ohlcv.io" is a blog, not research.

1. Passive OBI/queue execution slicer | ZN/ZB/ZF/TN/ZT | 07:30-17:00, 0-5 minutes | 0.13-0.21 bp
   saved a round trip, hundreds a year | Cartea et al. 2018; Hafsi et al. 2026 | partial
2. Month-end index duration extension | ZF/ZT/ZN | T−3 15:00 -> T 16:00 | 1.15-2.53 bp, 12 a year |
   ohlcv.io 2026; Soebhag et al. 2026 | yes
3. Pre-refunding-announcement day −1 long | UB/ZB/ZN | T−1 07:30 -> T−1 17:00 | 1.44-1.64 bp (3.61
   in debt-ceiling stress), 4 a year | Wang and Zhao 2025 | partial
4. Pension 60/40 mid-month threshold rebalance | ZN | T 16:00 -> T+1 16:00 | 0.56 bp per 1-SD
   signal, 10-18 a year | Harvey et al. 2025 | partial
5. Pension 60/40 calendar week 4 | ZN | week-4 16:00 -> +1 day 16:00 | 0.30 bp per 1 SD, 12-20 a
   year | Harvey et al. 2025 | partial
6. Weekly US-foreign 10-year spread reversion | ZN/TN vs Bund/Gilt/JGB | Fri 15:00 -> +1 week 15:00 |
   about 0.3-0.9 bp, 52 a year | Kim and Ochoa 2020 | yes
7. Pre-FOMC day −1, high macro-attention drift | ZN/TN/UB | FOMC−1 08:00 -> 17:00 | 1.40-1.57 bp,
   about 4 a year | Pan and Peng 2025 | partial
8. Hedged 20-year bond auction cycle | ZB vs ZN | T−6 15:00 -> T−1 / T+4 15:00 | about 0.66-1.20 bp,
   12 a year | ohlcv.io 2026 | yes
9. Pension rebalancing 10-day reversal | ZN | T+1 16:00 -> T+11 16:00 | 0.30-0.56 bp per 1 SD, 12-24
   a year | Harvey et al. 2025 | partial
10. Rate-amplifying long-end reversal | ZN/UB or ZT/ZN | rebalance 15:00 -> +1-6 months 15:00 |
    about 1.9-7.9 bp, 12-26 a year | Hanson et al. 2021 | partial
11. One-month front-end yield momentum | ZT/ZF/ZN | month-end 15:00 -> next month-end 15:00 | about
    4.28-4.49 bp, 12 a year | Sihvonen 2022 | partial
12. 10-year option-implied skewness | ZN/ZF/ZT | month-end 15:00 -> +3 months | several bp (R² 20%),
    4-12 a year | Bauer and Chernov 2024 | yes
13. Alpha-skewed passive market making | ZN/ZB | 07:30 -> 16:30 (flat by 17:00) | about 0.01-0.15
    bp, hundreds a year | Cartea et al. 2018; Hafsi et al. 2026 | partial
14. High-attention post-CPI/NFP fade | ZN/ZF/UB | 09:00-09:30 -> T+3-5 15:00 | about 0.85-2.45 bp,
    6-12 a year | Kroner 2025 | yes
15. High-volatility intraday auction swing | ZF/ZN/TN | 10:00 -> 12:59; 13:05 -> 16:00 | about
    0.52-1.12 bp, 20-30 a year | Fleming et al. 2026 | partial
16. ECB information-shock 3-day drift | ZT/ZF | 09:45-10:00 -> T+3 15:00 | about 0.44-0.65 bp per
    1 bp shock, 4-5 a year | Jarociński 2022 | partial
17. Value + carry curve factors | ZT/ZF/ZN/ZB | month-end 15:00 -> next month-end | about 1.4-3.9 bp,
    12 a year | Brooks and Moskowitz 2017 | partial
18. Prediction-market / nowcast vs consensus wedge | ZT/ZF/ZN | 08:20 or 13:50 -> 08:35-09:00 or
    14:30 | about 0.4-1.4 bp (unverified by Gemini itself), 4-8 a year | Diercks et al. 2026 | partial
19. Asymmetric post-FOMC easing drift | ZT/ZF/ZN | FOMC+1 15:00 -> +30-50 days | about 2-10 bp, 1-3 a
    year | Adrian et al. 2024; Brooks et al. 2018 | partial
20. Cash-futures-repo basis trade | ZN/ZB/ZT/ZF vs CTD + repo | 08:00-15:00 -> delivery month | about
    1.2-1.8 bp, 16-24 a year | Barth and Kahn 2020; Berg and Stemp 2026 | yes
21. Treasury buyback off-the-run relative value | cash off-the-run vs on-the-run | listing or
    operation day -> +1-14 days | at most 0 to +0.5 bp (dealer-dependent), 20-50 a year | Zhou 2025 |
    yes
22. Month-end dash-for-cash short then reversal | ZN | T−8 15:00 -> T−4; T−3 -> T−1 15:00 | about
    0.4-1.4 bp historically, 12-24 a year | Etula et al. 2020 | no (settlement-cycle changes removed
    the T−4 cliff)
23. Daytime long / overnight short | ZF/ZN | 08:00-09:30 -> 15:00-16:00 | about 0-0.25 bp (under
    0.15 in ZN), 250-500 a year | Hendershott, Livdan and Rösch 2020 (sample 1996-2013) | no
24. Quarterly roll calendar-spread liquidity provision | ZT/ZF/ZN/TN/ZB/UB calendars | first notice
    −5 08:00 -> first notice −2 15:00 | about 0.02-0.20 bp, 16-24 a year | Barth et al. 2024 | partial
25. Pre-release 30-minute informed drift | ZN | release −10 minutes -> −5 seconds (or +5-60 minutes)
    | about 0-0.55 bp (about 0.6 historically), 72 a year | Kurov et al. 2016 (2008-2014) | no (stricter
    embargo protocols after 2014)

Left out of the list by Gemini (non-futures or disqualified after 2015): T-bill reopening discounts
(Gao and Klingler 2026), long-end survey-revision fading (Wang 2021), pre-FOMC public predictors
(Bauer and Swanson 2023); the unconditional 2/5/7-year auction cycle outside month-end, the FOMC
even-week cycle, economic-surprise momentum, weekday and options-expiry drifts, April Japanese buying.

## Claude's reading

**What we already tested agrees with the list's ranking, but is weaker than its numbers.**
- Rule 2 is our EOM-1. Development matches Gemini's range (ZN net +2.93 bp a month at USD 3k), but
  the one-time holdout (2022-01..2026-10) earned +1.15 bp (t 1.07). The list's "yes" for after 2015
  is too generous: the effect is still there but about half its old size.
- Rule 3 is our REF-1. Grok and Gemini (Antigravity) both found that the development gain sits on
  days that are also month-end days, and validation 2019-22 is not positive. Not an independent
  effect in our data.
- Rule 7 is close to our FOMC-1 H1 (validated, holdout +3.57 bp a traded meeting net, t 1.29: real
  but thin). Rules 8 and 15 are AUC-1 territory (watch; the 1.4-cost version did not survive).
- Rules 22, 23 and 25 are marked "no" by Gemini itself, in line with GK-112 (pre/post-release drift
  rejected) and with SEAS-2 so far.

**What is new to us:**
- Rules 4, 5 and 9 (60/40 pension rebalancing, Harvey et al. 2025): a scheduled flow with 12-24
  events a year, on a signal we can build from S&P 500 and ZN daily data. The most promising untested
  idea here; it belongs in the 1-10 day book (C/D).
- Rule 6 (weekly US-foreign spread reversion) needs Bund/Gilt/JGB futures data (not in hand).
- Rule 12 (option-implied skewness) needs ZN options data (Databento has it).
- Rule 24 (roll) is covered by Deep Research #8, sent on 2026-12-01.

**What it means for the target:** apart from the execution overlays (1, 13), which the desk's algo
already does, every rule here trades 4-50 times a year with edges of 0.3-4 bp. None is a path to
about 1 bp a day on its own; together they are the slow sleeves next to an intraday book. That
agrees with report #1's conclusion and with our own.

Next checks: verify the citations for rules 4, 5, 9 (Harvey et al. 2025), 12 and 14 before any
pre-registration.
