# TalTech HPC

Using the cluster day to day: what runs where, and the commands. Setting it up, once:
[HPC setup](../../../getting-started/hpc-setup.md).

| Use | How | Page |
|---|---|---|
| A notebook on a compute node | `hpc start` submits a Jupyter job and opens a tunnel; VS Code runs the cells there | [Notebook sessions](../../../getting-started/notebooks.md) |
| Training experiments | `python -m core.runner ... --target taltech` or the Studio's Runs page: one SLURM job array per experiment | [Starting and following runs](../runs.md) |

Both run the cluster's own checkout of this branch, `~/marlem-studio`, at the commit
pushed from this PC (`git shipc`), in its `.venv` built from
[uv.lock](../../../../pyproject.toml). Your own values (account, SSH host, port) are in
a git-ignored `.env` ([.env.example](../../../../.env.example)).

More: [resources and parallelism](resources.md) (what a run gets, what the spec
controls), [monitoring and troubleshooting](operations.md),
[the PC-to-cluster pipeline](../runs.md#pc-to-cluster-pipeline) (what Start sends and
how results return), [cluster measurements](../../../experiments/measurements.md).

## What is where

| Thing | Where |
|---|---|
| Notebook files you edit | This PC |
| Code the cluster runs (`core/`) | Cluster: `~/marlem-studio`, a clone of branch `marlem-studio` |
| Submitted experiment and scenarios | Sent from this PC; saved under the cluster's `runs/<experiment>/` |
| Results (`runs/`) | Cluster: `~/marlem-studio/runs/`; synced experiments on this PC in `runs/@taltech/` |
| Python environment | Cluster: `~/marlem-studio/.venv` |
| Jupyter job script | [hpc/jupyter.slurm](../../../../hpc/jupyter.slurm), in the cluster's checkout |
| Jupyter token, logs | Cluster: `~/.jupyter_token`, `~/jupyter-<jobid>.out` |

A notebook cell runs as sent from VS Code. Code changes and named price files in
`config/data/` reach the cluster by a push and a pull there (`git shipc`). Experiment
starts from this PC send the spec and its scenarios over SSH, including local edits;
those source files need not be in the cluster checkout. A notebook that loads a file
on the cluster still needs that file there.

## The `hpc` helper

[hpc/hpc.ps1](../../../../hpc/hpc.ps1) drives the Jupyter job;
[hpc.cmd](../../../../hpc/hpc.cmd) makes `hpc` work in cmd too.

| Command | Does |
|---|---|
| `hpc start [sbatch options]` | Submit `hpc/jupyter.slurm` with the account from `.env`, wait for Jupyter, open the tunnel. E.g. `hpc start -c 78 --mem=60G -t 01:30:00` |
| `hpc tunnel` | Reopen the tunnel to the running job |
| `hpc status` | Your jobs and the end of the Jupyter log |
| `hpc log` | The last 30 lines of the Jupyter log |
| `hpc top` | Live `top` inside the job |
| `hpc stop` | Cancel the `jupyter` job, close local tunnels (experiment arrays are not touched) |

- One `jupyter` job at a time: `hpc start` refuses a second.
- The job runs in the cluster's checkout: `MARLEM_CLUSTER_REPO`, by default the folder
  of the same name as this checkout (`~/marlem-studio`), which must have
  `hpc/jupyter.slurm`.
- sbatch options given to `hpc start` override the script's `#SBATCH` lines.

## Git aliases

They update the cluster's checkout, through
[pull-cluster.sh](../../../../hpc/pull-cluster.sh), with the same `MARLEM_SSH_HOST` and
`MARLEM_CLUSTER_REPO` as `hpc` and the runner.

| Command | Does |
|---|---|
| `git pullc` | `git pull --ff-only` on the cluster in the folder of the same name as this checkout (`~/marlem-studio`), shows the commit it is at, then `uv sync --locked` so its `.venv` matches the pulled `uv.lock` (about a second when nothing changed). The sync waits while you have SLURM jobs (runs, Jupyter), which use that `.venv`; `git pullc` again once they finish. For code already pushed, from here or another machine |
| `git pushc` | Push, then `git pullc` |
| `git shipc "message"` | `git add -A`, commit, `git pushc`. With nothing to commit, it goes straight to `git pushc` (no message needed); with nothing to push, the push says so and the pull still runs. It stops only when a step fails |

`add -A` stages everything, new files included (`.env` is ignored): check
`git status` first when unsure. Do not pull on the cluster while experiments are
queued or running there ([why](../runs.md#limits)).
