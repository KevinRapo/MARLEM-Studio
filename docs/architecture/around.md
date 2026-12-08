# Around the code

Data and settings, notebooks, tests, and the files that run and build everything.

## config/: settings and data

| Folder | What it holds |
|---|---|
| [`config/scenarios/`](../../config/scenarios/) | Saved scenarios, opened from the Studio's header or named by an experiment ([Config](../reference/config.md)) |
| [`config/experiments/`](../../config/experiments/) | Experiments, one file each; the thesis's are in [Thesis experiments](../experiments/thesis/index.md) |
| [`config/archive/`](../../config/archive/) | Finished scenarios and experiments (`scenarios/`, `experiments/`), kept apart so the Studio and the runner list only the working set |
| [`config/data/`](../../config/data/) | Price files: synthetic days and German 2024 prices, with the script that builds them ([Prices](../using/data/prices.md)) |

## notebooks/

The core without the Studio: each imports `core/` only and runs in the `marlem`
environment.

| Folder | What the notebooks do |
|---|---|
| [`notebooks/workflow/`](../../notebooks/workflow/) | End to end with the core API: the whole workflow from a network to a run's results (`full_workflow`), and comparing finished runs (`results`) |
| [`notebooks/market/`](../../notebooks/market/) | The market in three levels (worked examples, one step, the test days), SimBench's study cases, the money ceiling |
| [`notebooks/rl/`](../../notebooks/rl/) | The RL probe check in the three paradigms |

## tests/

`python -m pytest` from the root (`pytest.ini` finds `tests/`). What each group
checks and how long it takes: [Validation](../methodology/validation/index.md).

| Folder | Checks |
|---|---|
| [`tests/market/`](../../tests/market/) | The market, the environment, the grid methods, the signals; the formulas' known answers ([test_formulas.py](../../tests/market/test_formulas.py)); what holds in every step of every saved scenario ([test_invariants.py](../../tests/market/test_invariants.py)) |
| [`tests/rl/`](../../tests/rl/) | The probe environments, the paradigms' structure, mixed actions, same seed same run, evaluation tables |
| [`tests/runner/`](../../tests/runner/) | Specs, run states, targets, SLURM and SSH without a cluster, the Studio's run and results services |
| [`tests/evaluation/`](../../tests/evaluation/) | Reading run folders, arms compared over seeds, validation scores, probe runs |
| [`tests/studio/`](../../tests/studio/) | Every page opens without an error ([test_every_page_opens.py](../../tests/studio/test_every_page_opens.py)); the numbers the Results page computes |

### What gets a test

A test earns its place when it fails only if something a user would care about is
wrong:

- **a result**: a number the model computes, checked against a known answer, or an
  invariant over every scenario;
- **data or money**: runs overwritten or lost, a job submitted twice, a wrong run
  cancelled;
- **a contract between programs**: what one writes and another reads (`status.json`,
  `experiment.json`, the runner's JSON that the PC reads from the cluster).

How a page looks, the wording of a message, which columns a table shows and helpers
a larger test already goes through get no test of their own: the page test opens
every page, and the invariants cover every scenario. A new page or scenario is
checked without a new test.

Keep a test when it catches a plausible, consequential mistake the existing tests
would miss, and name that mistake or the file contract it protects. A case another
test already covers gets no second test, however short or long the function. Reading
the code is not a substitute where the invariants are too weak: a wrong pricing
mechanism still prices between bid and ask.

Tests check, notebooks explain. No test runs a notebook, and a notebook's
calculations need no matching test each: it explains selected examples.

## Everything else

| Path | What it is |
|---|---|
| `run_studio.py`, `run_all.py` | Start the Studio, or the Studio and the docs preview together |
| `mkdocs.yml` | The docs site: its navigation, theme and build settings |
| `hpc/` | `targets.toml` (where experiments run) and the cluster's Jupyter helper ([HPC setup](../getting-started/hpc-setup.md)) |
| `.env.example`, `.env` | This machine's settings; `.env` is not in git ([HPC setup](../getting-started/hpc-setup.md#this-machines-settings-env)) |
| `runs/` | Training runs and their results; not in git ([What a run saves](../reference/files.md)) |
| `docs/`, `docs_site/` | This documentation and its site: build hooks, diagram export, screenshots ([These docs](docs.md)) |
| `pyproject.toml`, `uv.lock` | The Python environment: the direct dependencies and every pinned version; `uv sync` builds it in `.venv` |
| `AGENTS.md` | Rules for working in this repository |
