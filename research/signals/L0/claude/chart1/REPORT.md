# CHART-1 L0 screen (lane B, Claude): chart images read by a neural network

Card: `research/signals/L0/batch_2026-12-07_ta3.md` (sections "Data and clock", "Card B", "What is
reported"). Method: Jiang, Kelly and Xiu, "(Re-)Imag(in)ing Price Trends", *Journal of Finance*
78(6), 3193-3249, 2023, <https://doi.org/10.1111/jofi.13268>. Run `claude-r0-20261207`, extract
`l0b10` (development sessions 2010-06-07..2018-12-31 only), out-of-sample years 2014-2018.

**Verdict: stops at L0.** The network reading 20-day chart images does not predict the next 5
sessions of ZN: out-of-sample accuracy 49.4% (base rate of "up" 54.7%), Spearman IC -0.028
(t -0.45), H1 net -0.025 bp per trade, daily net NW t -0.04, gross 0.6x the desk round trip.
Three of the four pass criteria fail; the fourth (IC above the benchmark's) holds only because both
ICs are below zero.

## 1. Files

| file | content |
|---|---|
| `chart1_data.py` | clock, daily bars, same-contract chain, JKX image drawing, labels, statistics helpers (no torch) |
| `chart1.py` | networks, walk-forward, H1 trade rule, every reported statistic; writes the outputs below |
| `test_chart1.py` | known-answer and causality tests of the data layer (synthetic data; 6 pass) |
| `results.json` | every aggregate statistic (no prices, no images, no cost parameters) |
| `trials.jsonl` | 30 rows: one per evaluated variant and metric |
| `impulse_zn.png` | the one figure: mean ZN path around long and short signals (a statistic, not a price chart) |

Reproduce (PyTorch is not a project dependency; `--with torch` is a throwaway overlay and leaves
`pyproject.toml` and `uv.lock` untouched):

```
USTALPHA_DATA_DIR=<repo>/data/studies/l0b10 CHART1_CACHE=<scratch dir> \
  uv run --locked --with torch python research/signals/L0/claude/chart1/chart1.py
uv run --locked pytest research/signals/L0/claude/chart1/test_chart1.py
```

`code_sha256` in `results.json` and every trial row is the sha256 of `chart1.py`; the data
module's hash is stored beside it. A cold run takes about 30 minutes on an Apple-silicon GPU (MPS);
with the cache, about 40 seconds.

## 2. What was done

**Model.** PyTorch 2.15.0 imported through `uv run --locked --with torch` without changing the
project's lock, so the card's CNN was used (not the scikit-learn fallback). Device: MPS.
Determinism: all seeds fixed (`torch.manual_seed`, a seeded shuffle generator,
`use_deterministic_algorithms`); the run refits one cached fit (images, 2014, seed 0) from scratch
and compares the probabilities bit for bit: identical. (CPU and MPS give slightly different floats;
the numbers here are MPS.)

**Data and clock** (card, "Data and clock"; PROCESS 2b):

- Outright contracts only: the extract's "every listed contract" also holds calendar spreads
  (`TNH6-TNM6`) and user-defined instruments (`UD:Z1: TL ...`); rows whose symbol is not
  root + month code + year digit are dropped. TN rows before 2016-01-11 dropped (card).
- Mark = close of the 14:59 New York bar (else the last bar 14:00-14:59) of a contract on its
  session date; fill = close of the first bar 15:00-15:14 (one minute after the mark). Daily bar of
  (contract, session): open = first bar of the session, high/low/volume over bars **starting before
  15:00 on the session date**, close = mark. Bars after the mark (15:00-17:00) are not in that
  session's bar, so an image never sees anything after its 15:00 mark.
- Calendar of a root = sessions whose front (by volume, `rolls.parquet`) has a mark.
- Chain: the bar shown for session i is the front contract's own bar; the close-to-close return
  into i uses that contract's marks at i-1 and i (the extract holds every contract, so the new
  front's previous mark exists). P&L of (i, i+1] uses the contract held from fill i, h_i =
  front(i+1) (positions roll at the 15:00 fill of the session before the switch), fill to fill.
  No return spans two contracts.
- Units: yield bp per unit = price ratio x 1e4 / duration, durations of `src/ustalpha/ta/engine.py`
  (ZF 4.4, ZN 6.3, TN 8.0, ZB 15, UB 22) and ZT 1.9 (the engine has no ZT; TREND-1's README value).
  One unit = USD 3k DV01. Desk cost per order at USD 3k DV01 from the extract (`desk-v1`); its
  parameters are not printed anywhere.

**Images** (JKX 20-day format, card): 64 x 60 pixels, black/white; 3 pixels a day (open tick left,
high-low bar centre, close tick right); prices are the chain index (cumulated same-contract
close-to-close returns, so rolls never show a jump) with each day's open/high/low placed relative
to its own close; the 20-day moving average of that index drawn as a line through the centre
columns; top 51 rows scaled to the window's min-max of low, high and average; one blank row; the
bottom 12 rows hold volume scaled to the window's maximum. An image needs 39 consecutive finite
returns (20 bars + 19 more for the first average). 10,526 images pooled over six roots (2,104 each
for ZT ZF ZN ZB UB, 706 for TN). A scratch render of three ZN images was checked by eye against
JKX's format and kept outside the repository; no image of real prices is delivered.

**Labels.** y = 1 if the sum of the next 5 per-interval P&Ls from fill i (fill i to fill i+5) is
> 0; the 20-session label likewise (separate models).

**Walk-forward** (card): one pooled, contract-agnostic model; test year Y = 2014..2018, training
rows = session year < Y **and** label exit before 1 January Y (purge: no training label reaches
into the test year). Early stopping on the chronologically last 20% of the training rows; fit rows
must also finish their label before the first validation date. Fit rows grow from 3,375 (Y = 2014)
to 7,728 (Y = 2018), validation 850-1,944.

**Network** (JKX I20): three blocks of conv 5x3 (64, 128, 256 channels; first block stride (3, 1),
dilation (2, 1)), batch norm, leaky ReLU 0.01, max pool (2, 1); dropout 0.5; linear to two classes:
708,866 weights. Xavier-uniform init, Adam lr 1e-5, batch 128, cross-entropy, stop after 2 epochs
without a lower validation loss (cap 60, never reached for images), best epoch kept; ensemble =
mean probability of seeds 0-4.

**Benchmark** (card): the identical pipeline (rows, labels, walk-forward, optimiser, early
stopping, dropout, 5-seed ensemble) with an MLP 40-64-64-2 on the vector of the last 20
close-to-close returns (divided by their own sd) and 20 volumes (divided by their maximum). Also a
logistic regression on the same vector (reported).

**H1** (card): ZN, each session of 2014-2018 opens a 1/5-unit tranche, long if p > 0.5 + m, short
if p < 0.5 - m, m = 70th percentile of |p - 0.5| of the ensemble's in-sample probabilities on ZN's
training rows of that walk-forward year (m = 0.053, 0.054, 0.073, 0.079, 0.121 for 2014-2018), held
from fill i to fill i+5. Cost per tranche: 2 desk orders plus 2 per roll inside the hold, no
netting (netting is a reported variant). Daily net = sum of the five live tranches / 5, entry order
booked on the entry interval, exit order on the last, roll orders on the roll interval; NW t lag 10
on the daily series is the decision statistic. Stress: one tick + USD 2.50 per contract per round
trip.

### Readings and deviations (all fixed before any out-of-sample statistic was read)

1. "One image per (contract, session)" read as one image per root and session from its front chain
   (not one per listed contract: deferred contracts would add near-copies with thin volume).
2. Daily-bar high/low/volume stop at the mark (15:00); "high/low over the session" would otherwise
   use 15:00-17:00 bars after the decision.
3. Decision IC = ZN Spearman IC of p against the realised 5-session P&L (the trading contract);
   pooled IC reported. IC t uses n/H effective observations (overlap).
4. m from ZN's own training-year probabilities (pooled rows only when a root has fewer than 100,
   i.e. TN in 2016-17 for the replication runs).
5. Tranches whose exit would fall after 2018-12-31 are not opened (last sessions of 2018).
6. Sub-period rule read as: the overall daily net mean is positive and at least 2 of 3 sub-periods
   are positive.
7. Intraday variant: the same three conv blocks on 64 x 180 images (60 five-minute bars 09:00-14:00
   of the front, 60-bar average of the session's five-minute closes), not JKX's 96-pixel-high I60
   network; label = sign of 14:01 fill -> 15:00 mark; side = sign(p - 0.5) every session, no m.
   **Subsampled: one seed instead of five** (the shared machine ran out of memory and swapped
   during the intraday fits; seeds 1-2 were fitted for 2014-2017 and dropped for consistency).
8. Added after the first fits showed early stopping at epoch 1-3 and before any out-of-sample
   statistic was read: the same pipeline at lr 1e-4 (images and benchmark), reported only. JKX's
   lr 1e-5 suits far larger training sets; on 3-8 thousand images the network stops almost
   untrained. Logged in `trials.jsonl`; it does not decide.
9. Early stopping: images stopped at a mean of 3.3 epochs (best epoch 1.3); the MLP benchmark ran
   longer (mean 17 epochs; 3 of 25 fits reached the 60-epoch cap with the loss still falling by
   tiny amounts).

## 3. Results against each pass criterion

| criterion (card) | value | pass |
|---|---|---|
| H1 net NW t >= 2.0 (2014-2018, daily, lag 10) | **-0.04** (net -0.0015 bp/day, -0.025 bp/trade, USD -4.5 a day at 3k) | no |
| sign in >= 2 of 3 sub-periods (overall positive) | 2014-15 +0.006 bp/day (t 0.10), 2016-17 +0.029 (t 0.47), 2018 -0.081 (t -0.99); overall negative | no |
| gross >= 3x desk round trip | gross 0.034 bp/trade (t 0.06) = **0.62x** | no |
| OOS IC above the lagged-return benchmark's | images -0.028 vs benchmark -0.043 (ZN) | formally yes, both below zero |

Both ICs are indistinguishable from zero (t -0.45 and -0.67) and below it.

### Classification, out of sample 2014-2018

| model | ZN accuracy | ZN IC (t) | pooled accuracy | pooled IC (t) |
|---|---|---|---|---|
| CNN on images, 5 sessions (H1 model) | 0.494 | -0.028 (-0.45) | 0.498 | -0.031 (-1.16) |
| MLP benchmark, lagged returns + volume | 0.502 | -0.043 (-0.67) | 0.502 | -0.037 (-1.37) |
| logistic regression, same vector | 0.523 | 0.020 (0.31) | 0.517 | 0.001 (0.04) |
| CNN trained on ZN images only | 0.519 | 0.023 (0.36) | - | - |
| MLP trained on ZN only | 0.504 | -0.025 (-0.39) | - | - |
| CNN, 20-session label | 0.544 | 0.056 (0.44) | 0.526 | 0.045 (0.82) |
| MLP, 20-session label | 0.520 | -0.042 (-0.32) | 0.505 | -0.028 (-0.51) |
| CNN, lr 1e-4 (sensitivity) | 0.555 | 0.080 (1.26) | 0.533 | 0.045 (1.67) |
| MLP, lr 1e-4 (sensitivity) | 0.521 | -0.034 (-0.53) | 0.513 | -0.030 (-1.11) |
| intraday CNN (14:00 -> 15:00, 1 seed) | 0.509 | 0.018 (0.64) | 0.496 | -0.007 (-0.54) |
| intraday MLP | 0.507 | 0.011 (0.40) | 0.511 | -0.005 (-0.41) |

Chance: the share of "up" 5-session outcomes in 2014-2018 is 54.7% for ZN (53.4% pooled), so a
model that always says "up" scores 0.547 on ZN. Only the lr 1e-4 CNN edges past it (0.555), and it
predicts "up" on 69% of sessions: it mostly learned the up-drift of bond prices in the training
years. Its per-year ZN ICs swing in sign (+0.18, +0.02, -0.01, +0.29, -0.11); the 20-session CNN's
(-0.17, -0.12, +0.17, +0.28, +0.30) rest on about 12 independent outcomes a year. H1 model
per-year ZN IC: +0.06, -0.03, -0.09, +0.22, -0.08.

### H1 detail (ZN, pooled CNN)

379 tranches (76 a year), 74% of sessions with a position, 5-session hold. Long 203 (gross +0.19,
net +0.14 bp, hit 53%), short 176 (gross -0.15, net -0.21 bp, hit 47%). Per-trade gross sd 9.2 bp;
MDE at t 2 = 2 x 9.2 / sqrt(248 independent holds) = 1.17 bp per trade (the card estimated 1.5 bp
a week). Regimes (2c): 2014-15 +0.006 bp/day (t 0.10), 2016-18 -0.006 (t -0.13). Concentration
(2c): total net is negative, so best-day and best-trade shares are not defined; without the best
1% of trades -0.31 bp/trade; leave-one-year-out daily means -0.004, -0.003, +0.012, -0.031, +0.018
bp (dropping 2014, ..., 2018): 2017 carries what little there is.

| ZN variant (reported) | trades | gross bp/trade | net bp/trade | daily net NW t | gross / round trip |
|---|---|---|---|---|---|
| H1 (decision) | 379 | 0.034 | -0.025 | -0.04 | 0.62 |
| stress: tick + USD 2.50 | 379 | 0.034 | -0.212 | -0.34 | - |
| entry and exit one bar later (15:01) | 379 | 0.059 | 0.001 | 0.00 | 1.09 |
| netted tranches | 379 | 0.034 | -0.025 | -0.01 | 0.62 |
| CNN trained on ZN only | 408 | 0.879 | 0.822 | 1.01 | 16.2 |
| CNN at lr 1e-4 | 254 | 0.348 | 0.291 | 0.34 | 6.4 |
| benchmark MLP, same rule | 393 | -0.322 | -0.380 | -0.60 | -5.9 |

The ZN-only CNN is the best reported variant (net t 1.01; sub-periods -0.002, +0.129, +0.015
bp/day; USD 162 a day at 3k): below every gate and one of several reported variants, so read as
noise.

Other five contracts, same pooled model, own m (net bp/trade, daily net NW t): ZT -0.58 (-1.38),
ZF -0.10 (-0.16), TN +0.53 (+0.46, 2016-18 only), ZB -0.11 (-0.19), UB -0.35 (-0.71). All six roots
pooled daily: -0.010 bp/day, NW t -0.66.

Intraday variant (14:01 -> 15:00 mark, every session; gross bp/trade, gross t): ZT +0.009 (0.36),
ZF +0.034 (1.04), ZN +0.024 (0.78), TN -0.096 (-2.51), ZB -0.008 (-0.32), UB +0.003 (0.14). Every
gross is below the desk round trip. The largest |t| is TN's, negative, one of six (a 5% Bonferroni
bar is 2.64), on 2016-18 only.

### Does the network only learn trend? (pre-mortem, card)

No: it learned the opposite. On the 1,249 ZN out-of-sample sessions, the correlation of H1's
position with the sign of TREND-1's H1 forecast (README section 1, scales fitted on development)
is **-0.27** (-0.48 on days with a position; the image signal agrees with the trend sign on only
27% of active days); p - 0.5 against the TREND-1 forecast -0.42; position against the sign of the
last 20-session return -0.13; against the last session's return sign -0.07. The impulse figure
shows it: long signals follow a 20-session fall of about 3.6 bp and short signals a rise of about
7 bp, and after the fill both paths stay within about 1 bp of zero (bands about +-2.5-3.5 bp). The
network is a weak 20-day reversal reader, and the reversal did not pay in 2014-2018. The image and
benchmark probabilities correlate only 0.10: two different weak signals, both near zero.

## 4. Comparison with Jiang, Kelly and Xiu (2023)

JKX train CNNs on US stock price charts and find that the learned patterns predict returns better
than predefined trend signals, give more profitable strategies, work on longer time scales than
they were trained on, and transfer to international markets (abstract, Crossref record of the DOI
above). The card summarises their weekly long-short Sharpe as above 2 gross. Why the effect need
not carry here, and what this screen can and cannot say:

- **Cross-section vs time series.** JKX's portfolios sort thousands of stocks each period; the
  market move cancels in the long-short. Here there is one market (six Treasury futures that move
  almost together), so the task is to call the direction of rates, which macro news dominates.
  Pooling six roots adds images, not independent outcomes.
- **Training size.** JKX's networks learn from a very large panel of stock images; ours see 3,375
  to 7,728 per walk-forward year. With lr 1e-5 the network stops after one or two epochs
  (validation loss rises at once), so the H1 model is nearly untrained. The lr 1e-4 sensitivity
  trains a little more and mostly learns the up-drift.
- **Power.** MDE 1.17 bp per 5-session trade against a gross of 0.03 bp: the screen can find only
  a large effect; it finds none. A JKX-sized edge in accuracy terms (a few points above 50%) would
  need far more independent outcomes than five test years of one contract give.
- What the screen does show: on this sample a JKX-style chart reader, a lagged-return MLP and a
  logistic regression are all at chance for ZN, and the chart reader's positions lean against the
  trend.

## 5. Data problems and notes

- The extract's "all contracts" includes spreads and UD instruments (filtered, section 2). The roll
  table starts 2010-06-08, so 2010-06-07 has no front and is not in the calendar.
- UB: two fills fell back to the 14:59 mark (no 15:00-15:14 bar of the held contract); no other
  root had a fallback. One close-to-close return per root is undefined (the first session).
- TN has 744 sessions (2016-01-12..2018-12-31) and 706 images; it enters training only from the
  2017 test year and its H1 replication covers 2016-18.
- ZT duration 1.9 is not in `ta/engine.py`; taken from TREND-1's README. Ticks and point values
  come from `ustalpha.units` (only ZN's enter a reported number, through the stress cost).
- The cold run was slowed by memory pressure from other processes on the shared machine (about
  17 GB of swap in use); the intraday variant was cut to one seed for that reason (item 7).

## 6. Plain-language summary

We drew the last 20 days of each Treasury future as a small black-and-white bar chart, the way the
Jiang-Kelly-Xiu paper does for stocks, and trained a small image-reading neural network to guess
whether the price would be higher a week later. Each year it was trained only on earlier years and
then tested on the new year, 2014 to 2018. It guessed right 49% of the time on the 10-year future,
while simply saying "up" every time would have been right 55% of the time. Trading on its strongest
calls earned nothing after costs (about minus USD 4.5 a day on USD 3k of risk per bp), and the small
gross gain was well under the three-times-cost bar. A plain network fed the last 20 daily returns
did no better. What the chart reader did learn was mostly "buy after a fall, sell after a rise",
the opposite of trend following, and that did not work in these years. Charts read by a network
give no usable signal for ZN at a one-week horizon here; the card stops at L0.
