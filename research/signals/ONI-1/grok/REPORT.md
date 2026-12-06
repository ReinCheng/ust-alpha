# ONI-1 round 1 (Grok)

Run `grok-r1-20261205`. The decision rule is H1. The holdout was not run. Desk-cost figures are at USD 3,000 DV01 per order. Full precision is in `results.json`. The daily book is `daily.csv`, with z, weight and returns rounded to five decimals so the file stays under the 2 MB intake cap.

## (a) What was done, and where the text had to be read

`study.py` follows `research/signals/ONI-1/README.md`. A session ends at 17:00 ET. The evening that starts at 18:00 ET belongs to the next session. RSV is the DV01-weighted `(buy − sell) / (buy + sell)` from 13:00 through the 15:59 bar, on every contract of ZT, ZF, ZN, ZB and UB, with weights 40, 48, 70, 150 and 230 dollars. Half-days are left out of the scale. `z` is RSV divided by the sample standard deviation of strictly earlier RSV, and it stays undefined until 250 earlier values exist. The cut `|z| ≥ 1.28` is the pre-registered cut. The position is `−sign(z)` times one unit of ZN, entered at the first front bar at or after 18:30 ET and exited at the close of the 02:59 bar. After a Friday the next session is Monday, so the entry is Sunday evening unless a holiday moves the next session.

Readings that a second implementation might make differently:

- Yield bp of a long is `1e4 * (exit − entry) / entry / 6.3`. A price rise is a positive yield-bp number. This is the duration identity behind “price bps / duration” in the OFI-1 pre-registration. It is not a constant number of points per basis point, and it is not converted at one reference price.
- A half-day is a ZN session whose last bar starts before 16:00 ET. That is 93 sessions. The extract’s “has a bar in the 16:00 hour” flag is a different question and was not used.
- A missing entry uses the earliest front bar in the next 15 minutes, filled at its open. A missing exit uses the latest front bar in the previous 15 minutes, filled at its close. The exact 18:30 and 02:59 bars are used when they exist. Entry and exit must be the same instrument. A signalled session with no such bar is a listed zero (`no_bar`), not a dropped session.
- The session after 2022-12-30 is the holdout and is not in the extract. That decision stays in the validation book. On this sample the signal was flat, so no holdout price was required. A signal that day would have been a listed `no_bar`.
- The stress counts contracts from duration DV01 at that trade’s entry price (`6.3 * price * 0.1` dollars per basis point). The constant 70 dollars is the RSV weight only. One tick plus USD 2.50 per contract replaces the desk cost. It is not added on top.
- A partial weight `w` pays `2|w|` desk orders and `|w|` times the stress. A roll does not arise: entry and exit are one contract, and no return crosses 17:00–18:00.
- The daily series is the scored sessions. Burn-in, half-days and sessions with no imbalance are exclusions, not zeros in the denominator. Flat sessions and listed no-bar sessions are zeros. Development and validation are never pooled. The Newey-West lag is `max(floor(4(T/100)^(2/9)), 2)` with Bartlett weights and variance divisor `T`. At these lengths the floor of 2 does not bind (lag 7 in development, lag 6 in validation).
- Always-long is unconditional, so it keeps half-days and the burn-in. Its placeholder scale is not written out.
- Secondary 5 uses 14:00–14:59 ET, which is the pre-registration. The queue card says 14:00–15:00. The candidate id is `ONI-1/S5/1400-1500`, as the brief names it.
- The six secondaries are judged on development only. Holm uses one-sided normal p-values. Their validation numbers are stored and do not select. The deflated Sharpe uses the nine development per-session Sharpes (H1, six secondaries, two benchmarks).
- OFI-1b was not rebuilt. The OFI-1 pre-registration gives the amendment gate. The merged clocks, RMS window, threshold and contract are in that study’s holdout note. A partial copy would be a different strategy.
- The queue card’s falsifier adds “no gain over the price fade.” Section 7 of the pre-registration does not. The comparison is reported. The verdict uses section 7.

Nine candidates were evaluated. The code’s own checks cover the yield identity, the lag, the 250-session burn-in, Holm, the fade sign, and the 13:00–15:59 window. Causality is an actual rebook, described in (d).

## (b) Results, and each kill criterion

H1 is active on 387 of 1,892 development sessions (20.5 percent) and 173 of 1,001 validation sessions (17.3 percent). A normal two-tailed cut at 1.28 is about 20 percent, so the threshold is hitting the rate the power note expected. The desk round trip on a unit trade is the gap between mean gross and mean net, 0.054 yield bp. The stress charge is 0.227 yield bp. Dollars are yield bp times 3,000.

