# B_intraday_hours: Intraday, 1 hour to end of session

8 ranked ideas (15 verified entries incl. duplicates), 3 rejected by peers. Scoring rule: `scripts/build_final_list.py`.


## Tier 1 (4)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | CL-022 | Auction-day pressure is smaller when non-dealers take more of the auction | 3/0/0 | 1.00 | A | 60-240 | yes | have_databento |  | GM-132, GM-300, GK-184, GM-078, GM-063, GK-086, GK-108 |
| 2 | GM-254 | Intraday Multi-Factor OIS Decomposition of Central Bank Statements vs Pressers | 1/0/0 | 1.00 | A | 15-90 | yes | have_databento |  |  |
| 3 | GK-263 | Coupon-issuance beta of TGCR rises as Fed liquidity falls | 2/0/0 | 0.93 | A | 30-180 | yes | free |  | CX-018 |
| 4 | GM-307 | Intraday 2x2 Unwind Classifier: Separating Leveraged Swap-Spread vs Basis-Trade Liquidations | 0/1/0 | 0.70 | A | 30-180 | no | bloomberg |  |  |

## Tier 2 (2)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | GM-305 | MBS Negative-Convexity Paying Flow in 10Y SOFR Swap Spreads and 2s10s Steepeners | 0/1/0 | 0.62 | A | 30-120 | no | bloomberg |  |  |
| 2 | GM-250 | Eris SOFR Swap Futures vs CME Treasury Futures DV01-Neutral Invoice Spread | 0/1/0 | 0.51 | D | 15-120 | no | databento_buy |  |  |

## Tier 3 (2)

| # | id | idea | votes K/M/D | quality | grade | horizon | test now | data | our test | also covers |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | CL-021 | RMP coupon allocation: operation-day pressure in the 0-3y sector | 0/2/1 | 0.26 | D | 60-240 | yes | have_databento |  |  |
| 2 | GM-268 | MBS Convexity Hedging Spillover into the Futures Leg of the Treasury Cash-Futures Basis | 0/0/1 | 0.15 | E | 30-240 | no | paid_other |  |  |

## Rejected by peers (3)

| id | idea | why |
|---|---|---|
| GK-286 | JGB bid-to-cover surprise hits after the 12:35 result | agy: JGB-specific 12:35 JST bid-to-cover trade explicitly not transferable to UST futures without JGB execution infrastructure. \|\| codex: Japan-only strategy, with a fixed bid-to-cover cutoff that ignores changing auction size. |
| GK-307 | SOFR midcurve straddle sale into minutes | agy: Grade E SOFR mid-curve straddle sale into FOMC minutes; thin mid-curve bid-ask and occasional hawkish minutes jumps (CX-035) erode net carry. \|\| codex: Entering the prior session and covering after the release requires an overnight hold, which the rule forbids. |
| GK-299 | Foreign buying of KTB futures on an equity crash | agy: Grade E Korean equity-crash transfer; buying ZN at 14:00 ET simply because ES is down >1.5% fails badly in positive stock-bond correlation regimes (see GK-095). \|\| codex: Equity drawdowns have unstable Treasury signs in inflation regimes, and the 14:00-to-close trade is broad. |
