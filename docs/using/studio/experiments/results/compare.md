# Compare

**Which configuration is better, and by how much?** The section that opens first. The
ticked runs as arms ([Arms](index.md#arms)), each over its seeds, on the same evaluation
days. Drawn by [`compare.py`](../../../../../studio/pages/results/compare.py) from
[`Comparison`](../../../../../core/evaluation/comparison.py).

```text
Compare
├── 1  The arms           difference from · each seed · references
├── 2  Each seed          indicator
├── 3  Who gains
└── 4  What the arms differ in
```

## What is compared, and what is refused

A run is totalled over its evaluation days: money, energy and hours summed, peaks the
highest, the participants better off the mean daily count. The VTI is a ratio of those
sums, against the run's own references. An arm is the mean over its seeds with a 95 %
percentile bootstrap interval over them ([RP-7b](../../../../temp/open.md)); a seed is
one number, never a day.

Runs that cannot be compared are not: the section says *Not compared* and why, naming
the runs. Refused are runs on different evaluation days, or whose days do not all start
from the initial state alike; an arm with two budgets, a seed twice, or a run without
its evaluation or its references; an indicator twice on a day or on some days only; a
difference without the same seeds on both sides. What a reference does not define
stays empty: the ceiling has no money after fees, so no VTI after fees.

## Panels

**1 The arms.** A row per arm: its seeds, its budget (the environment steps of the
policy evaluated) and ten headline indicators.

| Column | What it is |
|---|---|
| VTI, after fees | Team money after fees against the references before fees ([Metrics](../../../../methodology/evaluation/metrics.md)) |
| VTI, on energy money | The same before fees and loss charges |
| Team money, after fees | The participants' bills summed over the days, EUR |
| Grid fees | Paid over the days, EUR |
| Better off than alone | Participants whose bill beats their own non-P2P bill, mean per day |
| Hours over a limit | Hours with a loading or voltage limit broken |
| Highest transformer loading, highest voltage | The worst step of the days |
| Peer energy, losses | kWh over the days |

- *Difference from* an arm: each other arm minus it, seed by seed, with its interval and
  how many seeds have the sign of the mean (`+0.057 [0.015, 0.099] · 4/5`). *An arm ·
  net_position* takes the rule that arm played as the reference.
- *Each seed* adds a row per seed under its arm.
- *References* adds the ceiling, `net_position` and `non_p2p`, once when every arm has
  them alike, else per arm. Off by default: the VTI already places an arm between
  `non_p2p` (0) and the ceiling (1).

**2 Each seed.** One indicator: every seed of every arm as a light point, the arm's mean
and its interval dark; with *References*, the references as dotted lines.

**3 Who gains.** Each participant's gain over trading alone with the retailer, EUR per
evaluation day after fees, the mean over the arm's seeds: blue better off, red worse.

**4 What the arms differ in.** The settings that are not the same in every arm, read
from the runs' own folders setting by setting, each named with its class
(`learner · training.ppo.lr`, `agent · env_config.reward`, `world · scenario.dso.prices`).
Arms in more than one world get a *World* column in the table above, and a difference
only within one ([When arms compare](../../../../methodology/evaluation/comparison.md#when-arms-compare-by-what-they-differ-in)).
