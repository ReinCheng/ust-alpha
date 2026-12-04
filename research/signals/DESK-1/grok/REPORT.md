# Can the desk make money from the signals it has already studied?

With the desk's own execution cost, the patient trades are the ones that can pay. EOM-1 primary: yes. FOMC-1 H1 primary: yes. AUC-1: maybe. GK-112 fade: no; ride: no. A yes below is the pre-registered primary only. A maybe is a search, or a trade whose fill is too urgent for the desk cost to be taken at face value. Numbers are on development and the already-seen validation. No holdout was recomputed.

## How to read the numbers

P&L is in bp of yield per 1,000 DV01 deployed, unless the name says `_pbps` or `_usd`. A long futures trade converts price bps by dividing by modified duration, so a ZN price move of 6.3 price bps is 1 yield bp. Positive means the trade made money.

The pre-registered primary is the only design that can be called yes. That requires both windows positive, a development t at or above the signal's own bar (GK 2.5, AUC 2.0, EOM 2.0, FOMC 1.0), a validation t of at least 1, and a patient entry. Anything chosen after scanning the grid is a search: it can be maybe, and it cannot be yes.

Selection, declared before the run: among variants with at least 20 development trades, maximise development USD per year per 1k DV01. Validation was already in the study and is reported; it was not used to pick. Holm is a one-sided step-down over the whole counted family. The deflated Sharpe uses the cross-sectional variance of that family's per-trade Sharpes (Bailey and Lopez de Prado, 2014). The 08:30 holdout was not opened. Published holdout figures below are quoted from the studies, not recomputed.

The desk cost is the realised all-in cost. Its coefficients are not in this report. For a fill that has to happen within seconds of an 08:30 release, an auction print or an FOMC statement, that cost is treated as a floor and the public one-tick-plus-2.50 cost is the stress.


## GK-112, the 08:30 release

Two trades. Fade sells the first minute. Ride buys it. Both have to be in the market within seconds of 08:30, so the desk's passive cost is a floor, not a forecast. The z-weighted ZN fade on development is -3.22 price bps (n 465). The published study was about -3.22.

Fade at 1k DV01. 1k, order 1.0k DV01: dev n 420 gross -0.10 net -0.15 bp t -1.73 Sharpe/trade -0.08; val n 190 gross 0.08 net 0.03 t 0.18

Fade at 10k DV01. 10k, order 10.0k DV01: dev n 420 gross -0.10 net -0.18 bp t -2.09 Sharpe/trade -0.10; val n 190 gross 0.08 net -0.00 t -0.02

The watch-unit ride (ZN, three minutes, sign of the first minute) is one of the 30 declared rides. ride_ZN_h3_d1_sign: dev n 420 mean 0.06 bp t 1.20 USD/yr/1k 2765; val n 190 mean -0.12 t -1.22 USD/yr/1k -5579

The same ride at one tick plus 2.50, which is the stress for an 08:31 fill. Gross and net are the same series here because the stress replaces the desk cost: stress: dev n 420 gross -0.12 net -0.12 bp t -2.22 Sharpe/trade -0.11; val n 190 gross -0.30 net -0.30 t -3.12

Passive 30-second touch on development filled 97.14% of the time. That is a touch test, not a queue. A high fill rate does not show that the passive order would have been filled at the desk's cost.

Family: 216 pre-registered fade cells plus 30 declared rides (246 counted). Best on development: ride_basket_h30_d1_k2mean: dev n 131 mean 0.37 bp t 2.54 USD/yr/1k 5008; val n 63 mean 0.20 t 0.51 USD/yr/1k 3152. Holm p 1.000, deflated Sharpe 0.409.

Size 13.4k DV01 (depth_share_of_top_of_book). Development, in sample: 4106 USD per trade (sd 24514), 56224 USD per year (sd 90715). Validation at that same size: 1888 USD per trade, 29756 USD per year. The development winner is a four-root basket. The size is the ZN leg under the urgent depth cap, Holm does not clear, and the validation t is about 0.5. The USD figure is not a forecast.

