# Getting started: set the tool up

> From an empty machine to a running Studio, a passing test and the TalTech cluster
> ready to use. About ten minutes, most of it downloads. The setup script does the
> cluster too; the [HPC setup](hpc-setup.md) explains that part. Then go on with
> [First steps](first-steps.md).

## What you need

- **Windows 10 or 11**, for the setup script below, on a PC where you can approve
  installs (Git's installer asks for administrator rights). It installs what is
  missing: Git, [uv](https://docs.astral.sh/uv/) and, if you want it, VS Code.
  Python 3.12 and every package come through uv, from
  [pyproject.toml](../../pyproject.toml) and its lock file `uv.lock`.
- **Linux** works too, by hand (the numbered steps below); the `hpc` helper is
  Windows only. The cluster is Linux. A GPU is optional: PPO here trains on the CPU.
- **For cluster runs only:** an account on the TalTech HPC. The cluster takes SSH
  directly from the university and from Estonia's major internet providers; from
  abroad, or another provider, TalTech's FortiVPN first ([TalTech HPC](https://docs.hpc.taltech.ee/quickstart.html)).
  Everything else works without it.

## The setup script (Windows)

One script sets everything up, from wherever you start. It asks its questions
first; after them, and your TalTech password once, it needs nothing from you for
about five to ten minutes, the environment on this PC and the cluster built side by side. Each step checks first and skips what is already done, so run it
again after a failed step, or to add the cluster once you have an account.

**From nothing**, no Git and no code needed: in PowerShell, from the folder that
should hold the code (your user folder, by default), paste:

```
irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1 | iex
```

It downloads only the latest script, which installs Git, clones the code into
`marlem-studio` (or brings an existing copy there up to date, when that is safe) and
finishes the setup in it, in the same run.

**With Git**, clone as in step 1, then from `marlem-studio`:

```
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Without options the script asks what it needs. Options answer a question in advance
or change a step:

| Option | What it does |
|---|---|
| `-LocalOnly` | This PC only: no TalTech question, no SSH, nothing on the cluster |
| `-User <name>` | Your TalTech user name (your Uni-ID), so it is not asked |
| `-Account <account>` | The SLURM billing account, e.g. `user_<name>` or `project_<name>`, so it is not asked. Your user name must be a member of it; SLURM checks that only at the first submission |
| `-SshHost <name>` | The cluster's SSH alias in `~/.ssh/config`, if not `taltech`. Without it, an alias you already have for `base.hpc.taltech.ee` is found and used. Written to `.env` as `MARLEM_SSH_HOST`, so `hpc`, the runner and the git aliases use it too |
| `-Folder <name>` | The checkout's folder, `marlem-studio` by default; the cluster's checkout gets the same name in your home folder. A new name makes a fresh instance on both, with its own `.venv`, next to an existing one. Only with the one-liner, which clones |
| `-Branch <name>` | The branch to clone, `marlem-studio` by default; the cluster's checkout follows it |
| `-SkipTests` | Skip the market tests at the end of step 5 (about a minute) |

They go after the command, e.g. `.\setup.ps1 -LocalOnly`. With the one-liner,
options need the form below. Three common ones:

**This PC only**, to try the tool without a TalTech account (the cluster can be added
later by running the script again):

```
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1))) -LocalOnly
```

**With the cluster, its questions answered in advance**: replace `<uni-id>` and
`<account>` with your TalTech user name and billing account, brackets included.

```
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1))) -User <uni-id> -Account <account>
```

**A second instance**, next to the one you have, e.g. to try another version or time
a fresh setup: a new folder here and on the cluster. To try a branch's own setup, put
the branch in the URL too, in place of the first `marlem-studio`.

```
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1))) -Folder marlem-test
```

Without options the setup asks: a new folder name, only if `marlem-studio` exists already; a git name
and e-mail if none is set, your Uni-ID and billing account, and whether to install VS
Code if it is missing. Each question says what it is for, and Enter is always safe. An
option skips its question.

What it does, in order:

| Step | It |
|---|---|
| 1. The code | with the one-liner: installs Git if missing and clones into `marlem-studio` in the window's folder. If that folder exists already, it asks: a new folder name makes a separate copy (as `-Folder`); Enter updates the existing copy and uses it. The update is a fast-forward of a clean copy on the branch; a copy that is behind with uncommitted changes, diverged or on another branch stops with the reason, so the latest script never runs on older code. From your own clone (`.\setup.ps1`): that copy as it is, no pull. A copy of the script outside a git checkout (e.g. from a ZIP) stops |
| 2. Questions | a git name and e-mail if unset; your Uni-ID for the cluster (Enter: this PC only) and the SLURM account the cluster time is billed to; whether to install VS Code |
| 3. Tools | allows PowerShell scripts for your user; uv if it is missing; VS Code and its Python and Jupyter extensions |
| 4. Connection | with a TalTech user: the SSH alias in `~/.ssh/config` (`taltech`, or `-SshHost`), the VPN check, an SSH key put on the cluster (your password, once). If the connection fails (no VPN, no HPC access yet), it asks whether to go on with this PC only, and removes the alias it added; or stop, fix it and run again |
| 5. Build | the environment, `.venv` (step 2 below), `.env` (step 3), the market tests (step 4); with a TalTech user, at the same time on the cluster [hpc/cluster-setup.sh](../../hpc/cluster-setup.sh) (uv, the checkout, its `.venv`, its `.env`, the Jupyter token), and here `hpc` on your PATH and the git aliases ([HPC setup](hpc-setup.md)) |
| 6. Done | what is left by hand: restart VS Code, the first connection to the cluster's Jupyter |

The steps below do the same by hand, in the same order; then start the Studio.

## 1. Get the code

The code is the `marlem-studio` branch of one public repository:

```
git clone -b marlem-studio https://github.com/KevinRapo/MARLEM-Studio.git marlem-studio
cd marlem-studio
```

All commands on these pages run from this folder, the **repository root**.

The `main` branch holds the original MARLEM as published, for reference.

## 2. Create the environment

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed:

```
uv sync
```

This builds the environment in `.venv` in the repository root, with Python 3.12
(uv fetches it if needed). It holds:
- pandapower and SimBench (the grid);
- Ray RLlib and PyTorch (learning);
- NiceGUI (the Studio);
- Jupyter, pytest, MkDocs and Black.

Every version is fixed: the direct ones in [pyproject.toml](../../pyproject.toml),
all the others in `uv.lock`, those the results were produced with. After a pull that
changes them, run `uv sync` again; it takes seconds when little changed.

Run a command in the environment with `uv run`, e.g. `uv run pytest`, or activate it
once per window: `.venv\Scripts\activate` (Windows), `source .venv/bin/activate`
(Linux).

torch is PyTorch's CPU build: no run uses a GPU. Runs before 8 Dec 2026 used its
CUDA 12.6 build, on the CPU as well; the git tag `env-cu126` holds that environment.

In VS Code, open the repository root as a single folder: it finds `.venv` as the
interpreter. The tests and notebooks find the root from there.

## 3. This machine's settings

Settings that belong to a person or a machine, not to the project, go in a file
`.env` in the repository root. The file is not committed. To make one, copy
[.env.example](../../.env.example) to `.env` and fill in what you need.

Usually that is only `MARLEM_SLURM_ACCOUNT`, and only to run on the cluster. The
other keys have working defaults:
- the runs folder;
- the Studio's port;
- the SSH host.

Every key is listed in the [HPC setup](hpc-setup.md#this-machines-settings-env).

## 4. Check it works

```
uv run pytest tests/market
```

The market tests load SimBench networks and run power flows. They take under a
minute. If they pass, the grid and the market are installed correctly.

`uv run pytest tests/rl` trains small PPO policies and takes longer. Run it when you change
the learning layer.

## Start the Studio

After the script or the steps by hand, from the repository root:

```
uv run python run_studio.py
```

Then open <http://localhost:8091>. The [Studio](../using/studio/index.md) is the
interface to the whole workflow:
- look at networks and profiles;
- build a scenario;
- step through the market;
- start runs and read their results.

It reads and writes the same files as the command line, so you can mix the two.

## Where things are

| Folder | Holds |
|---|---|
| `core/` | Everything that computes. `grid/` (SimBench, power flow), `market/`, `env/` (the market as an RL environment), `rl/` (PPO), `runner/` (experiments), `evaluation/` (their results) |
| `config/` | `scenarios/` (a network, day, participants, market settings), `experiments/` (training runs), `data/` (price files) |
| `studio/` | The Studio. It shows what `core/` computes |
| `notebooks/` | Validation and analysis, calling `core/` |
| `tests/` | `market/`, `rl/`, `runner/`, `evaluation/`, `studio/` |
| `runs/` | Every training run and its results. Created on the first run; not committed |
| `.studio/` | The Studio's own data: the network cache, the scenario being edited, browser state. Not committed |
| `docs/` | These pages |

Every folder and file is described in [Architecture](../architecture/index.md).
