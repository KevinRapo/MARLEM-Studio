# HPC setup

What the TalTech cluster needs, once: access, this machine's settings, the helpers
and the cluster's environment. On Windows, [setup.ps1](../../setup.ps1) does all of it
except getting the billing account ([the setup script](setup.md#the-setup-script-windows));
this page is the same by hand, and what to look at when something is off. Using the
cluster day to day: [TalTech HPC](../using/running/hpc/index.md).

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

## The helpers

**`hpc`** ([hpc/hpc.ps1](../../hpc/hpc.ps1), with [hpc.cmd](../../hpc/hpc.cmd) for
cmd) drives the Jupyter job. Add `marlem-studio\hpc` to the user PATH, from
the repository root:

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

**The git aliases** `pullc`, `pushc` and `shipc`, in
[hpc/git-aliases.ini](../../hpc/git-aliases.ini). A clone does not bring git
configuration with it, so each machine includes the file once, from the repository
root:

```
git config --local include.path "$(pwd)/hpc/git-aliases.ini"
```

What they do: [TalTech HPC](../using/running/hpc/index.md#the-hpc-helper).

## The cluster's environment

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