Declared rides: ride_ZN_h2_d1_sign, ride_ZN_h3_d1_sign, ride_ZN_h5_d1_sign, ride_ZN_h15_d1_sign, ride_ZN_h30_d1_sign, ride_ZN_h3_d1_k0.5, ride_ZN_h3_d1_k1, ride_ZN_h3_d1_k2, ride_ZN_h3_d5_sign, ride_ZN_h3_d60_sign, ride_ZN_h3_d5_k1, ride_ZN_h3_d60_k1, ride_ZF_h3_d1_k1, ride_ZT_h3_d1_k1, ride_ZB_h3_d1_k1, ride_UB_h3_d1_k1, ride_TN_h3_d1_k1, ride_UB_h3_d1_sign, ride_ZF_h3_d1_sign, ride_basket_h3_d1_sign, ride_basket_h30_d1_k2mean, ride_ZN_h3_d1_cpi_or_nfp, ride_ZN_h3_d1_not_nfp, ride_curve_ZN_ZT_h3_d1_k1, ride_curve_ZN_ZF_h3_d1_k1, ride_ZN_h3_d1_zf_confirm, ride_ZN_h3_d1_passive, ride_ZN_h3_d1_k1_passive, ride_ZN_h5_d60_k1, ride_ZN_h2_d1_k1.

Top of the development ranking (validation was not used to sort):

- ride_basket_h30_d1_k2mean: dev n 131 mean 0.37 bp t 2.54 USD/yr/1k 5008; val n 63 mean 0.20 t 0.51 USD/yr/1k 3152
- ride_ZN_h3_d1_k1: dev n 234 mean 0.15 bp t 1.95 USD/yr/1k 3632; val n 109 mean -0.11 t -0.63 USD/yr/1k -3099
- ride_ZN_h3_d5_k1: dev n 234 mean 0.13 bp t 1.87 USD/yr/1k 3196; val n 109 mean -0.08 t -0.50 USD/yr/1k -2249
- ride_ZN_h3_d1_k1_passive: dev n 232 mean 0.11 bp t 1.63 USD/yr/1k 2786; val n 100 mean -0.22 t -1.20 USD/yr/1k -5549
- ride_ZN_h3_d1_sign: dev n 420 mean 0.06 bp t 1.20 USD/yr/1k 2765; val n 190 mean -0.12 t -1.22 USD/yr/1k -5579

Verdict: fade no; ride no. Fade is the pre-registered trade and it does not make money. Ride was scanned with 245 other cells. It is maybe only when both windows are positive at the desk cost and the one-tick stress is still positive; otherwise the passive cost is not a cost the 08:31 print will let us have.

## AUC-1, auction price pressure

Short the two hours before the 13:00 close and own the three hours after. The pre-leg can be worked patiently. The post-leg starts five minutes after the close, so half the round trip is urgent. The hybrid prices the pre-leg at the desk cost and the post-leg at one tick plus 2.50.

Development gross is 0.441 yield bp (n 386). The published study was 0.441 on 1-second bars. This run uses 1-minute bars and the same clocks.

Primary 1k, four orders: dev n 386 gross 0.44 net 0.36 bp t 2.49 Sharpe/trade 0.13; val n 317 gross 0.30 net 0.23 t 1.23

Primary 10k, clipped to each root's fitted range: dev n 386 gross 0.44 net 0.27 bp t 1.87 Sharpe/trade 0.09; val n 317 gross 0.30 net 0.14 t 0.76

Hybrid: pre desk, post tick: dev n 386 gross 0.44 net 0.21 bp t 1.42 Sharpe/trade 0.07; val n 317 gross 0.30 net 0.07 t 0.36

Family: 225 pre-registered cells plus 30 declared variants (255 counted). Best on development: include_2y3y_both: dev n 570 mean 0.32 bp t 2.78 USD/yr/1k 21108; val n 423 mean 0.27 t 1.67 USD/yr/1k 20572. Holm p 0.662, deflated Sharpe 0.000.

Size 13.4k DV01 (depth_share_of_top_of_book). Development, in sample: 2855 USD per trade (sd 33568), 189946 USD per year (sd 273811). Validation at that same size: 2185 USD per trade, 165634 USD per year. The development winner is a multi-tenor book. The size is the ZN leg under the urgent depth cap. Holm does not clear, and the USD figure is in sample.

