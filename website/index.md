---
hide:
  - navigation
  - toc
---

<header class="paper-head home-head" markdown>

# UST Alpha Lab

<p class="home-sub">Working papers on intraday and short-horizon alpha in US Treasury, SOFR and
fed funds futures</p>

<p class="paper-actions"><a href="findings/">Findings</a><a href="signals/">All papers</a><a href="research/">Method</a><a href="https://github.com/ReinCheng/ust-alpha">Code and data notes</a></p>

</header>

<div class="abstract home-abstract" markdown>

A US Treasury desk's search for trading rules that survive execution costs. Every idea is
pre-registered, studied independently by four AI researchers, judged once on data none of them saw,
and published whether it worked or not.

</div>

--8<-- "_gen/ledger.md"

## Findings

One rule validated, two on watch plus one exploratory watch label, the rest rejected. Most published Treasury effects are real
before costs and gone after them; the survivors are slow, calendar-driven sleeves, and breadth
across uncorrelated signals is the route to the desk's target. [Read the synthesis](findings.md).

## Working papers

Newest first. Each paper has a web version with its equations and tables, a PDF typeset in LaTeX
and a notebook that recomputes every number.

--8<-- "_gen/papers_index_home.md"

## Studies in progress

Pre-registered and under study; each becomes a working paper when its four studies, review and
holdout are done. The links open the study folder with its pre-registration and reports.

--8<-- "_gen/in_study.md"

## How a paper is made

1. **Pre-registration.** Hypothesis, data, exact rule, costs, windows and kill criteria are written
   down before any result is computed; the holdout window is removed from the research data.
2. **Four independent studies.** Codex, Grok, Antigravity and Claude implement the same plan in
   separate workspaces. Agreement to the last digit is the first test that the code is right.
3. **Review and one improvement round.** Disagreements become shared conventions; each researcher
   may try a small number of declared variants, scored on development data only.
4. **One holdout run.** A surviving rule is run once on the untouched window; the verdict is
   `validated`, `watch` or `rejected`, and failures keep their paper.

Details: [research process](research/index.md), [data](data/index.md),
[combining signals](portfolio/index.md), [research order](signals/queue.md).

<p class="paper-series home-foot">Research only, not investment advice. CME data are used under a
personal-use licence: the site shows methods, aggregate statistics and charts, never raw vendor
data.</p>

--8<-- "_gen/built.md"
