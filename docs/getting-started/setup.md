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

What it does, in order:

1. **The code.** The one-liner installs Git if missing and clones into
   `marlem-studio` in the window's folder. If that folder exists, it asks: a new
   folder name makes a separate copy (as `-Folder`); Enter updates the existing copy
   and uses it. It updates only a clean copy on the branch, by a fast-forward;
   otherwise it stops and says why. From your own clone, `.\setup.ps1` uses that copy
   as it is.
2. **Questions**, each with a line on what it is for; Enter is always safe: a git
   name and e-mail if none is set, your Uni-ID (Enter: this PC only), the billing
   account, whether to install VS Code. An option answers its question in advance.
3. **Tools**: allows PowerShell scripts for your user; uv, and VS Code with its
   Python and Jupyter extensions, if missing.
4. **Connection**, with a Uni-ID: the SSH alias `taltech` in `~/.ssh/config`, a check
   that the cluster answers, an SSH key put on the cluster (your password, once). If
   the connection fails (no VPN, no HPC access yet), it offers to go on with this PC
   only.
5. **Build**: here `.venv`, `.env` and the market tests (steps 2 to 4 below); at the
   same time on the cluster [hpc/cluster-setup.sh](../../hpc/cluster-setup.sh): the
   checkout, its `.venv` and `.env`. Then `hpc` on your PATH and the git aliases
   ([HPC setup](hpc-setup.md)).
6. **Done**: what is left by hand, such as restarting VS Code.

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

Usually that is only `MARLEM_SLURM_ACCOUNT`, and only to run on the cluster; the
other keys have working defaults. Every key is in the
[HPC setup](hpc-setup.md#this-machines-settings-env).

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

Then open <http://localhost:8091>. The [Studio](../using/studio/index.md) covers the
whole workflow, from networks to results, on the same files as the command line. Go
on with [First steps](first-steps.md); the folders of the repository are described in
[Architecture](../architecture/index.md#the-folders).