Declared variants: ex_minutes, ex_7y, y10_zn_both, y5_zf_both, y10_30_ub_both, ub_post_50, post_60, post_30, pre_60, y10_reopen_post30_zn, y10_new_post30_zn, post60_high_btc, post60_high_dealer, post60_low_dealer, curve_pre_zn_short_zf_long, ub_post60_on_10_or_30, include_2y3y_both, basket_zn_ub_10y_both, post_start2_len30, post_start15_len60, reopen_only_both, new_only_both, quarter_only_both, nonquarter_both, y5_zf_post180, y10_zn_post180, long_end_20_30_both, post30_ex_minutes, fly_10y_post60, y5_zf_post60_ex_minutes.

Top of the development ranking:

- include_2y3y_both: dev n 570 mean 0.32 bp t 2.78 USD/yr/1k 21108; val n 423 mean 0.27 t 1.67 USD/yr/1k 20572
- ex_7y: dev n 290 mean 0.51 bp t 2.92 USD/yr/1k 17231; val n 248 mean 0.36 t 1.72 USD/yr/1k 16019
- primary_both: dev n 386 mean 0.36 bp t 2.49 USD/yr/1k 16395; val n 317 mean 0.23 t 1.23 USD/yr/1k 12908
- y10_30_ub_both: dev n 200 mean 0.68 bp t 3.09 USD/yr/1k 15763; val n 134 mean 0.41 t 1.42 USD/yr/1k 9953
- ex_minutes: dev n 364 mean 0.25 bp t 1.67 USD/yr/1k 10697; val n 294 mean 0.20 t 1.07 USD/yr/1k 10491

The published AUC-1b holdout (FINAL.md, not recomputed) was gross +0.028 yield bp, t 0.12, net -0.281, t -1.25. The gross effect was gone. That is why a positive seen-sample cell is not a new book.

Verdict: maybe. The post-leg has to be on within minutes of the auction print, so the verdict uses the hybrid, not the all-desk-cost number. The published AUC-1b holdout already showed the gross effect gone. This is not a paper book.

## EOM-1, the month-end duration bid

Long from 15:00 three sessions before month-end to 15:00 on month-end. The entry is patient, so the desk cost is the right cost. The 70-cell family is 6 roots and the ZF/ZN/ZB/UB basket, five holds and two clocks. The four H-E conditioners are contrasts, not extra trades. Thirty filters, curves and clocks were declared on top.

Development gross is 18.79 price bps (n 103). The published study was 18.79 on 103 months.

Primary ZN 1k: dev n 103 gross 2.98 net 2.94 bp t 4.45 Sharpe/trade 0.39; val n 41 gross 2.74 net 2.69 t 2.03

On ZN, 1 yield bp is 6.3 price bps. The 1k book is 18.49 price bps in development and 16.94 in validation. That is the published desk view.

Primary ZN 10k: dev n 103 gross 2.98 net 2.90 bp t 4.40 Sharpe/trade 0.39; val n 41 gross 2.74 net 2.66 t 2.00

Family: 70 pre-registered plus 30 declared (100 counted). Best on development: ZF_h5_15:00: dev n 103 mean 3.95 bp t 5.26 USD/yr/1k 47536; val n 41 mean 3.02 t 2.43 USD/yr/1k 35427. Holm p 0.000, deflated Sharpe 0.859. A searched cell, including a front-end contract that ranks first on development, stays maybe.

Size 5.1k DV01 (depth_share_of_top_of_book). Development, in sample: 19999 USD per trade (sd 44265), 240459 USD per year (sd 153488). Validation at that same size: 15248 USD per trade, 178947 USD per year. This size belongs to the development-best cell, not to the ZN three-day primary. ZF five-day is inside the original 70. It validates and its Holm p is small, and it is still a searched cell: a maybe inside the same month-end book, not a second study.

