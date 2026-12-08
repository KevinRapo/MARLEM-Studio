# Setup

On Windows, [setup.ps1](../../setup.ps1) does everything on this page except the
billing account itself ([the setup script](setup.md#the-setup-script-windows)).
The sections below are what it does, by hand.

## Access

- Login node `base.hpc.taltech.ee` with your TalTech user, through an SSH alias
  (`taltech` unless `MARLEM_SSH_HOST` names another, in `~/.ssh/config`, key login). It answers directly from the university and from Estonia's major
  internet providers; from abroad, or another provider, connect TalTech's FortiVPN
  first ([TalTech HPC](https://docs.hpc.taltech.ee/quickstart.html)).
- A key without a passphrase, since `hpc`, `git pushc` and the runner connect
  unattended. In `~/.ssh/config`:

  ```
  Host taltech
      HostName base.hpc.taltech.ee
      User <your TalTech user>
      IdentityFile ~/.ssh/id_ed25519
      ServerAliveInterval 60
  ```

  Then `ssh-keygen -t ed25519` (no passphrase), and copy the public key into the
  cluster's `~/.ssh/authorized_keys`. The first `ssh taltech` also accepts the
  cluster's host key, which the unattended connections cannot do themselves.
- A billing account (a personal `user_<name>` account, about 10 EUR per quarter,
  or a project account), set as `MARLEM_SLURM_ACCOUNT` in `.env` on both machines.
  Since 2 November 2026 the runs bill to the project account; the personal one is
  a reserve.
- Docs: <https://docs.hpc.taltech.ee/>. Support: hpcsupport@taltech.ee.

## This machine's settings (`.env`)

What belongs to a person or a site, not to the project, is in `.env` in the
repository root: git-ignored, one `KEY=VALUE` per line.
[.env.example](../../.env.example) lists every key with its default; copy it to
`.env` and fill in. An environment variable of the same name takes precedence.
[core/settings.py](../../core/settings.py) reads it for the Python code, and
[hpc.ps1](../../hpc/hpc.ps1) reads the same file.

| Key | Default | Used by |
|---|---|---|
| `MARLEM_SLURM_ACCOUNT` | none (required to submit) | `targets.toml`, `hpc start` |
| `MARLEM_SSH_HOST` | `taltech` | `targets.toml`, `hpc`, the git aliases, `setup.ps1` |
| `MARLEM_CLUSTER_REPO` | `~/marlem-studio` (`hpc` and the git aliases: `~/` and this checkout's folder name; `setup.ps1` writes the key when that differs) | `targets.toml`, `hpc`, the git aliases |
| `MARLEM_CLUSTER_PYTHON` | the checkout's `.venv/bin/python` | `targets.toml`, the Jupyter job (`hpc start` passes it), the probe jobs (from the cluster checkout's `.env`): every job runs in its environment ([activate-env.sh](../../hpc/activate-env.sh)) |
| `MARLEM_JUPYTER_PORT` | `9437` | `hpc`, the Jupyter job |
| `MARLEM_RUNS` | `<repo>/runs` | the runner |
| `MARLEM_HOME` | `<repo>/.studio` | the Studio's workspace |
| `MARLEM_STUDIO_PORT`, `MARLEM_STUDIO_SHOW` | `8091`, `1` | the Studio |

[hpc/targets.toml](../../hpc/targets.toml) refers to them as `${KEY}` or
`${KEY:-default}`. A missing value is an error only where it is used: the PC
needs no account to list or watch the cluster, but the cluster's checkout needs
one to submit, so put a `.env` there too (`~/marlem-studio/.env`, at least
`MARLEM_SLURM_ACCOUNT`).

## What is where

| Thing | Where |
|---|---|
| Notebook files you edit | This PC |
| Code the cluster runs (`core/`) | Cluster: `~/marlem-studio`, a clone of branch `marlem-studio` |
| Submitted experiment and scenarios | Sent from this PC; saved under the cluster's `runs/<experiment>/` |
| Results (`runs/`) | Cluster: `~/marlem-studio/runs/`; synced experiments on this PC in `runs/@taltech/` |
| Python environment | Cluster: `~/marlem-studio/.venv` |
| Jupyter job script | [hpc/jupyter.slurm](../../hpc/jupyter.slurm), in the cluster's checkout |
| Jupyter token, logs | Cluster: `~/.jupyter_token`, `~/jupyter-<jobid>.out` |

A notebook cell runs as sent from VS Code. Code changes and named price files in
`config/data/` reach the cluster by a push and a pull there (`git shipc`). Experiment
starts from this PC send the spec and its scenarios over SSH, including local edits;
those source files need not be in the cluster checkout
([PC-to-cluster pipeline](../using/running/runs.md#pc-to-cluster-pipeline)). A notebook
that loads a file on the cluster still needs that file there.

## The `hpc` helper

[hpc/hpc.ps1](../../hpc/hpc.ps1) drives the Jupyter job;
[hpc.cmd](../../hpc/hpc.cmd) makes `hpc` work in cmd too.

| Command | Does |
|---|---|
| `hpc start [sbatch options]` | Submit `hpc/jupyter.slurm` with the account from `.env`, wait for Jupyter, open the tunnel. E.g. `hpc start -c 78 --mem=60G -t 01:30:00` |
| `hpc tunnel` | Reopen the tunnel to the running job |
| `hpc status` | Your jobs and the end of the Jupyter log |
| `hpc log` | The last 30 lines of the Jupyter log |
| `hpc top` | Live `top` inside the job |
| `hpc stop` | Cancel the `jupyter` job, close local tunnels (experiment arrays are not touched) |

- One `jupyter` job at a time: `hpc start` refuses a second.
- The job runs in the cluster folder named after the branch checked out here
  (`marlem-studio` → `~/marlem-studio`), so that checkout must have `hpc/jupyter.slurm`.
- sbatch options given to `hpc start` override the script's `#SBATCH` lines.

**Install:** add `marlem-studio\hpc` to the user PATH, from the repository root:

```powershell
$helperDirectory = (Resolve-Path .\hpc).Path
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$pathEntries = @($userPath -split ';' | Where-Object { $_ })
if ($helperDirectory -notin $pathEntries) {
    [Environment]::SetEnvironmentVariable('Path', (($pathEntries + $helperDirectory) -join ';'), 'User')
}
```

Then restart VS Code fully (it reads PATH at start). `hpc help` prints the usage
without contacting the cluster.

## Git aliases

Two aliases in [hpc/git-aliases.ini](../../hpc/git-aliases.ini). A clone does not
bring git configuration with it, so each machine includes the file once (this is
what `setup.ps1` does), from the repository root:

```
git config --local include.path "$(pwd)/hpc/git-aliases.ini"
```

They reach the cluster through [pull-cluster.sh](../../hpc/pull-cluster.sh), with the same `MARLEM_SSH_HOST` and `MARLEM_CLUSTER_REPO` as `hpc` and the runner.

| Command | Does |
|---|---|
| `git pullc` | `git pull --ff-only` on the cluster in the folder of the same name as this checkout (`~/marlem-studio`), shows the commit it is at, then `uv sync --locked` so its `.venv` matches the pulled `uv.lock` (about a second when nothing changed). The sync waits while you have SLURM jobs (runs, Jupyter), which use that `.venv`; `git pullc` again once they finish. For code already pushed, from here or another machine |
| `git pushc` | Push, then `git pullc` |
| `git shipc "message"` | `git add -A`, commit, `git pushc`. With nothing to commit, it goes straight to `git pushc` (no message needed); with nothing to push, the push says so and the pull still runs. It stops only when a step fails |

`add -A` stages everything, new files included (`.env` is ignored): check
`git status` first when unsure. Do not pull on the cluster while experiments are
queued or running there ([why](../using/running/runs.md#limits)).

## Rebuild the cluster environment

[hpc/cluster-setup.sh](../../hpc/cluster-setup.sh) does this and skips what is
already there (an existing checkout is fast-forwarded only when clean, and left alone
while you have SLURM jobs); `setup.ps1` copies it to the cluster and runs it. On `base` (free;
home is not backed up), by hand:

```bash
cd ~
wget -qO- https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh
git clone -b marlem-studio https://github.com/KevinRapo/MARLEM-Studio.git ~/marlem-studio
~/.local/bin/uv sync --project ~/marlem-studio
echo "MARLEM_SLURM_ACCOUNT=<account>" > ~/marlem-studio/.env
openssl rand -hex 16 > ~/.jupyter_token
chmod 600 ~/.jupyter_token
```

uv goes into `~/.local/bin` and the environment into the checkout's `.venv`; neither
changes `~/.bashrc` or a conda you set up before, and the jobs load `.venv`
themselves. To use it on the login node: `source ~/marlem-studio/.venv/bin/activate`.
The same `uv.lock` builds the environment on this PC. Jupyter listens on
the node's network behind the token: reach it only through the tunnel, and keep
the token file private.

With this PC and the cluster set up, go on with [First steps](first-steps.md).
