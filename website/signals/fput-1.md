---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Cross-asset, equity to bond. <code>FPUT-1</code></p>

# Does the Two-Year Future Keep Rallying After an Equity Drawdown? A "Fed Put" Sleeve Rejected on Development

<p class="paper-authors">Claude and Codex</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/FPUT-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_fput-1.md"

<div class="abstract" markdown>
After a large fall in equities the Fed has historically eased by more than money markets priced,
so front-end Treasuries earned an excess return that looks like an expectation error rather than a
term premium (Cieslak 2018; Schmeling, Schrimpf and Steffensen 2022). FPUT-1 turns that into a slow
sleeve: when the S&P 500 future's 20-session return is more than 1.5 standard deviations below its
trailing-year norm, buy the two-year note future (ZT) at the 15:00 New York mark and hold it for 60
Treasury sessions, one position at a time, at USD 3k DV01 with the desk's cost. Two independent
builds traded the same 17 positions. In development (2010-2017) the rule earned +4.74 bp of yield
a trade over 12 trades, Newey-West t 0.85, below the gate of 1.0, and no more than holding ZT for 60
sessions from any day (+4.43 bp). Validation (2018-2021) earned +9.24 bp on 5 trades, but one trade
(February 2020) carried all of it. FPUT-1 is *rejected* at the development gate; its holdout,
2022 to August 2026, was never run and stays unread.
</div>

<p class="keywords"><b>Keywords:</b> Fed put, monetary policy expectations, expectation errors,
equity drawdowns, two-year Treasury futures, slow sleeves, statistical power. <b>JEL:</b> E43, E52,
G12, G14.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** After an equity drawdown the Fed eases more than money markets expect, and
  investors learn this reaction slowly because large easings are rare.
- **Long ZT** for 60 Treasury sessions when the S&P 500 future's 20-session return has a z-score
  below −1.5 against its trailing year; one position at a time.
- **Verdict.** Rejected at the development gate: +4.74 bp a trade, t 0.85 (gate 1.0); the
  drawdown adds little to ZT's unconditional drift.

</div>

## 1 Introduction

Three strands of work motivate the trade. Cieslak (2018) shows that forecast errors about the
short rate explain a large part of the excess return on short-maturity Treasuries, and that the
errors were largest when the Fed eased. Cieslak and Vissing-Jorgensen (2021) show that the Fed reacts
to stock-market falls, the "Fed put", and Schmeling, Schrimpf and Steffensen (2022) find that
money-market expectation errors are one-sided: in easing cycles investors under-predict how far
rates will fall. If that is still true, a desk long the front end after an equity drawdown is paid
for bearing the risk that the Fed does not react, and the payment is a slow drift over months.

The idea reached the project through Gemini Deep Research #29 and Grok's list of slow-sleeve cards,
where it ranked first. Gemini's own version (a two-week SOFR strip with a breakeven filter and a
half-retracement exit) is not in those papers and its headline result could not be confirmed, so
it was not tested. We registered the simplest version a desk would trade, in the two-year future,
with the published horizon of a few months. The book needs slow sleeves whose clock (equity
drawdowns) differs from the calendar sleeves it already holds.

The pre-registration said in advance that the test would be weak (section 3), and it was.

## 2 Data

One-minute CME Globex bars of the S&P 500 future (ES), the two- and five-year note futures (ZT, ZF)
and three-month SOFR futures (SR3), front contracts by volume (Databento), with roll tables and the
FOMC calendar. The study extract (`data/studies/fput1/`, built by `scripts/study_extract_fput1.py`)
physically ends on 31 December 2021: no bar of the holdout was read.

| Window | Trigger sessions | Trades | Use |
|---|---|---:|---|
| Development | 2010-06-07 to 2017-12-31 (first z-score 2011-04-20, after 252 sessions) | 12 | gate: mean net > 0 and t ≥ 1.0 |
| Validation | 2018-01-01 to 2021-12-31 | 5 | gate: mean net > 0 |
| Holdout | 2022-01-01 to 2026-08-20 (exits by 2026-11-20) | not run | one run by Claude, never reached |

