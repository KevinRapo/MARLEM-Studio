#!/usr/bin/env bash
# git pullc: `git pull --ff-only` in the cluster's checkout, then the commit it is at.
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

ssh -o BatchMode=yes "$host" "cd $repo && git pull --ff-only && git log -1 --oneline" 2>&1 | grep -v "^tput:"
