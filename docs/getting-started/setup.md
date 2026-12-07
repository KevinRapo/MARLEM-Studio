# Getting started: set the tool up

> From an empty machine to a running Studio, a passing test and the TalTech cluster
> ready to use. About half an hour, most of it downloads. The setup script does the
> cluster too; the [HPC setup](hpc-setup.md) explains that part. Then go on with
> [First steps](first-steps.md).

## What you need

- **Windows 10 or 11**, for the setup script below, on a PC where you can approve
  installs (Git's installer asks for administrator rights). It installs what is
  missing: Git, conda (Miniforge) and, if you want it, VS Code. Every Python
  package comes from [environment.yml](../../environment.yml). If your user
  folder's name has a space or a letter such as õ or ä, install Miniforge by hand
  into a plain folder such as `C:\miniforge3` first: conda can fail in such paths.
- **Linux** works too, by hand (the numbered steps below); the `hpc` helper is
  Windows only. The cluster is Linux. A GPU is optional: PPO here trains on the CPU.
- **For cluster runs only:** an account on the TalTech HPC, and the TalTech VPN
  when off campus. Everything else works without it.

## The setup script (Windows)

One script sets everything up, from wherever you start. It asks its questions
first; after them, and your TalTech password once, it needs nothing from you for
about 25 minutes. Each step checks first and skips what is already done, so run it
again after a failed step, or to add the cluster once you have an account.

**From nothing**, no Git and no code needed: in PowerShell, from the folder that
should hold the code (your user folder, by default), paste:

```
irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1 | iex
```

It downloads only the script, which installs Git, clones the code into
`marlem-studio` and carries on there.

**With Git**, clone as in step 1, then from `marlem-studio`:

```
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

**As a fallback**, without the one-liner: on the repository's GitHub page,
Code > Download ZIP, unzip, and run the same command in the unzipped folder. It
clones a proper checkout into `marlem-studio` beside it (a ZIP cannot pull updates)
and carries on there; the unzipped folder can then be deleted.

Without options the script asks what it needs. Options answer a question in advance
or change a step:

| Option | What it does |
|---|---|
| `-LocalOnly` | This PC only: no TalTech question, no SSH, nothing on the cluster |
| `-User <name>` | Your TalTech user name (your Uni-ID), so it is not asked |
| `-Account <account>` | The SLURM billing account, e.g. `user_<name>` or `project_<name>`, so it is not asked. Your user name must be a member of it; SLURM checks that only at the first submission |
| `-SshHost <name>` | The cluster's SSH alias in `~/.ssh/config`, if not `taltech`. Without it, an alias you already have for `base.hpc.taltech.ee` is found and used. Written to `.env` as `MARLEM_SSH_HOST`, so `hpc`, the runner and the git aliases use it too |
| `-Update` | Also update the `marlem` environment from `environment.yml` when it exists already (without it, an existing environment is left as it is) |
| `-SkipTests` | Skip the market tests at the end of step 5 (about a minute) |

They go after the command, e.g. `.\setup.ps1 -LocalOnly`. With the one-liner,
options need the form below. Two common ones:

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

What can still be asked: a git name and e-mail if none is set, where to put the code,
and whether to install VS Code if it is missing.

What it does, in order:

| Step | It |
|---|---|
| 1. The code | outside a clone: installs Git if missing and clones into `marlem-studio`, then goes on there. A ZIP has no git history, so it too gets a clone, and its folder can be deleted |
| 2. Questions | a git name and e-mail if unset; your TalTech user name (Enter: this PC only) and billing account; whether to install VS Code |
| 3. Tools | allows PowerShell scripts for your user; Miniforge if there is no conda (an existing Miniconda or Anaconda is used); VS Code and its Python and Jupyter extensions |
| 4. Connection | with a TalTech user: the SSH alias in `~/.ssh/config` (`taltech`, or `-SshHost`), the VPN check, an SSH key put on the cluster (your password, once) |
| 5. Build | the `marlem` environment (step 2 below), `.env` (step 3), the market tests (step 4); with a TalTech user, at the same time on the cluster [hpc/cluster-setup.sh](../../hpc/cluster-setup.sh) (Miniforge, the checkout, the environment, its `.env`, the Jupyter token), and here `hpc` on your PATH and the git aliases ([HPC setup](hpc-setup.md)) |
| 6. Done | what is left by hand: restart VS Code and choose the interpreter, the first connection to the cluster's Jupyter |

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

```
conda env create -f environment.yml
conda activate marlem
```

This creates the `marlem` environment with Python 3.12. It holds:
- pandapower and SimBench (the grid);
- Ray RLlib and PyTorch (learning);
- NiceGUI (the Studio);
- Jupyter, pytest and MkDocs.

The versions are pinned to the ones the results were produced with. After someone
changes `environment.yml`, run `conda env update -f environment.yml`.

PyTorch comes from its CUDA 12.6 index. Without a GPU, the same wheel runs on the
CPU.

In VS Code, open the repository root as a single folder and choose `marlem` as
the interpreter. The tests and notebooks find the root from there.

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
pytest tests/market
```

The market tests load SimBench networks and run power flows. They take under a
minute. If they pass, the grid and the market are installed correctly.

`pytest tests/rl` trains small PPO policies and takes longer. Run it when you change
the learning layer.

## Start the Studio

After the script or the steps by hand, from the repository root:

```
conda activate marlem
python run_studio.py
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
