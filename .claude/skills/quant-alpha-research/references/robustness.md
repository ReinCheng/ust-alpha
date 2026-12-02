# Robustness tests

Run all that apply; report every result, including the ones that hurt.

| test | question | how | red flag |
|---|---|---|---|
| placebo / permutation | could chance or a calendar effect produce this? | `permutation_test` (shuffle within date / circular shift); random-date and lagged placebos | placebo as good as the signal |
| parameter neighbourhood | is the pick a plateau or a spike? | `neighbourhood` on the grid; ±1 step in each parameter | neighbours ≤ 0 or median < half the pick |
| subperiods | does it work in most years and regimes? | `subperiod_stability` by year; split by volatility, rate regime, bull/bear | one or two periods carry everything |
| concentration | is it a few days? | `concentration`; result without the best day/event | mean without the best period ≈ 0 |
| costs | does it survive worse execution? | stress cost; breakeven ≥ 2× cost; cost 0.5×-3× table | breakeven near the assumed cost |
| timing | is it fragile to latency? | enter 1 bar later; exit ±1 bar; ±10 minutes for event windows | sign flips with one bar of delay |
| universe | is it one asset or one bucket? | drop each asset/sector; other contracts or markets | one name carries it |
| definition | is the signal construction arbitrary? | alternative but equally sensible definitions | only the chosen definition works |
| out-of-sample in time | does it decay? | validation, holdout, forward period; rolling IC | monotone decline after discovery |
| multiple testing | does it survive the search? | DSR with the real trial count; Holm/BY haircut; PBO on the grid | DSR < 0.95, PBO > 0.5 |
| independent replication | is the code right? | a second implementation from the written spec, compared trade by trade | numbers differ beyond rounding |

Independent replication is the strongest robustness test available to a team: two or more people
(or AI agents) implement the same pre-registered rule separately; identical numbers mean the study
is right, differences find bugs (calendar gaps, boundary conventions, missing-bar handling).

Decay is expected: McLean and Pontiff (2016) find returns about a third lower after publication;
Hou, Xue and Zhang (2020) fail to replicate most anomalies once micro-caps and data snooping are
controlled; Jensen, Kelly and Pedersen (2023) argue most factors do replicate in a Bayesian
framework. Read both sides: robustness work decides which camp your signal is in.
