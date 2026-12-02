---
hide:
  - navigation
  - toc
---

<div class="lab-masthead" markdown>

<svg class="lab-curve" viewBox="0 0 820 150" role="img" aria-label="A stylised Treasury yield curve from three months to thirty years">
  <line class="axis" x1="20" y1="130" x2="800" y2="130"/>
  <path class="curve-old" d="M20,118 C120,102 210,90 320,84 S560,70 800,64"/>
  <path class="curve" d="M20,52 C80,70 150,96 240,98 C360,101 470,82 600,62 S760,36 800,30"/>
  <circle class="node" cx="20" cy="52" r="4"/><circle class="node" cx="240" cy="98" r="4"/>
  <circle class="node" cx="400" cy="92" r="4"/><circle class="node" cx="600" cy="62" r="4"/>
  <circle class="node" cx="800" cy="30" r="4"/>
  <text x="20" y="146">3M</text><text x="232" y="146">2Y</text><text x="392" y="146">5Y</text>
  <text x="588" y="146">10Y</text><text x="780" y="146">30Y</text>
</svg>

# UST Alpha Lab

<p class="lede">Working papers from a US Treasury desk's search for intraday and short-horizon
alpha in Treasury, SOFR and fed funds futures. <strong>Every idea is pre-registered, studied
independently by four AI researchers, judged on data none of them saw, and published whether it
worked or not.</strong></p>

--8<-- "_gen/ledger.md"

</div>

## What we found

One rule validated, four on watch, the rest rejected: most published Treasury effects are
real before costs and gone after them, and the survivors are slow, calendar-driven sleeves.
[Read the synthesis](findings.md).

## Working papers

Newest first. Each paper has a web version with its equations and tables, a PDF typeset in LaTeX,
and a notebook that recomputes every number.

--8<-- "_gen/papers_index_home.md"

## How a paper is made

1. **Pre-registration.** Hypothesis, data, exact rule, costs, windows and kill criteria are written
   down before any result is computed; the holdout window is removed from the research data.
2. **Four independent studies.** Codex, Grok, Antigravity and Claude implement the same plan in
   separate workspaces. Agreement to the last digit is the first test that the code is right.
3. **Review and one improvement round.** Disagreements become shared conventions; each researcher
   may try at most twenty declared variants, scored on development data only.
4. **One holdout run.** A surviving rule is run once on the untouched window; the verdict is
   `validated`, `watch` or `rejected`, and failures keep their paper.

Details: [research process](research/index.md), [data](data/index.md),
[combining signals](portfolio/index.md).

<p class="paper-series">Research only, not investment advice. CME data are used under a
personal-use licence: the site shows methods, aggregate statistics and charts, never raw vendor
data.</p>

--8<-- "_gen/built.md"
