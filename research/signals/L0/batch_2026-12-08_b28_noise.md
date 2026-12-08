# L0 batch 28: how much of the cash residual is survey noise, and debt-ceiling bills (pre-registration)

Written 2026-12-08 13:05 New York by Claude. Batches 18-27 found no cash-lane sleeve. The fitted-curve
residual does revert (CRES-1: 0.93 bp to 0.24 bp over ten sessions) but no rule kept it after costs and
hedging. Before asking the owner for better cash data, we need to know how much of that reversion is
noise in the FedInvest 11:30 survey (a dealer-poll mid, not a trade) and how much is mispricing a
desk could earn. Neither item below is a sleeve card; both are diagnostics with no L0 verdict.
Cash-lane windows; development 2018-2020 only for W1 (CRES-1's development is already read, so W1
adds no new sample exposure); W2 reads 2019, 2021 and 2023 (development, validation, recent) for
debt-ceiling episodes only.

## W1 NOISE-1: the noise budget of the FedInvest survey

1. **Two prices, one bond, one day.** The 11:30 survey `buy_px` and the 15:30 `eod_px` of the same
   CUSIP and day, converted to yield, against the same-day futures move from 11:30 to 15:30 (ZT, ZF,
   ZN, UB at matching duration, from the basis-table CTD DV01): the residual disagreement (bp) by
   sector and year is an upper bound on measurement noise.
2. **Bounce-back.** First-order autocorrelation of daily changes in each CUSIP's NSS residual (18b
   fit): pure white measurement noise of variance s^2 gives autocorrelation -0.5 for the change; the
   observed value maps to a noise share of residual-change variance.
3. **Split of the CRES-1 reversion.** Using (1) and (2), the expected decay of a residual made only of
   noise, compared with the measured decay path (batch 18b impulse). Report the mispricing part in bp.
4. **What would be needed.** For the mispricing part alone, the round trip and hedge at desk-v1, and
   the daily t and Sharpe a residual-reversion book would have at 3k DV01 per bond with N bonds a day
   (N = 5, 20, 50), assuming independent residuals and the measured decay. This is arithmetic, not a
   backtest; it tells the owner whether better cash data (executable closes, intraday) is worth buying.

## W2 DEBTCEIL-1: bills around projected X-dates (event study, information only)

For the 2019 (development), 2021 (validation) and 2023 (recent) debt-limit episodes: identify bills
maturing within two weeks after the public consensus X-date (Treasury and CBO statements, dated and
cited), measure their yield against the interpolated bill curve (maturities outside D-30..D+60) from
60 sessions before the X-date to 30 sessions after the resolution, and report the peak kink, when it
built, and how fast it closed after the resolution. No trading rule is judged; if the kink is large
and closes predictably, a rule is written for the next episode only.

## Who screens

| item | screener | output |
|---|---|---|
| W1 NOISE-1 | Claude agent | `research/signals/L0/claude/b28w1/` |
| W2 DEBTCEIL-1 | Claude agent | `research/signals/L0/claude/b28w2/` |

## Results

| item | screener | result |
|---|---|---|
| W1 NOISE-1 | Claude agent | the FedInvest survey is precise: noise per price about 0.07 bp (long bonds) to 0.5 bp (2-year), robust measure, larger in March 2020; the four hours from the 11:30 survey to the 15:30 entry cost nothing. Of CRES-1's 0.70 bp ten-session decay, about 0.25 bp is curve-fit noise (the NSS tau pair switching on 17% of sessions), 0.02-0.15 bp is price noise and 0.30-0.43 bp is real mispricing; a 15:30 entry captures about 0.28 bp (batch 18c realised 0.29). What binds is not data: futures-hedged positions share the basis factor (pair correlation 0.42, Sharpe capped near 1), only about 13 bonds a day have s >= 2, and desk-v1 may understate seasoned off-the-run costs. Buying intraday or less noisy prices is not worth it; executable end-of-day bid/offer for off-the-runs would settle the cost question |
| W2 DEBTCEIL-1 | Claude agent | one large kink in four episodes: 2023 peaked at about 129 bp over the bill curve (bills maturing X to X+14 days) and halved the session after the deal was announced; 2021 kinks were 5-8 bp; 2019 shows no kink tied to the X-date. Every kink closed on deal news or a chamber vote, before the law was signed. Information only: a narrow rule may be written for the next episode (enter at a kink of 25 bp or more once Treasury names an X-date within 35 days; exit at the first deal or chamber vote; never hold past X-3), and it cannot be tested before it runs |