| | development | validation |
|---|---:|---:|
| Scored sessions | 1,892 | 1,001 |
| Trades | 387 | 173 |
| Share long / short | 0.47 / 0.53 | 0.44 / 0.56 |
| Mean gross bp / trade | 0.219 | 0.264 |
| Mean desk net bp / trade | 0.164 | 0.209 |
| Mean stress net bp / trade | −0.009 | 0.043 |
| Mean desk net bp / session | 0.034 | 0.036 |
| Newey-West t, daily desk net | 2.17 | 1.78 |
| Annualised Sharpe, daily desk net | 0.79 | 0.85 |
| Hit rate | 0.57 | 0.53 |
| USD per trade / per scored session | 493 / 101 | 628 / 108 |

Concentration, development. Best trade 4.13 bp on 2018-11-01. Worst trade −6.95 bp on 2014-08-07. The mean without the best is 0.154 bp. The mean without the worst is 0.183 bp. Leave-one-year-out daily t runs from 1.33 (without 2018) to 2.60 (without 2011).

Concentration, validation. Best trade 6.24 bp on 2021-01-05. Worst trade −5.61 bp on 2020-04-06. The mean without the best is 0.174 bp. The mean without the worst is 0.243 bp. Leave-one-year-out daily t runs from 0.91 (without 2022) to 2.56 (without 2020).

By signal year, H1 desk net per trade (trades in parentheses). Development: 2011 −0.24 (21), 2012 +0.18 (62), 2013 −0.09 (39), 2014 +0.03 (60), 2015 +0.25 (31), 2016 +0.37 (44), 2017 +0.14 (62), 2018 +0.40 (68). Validation: 2019 +0.16 (46), 2020 −0.13 (55), 2021 +0.32 (52), 2022 +0.98 (20). 2011 is a partial year because the first 250 scaled sessions end in June 2011. 2022 has few trades and a large mean.

Long and short, desk net per trade. Development longs, which are the trades after a sell imbalance: 181 trades, +0.276 bp, stress +0.103 bp, hit rate 0.59. Development shorts: 206 trades, +0.066 bp, stress −0.106 bp, hit rate 0.54. Validation longs: 76 trades, +0.309 bp, stress +0.142 bp. Validation shorts: 97 trades, +0.131 bp, stress −0.034 bp. The long side carries the average. The short side is positive at the desk cost and negative at one tick.

Benchmarks, reported and not used as tests.

- Against zero, the test is the daily Newey-West t above.
- The same fade on the ZN front’s 13:00–16:00 price move: development 145 trades, desk net +0.116 bp, daily t 0.62, stress −0.056 bp. Validation 113 trades, desk net +0.765 bp, daily t 2.43, stress +0.589 bp. H1 minus this book, on common scored sessions: development +0.025 bp, t 1.35 (1,892 sessions); validation −0.050 bp, t −1.33 (999 sessions). In validation the afternoon price fade is the stronger of the two. Its development t would not have passed H1’s own gate, so the validation result is not a rule this study selects.
- Always long 18:30–03:00: development desk net +0.049 bp per trade, daily t 1.36, stress −0.125 bp (2,194 trades). Validation desk net −0.013 bp, daily t −0.21, stress −0.183 bp (1,031 trades). The unconditional overnight drift is small and is not present in 2019–2022.

Diagnostics. RSV and the afternoon price move correlate 0.56 in development (2,142 sessions) and 0.50 in validation (999 sessions). The 02:00–03:00 mark-to-market is 30 percent of H1 gross in development and 28 percent in validation, on every H1 trade (the 02:00 bar was there for all 387 and all 173). That hour is one-eighth of the clock from 18:30 to 03:00 and about a third of the gross. OFI-1b was not correlated, for the reason in (a).

Secondary family, development daily t, Holm p-value, and the validation mean that was not used to pick.

| id | rule | dev t | Holm p | dev net bp | dev stress bp | val net bp | val t |
|---|---|---:|---:|---:|---:|---:|---:|
| S1 | long only after a sell imbalance | 2.87 | 0.012 | 0.276 | +0.103 | 0.309 | 1.73 |
| S6 | continuous `clip(−z/2, −1, 1)` | 2.10 | 0.090 | 0.037 | −0.031 | 0.050 | 1.85 |
| S4 | ZN flow only | 1.63 | 0.208 | 0.113 | −0.060 | 0.216 | 1.89 |
| S5 | imbalance 14:00–14:59 | 1.26 | 0.312 | 0.092 | −0.081 | 0.273 | 1.55 |
| S2 | hold 02:00–03:00 only | 0.29 | 0.772 | 0.012 | −0.161 | 0.019 | 0.33 |
| S3 | exit at the 07:59 close | 0.27 | 0.772 | 0.029 | −0.144 | 0.257 | 1.49 |

