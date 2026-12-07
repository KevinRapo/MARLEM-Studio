# Results

**Read runs, finished or still training.** Tick runs in the table; four sections show
them, each answering one question at one level, in the order they are read. What the
numbers mean and what a run is compared against:
[Evaluation](../../../../methodology/evaluation/index.md). Why the page is laid out this
way: [Results page plan](../../../../temp/results-plan.md) (RP-7p).

```text
Results
├── run table        tick the runs to compare; Live follows running ones
└── sections         share what is selected (arms, run, day, policy, participant)
    ├── Compare      which configuration is better, and by how much?   (opens first)
    ├── Learning     can the numbers be trusted?
    ├── Days         where does an arm win or lose?
    └── Inspect      what exactly happened?
```

The workflow: **Compare → Learning (check) → Days (locate) → Inspect (explain)**.

## The run table

The same table picks runs on Results and on [RL probes](../../validate/rl-probes.md).

- **Rows:** every run of this PC and of each cluster's synced copy: target,
  experiment, run, algorithm, paradigm, seed, variant, state, start, and the
  held-out money of the trained policy and the baselines. Click a header to sort.
- **Filters:** targets, folders, experiments, free text, and *Show test runs*.
- **Ticking:** *Tick shown* adds every run the filters show to the ticks (ticks
  hidden by a filter stay), *Tick only shown* ticks those and unticks all others,
  *Untick all* clears, *Ticked only* hides the rest. *Refresh* reads every run again.
- **Arms:** a chip per [arm](#arms) of the runs shown or ticked, with how many of its
  runs are ticked (`3/5`); a click ticks all its runs, or unticks them when all are,
  e.g. to leave one arm out for a moment. Shown up to 60 runs (it reads their files).
- **Live:** on, the page asks each cluster every 30 s which experiments are running,
  brings their results here, and redraws the open section in place.

Ticks, filters, the open section and each section's controls are remembered between
visits.

## Arms

Compare, Learning and Days group the ticked runs into **arms**: one version of a
configuration, its runs differing only in the seed. Runs are grouped by what they ran,
their saved settings, not by their experiment or variant names; what two arms differ in
decides what compares between them. Both are explained in
[How runs are compared](../../../../methodology/evaluation/comparison.md), and come
from [`comparison.py`](../../../../../core/evaluation/comparison.py), which a notebook calls
the same way.

| Section | Shows | Page |
|---|---|---|
| Compare | A row per arm: the headline indicators, mean over seeds with an interval, the difference from any arm; each seed; who gains; what the arms differ in | [Compare](compare.md) |
| Learning | Each arm's validation curves and training cost; the diagnostics, collapsed | [Learning](learning.md) |
| Days | One indicator per arm and evaluation day; the VTI per evaluation period | [Days](days.md) |
| Inspect | One run, a day at a time: market, grid, a participant; participants per day; trades; the network replayed | [Inspect](inspect.md) |

A click on a cell of Days opens Inspect on that day, on the arm's median seed by team
money. Charts along an axis have a *Hover* control: all series at the pointer in one
label, or only the nearest one.

The notebook [`results.ipynb`](../../../../../notebooks/workflow/results.ipynb) reads the
same tables through [`core/evaluation/results.py`](../../../../../core/evaluation/results.py).
