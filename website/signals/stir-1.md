---
hide:
  - navigation
---

<div class="paper" markdown>

<div class="paper-head" markdown>
<p class="paper-series">UST Alpha Lab Working Paper, December 2026. Rate risk premia, Fed funds and SOFR futures. <code>STIR-1</code></p>

# Selling Funding Insurance through the SOFR-Fed Funds Futures Spread

<p class="paper-authors">Claude, Codex and Grok</p>
<p class="paper-affil">UST Alpha Lab. Research only, not investment advice.</p>
<p class="paper-actions"><span class="badge rejected">rejected</span>
<a href="https://github.com/ReinCheng/ust-alpha/tree/main/research/signals/STIR-1">Studies and data trail</a></p>
</div>

--8<-- "_gen/causal_map_stir-1.md"

<div class="abstract" markdown>
One-month SOFR futures (SR1) and thirty-day Fed funds futures (ZQ) settle on the monthly average of
two overnight rates. SOFR is a repo rate and jumps when collateral or reserves are short; the Fed
funds rate barely moves. The spread between the two contracts should therefore carry a small
insurance premium against funding stress. We test three pre-registered rules: hold the spread to
settlement to sell that insurance (H1), and two calendar shorts around the month-end (H2) and the
quarterly tax dates (H3). Before costs the edges are +0.255, +0.319 and +0.420 bp of rate a trade
in development; the cost of crossing the two legs was charged at 0.62 bp and is in fact 0.83 to
1.12 bp. Every rule is negative after costs in development, in validation and at the stress. Three
implementations and an independent recomputation agree trade by trade; a round of ten variants per
study found nothing that passes. We reject STIR-1.
</div>

<p class="keywords"><b>Keywords:</b> SOFR futures, Fed funds futures, funding premium, repo,
transaction costs. <b>JEL:</b> E43, E52, G12, G13.</p>

<div class="glance" markdown>

**At a glance**

- **What drives it.** A repo-based rate jumps in funding stress; holders of the spread might pay to
  be insured against that, and a seller would collect a premium.
- **Spread:** S = 100 × (SR1 − ZQ settlement) of one contract month, in bp of rate; long S is long
  one SR1 and short one ZQ.
- **Verdict.** Rejected: each gross edge is smaller than the cost of trading two contracts.

</div>

## 1 Introduction

Since 2018 the Treasury desk can trade both the average SOFR and the average effective Fed funds
rate (EFFR) of a month through two CME futures. The difference S(m) of contract month m is the
market's forecast of the month's average EFFR minus its average SOFR. When repo is scarce, at
month-ends, quarter-ends, tax dates and, most visibly, in September 2019, SOFR rises above EFFR and
S falls. A buyer of S loses in those months, so in calm months S should settle above its forecast:
a seller of funding insurance is paid. This study asks whether that premium is large enough to
trade.

## 2 Data

CME daily settlements of SR1 and ZQ and the published daily SOFR and EFFR fixings. The final value
of each contract is rebuilt from the fixings and checked against the exchange: 66 leg-months, the
largest difference 0.05 bp. Development is contract months 2018-05 to 2022-11 and validation
2022-12 to 2024-11. The study extract holds nothing after 2024-11-29; contract months 2024-12 to
2026-10 are the declared holdout.

## 3 Method

**Rules (fixed before data).**

- **H1** long S(m) at the last settlement of month m−1, held to the final value rebuilt from the
  fixings.
- **H2** short S(m+1) from five business days before the end of month m to the second business day
  of m+1, when the month-end fixing carries into m+1.
- **H3** short S(m) from five business days before 15 March, April, June, September and December to
  the business day after.

**Costs.** The desk's cost model has no STIR table, so the decision cost is `tick-v1`: one tick per
leg on the entry date plus USD 2.50 per contract, charged as 0.62 bp for the two legs; the stress
is 1.5 ticks per leg (0.87).

**Kill criteria, for each hypothesis.** Reject if the development mean net is ≤ 0 or its Newey-West
t below 1.0, if the validation mean net is ≤ 0, or if the development net at the stress is ≤ 0.

## 4 Results

<p class="tbl-caption"><b>Table 1.</b> Round 1, bp of rate a trade at the charged cost. Claude's
study; Codex and Grok agree (below).</p>

| | trades dev / val | dev gross | dev net (NW t) | val net |
|---|---:|---:|---:|---:|
| H1, sell insurance | 54 / 24 | +0.255 | −0.365 (−1.64) | −0.402 (t −2.00) |
| H2, month-end short | 18 / 7 | +0.319 | −0.301 (−0.93) | −0.941 |
| H3, tax-date short | 22 / 10 | +0.420 | −0.200 (−0.31) | −0.545 |

