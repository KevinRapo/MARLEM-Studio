# analysis/

Working scripts for comparing experiments, kept so the numbers in the
[experiment diary](../docs/experiments/diary.md) can be reproduced. Not part of
`core/` and not documented on the site; whether it stays, and in what form, is
undecided. Run from the repository root in the project's environment (`uv run`, or `.venv` active), after syncing the
runs (`python -m core.runner sync <experiment> --target taltech`).

| Script | What it gives |
|---|---|
| `analyse.py [1\|0] [experiments...]` | per run and policy, over all test days: money, fees, grid hours, VTI pooled over the days, and the VTI per season. `0` turns `keep_end` off in the references. Writes `out/summary[_<experiments>]_keep<0\|1>.csv` |
| `table.py [summary.csv]` | that summary pooled over seeds, one row per arm (mean, sd, every seed) |
| `stress_case.py [scales...]` | the thesis's base configuration, Step 1: `net_position` on the validation days (each on its own) per PV scale; hours over a loading or voltage limit, per season; the scale chosen. Writes `out/stress_case.csv` |
| `curves.py` | every TalTech run's learning curve: training return at 50/75/100 % of the budget, slope over the last quarter, entropy, KL per update, evaluation returns |
| `refresh_probes.py` | the existing short probe protocol with PPO settings read from a thesis experiment, defaulting to `thesis_base.json` / `lr1e3`; three seeds with `--seeds 0 1 2 --index <array task>`, or score one seed with `--seed`; use a new `--label` for each code version |
| `probe_value_expectations.py <refresh folder>` | probe 6's exact one-step expected return under the final exploratory policy, from its logged Gaussian statistics and correct-category probabilities, compared with the critic and the original optimal-value target; preserves the probe's pass/fail results |

`out/night_12nov_keep1.csv` and `out/night_12nov_keep0.csv` are the summaries behind
the diary's 12 Nov tables (111 runs; `keep_end` on and off).
