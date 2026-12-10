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
pre-registered, implemented independently in separate workspaces (four studies on early papers;
role-split builds and red-team review since December 2026), judged once on unseen holdout data when
it passes development and validation, and published whether it worked or not.

</div>

--8<-- "_gen/ledger.md"

## Findings

**The project is paused (10 December 2026).** About 250 ideas, 55 screening batches and 15 one-time
holdout reads later, one design held on years it had never seen: `CLOCKWF-1`, a walk-forward
machine that trades forced flows around public calendar clocks, at an honest Sharpe of about
0.9-1.2. `FOMC-1` and `OPS-1` passed thinly and `EOM-1` is on watch; everything else was rejected.
Most published Treasury effects are real before costs and gone after them, too rare to measure, or
decayed. The closing synthesis is written as a textbook: what each family of ideas was, what
happened to it, and why. [Read it](findings.md).

## Working papers

Newest first. All 29 papers have a web version with their equations and tables; 11 also ship a
typeset LaTeX PDF and 7 include a notebook that recomputes their numbers.

--8<-- "_gen/papers_index_home.md"

## Studies without a working paper yet

Pre-registered studies currently in study, frozen for forward tracking, or closed after round 1
(Grok and Antigravity L2 copies were cancelled on 6 December 2026; rules rejected in development or
validation close without a holdout). The links open the study folder with its pre-registration and
reports.

--8<-- "_gen/in_study.md"

## How a paper is made

1. **Pre-registration.** Hypothesis, data, exact rule, costs, windows and kill criteria are written
   down before any result is computed; the holdout window is removed from the research data.
2. **Independent builds and red-team review.** Early papers ran four independent studies (Codex,
   Grok, Antigravity and Claude) in separate workspaces. Since 6–7 December 2026, studies use two
   independent builds (Claude and Codex) that must agree trade by trade, plus a red-team review by
   Grok or Antigravity and a blind replication before any holdout.
3. **Review and one improvement round.** Disagreements become shared conventions; surviving rules
   may try a small number of declared variants, scored on development data only.
4. **One holdout run.** Rules rejected in development or validation close without a holdout. A
   surviving rule is run once on the untouched window; the verdict is `validated`, `watch` or
   `rejected`, and failures keep their record.

Details: [research process](research/index.md), [data](data/index.md),
[combining signals](portfolio/index.md), [research order](signals/queue.md).

<p class="paper-series home-foot">Research only, not investment advice. CME data are used under a
personal-use licence: the site shows methods, aggregate statistics and charts, never raw vendor
data.</p>

--8<-- "_gen/built.md"
