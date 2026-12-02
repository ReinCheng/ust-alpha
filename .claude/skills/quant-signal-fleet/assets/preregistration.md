# <Signal title>

Summarize the research question and pointing evidence for a reader. Fill the policy block
and remove this instruction before freezing. Append changes under one Amendments heading
with a dated subheading and reason for each entry.

```toml
signal_id = "<Signal ID>"
family_id = "<Question family ID>"
registered_on = "YYYY-MM-DD"
researchers = ["<Required lane>"]
hypothesis = "<Directional prediction with unit and horizon>"
mechanism = "<Why the edge could persist>"
evidence = "<Verified sources and counterevidence>"
expectation = "<Expected magnitude and disconfirming outcome>"
intended_use = "<Book and holding period>"

[data]
snapshot = "<Frozen version and coverage>"
reader = "<Frozen reader identity>"
calendar = "<Independent eligible-event inventory>"
exposure_history = "<Known relevant exposures and their scope>"

[rule]
universe = "<Point-in-time universe>"
feature = "<Exact causal feature calculation>"
eligibility = "<Eligible events and missing-mark policy>"
clock = "<Availability clock and venue session>"
entry = "<Entry mark and execution rule>"
exit = "<Exit mark and deadline>"
latency_seconds = "<Positive number in seconds>"
target = "<Forward return bounds>"
units = "<Headline, risk and P&L units>"
gaps = "<State restart and contract rollover>"
calibration = "<Development-only fits>"

[windows]
footprint = "<Registered data footprint ID>"
development = ["YYYY-MM-DD", "YYYY-MM-DD"]
validation = ["YYYY-MM-DD", "YYYY-MM-DD"]
holdout = ["YYYY-MM-DD", "YYYY-MM-DD"]
seen = []

[costs]
mode = "<public, private or proxy>"
decision = "<Decision-cost model ID and per-event conversion>"
stress = "<Harsher stress-cost model>"
size_convention = "<Approved convention ID>"

[inference]
primary_metric = "<Registered net estimator and dependence treatment>"
power = "<Effective sample and minimum detectable effect>"
minimum_sample = "<Minimum eligible/usable sample>"
secondary_family = "<Full Round-1 family and expected tests>"
placebo = "<Predeclared mechanism-null comparator>"
robustness = "<Stress, subperiod, latency and concentration checks>"
multiplicity = "<Full ledger, p-value estimator, Holm family and DSR input>"
neighbours = ["<Registered perturbation ID>"]

[round2]
max_variants = 20
metric = "net_t"
direction = "max"

[gates.primary]
# Fill overrides here if the primary needs study-specific cutoffs.

[gates.followup]
# Fill overrides here if the follow-up needs study-specific cutoffs.

[audit]
position = "<Absolute position tolerance as a number>"
mark = "<Absolute mark tolerance as a number>"
pnl = "<Absolute P&L tolerance as a number>"

[[kills]]
id = "<First kill ID>"
phase = "qualify"
predicate = "threshold"
metric = "<Evidence metric ID>"
operator = ">="
threshold = "<Numeric kill cutoff>"
evidence = "<Evidence record to consult>"
consequence = "rejected"
```