S1 is the only secondary with a Holm p-value under 0.05. It is also the only book whose development stress mean is clearly positive. S6’s per-trade mean is smaller because the weights are smaller than one; its daily t is close to H1’s and it still loses a tick. S2 shows that the European-open hour does not pay its own round trip. S3 shows that, in development, holding through the New York morning gives the gross back (0.083 bp against H1’s 0.219). Validation does not repeat that give-back, so the exit clock is not a stable finding. None of these replace H1.

Deflated Sharpe of H1’s development daily net, across the nine per-session Sharpes: 0.78. The per-session Sharpe is 0.050 against a selection threshold of 0.031. That is a modest gap. It is not a 0.95 result.

Kill criteria, as frozen in section 7.

1. Development. Mean desk net per trade is +0.164, which is above zero. The daily Newey-West t is 2.17, which is above 1.5. The gate passes. It is sensitive to one year: without 2018 the same t is 1.33. The power note said a t of 1.5 needed about 0.17 bp a trade. The estimate landed on that line.
2. Validation. Mean desk net per trade is +0.209, which is above zero. The gate passes. The gate is the mean, not a t. Without 2022 the daily t falls to 0.91. The mean without the single best trade is still +0.174, so the sign is not one print. 2020 is a losing year.
3. Stress. Development mean net under the one-tick stress is −0.009 bp. The gate fails. Section 7 then caps the verdict at `watch`. The miss is 0.009 bp, so it is a close call. Replacing the price-based contract count with the constant 70-dollar weight would change the USD 2.50 fee by `2.50 * (1/70 − 1/DV01)`. Flipping −0.009 bp would require an average contract DV01 below about 56 dollars, a futures price below about 90. This study does not publish prices. The stress sign should be read as close, and the recorded verdict uses the price-based count. Validation stress is positive (+0.043). The frozen gate uses the development stress.
4. The holdout is Claude’s one run after review. It was not run. This study does not call the rule validated.

Verdict on the pre-registered gates: `watch`.

The 3,238 sessions in the extract equal 2,893 scored H1 sessions plus 345 exclusions (93 half-days, 250 burn-in, 2 with no imbalance). Two signalled sessions are listed `no_bar`: 2012-12-31 and 2020-02-27.

## (c) Comparison with Boyarchenko, Larsen and Whelan (2023)

