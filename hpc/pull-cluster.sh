#!/usr/bin/env bash
# git pullc: `git pull --ff-only` in the cluster's checkout, then the commit it is at,
# then `uv sync --locked`, so its .venv matches the uv.lock just pulled (about a second
# when nothing changed). The sync is skipped while you have SLURM jobs (runs, Jupyter):
# they import from that .venv, and swapping packages under them can break them.
# The settings are read as hpc and the runner read them: the environment, then .env,
# else the default.
#   MARLEM_SSH_HOST      the cluster's SSH alias in ~/.ssh/config (default taltech)
#   MARLEM_CLUSTER_REPO  the checkout there (default ~/<this checkout's folder name>)
set -o pipefail
root=$(git rev-parse --show-toplevel) || exit 1

setting() {  # setting KEY DEFAULT
    local value=${!1}

    if [ -z "$value" ] && [ -f "$root/.env" ]; then
        value=$(sed -n "s/^[[:space:]]*$1[[:space:]]*=//p" "$root/.env" | tail -n 1 | tr -d "[:space:]\"'")
    fi

    printf '%s' "${value:-$2}"
}

host=$(setting MARLEM_SSH_HOST taltech)
repo=$(setting MARLEM_CLUSTER_REPO "~/$(basename "$root")")  # ~ expands on the cluster

# $repo is filled in here; the escaped \$ parts run on the cluster.
ssh -o BatchMode=yes "$host" bash -s <<EOF 2>&1 | grep -v "^tput:"
cd $repo && git pull --ff-only && git log -1 --oneline || exit 1
uv=\$(command -v uv || echo ~/.local/bin/uv)
if ! jobs=\$(squeue -h -u "\${USER:-\$(id -un)}" 2>/dev/null); then
    echo "squeue failed, so running jobs cannot be ruled out: .venv left as it is (uv sync by hand once sure)"
elif [ -n "\$jobs" ]; then
    echo "jobs running: .venv left as it is (git pullc again, or uv sync, once they finish)"
else
    "\$uv" sync --locked --quiet && echo ".venv in sync with uv.lock"
fi
EOF