Declared variants: ZN_3d_quarter, ZN_3d_nonquarter, ZN_3d_ex_fomc, ZN_3d_fomc_only, ZN_3d_trend_up, ZN_3d_trend_down, ZN_3d_prior_month_up, ZN_3d_prior_month_down, ZN_3d_ex_notice_months, curve_ZN_short_ZT_3d, curve_UB_short_ZF_3d, curve_ZN_short_ZB_3d, basket_all6_3d, basket_ZF_ZN_3d, ZN_3d_enter_12_exit_15, ZN_3d_enter_15_exit_12, ZN_3d_enter_15_exit_16, ZN_3d_high_supply, ZN_3d_low_supply, ZF_3d_trend_up, ZT_3d_ex_fomc, UB_3d_trend_up, ZN_5d_nonquarter, ZN_3d_ex_payroll, basket_ZF_ZN_ZB_3d, ZN_ZF_both_prior_up, curve_ZN_short_ZT_5d, ZN_close_window_E, ZN_3d_high_rv, ZN_3d_low_rv.

Top of the development ranking:

- ZF_h5_15:00: dev n 103 mean 3.95 bp t 5.26 USD/yr/1k 47536; val n 41 mean 3.02 t 2.43 USD/yr/1k 35427
- ZF_h5_16:00: dev n 103 mean 3.87 bp t 5.19 USD/yr/1k 46482; val n 42 mean 4.03 t 2.48 USD/yr/1k 48498
- ZN_h5_15:00: dev n 103 mean 3.69 bp t 4.93 USD/yr/1k 44404; val n 41 mean 2.56 t 1.96 USD/yr/1k 30065
- ZN_h5_16:00: dev n 103 mean 3.64 bp t 4.88 USD/yr/1k 43752; val n 42 mean 3.41 t 2.10 USD/yr/1k 41027
- ZF_h4_15:00: dev n 103 mean 3.30 bp t 5.03 USD/yr/1k 39734; val n 41 mean 2.79 t 2.35 USD/yr/1k 32723

Published holdout, not recomputed: +5.94 price bps, t 0.88 at the research cost; the desk view of that same holdout was +7.27, t 1.08. Paper trading is how that gets confirmed.

Verdict: yes. 15:00 is a patient entry. The verdict is the pre-registered ZN three-day trade, not the development-best cell in the 100.

## FOMC-1, the meeting drift

H1 is long from 15:00 two sessions before the statement to 15:00 the session after. Both clocks are 15:00, so the fill is patient even though the position is open through the statement. H2 trades the press conference and has to be in at the statement move: urgent.

Development gross is 11.33 price bps (n 69). The published study was 11.33 on 69 meetings.

H1 primary 1k, order 1.0k DV01: dev n 69 gross 1.80 net 1.75 bp t 1.15 Sharpe/trade 0.16; val n 31 gross 1.99 net 1.94 t 1.11

On ZN that is 11.03 price bps in development (t 1.15) and 12.24 in validation (t 1.11). The t-statistics clear the bar of 1 by a small margin.

H1 primary 10k, order 10.0k DV01: dev n 69 gross 1.80 net 1.72 bp t 1.13 Sharpe/trade 0.16; val n 31 gross 1.99 net 1.91 t 1.09

H2 primary (ZN, regime, exit 60 minutes, lookback 8), desk cost: H2: dev n 26 gross 0.93 net 0.88 bp t 1.46 Sharpe/trade 0.22; val n 31 gross -0.16 net -0.21 t -0.40

Same H2 at one tick plus 2.50: H2 stress: dev n 26 gross n/a net 0.70 bp t 1.16 Sharpe/trade 0.18; val n 31 gross n/a net -0.38 t -0.74

Family: 82 pre-registered (35 H1 + 47 H2) plus 30 declared (112 counted). Best on development: ZN_trend_up_ex_payroll: dev n 31 mean 5.34 bp t 1.95 USD/yr/1k 19329; val n 10 mean 2.85 t 1.27 USD/yr/1k 7139. Holm p 1.000, deflated Sharpe 0.449.

