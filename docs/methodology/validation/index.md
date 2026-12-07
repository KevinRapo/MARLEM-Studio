# Validation: how this implementation is checked

> The market and the learning layer are checked **separately, before they are
> joined**, each on cases whose right answer is known in advance. This page lists
> every check, what it shows and where it is. The issues found in the *original*
> MARLEM are a different list: the [issue register](../../original/issues/register.md).

## The market

Three levels, each catching what the one before cannot. No learning is involved:
the participants bid by fixed rules.

| Level | What it checks | Where |
|---|---|---|
| 1. Worked examples | The parts of a step that are not obvious from one function, on numbers small enough to follow by hand: the clearing stages, settlement, the fees, reputation. The notebook explains; the tests check the same behaviour, the cases no other test holds in [test_formulas.py](../../../tests/market/test_formulas.py) | [market_1_worked_examples.ipynb](../../../notebooks/market/market_1_worked_examples.ipynb) |
| 2. One step | The wiring: each phase of a real step gets the right inputs from the one before | [market_2_step.ipynb](../../../notebooks/market/market_2_step.ipynb), the Studio's Validate → Market → Step |
| 3. Whole days | The 14 test days played through, every step against rules that must always hold: energy and money balance, battery limits, state carried from step to step. The rules are [rules.py](../../../core/market/rules.py); the tests assert them on every saved scenario | [market_3_days.ipynb](../../../notebooks/market/market_3_days.ipynb), [test_invariants.py](../../../tests/market/test_invariants.py) |

Two notebooks set the references the results are read against:

| Notebook | What it gives |
|---|---|
| [market_ceiling.ipynb](../../../notebooks/market/market_ceiling.ipynb) | The two ends of the [VTI](../evaluation/metrics.md) on the thesis scenario's summer test days: the most money the community could make (the ceiling) and what each participant makes on its own (the floor) |
| [simbench_study_cases.ipynb](../../../notebooks/market/simbench_study_cases.ipynb) | How heavily the profiles and SimBench's study cases load each network |

## The learning layer

PPO is checked on **probe environments**: tiny tasks with an exact answer, each
adding one piece of the learning problem. They cover:
- a constant reward;
- an observation;
- discounting;
- an action;
- the paradigms' structure;
- the mixed action;
- small market cases.

The first probe that a paradigm fails names the broken piece.

| What | Where |
|---|---|
| The probes, their expected answers and the results | [How the probes work](probes.md) |
| The environments | [core/rl/envs/probes.py](../../../core/rl/envs/probes.py) |
| The tests, one file per probe | [tests/rl/](../../../tests/rl/) |
| All paradigms at once, with plots | [probe_paradigms.ipynb](../../../notebooks/rl/probe_paradigms.ipynb), the Studio's Validate → RL probes |

**Same seed, same run.** On one machine, a run repeated with its seed gives the same
result ([test_7_same_seed_same_run.py](../../../tests/rl/test_7_same_seed_same_run.py)).
Two things in RLlib had to be pinned for that:

| Cause of a difference | Fix |
|---|---|
| The per-agent modules given as a set: built, and given their initial weights, in an order that changes with every process | A list in agent order ([config.py:144-146](../../../core/rl/config.py#L144-L146)) |
| Agent ids kept in sets while sampling, so Python's per-process hash seed changes multi-agent runs | `PYTHONHASHSEED=0` in every runner job ([launch.py:83](../../../core/runner/launch.py#L83)), recorded in `run.json` |

Across machines, rounding differs slightly between CPUs and libraries and training
amplifies it, so results there agree statistically, not exactly. A notebook's runs
fix the hash seed only if the notebook sets `PYTHONHASHSEED`.

## The tests

| Folder | Covers | Time |
|---|---|---|
| [tests/market/](../../../tests/market/) | Market, grid methods, power flow, fees, battery, signals, the environment, and that the Studio shows what the core computes; energy and money conserved in every step of every saved scenario | about a minute |
| [tests/rl/](../../../tests/rl/) | The probes, the action heads, evaluation tables, training metrics | longer: trains small policies |
| [tests/runner/](../../../tests/runner/) | Specs, run states, targets, SLURM and SSH without a cluster | seconds |
| [tests/evaluation/](../../../tests/evaluation/) | Reading run folders, arms compared over seeds, validation scores | seconds |
| [tests/studio/](../../../tests/studio/) | Every page opens without an error; the numbers the Results page computes | under a minute |

Run one folder at a time from the repository root, for example `pytest tests/market`.
Which tests are kept, and what gets a new one: [Around the code](../../architecture/around.md#what-gets-a-test).
