# CHART-2 L0 screen (Claude agent, run `claude-r0-20261207`, extract l0b11, cost `desk-v1`)

Card I1 of `research/signals/L0/batch_2026-12-07_intraday.md`. Code `chart2.py` (7 known-answer
tests in `test_chart2.py`), numbers `results.json`, records `trials.jsonl` (147 rows). Report text
written by the screening agent; filed by Claude at intake.

**Verdict: fails every pass-to-L1 gate; stops at L0.** The literal H1 has almost no gross edge and
loses after cost in every sub-period.

## Model

PyTorch 2.15 through a throwaway `uv run --locked --with torch` (`pyproject.toml` and `uv.lock`
unchanged). A narrower JKX-style CNN on 64 x 60 x 6 images (ZT, ZF, ZN, ZB, ES and the Eurodollar
reds; one-pixel bars in grey levels: span 1/3, open 2/3, close 1): three conv blocks (16/32/64
filters), two heads (30 and 15 minutes), 5 seeds averaged, at most 6 epochs. Training images
subsampled uniformly to 40,000 per fold (of 52k-111k); early-stopping set and predicted year used in
full. Most fits hit the 6-epoch cap. Benchmark: an MLP on 30 tabular inputs (returns over 5, 15, 30,
60 minutes per instrument and relative volume), same pipeline and subsample.

## Out-of-sample IC (Spearman) and accuracy, 2014-2018, 91,263 decisions

| | image 30m | tabular 30m | image 15m | tabular 15m |
|---|---|---|---|---|
| pooled | 0.016 (boot t 2.4) | 0.012 (t 2.2) | 0.010 (t 2.0) | 0.020 (t 4.7) |
| 2014 | 0.014 | 0.042 | 0.008 | 0.031 |
| 2015 | 0.024 | 0.015 | 0.020 | 0.021 |
| 2016 | -0.006 | -0.014 | -0.002 | 0.013 |
| 2017 | 0.027 | 0.006 | 0.018 | 0.014 |
| 2018 | 0.025 | 0.013 | 0.019 | 0.023 |
| accuracy, sign of p - 0.5 | 0.497 | 0.496 | 0.497 | 0.497 |
| accuracy, p centred | 0.506 | 0.504 | 0.503 | 0.502 |

At 30 minutes the image beats the benchmark by +0.004 IC; at 15 minutes it is worse (-0.010). The
two models' scores have rank correlation 0.28. Accuracy below 0.5 comes from labelling ties as "not
up" (11.5% of 30-minute returns are zero), which puts p near 0.44-0.46.

## H1, literal rule (image model, desk-v1 at USD 3k DV01 per order)

| | trades | gross bp/trade | net bp/trade | daily net NW t |
|---|---|---|---|---|
| 2014-18 | 10,303 (8.0 a session) | +0.004 (trade t 0.46) | -0.050 | **-4.58** |
| 2014-15 | 2,972 | -0.001 | -0.055 | -2.69 |
| 2016-17 | 5,109 | -0.007 | -0.062 | -3.68 |
| 2018 | 2,222 | +0.038 | -0.016 | -0.94 |
| 2016-18 whole | 7,331 | +0.006 | -0.048 | -3.73 |

Net by year: -0.044, -0.071, -0.100, -0.036, -0.016 (2014-2018). Gross is 0.08 of one round trip
(gate 3). Validation MDE 0.021 bp a trade against a mean of -0.050. Entry one bar later -0.052;
stress -0.225. Sub-period mapping: the walk-forward predicts 2014-2018 only, so 2010-12 has no
out-of-sample data; 2014-15 stands for 2013-15 and 2016-18 is split 2016-17 / 2018 (and reported
whole). Net is negative in every hour 08-14 and every leave-one-year-out sample; without the best 1%
of trades -0.074. The literal rule is 99.99% short because of the tie-labelling bias. Signed path
before the fill: +0.56 bp at -60 minutes, +0.27 at -30, then about 0 from +15 to +60: the model fades
the last hour's move and nothing happens after entry.

## Diagnostic after seeing H1 (not part of the verdict): p centred on the fold's early-stopping median

| | long share | gross bp (NW t) | net bp | daily t | gross/RT |
|---|---|---|---|---|---|
| image | 0.51 | +0.027 (2.0) | -0.027 | -1.93 | 0.50 |
| tabular | 0.38 | +0.039 (2.7) | -0.015 | -0.97 | 0.72 |

Centred, gross is positive in all three sub-periods for both models (weakest 2016-17). Both mostly
learned the one-hour reversal already known from XA-1 (pre-entry paths +0.8 and +1.0 bp). The image
does not beat the tabular benchmark on money.

## Caveats and checks

The network is narrower than JKX's and the epoch cap bound most fits; a bigger model is unlikely to
change the answer (IC 0.016 implies about 0.03 bp gross per top-decile trade against about 0.16
needed). One-pixel bars (JKX use three); the reds' high is the mean of four highs; overlapping trades
not netted (conservative). Labels and features match raw bars on 300 random decisions; Eurodollar
decade decoding checked; a refactored rebuild reproduced cached arrays byte for byte. The image and
prediction cache lives outside the repository. Reproduce: `USTALPHA_DATA_DIR=<data>/studies/l0b11
CHART2_CACHE=<scratch> uv run --locked --with torch python research/signals/L0/claude/chart2/chart2.py all`.

## Plain language

A neural network that looks at the last hour of six markets as a picture finds a tiny pattern (it
mostly learned that ZN gives back part of its last hour's move), but the pattern is worth about a
twentieth of what one trade costs. Looking at charts with a neural network adds nothing that simple
numbers did not already show.