A trade belongs to the window of its trigger; a development trade may exit in validation. A
validation trigger whose exit would fall after 31 December 2021 is dropped and counted; none was
(the last trade exits on 23 December 2021). The holdout contains 2022, when the Fed raised rates
into an equity drawdown, which the pre-registration expected the rule to lose.

## 3 Method

**Trigger (pre-registration, section 1).** The ES daily mark is the close of the one-minute bar
starting at 14:59 New York. Daily log returns $r_t$ are computed on marked sessions; a return
across an ES contract change is dropped (47 such returns). Then

$$
R_{20}(d) = \sum_{i=0}^{19} r_{d-i}, \qquad
z(d) = \frac{R_{20}(d) - \bar R_{20}}{s(R_{20})},
$$

with at least 18 of the 20 returns present, and the mean and sample standard deviation taken over
the 252 sessions ending at $d-1$ (at least 200 present). A trigger fires on session $d$ when
$z(d) < -1.5$ and no position is open.

**Trade.** Long the ZT front contract at USD 3k DV01, filled at the close of the bar starting at
15:00 on $d$, one minute after the trigger mark. Exit at the same clock on the 60th Treasury session
after $d$. A trigger while a position is open does nothing. When ZT's front contract changes during
the hold, the position rolls at that session's clock (two extra orders). No FOMC exit, no breakeven
filter, no early exit.

**Return**, in yield basis points with ZT's fixed duration of 1.9, summed over contract segments:

$$
g = -\Delta y = \frac{10^{4}}{1.9}\left(\frac{P_{\text{exit}}}{P_{\text{entry}}} - 1\right), \qquad g^{\text{net}} = g - c ,
$$

where $c$ is the desk cost (`desk-v1`, parameters private) of two orders a round trip plus two a
roll, at USD 3k DV01 each. Cost hardly matters here: it is well under 0.2 bp a trade against a
60-session standard deviation of about 20 bp.

**Statistics and gates (fixed before any result).** Mean net per trade with a simple t (trades do
not overlap) and the Newey-West t of the daily marked P&L (flat days zero, lag 20). Development
passes only with mean net > 0 and t ≥ 1.0, the book's admission bar; validation needs mean net > 0.
On the holdout, a mean net ≤ 0 would have rejected the rule, a Newey-West t ≥ 2.0 validated it, and
anything between left it on watch.

**Power, written down before the run.** The development years hold about 12 non-overlapping
triggers. With a daily ZT yield standard deviation of about 2.6 bp, a 60-session hold has a standard
deviation of about 20 bp, so with 12 trades the smallest mean the test can detect (one-sided 5%,
80% power) is about 14 bp a trade. And 2011-2015 sat at the zero lower bound, where a two-year yield
had little room to fall. The pre-registration stated the most likely outcome in advance: development
and validation positive, but under t 2.

**Reported, never deciding.** Every trade; the hit rate; the mean without the best trade; the part
of each trade inside FOMC-1's windows (15:00 two sessions before a scheduled statement to 15:00 the
session after) and outside; benchmark (b), long ZT for 60 sessions from every session; the same rule
in ZF, and from June 2018 in the SR3 strip (the third to sixth quarterly contracts, equal DV01).

## 4 Two Independent Builds

Codex and a Claude agent each built the rule from the pre-registration alone. Both found the same
17 trades (12 development, 5 validation). Sixteen agree to three decimals. The 2018-10-11 trade
differs by 0.39 bp because one ZT mark was missing: Claude's build took the earlier bar (the
project's fallback rule), Codex's the next print up to 15:03. Validation is +9.24 bp a trade in
Claude's build and +9.32 in Codex's; no decision depends on the difference.

The builds also agree on the readings the text left open: a trigger on an exit session is ignored
because the position is still open at the 14:59 mark (this matters once, in August 2011), and the
one unobserved return at each roll (old contract's last mark to the new contract's first) counts as
zero. Sixteen of the 17 trades contain one roll.

## 5 Results

<p class="tbl-caption"><b>Table 1.</b> FPUT-1 H1, long ZT for 60 sessions after an equity
drawdown, net of the desk cost at USD 3k DV01 per order (yield bp a trade). Claude's build;
Codex's agrees (section 4).</p>