Size 17.4k DV01 (depth_share_of_top_of_book). Development, in sample: 91939 USD per trade (sd 194640), 332693 USD per year (sd 370259). Validation at that same size: 48649 USD per trade, 121705 USD per year. This size is the development winner, a payroll filter with 10 validation meetings, not the H1 primary. Holm does not clear. Do not size the filter.

Declared variants: ZN_trend_up, ZN_trend_down, ZN_ex_payroll_cpi, ZN_ex_month_end, ZN_month_end_only, ZN_sep_only, ZN_no_sep, ZN_press_conference, ZN_day_Tm1, ZN_day_Tp1, basket_trend_up, ZN_trend_up_ex_month_end, ZN_trend_up_ex_payroll, curve_ZN_long_ZT_short, curve_ZN_long_ZT_short_trend_up, ZN_clock_16, ZN_enter_12_exit_15, ZN_fade_primary, basket_all6, ZF_trend_up, UB_trend_up, ZN_trend_up_window_Tm1_T, ZN_trend_up_window_T_Tp1, ZN_prev_meeting_up, ZN_prev_meeting_down, curve_ZT_long_ZN_short, ZN_exit_before_statement, ZN_post_statement, ZN_flat_across_statement, ZN_trend_up_clock_16.

Top of the development ranking:

- ZN_trend_up_ex_payroll: dev n 31 mean 5.34 bp t 1.95 USD/yr/1k 19329; val n 10 mean 2.85 t 1.27 USD/yr/1k 7139
- ZN_ex_payroll_cpi: dev n 49 mean 3.33 bp t 1.64 USD/yr/1k 19027; val n 27 mean 0.99 t 0.50 USD/yr/1k 6708
- h1_ZN_T-2..T+2: dev n 69 mean 2.24 bp t 1.39 USD/yr/1k 18071; val n 31 mean 0.60 t 0.25 USD/yr/1k 4689
- ZN_trend_up_clock_16: dev n 35 mean 4.09 bp t 1.40 USD/yr/1k 16695; val n 10 mean 2.54 t 1.25 USD/yr/1k 6350
- ZN_trend_up: dev n 35 mean 4.06 bp t 1.43 USD/yr/1k 16580; val n 10 mean 2.85 t 1.27 USD/yr/1k 7139

Published H1 holdout, not recomputed: +21.2 price bps, t 1.22. One meeting moves it. H2 was already rejected on the seen validation.

Verdict: H1 yes; H2 no. H1 enters and exits at 15:00, so the desk cost is the cost. H2 has to trade off the statement and is judged at the one-tick stress.

## What is worth paper trading, and what is dead

Paper trading means a small live book whose rules are already frozen. It does not mean trading the development winner of a search.

1. EOM-1 primary: long ZN from 15:00 three sessions before month-end to 15:00 on month-end, 1k DV01 to start. Patient. Confirm with paper trading; the published holdout was positive and thin.
2. FOMC-1 H1 primary: long ZN from 15:00 on T-2 to 15:00 on T+1. Patient. The published holdout was positive and concentrated in a few meetings, so the paper book should be small and the rule must stay frozen.

Dead at the desk cost, or dead once the urgent fill is priced honestly:

- GK-112 fade. Development is negative. Validation of the sign fade is flat, and the z-weighted fade the study measured is the one that stays negative. The market keeps the first minute.
- FOMC-1 H2, statement versus press conference. Urgent, and the seen validation does not pay.
- AUC-1 as a stand-alone book. Even where the seen sample is positive at the desk cost, the post-leg is urgent and the published AUC-1b holdout gross was about zero.
- Development winners are not promoted, even when a Holm p is small. EOM's ZF five-day cell clears Holm and still is not the pre-registered primary. FOMC's payroll filter and the GK basket do not clear Holm.
- GK-112 ride, once the fill is priced at one tick. The desk cost flatters a trade that has to be done in the minute after 08:30.

Depth used for the size cap is 25% of the median top-of-book size on 08:30 mornings in the quote file. The patient cap uses 08:25-08:30 as a normal-hours proxy, which is conservative for a 15:00 entry because the book is already thinner into a payroll print. The urgent cap uses 08:30-08:35. Contract counts and the resulting DV01 caps are in results.json. Prices are not.
