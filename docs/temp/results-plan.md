# Results page: plan

The plan for reorganising the Studio's Results page (RP-7p, agreed 18 Nov 2026). All six
stages were built on 18 Nov 2026: the page is described in
[Results](../using/studio/experiments/results/index.md).

## Why

The page has four tabs by subject (Validation, Learning, Market, Grid), and each mixes
three levels: experiment aggregates, per-day charts and single steps. For large
experiments nobody reads the steps of every run; the questions come in a fixed order,
from "which configuration is better" down to "what happened in this hour". The rule
`net_position` also has too central a place (each run against its own baseline,
baseline overlays): it is one comparison point, not the yardstick of every chart. The
VTI already places a result between `non_p2p` and the ceiling.

## Four sections, in reading order

Each section answers one question at one level of aggregation, and says the question in
one line at its top.

| Section | Question | Level | Content |
|---|---|---|---|
| **Compare** (opens first) | Which configuration is better, and by how much? | Arm: seeds and all evaluation days aggregated | A row per arm, seeds expandable under it; a column per headline indicator ([Metrics](../methodology/evaluation/metrics.md)): mean with 95 % bootstrap interval over seeds. Optionally the paired difference from any arm chosen as reference. A per-seed figure of one chosen indicator. Who gains: each participant's gain, aggregated. References as an optional row group, off by default |
| **Learning** | Can the numbers be trusted: did it learn, was the budget enough? | Arm over training | The validation curves (mean and seeds) and the cost per arm (hours, environment steps per second). Losses, entropy, KL, gradient norms, action parts and timing in a collapsed *Diagnostics* panel |
| **Days** | Where does it win or lose? | Arm × evaluation day | The one place for per-day metrics: arms × days of one chosen indicator, grouped by season. A cell opens that day of the arm's median seed in Inspect |
| **Inspect** | What exactly happened? | One run, one day, step by step | Orders, trades, prices, batteries, who traded with whom, loading and voltages, the network replay; optionally a second run drawn over it. Opened from Days or by choosing a run |

The workflow: **Compare → Learning (check) → Days (locate) → Inspect (explain)**.

## Decisions

- **Compare's rows are arms**, an arm being experiment, variant and paradigm; its seeds
  are expandable rows under it.
- **References** (`net_position`, `non_p2p`, the ceiling) are an optional row group in
  Compare, off by default. "Each run against its own baseline" and the baseline
  overlays go. A reference can be chosen as the comparison row like any arm.
- **Learning's diagnostics** stay in Learning, collapsed.
- **Inspect** opens from a cell in Days (a run and a day) or directly.

## Rules of a comparison

Compare computes in the core, so the Studio, a notebook and the thesis's figures show the
same numbers. Its rules, each a refusal with a message naming the runs, never a silent
fix:

| Rule | Why |
|---|---|
| Every run of a comparison has the same evaluation days (the dates, each day from the initial state) | The VTI is a ratio of money summed over the days; its denominator changes with them |
| An arm's runs have one budget (environment steps of the policy evaluated) | Otherwise an arm mixes policies of different training |
| A paired difference needs the same seeds in both arms | Pairing is by seed; a missing seed is shown, not dropped |
| No day appears twice for a run, and no indicator is missing on a day | A duplicate would be averaged and a gap summed as zero |
| A quantity a reference does not define (the ceiling's money after fees) stays undefined | Not zero |

Overlapping but different day sets are not intersected automatically. Scoring on the
shared days only would be an explicit option that names itself in the comparison's
title; it is not built until it is needed.

## What moves where

| Now | Goes to |
|---|---|
| Validation: Overview (a row per pick, a column per indicator) | Compare |
| Validation: against each run's own baseline | removed |
| Validation: gain per test day | Days |
| Validation: per participant | Compare, *who gains* |
| Validation: one run's settings | Compare, the arm's row (what differs between arms) |
| Learning: return | Learning |
| Learning: losses, action parts, Timing | Learning, *Diagnostics* |
| Market and Grid: indicators per test day | Days |
| Market: participants against a baseline | removed; the gains are in Compare |
| Market: who trades with whom, trade sizes and prices | Inspect |
| Market and Grid: step by step | Inspect |
| Grid: network replay | Inspect |

Parked items this settles: the scorecard against `net_position` (RP-7j) is dropped; the
average day and the loading duration curve (RP-7k) and the time-resolution control
(RP-7i) belong in Days or Inspect if they are taken up.

## Stages

1. **The comparison in the core.** `analysis/thesis_results.py`'s scoring (totals per
   run, the VTI as a ratio of sums, the bootstrap over seeds, paired differences, the
   checks) moves into a core module with the rules above, and tests for each refusal.
   **Check:** it reproduces the thesis's Table 6.3 (`analysis/out/thesis_arms_lr1e3.csv`,
   `thesis_paired_lr1e3.csv`) exactly; the thesis's figure script then calls it.
2. **Compare.**
3. **Learning**, with the cost per arm and the collapsed diagnostics.
4. **Days.**
5. **Inspect**, from the step views, the trades and the replay of Market and Grid.
6. **The old tabs removed**, and the Studio's [Results pages](../using/studio/experiments/results/index.md)
   rewritten section by section.