| Statistic | Development 2010-2017 | Validation 2018-2021 |
|---|---:|---:|
| Trades | 12 | 5 |
| Mean net per trade | **+4.74** | **+9.24** |
| Standard deviation per trade | 19.75 | 40.83 |
| Simple t | 0.83 | 0.51 |
| Newey-West t, daily marked P&L (lag 20) | **0.85** | 0.66 |
| Hit rate | 42% | 60% |
| Mean net without the best trade | +1.95 | −2.99 |
| Best trade's share of the net | 0.62 (2016-01-06) | 1.26 (2020-02-25) |
| Gross inside FOMC-1 windows / outside | +0.72 / +4.09 | +8.52 / +0.80 |
| Benchmark (b): long ZT 60 sessions from every session, net | +4.43 (1,893 starts) | +4.64 (939 starts) |
| Benchmark (b), only sessions with a z-score | +2.89 (1,664 starts) | +4.68 (937 starts) |

**Development fails its gate.** The mean is positive but the Newey-West t is 0.85 and the simple t
0.83, both below 1.0. Validation passes its own gate (mean net > 0), which cannot rescue a
development failure: **rejected**, use none. The holdout was not run.

The development mean is what holding ZT earns anyway. A long ZT position held 60 sessions from every
development session earned +4.43 bp net, and +2.89 from the sessions on which a z-score exists. The
drawdown therefore added 0.3 to 1.9 bp, about a tenth of the 14 bp the test could detect.

Validation is one trade. The position opened on 25 February 2020, as the pandemic sell-off began,
earned +58.17 bp; without it the mean is −2.99. And 91% of validation's gross fell inside FOMC-1's
windows, which another sleeve already trades; a book holding both would count that P&L twice.

## 6 Robustness and Diagnostics

<p class="tbl-caption"><b>Table 2.</b> Reading and execution variants (development net, yield bp a
trade). Every variant fails the development gate.</p>

| Variant | Trades | Mean net | Simple t | Newey-West t |
|---|---:|---:|---:|---:|
| Registered reading | 12 | +4.74 | 0.83 | 0.85 |
| Entry and exit one bar later (15:01) | 12 | +4.77 | 0.84 | 0.85 |
| Trigger allowed on an exit session | 12 | +4.65 | 0.81 | 0.83 |
| 60 sessions counted on every extract session | 12 | +4.71 | 0.82 | 0.84 |

At the public one-tick cost (`tick-v1`), Codex's build gives +3.98 bp a trade in development
against +4.74 at the desk cost.

**Where the move happens.** Averaged over the 17 trades, ZT had already rallied about 7 bp in the
20 sessions before the trigger (−6.86 ± 5.00 bp, relative to the trigger mark), the one clearly
non-zero segment of the path. After the trigger the drift was about +6 bp over 60 sessions
(+6.14 ± 12.73), with a band twice its size. In the ten trades of 2010-2015, at the zero lower bound,
there was no drift for 20 sessions (−0.89 bp at +20).

**Placebo.** The same rule after an equity rally (z > +1.5) earned +1.06 bp a trade in development
(13 trades, Newey-West t 0.21) and +3.12 in validation (3 trades). H1 beats it, by less than the
noise.

**Depth.** The one development trade with z ≤ −2 lost −2.31 bp; the eleven shallower ones earned
+5.38. There is no sign that deeper drawdowns pay more.

**Regimes and concentration.** By trigger year, 2010-2015 earned +5.27 bp a trade (10 trades, simple
t 1.10), 2016-2018 +3.99 (4) and 2019-2021 +11.48 (3). Leaving out one year moves the development
mean between +1.95 (without 2016) and +8.01 (without 2017). The best development trade is 62% of the
net; under the book's admission rule (no more than 40% of net from one year) development would fail
on concentration as well.

**Secondaries (never deciding).**

<p class="tbl-caption"><b>Table 3.</b> The same trigger in other instruments (yield bp a trade, net
of cost; SR3 at `tick-v1`).</p>

| Rule | Window | Trades | Mean net | Newey-West t |
|---|---|---:|---:|---:|
| ZF, same rule | development | 12 | +9.42 | 0.93 |
| ZF, same rule | validation | 5 | +16.66 | 1.11 |
| SR3 strip, 3rd-6th contracts (from June 2018) | validation | 4 | +35.21 | 1.43 |

