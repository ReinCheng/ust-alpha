# L0 batch 50: the remaining three adviser candidates (pre-registration)

Written 2026-12-10 by Claude (push time in git), before any return of these cards was computed. The
owner asked to test the remaining candidates of `research/ideas/round49_2026-12-10/FROM_ADVISERS.md`
(ranks 5-7, from Gemini Deep Research). Two independent builds each.

## Cards

### FEDALIGN-1: follow speeches aligned with the Chair, fade the ones that are not

Press-conference transcripts are not on disk, so the Chair's reference text is the Chair's latest
Board speech or testimony released strictly before the item. Items: every Board speech or testimony
in `data/speeches/fed_board_speeches.csv` by a Governor, Vice Chair or Vice Chair for Supervision
(not the Chair, not staff), time usable, not prerecorded, outside blackout, release time t0 in
08:00-14:30 New York, and no 08:30/10:00/14:00 release or FOMC statement in [t0-10m, t0+35m]. Text:
the article body of the item's page (as SPTONE-1, batch 46 rule T2). Alignment a = cosine similarity
of TF-IDF vectors (unigrams and bigrams, English stop words removed, sublinear tf, vocabulary and idf
fitted only on items released before the current year) between the item and the Chair's reference
text; aligned = a above the median a of the previous 40 scored items (strictly earlier). Move dR =
the change in the front-year SR3 pack rate (Eurodollar pack before 2022-06-06) from t0-5m to t0+30m;
trade only if |dR| is at least the median |dR| of the previous 40 items. **Rule:** aligned → follow
the move (dR > 0 hawkish → DV01-neutral 2s10s flattener, short ZT long ZN; dR < 0 → steepener);
not aligned → fade it (the opposite trade). Enter at t0+31m, exit at the 15:00 New York mark three
sessions later. Secondaries (Holm): S1 aligned items only; S2 not-aligned items only; S3 exit at the
same day's 15:00 mark.

### TVRP-1: the Treasury variance risk premium as a weekly predictor

VRP_t = (ZN near-expiry 30-day constant-maturity ATM implied vol, `zn_option_iv/constant_maturity`,
annualised, squared) minus the HAR forecast of the next 22 sessions' realised variance (daily,
weekly, monthly realised variance of ZN 5-minute log returns, 08:20-15:00 New York; HAR
coefficients re-fitted each January on all earlier data, first fit on 2010-06..2011-12; trading
starts 2012). Both known at the session's 15:00 mark (IV from the latest valuation with
`available_at` at or before 15:00). z = (VRP_t - mean of the previous 252 sessions) / sd of the
previous 252. **Rule (Choi, Mueller and Vedolin 2017: a high variance premium predicts higher bond
excess returns):** each Friday at 15:00 (or the week's last session), position in ZN = clip(z, -2,
+2) / 2 units of USD 3k DV01, held to the next week's last 15:00 mark. Secondaries (Holm): S1 trade
only when |z| > 1 (sign of z, 1 unit); S2 the 5s30s curve: z > 0 → DV01-neutral steepener long ZF
short ZB, scaled as H1; S3 daily rebalancing of H1.

### SR3CVX-1: SR3 deferred slope against the Treasury forward slope, net of convexity

Each session at the 15:00 mark: F_k = 100 - price of the k-th quarterly SR3 contract (Eurodollar
before 2022-06-06; the strip `stir_strip`), k = 1..20. Futures slope S_fut = mean(F_13..F_20) -
mean(F_5..F_8) (years 3-5 minus year 2). Forward slope S_fwd = the same quarterly windows from the
GSW nominal instantaneous forward curve of the previous session (latest row strictly before the
session). Convexity term C = 0.5 sigma^2 (mean T1 T2 over 13..20 - mean T1 T2 over 5..8), sigma =
ZN 30-day ATM normal vol in rate terms (implied vol times the ZN futures yield level proxy: GSW
7-year par yield; known before the session). Residual e = S_fut - S_fwd - C; z = (e - 252-session
mean) / 252-session sd. **Rule:** fade |z| > 1.5: z > 1.5 (futures slope too steep) → sell the
deferred pack (contracts 13-20) and buy the front pack (5-8), DV01-neutral, USD 3k DV01 per leg;
z < -1.5 the opposite; exit when |z| < 0.5 or after 20 sessions. Costs: tick-v1 per contract
(STIR) on every leg. Secondaries (Holm): S1 thresholds 2.0/0.5; S2 no convexity term (C = 0).

## Common rules

Batch 31 rules: development 2010-06-07..2018-12-31 (TVRP-1 2012..2018), validation 2019-2022,
recent 2023-2024, seal 2025-01-01; development floored daily t >= 2, gross >= 3x the round trip,
batch 16 admission on development and validation, recent net > 0; Holm within card; daily
correlation with CLOCKWF-1's 2019-2024 book reported (a pass needs below 0.3); both builds agree.
desk-v1 via `ustalpha.eval.desk_cost` for Treasury futures, tick-v1 for STIR (never printed),
one-tick stress. **If a card passes:** one read of 2025-01-01..2026-11-30 by Claude with the frozen
code (new families). Options are inputs only (owner rule): no option position is taken.

## Who screens what

- FEDALIGN-1: I (`claude/b50i/`, `claude-r0-20261210`) and J (`claude/b50j/`, `claude-r1-20261210`).
- TVRP-1: K (`claude/b50k/`, r0) and L (`claude/b50l/`, r1).
- SR3CVX-1: M (`claude/b50m/`, r0) and N (`claude/b50n/`, r1).

Trial ids `<ID>/<arm>/<build>` (one hyphen in the ID).

## Results

H1, net bp per trade or week (floored daily t):

| card | screen | development | validation | recent | verdict |
|---|---|---|---|---|---|
| FEDALIGN-1 | I | +0.55 (1.01, 66 trades) | +0.90 (1.24) | +0.07 (0.05) | rejected |
| FEDALIGN-1 | J | +0.20 (0.30, 32 trades) | +0.14 (0.14) | +0.07 (0.05) | rejected |
| TVRP-1 (per week) | K | -0.09 (-0.34) | +0.26 (0.43) | +1.26 (1.82) | rejected |
| TVRP-1 (per week) | L | -0.10 (-0.36) | +0.27 (0.46) | +1.26 (1.83) | rejected |
| SR3CVX-1 | M | -2.17 (-1.38, 67 trades) | -4.13 (-2.18) | +6.94 (1.65) | rejected |
| SR3CVX-1 | N | -2.17 (-1.38, 67 trades) | -4.13 (-2.18) | +6.94 (1.65) | rejected |

**Decision (Claude, 2026-12-10): all three rejected; both builds agree on each; no 2025-2026 read.**
FEDALIGN-1: thin and noisy; aligned and not-aligned items earn about the same, so the alignment score
does not separate follow from fade (the two builds differ in trade counts through the text-fit and
release-time rulings, not in the verdict). TVRP-1: the variance premium has no development edge
(IC about 0 in 2012-2018); only 2023-2024 is positive. SR3CVX-1: the residual is persistently
negative (futures slope below forward slope after convexity) and fading it loses in 2010-2022.
**Card error disclosed:** the SR3CVX-1 leg wording (z > 1.5: sell the deferred pack, buy the front)
follows the move instead of fading it; both builds traded the fade, as the card's stated intent,
and both also ran the literal legs (XLEGS), which are negative in development too, so the error does
not change the verdict. Both builds also ruled that the ZN implied vol is a price vol, so sigma =
IV / 7-year duration (the card's IV x yield makes C about 50 times too small). All |r| with
CLOCKWF-1 <= 0.17.
