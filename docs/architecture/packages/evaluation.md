# core/evaluation/: finished runs

Reads what the [runner](runner.md) wrote under `runs/`, for this PC's runs and each
cluster's synced mirror: the runs' tables, arms of runs compared over their seeds,
and the RL probe runs' scores. The Studio's Results and RL probes pages, the notebook
[`results.ipynb`](../../../notebooks/workflow/results.ipynb) and the scripts in
`analysis/` all read runs through it. Nothing here starts Ray or connects to a
cluster, and a table is read only when it is asked for. A run's references, which
run the market's power flow, are computed once and stored in its folder
(`references.py`); the runner's job calls it at the end of a run. What the numbers
mean: [Evaluation](../../methodology/evaluation/index.md).

An arrow means "imports". The indicators and the references (`indicators.py`,
`ceiling.py`) are market scoring and stay in [`core/market/`](market.md);
`results.py` reads them.

```mermaid
%%{init: {"flowchart": {"rankSpacing": 34, "nodeSpacing": 18, "padding": 8}}}%%
flowchart LR
  comparison["comparison.py"]:::code --> results["results.py"]:::code
  results --> runner["core/runner/<br/>registry · spec · targets"]:::code
  results --> market["core/market/<br/>indicators · ceiling"]:::code
  references["references.py"]:::code --> results
  references --> market
  probe_runs["probe_runs.py"]:::code --> runner

  classDef code fill:#dcfce7,stroke:#15803d,color:#111
```

| Module | What it is |
|---|---|
| [`results`](../../api/evaluation/results.md) | Runs read from their folders: settings, state and tables per run, and the tables that compare many runs |
| [`comparison`](../../api/evaluation/comparison.md) | Arms of runs compared on the same evaluation days: totals per run, the mean over seeds with its interval, paired differences, and what it refuses (RP-7p) |
| [`probe_runs`](../../api/evaluation/probe_runs.md) | The RL probe runs: what each probe is, what it scored, and why a run has no score |
| [`references`](../../api/evaluation/references.md) | A run's references (the VTI's ceiling and non-P2P), computed once and stored in its folder; the command that fills them in for older runs |