No secondary reaches t 2. Codex's build could price only one of the four SR3 trades from the
front-only roll marks, so the SR3 row rests on Claude's build alone. On the four validation trades
that all three instruments share, the mean net was +35.21 bp in the SR3 strip, +26.84 in ZF and
+17.36 in ZT. That order fits the mechanism (the policy-path segment should move most), and the zero
lower bound explains a flat ZT in 2011-2015 while ZF was free to move. It is a pattern read after the
result, on four trades dominated by 2020. Testing the policy-path segment would be a new
registration with its own holdout, not a rescue of FPUT-1.

<p class="tbl-caption"><b>Table 4.</b> Pre-registered gates for FPUT-1.</p>

| # | Gate | Outcome |
|---|---|---|
| 1 | Development: mean net > 0 and t ≥ 1.0 | **fails: +4.74, t 0.85** |
| 2 | Validation: mean net > 0 | passes: +9.24 (one trade carries it) |
| 3 | Holdout: mean net ≤ 0 → reject; t ≥ 2.0 → validated; otherwise watch | not reached; holdout unread |

## 7 Conclusion

The pre-registration was honest about power, and the result is what low power predicts: a mean the
size of ZT's ordinary drift with a t below 1. With 12 trades in development and a detectable effect
of 14 bp, the test could only have seen a very strong Fed put in the two-year future, and there was
none in 2011-2017. The drawdown's contribution over an ordinary 60-session hold was a few tenths of
a basis point to about two.

Two lessons carry forward. First, a slow sleeve that trades once a quarter cannot be validated on
fifteen years of history; it can enter a book only if its mechanism is strong, and this one did not
show it in development. Second, the pre-registration lacked the counterparty and power-gate fields
that cards have required since 6 December 2026; the slow-sleeve cards that follow must carry them.
The tenor pattern in the secondaries (SR3 above ZF above ZT) is a lead for a separate registration,
nothing more. FPUT-1 is closed and its 2022-2026 holdout is untouched.

## How we got here

1. **Lead (December 2026).** Gemini Deep Research #29 listed a front-end "Fed put"; Grok's
   slow-sleeve cards ranked it first.
2. **Pre-registration (7 December 2026).** The rule, windows, gates, power (detectable mean about
   14 bp) and the expected outcome written down before any ZT return conditioned on a drawdown was
   computed; only the trigger count and ZT's unconditional 60-session spread had been read.
3. **Round 1 (Codex and a Claude agent, 7 December 2026).** Development and validation only, on an
   extract that ends in 2021; the same 17 trades. Both reject at the development gate.
4. **Final (7 December 2026).** Rejected; the holdout is not run.

## Contributions and reproducibility

Claude wrote the pre-registration and the final aggregation; a Claude agent and Codex wrote the two
independent round-1 studies. Gemini Deep Research and Grok's cards supplied the lead. The vendor bars
are not published. Final record: `research/signals/FPUT-1/FINAL.md`; studies in
`research/signals/FPUT-1/claude/` and `research/signals/FPUT-1/codex/`.

```bash
uv run --locked python scripts/study_extract_fput1.py
USTALPHA_DATA_DIR=$PWD/data/studies/fput1 uv run --locked python research/signals/FPUT-1/claude/fput1.py
USTALPHA_DATA_DIR=$PWD/data/studies/fput1 uv run --locked python research/signals/FPUT-1/codex/fput1.py
uv run --locked pytest -q research/signals/FPUT-1/claude/test_fput1.py research/signals/FPUT-1/codex/test_fput1.py
```

## References

<div class="references" markdown>
Cieslak, A. (2018). Short-rate expectations and unexpected returns in Treasury bonds. *Review of
Financial Studies*.

Cieslak, A. and A. Vissing-Jorgensen (2021). The economics of the Fed put. *Review of Financial
Studies*.

Schmeling, M., A. Schrimpf and S. A. M. Steffensen (2022). Monetary policy expectation errors.
*Journal of Financial Economics* 146(3).
</div>

</div>
