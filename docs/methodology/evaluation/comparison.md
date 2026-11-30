# How runs are compared

How the Studio's Results page and the notebooks put runs side by side: what a run is
made of, how runs become **arms**, what is computed, and which comparisons are refused.
The code is [`comparison.py`](../../../core/evaluation/comparison.py); the page is
[Results](../../using/studio/experiments/results/index.md); why it is laid out this way:
the [Results page plan](../../temp/results-plan.md) (RP-7p).

## The dimensions of a run

An experiment file expands into a grid of runs, one per combination
([`spec.py`](../../../core/runner/spec.py)):

```text
algorithms × paradigms × variants × seeds        e.g. ppo_dtde_s3_obs_agent_lr1e3
```

| Dimension | What it is | Can differ between the arms compared? |
|---|---|---|
| **Algorithm** | The learner (PPO today) | Yes: that is a comparison |
| **Paradigm** | CTCE, CTDE, DTDE | Yes: that is a comparison (E3) |
| **Variant** | A named set of changes to the experiment's base: training settings, the observation or reward, the model, the budget, the scenario (prices, fees, PV, participants), the days | Yes; what it changes decides what compares ([When arms compare](#when-arms-compare-by-what-they-differ-in)) |
| **Seed** | The training seed | Never an arm: an arm *is* its seeds, the unit of uncertainty (RP-7b) |
| Experiment, target, variant name | The file the runs came from, where they ran, what the variant is called | Only names: an arm is its settings and can span experiments |

And what a run is **evaluated on**, separately from what it trains on:

| Days | Played when | Used for |
|---|---|---|
| Validation days | At every evaluation point during training | Learning: the validation curves; choosing the settings (RP-6d) |
| Test days | Once, with the final policy (or a saved policy, `heldout_at.py`) | Compare and Days: every result |

Every evaluation day is played on its own from the scenario's initial state (MP-1c),
against the run's own references on that day (the ceiling and `non_p2p`).

## From runs to arms

An **arm** is one version of a configuration: runs that differ only in their seed.

$$
\text{run} \;=\; \text{seed} \times
\underbrace{\text{algorithm} \times \text{paradigm} \times \text{variant}}_{\text{arm}}
$$

Here *variant* stands for everything else the run ran: its experiment's settings, its
scenario and the budget evaluated, not the variant's name.

Runs are grouped into arms by **what they ran, not by what they are called**: two runs
are in one arm when their settings are the same, whatever their experiment or variant
name ([`run_content`](../../../core/evaluation/comparison.py)). A run's settings are read
from its own folder:

| From | Settings |
|---|---|
| `run.json` | the algorithm, the paradigm, the budget the policy was evaluated at |
| `experiment.json` (the arm as a complete experiment) | the training settings, the model, the environment (observation, reward), the training, validation and test days; not what only says how it was run (seeds list, resources, evaluation schedule, names) |
| `scenario.json` | the scenario, setting by setting, without its name |

So the base arm of the thesis, seeds 0-2 in `base_step2` and 3-4 in `thesis_base`, is
one arm by itself, and a variant name used for two different things in two experiments
gives two arms (named with their experiments). An arm is named by its runs' variant
names and paradigm, the algorithm first when there are several. A run saved without its
arm's experiment (older runs) is told apart by its variant's name.

A run that never trained (no `metrics.csv`: stopped before its first progress report) is
in no arm. Re-running an experiment's runs under a new experiment would otherwise put
both the stopped run and its replacement in one arm, with their seed twice. A run still
training is in its arm, so its validation curve shows while it trains.

```text
ticked runs ──group──► arms ──total over days──► a number per run (seed)
                                                     │
                       mean over seeds, 95 % bootstrap interval ◄┘   (an arm)
                       arm − reference, seed by seed            ◄┘   (a difference)
```

## What is computed

1. **A run's total** over its evaluation days: money, energy and hours summed, peaks the
   highest, the participants better off the mean daily count. The VTI is a ratio of those
   sums: the policy's money minus `non_p2p`'s, over the ceiling's energy money minus
   `non_p2p`'s, each run against its own references ([Metrics](metrics.md)). Per
   evaluation period (a season) the same, over that period's days.
2. **An arm** is the mean of its seeds' totals with a 95 % percentile bootstrap interval
   over them. Days are never the unit: every seed plays the same days.
3. **A difference** between two arms is taken seed by seed (the same seed in both), with
   its interval and how many seeds have the sign of the mean. The reference is any arm's
   trained policy, or a policy it played (`net_position`).

## The rules

What a comparison refuses, with the runs named, instead of fixing it silently:

| Rule | Why | Compare | Days | Learning |
|---|---|---|---|---|
| Every run on the same evaluation days | The VTI's denominator depends on the days | ✓ | ✓ | marked |
| Every day starting from the initial state alike | A day carried over is another benchmark | ✓ | ✓ | – |
| An arm has one budget (the steps of the policy evaluated) | Otherwise an arm mixes policies of different training | ✓ | ✓ | – |
| A seed once per arm | Pairing and the interval are by seed | ✓ | ✓ | – |
| Every run evaluated, with its references | A missing seed would bias the mean unseen | ✓ | ✓ | – |
| An indicator on all of a run's days or on none | A gap summed as zero would read as a value | ✓ | ✓ | – |
| A difference needs the same seeds on both sides | It is paired by seed | ✓ | – | – |
| What a reference does not define stays empty | The ceiling has no money after fees: no VTI after fees | ✓ | ✓ | – |

Learning's curves and Inspect's single run compare nothing across arms by a rule:
Learning draws each arm's own validation days, Inspect shows one run.

## What each section uses

| Section | Level | Uses |
|---|---|---|
| Compare | Arm, all evaluation days | Run totals → arm means, intervals, differences; who gains; what differs |
| Learning | Arm over training | Each run's validation curve; the arm's mean and seeds; the run's wall time |
| Days | Arm × evaluation day | The day values, the mean over seeds per day; the VTI per period |
| Inspect | One run, one day | The run's step tables; no aggregation |

## When arms compare: by what they differ in

Every setting has a **class**, and what two arms differ in decides what may be compared
between them (RP-7q, `setting_class`). *What the arms differ in* on Compare names each
differing setting with its class.

| Class | Settings | VTI | Money, hours, peaks | Difference by seed |
|---|---|---|---|---|
| **learner** | algorithm, paradigm, budget, training settings (`training.ppo.lr`), model, training days | ✓ | ✓ | ✓ |
| **agent** | the environment: observation, reward (`env_config.*`) | ✓ | ✓ | ✓ |
| **world** | the scenario: prices, fees, PV, participants, network (`scenario.*`) | ✓ each run against its own references | within one world only | within one world only |
| **test** | the test days and how they are played (`test_days`, `test_periods`, `heldout_carry`) | refused | refused | refused |
| **validation** | the validation days (`validation_periods`) | – | – | – (Learning's curves are marked) |

Arms that share their world settings are in one **world**. When the arms of a comparison
are in more than one, Compare adds a *World* column and says which indicators compare;
a difference from an arm of another world is left out (*other world*), on Compare and on
Days. Learning marks curves of arms validated on different days. The thesis's arms all
play one world (they differ in observation, reward, paradigm or learning rate), so every
comparison of theirs is complete.