Boyarchenko, Larsen and Whelan, “The Overnight Drift,” *Review of Financial Studies* 36(9), 2023, 3502–3547 (https://econpapers.repec.org/RePEc:oup:rfinst:v:36:y:2023:i:9:p:3502-3547). The staff-report text is New York Fed Staff Report 917 (https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf). The queue card records the lines that were read: equity-index futures earn large positive returns around the European open, “averaging 3.7% on an annualized basis (1.48 basis points per day)”; there is “a strong relationship with order imbalances at the close of the preceding U.S. trading day”; “market selloffs generate robust positive overnight reversals, while reversals following market rallies are much more modest.” The paper is about equities. Grossman and Miller (1988) is the inventory mechanism they cite. It was not re-read here.

What transfers, on this sample. The sign pattern does. After a sell imbalance, ZN’s overnight long is +0.28 bp in development and +0.31 bp in validation, and that leg still has a positive stress mean. After a buy imbalance the reversal is much smaller and does not survive a tick. That is the same asymmetry as the equity result. The scale is the one the queue card’s own arithmetic suggested: a risk-matched slice of a 1.48 bp equity day is about 0.15 yield bp on the imbalanced days, and H1’s gross is 0.22 bp.

What does not transfer. The equity drift sits in the 02:00–03:00 hour. Here that hour is 30 percent of the gross and, traded on its own, nets +0.012 bp with a t of 0.29. Most of the Treasury gross is earned on the rest of the overnight. Holding on to 08:00 gives the development gross back. The imbalance is also not separate from the price: the correlation with the afternoon move is about one half, and in validation the price fade beats the flow fade. Dealers in Treasuries can hedge in cash and swaps, so an end-of-day futures imbalance need not be an inventory concession. The pre-registration said a null was the most likely outcome. The desk-cost mean is positive and small. The tick, which is the relevant overnight cost, takes it away.

Liberty Street Economics, “The Disappearing Overnight Drift” (July 2026, https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/), is unverified, as the pre-registration says. It describes equity European-open returns as flat in 2021–2025. That window overlaps the end of validation and all of the holdout. This study’s own unconditional 18:30–03:00 long is already flat to negative in 2019–2022. That is a different clock from the paper’s hour, and it is not a test of the blog.

## (d) Data problems

The extract has 3,238 sessions, from 2010-06-07 through 2022-12-30. Rows from 2023-01-01 on are absent by construction. Nothing in this run reads them.

The 93 half-days all end in the 10:00–13:00 ET hour: 1 in the 10:00 hour, 4 in the 11:00 hour, 66 in the 12:00 hour and 22 in the 13:00 hour. None end in the 14:00 or 15:00 hour, so the rule is not dropping a full afternoon that merely stops at the settlement. Another 255 sessions have a last bar in the 17:00 hour, on the maintenance boundary, and stay in the sample. A hand RSV for 2011-06-07, summed from the five roots with the fixed DV01 weights on 13:00–15:59 only, matches the book's z (2.33, a short). Its overnight gross, from the 18:30 open to the 02:59 close of the next session's front, matches the book. The Friday 2011-07-15 trade enters on Sunday 2011-07-17 and its gross matches the same way. Every unit H1 trade pays the same desk round trip.

ZN afternoon flow has a median of 180 minutes in a 180-minute window, and 99.2 percent of those sessions have at least 150 minutes. The latest flow minute in the extract is 15:59. There is no 16:00 row to corrupt. A fabricated 16:00 row with a huge buy does not change the 13:00–15:59 sums. `unsigned_volume` is zero on every one of the 1,994,736 ZN flow rows, and none of those values are missing. The tick rule carries the last price sign, and this column does not record a residual. RSV uses buy and sell only, which is what the pre-registration specifies. OFI-1’s own check against true aggressor flow, on a later span, put the one-minute ZN correlation at 0.58. This study does not re-estimate that.

2010-06-07 has a session row and no ZN flow. 2018-08-05 is the only Sunday session date, and it has no ZN flow. Both are the two “no imbalance” exclusions. The other exclusions are the 93 early closes and the 250 sessions that build the scale.

The two listed no-trades are 2012-12-31 and 2020-02-27. No bar was invented for them. 2012-12-31 sits against the New Year holiday. 2020-02-27 is not a spring-forward Monday. The cause of that gap was not forced.

Of 121 Friday H1 trades, 116 enter on Sunday. The other five enter on the evening before a later session. Every fill is one contract, the entry minute is inside 18:30–18:45 for an evening entry, and the exit does not cross the 17:00–18:00 break. The check raises if that fails. It passed.

Every ZN front trade matched one tick, by instrument id, symbol and hold date together. The only tick used is 1/64 of a point. Overwriting every front price after 15:00 ET changed the overnight gross and the afternoon move, and it left the trade dates and the signs unchanged. Cutting RSV at 2014-06-30, at the end of development, and at the end of validation leaves `z` unchanged. Returns do not cross a roll.

The desk model is fitted on US hours. The stress is there because the overnight book is thinner. OFI-1b’s daily P&L was not built, so the correlation the pre-registration asked for is a gap.

## (e) What I would change in round 2

I would not retune 1.28, the clocks, or the weights on this sample.

The long-only leg is the result that matches the equity paper, and it is the leg that still pays a tick in development. Making it the decision rule is a new pre-registration, not a repair of H1. The short leg is why H1’s stress mean is negative.

I would put the price-fade comparison into the kill line if the question is whether flow adds anything to the afternoon move. On these windows it does not, once validation is reached. Choosing the price fade now would be selecting on validation. Its development t is 0.62.

I would not loosen the stress to change `watch` into a pass. The miss is small, and the honest next measurement is an overnight queue or a spread, pre-registered, not a one-tick waiver.

I would rebuild OFI-1b only from its published rule, and only if the rebuilt development daily net reproduces the published figure. Otherwise the correlation stays unreported, as it is here.

I would leave the holdout untouched until Claude runs it once.

## (f) Plain language

When Treasury futures trade in a rush through the afternoon, the ten-year note tends to move back a little between the evening reopen and 3:00 in the morning. The move is about the size the study said would be barely detectable. It is a bit larger than the desk’s commission and smaller than crossing one tick. The useful part is the night after heavy selling, when the long position makes money. The night after heavy buying does not. The same bet, driven by the afternoon price instead of the order flow, did better in the later years, so the order flow is not showing something the price did not already show. Because a one-tick cost removes the average, the rule is a watch. The years after 2022 were not tested.
