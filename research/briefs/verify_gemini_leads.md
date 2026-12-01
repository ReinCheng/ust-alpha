ROLE: research verifier with web search. Gemini (another AI) listed candidate US Treasury trading
rules with papers and numbers. Gemini has invented citations before. Your job: verify each source
exists and says what is claimed, and extract the exact evidence a quant desk needs to pre-register a
test. Never invent a URL, DOI, author or number; if you cannot find or open a source, say so.

For each lead below: (1) does the paper exist (title, authors, year, venue, working URL or DOI you
actually opened)? (2) the exact trading rule it supports (instrument, entry and exit clock, holding
period, sample); (3) the effect size, t-statistic and sample period it reports, quoted with page or
table; (4) any post-2015 or out-of-sample evidence, from this paper or others; (5) your verdict:
verified / partly verified (what differs) / not found / misrepresented.

LEADS (Gemini's claims, unverified):
1. Pre-refunding long-end drift: long 30-year/10-year Treasury futures the business day before each
   quarterly Treasury Refunding Announcement, 08:00-17:00 ET; "Wang and Zhao (2025)", claimed URL
   chenwang.one/files/pretra.pdf; 10y +12.6 bps, 30y +24.3 bps average, 1991-2023, 30y Sharpe > 4.
2. 60/40 rebalancing front-running: when a 60/40 portfolio drifts about 2 percentage points off
   target (stocks outperform bonds), or in the last 4 trading days of the month, bonds rise and
   stocks fall the next day; "Harvey, Mazzoleni and Melone (2025)", AFA conference paper; +1 SD
   signal moves ES -16 bps and ZN +4 bps next day; managed strategy Sharpe > 1, 1997-2023.
3. Day versus night Treasury returns: long Treasury futures in US daytime, flat overnight;
   "Hendershott, Livdan and Rosch (2020)" (CAPM day and night); "Hu, Jin and Pan (2025)" on the
   stock-bond correlation regime; claimed ZB day +1.2 bps (t 2.0), night -0.3; UB day +3.3 bps.
4. Pre-FOMC day -1 drift: long the long end the day before scheduled FOMC meetings, scaled by macro
   uncertainty; "Pan and Peng (2025)"; 10y zero-coupon yield -0.71 bps on day -1 (t 2.2), 1994-2022.
5. Overnight US-foreign 10-year spread reversion: when the US 10y minus Bund/Gilt/JGB spread widens
   overnight, US yields fall during the US day; "Kim and Ochoa (2021)", Fed FEDS 2021-001;
   non-announcement-day beta -3.50 (t -4.24), 1-week beta 20.83 (t 4.68).
6. Treasury buyback operations (2024-2026) and quarterly refunding: any evidence of tradable
   intraday or one-day price effects in Treasury futures around buyback operations or refunding
   announcements (find the best sources yourself).

DELIVER: one markdown report with a section per lead (the five items above), a final table (lead |
verdict | real source | rule | effect, t | post-2015 evidence | testable with 1-minute CME futures
bars since 2010: yes/no), and the list of every URL you opened. Write only the final answer.