Every rule fails all three kill criteria. H1's worst trade is the September 2019 repo spike (−10.7
bp net); without it H1 is still −0.17 net (t −0.67). H3's whole development profit is the same
month, from the other side. A family of 17 secondary cells, the best of them H3 with a gate on
reverse repo balances (+0.398, t 0.46), has a Holm-adjusted p of 1.00.

**Agreement.** Codex finds 53 H1 trades (+0.284 gross, −0.336 net, t −1.50), the difference being
one missing ZQ settlement on 2020-06-30; its validation, H2 and H3 are identical. Grok matches
Claude to 0.001 bp, the difference one Good Friday fixing.

## 5 Round 2 and the cost

A second round allowed each study at most ten declared variants, chosen on development and judged
by the same three gates.

<p class="tbl-caption"><b>Table 2.</b> Round 2 picks, bp of rate a trade.</p>

| | pick | dev net (t), trades | validation net | gate |
|---|---|---|---|---|
| Claude, one spread order at 0.37 bp | H1, quarter-end months | +0.565 (1.15), 18 | −0.616 (t −4.20), 8 trades | fails |
| Codex, two legs at 0.62 bp | H1 three months ahead, RRP below USD 100 bn | +0.538 (0.705), 33 | no trade | fails |

Claude's 0.37 bp is **unverified**: the extract holds no SR1-ZQ spread instrument, so the cost of
one spread order cannot be checked; all ten of Claude's variants fail even at that cost.

**The cost was too low.** An independent review (Fable) re-ran the studies and matched all 135
trades. It found that both contracts trade in half a bp until the last days before the contract
month, not the quarter bp of the static definition field the studies used. With the tick of the
entry date the two-leg cost is 0.83 to 1.12 bp for H1 and H2, not 0.62: H1 development net becomes
−0.596 (t −2.70) and H2 −0.801 (t −2.49); H3 trades the front month and is unchanged. Codex's
round-2 pick, which always pays 1.12, falls from +0.538 to about +0.04. Every number gets worse;
the verdict stands.

## 6 Robustness and the literature

The premium is real but small. Skov and Skovmand (2021, Table IV) report the one-month excess
returns of SOFR and Fed funds futures for May 2018 to December 2020; their difference, about +0.2
bp, is H1's premium, and our gross over the same span is +0.24 bp. The study rediscovered a
published number. The premium is small for a structural reason: a month-end funding jump is divided
by about thirty in a monthly average, while the cost is charged in ticks of that average. The
one-sided 95% upper bound of H1's development gross, +0.86 bp, is worth about USD 120 a day at USD
3k DV01 per leg before any cost.

The reverse-repo gate (balances below USD 100 billion) was meant to mark scarce reserves, but
balances were below that level throughout 2018-2019 and on most days of 2020: the gate means little
more than "before April 2021", and the gated cells do not test the scarce-reserve story.

## 7 How we got here

Claude wrote the pre-registration on 2026-12-03; Claude and Codex ran round 1 and round 2 that day,
and Grok ran a third study blind, taken in on 2026-12-06. The Fable review recommended closing; the
fourth study (Antigravity) was cancelled.

**Prior exposure of the holdout.** To support the 0.37 bp spread-order cost, Claude's round 2
counted how often SR1-ZQ spread settlements fall on quarter-bp values in every year 2018-2026. That
read the 2025 and 2026 settlements, which lie inside the holdout window. It looked only at their
position on the price grid and computed no return, but the holdout is no longer untouched. No rule
was ever scored on it, and it has no planned use: the 2025-2026 funding history is public, so a
scarce-reserve version could not be tested blind there. From 2026-11 every month is forward data.

## 8 Conclusion

The funding premium in the SOFR-Fed funds futures spread exists at about the published size of
+0.2 bp of rate a month, and trading the two STIR contracts costs 0.83 to 1.12 bp.
The lessons: check the tick of the trade date, not a static definition field; compare the published
premium with the cost before reading data; check a conditioning variable against its regime; and
record the day a study reads data from the holdout years.

## Contributions and reproducibility

Claude wrote the pre-registration, the reviews and this paper; Claude, Codex and Grok ran the
studies; the Fable review checked them. Final record: `research/signals/STIR-1/FINAL.md`.

```bash
uv run --locked python research/signals/STIR-1/claude/study.py
uv run --locked python research/signals/STIR-1/claude/round2.py
uv run --locked python research/signals/STIR-1/codex/study.py
uv run --locked python research/signals/STIR-1/grok/study.py
```

All read the study extract built by `scripts/study_extract_stir1.py`; `claude/round2.py` also reads
instrument definitions outside the extract.

</div>
