#!/bin/bash
# Set up this tool on the cluster, or check an existing setup: Miniforge, the
# checkout, the `marlem` environment, the checkout's .env and the Jupyter token.
# Each step is skipped when already done, so running it again is safe.
#
# setup.ps1 copies it to the cluster and runs it there. By hand, on the login node:
#   bash cluster-setup.sh [account] [checkout folder] [repository URL] [branch]
# Defaults: no account, ~/marlem-studio, the public repository, marlem-studio.
set -euo pipefail

ACCOUNT="${1:-}"
REPO="${2:-$HOME/marlem-studio}"
URL="${3:-https://github.com/KevinRapo/MARLEM-Studio.git}"
BRANCH="${4:-marlem-studio}"
CONDA="$HOME/miniforge3/bin/conda"

step() { printf '\n== %s\n' "$*"; }

step "Miniforge (~/miniforge3)"
if [ -x "$CONDA" ]; then
    echo "present"
else
    installer="$(mktemp --suffix=.sh)"
    wget -q -O "$installer" \
        https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh
    bash "$installer" -b -p "$HOME/miniforge3"
    rm -f "$installer"
    # `conda activate` in interactive logins; the job scripts source conda.sh themselves.
    # A conda you set up before keeps ~/.bashrc: this Miniforge stays apart from it.
    if grep -q '>>> conda initialize >>>' "$HOME/.bashrc" 2>/dev/null; then
        echo "~/.bashrc already starts a conda: left as it is"
    else
        "$CONDA" init bash
    fi
fi

step "Checkout ($REPO, branch $BRANCH)"
if [ -d "$REPO/.git" ]; then
    echo "present, at $(git -C "$REPO" rev-parse --abbrev-ref HEAD) $(git -C "$REPO" log -1 --format=%h)"
else
    git clone -b "$BRANCH" "$URL" "$REPO"
fi

step "Environment marlem (about 20 minutes the first time)"
if "$CONDA" env list | grep -q '^marlem '; then
    echo "present"
else
    "$CONDA" env create -f "$REPO/environment.yml"
fi

step "Settings ($REPO/.env)"
if [ -f "$REPO/.env" ]; then
    grep '^MARLEM_SLURM_ACCOUNT=' "$REPO/.env" || echo "present, without MARLEM_SLURM_ACCOUNT"
elif [ -n "$ACCOUNT" ]; then
    echo "MARLEM_SLURM_ACCOUNT=$ACCOUNT" > "$REPO/.env"
    echo "written: MARLEM_SLURM_ACCOUNT=$ACCOUNT"
else
    echo "none: without an account the cluster cannot submit runs (add MARLEM_SLURM_ACCOUNT=<account>)"
fi

step "Jupyter token (~/.jupyter_token)"
if [ -s "$HOME/.jupyter_token" ]; then
    echo "present"
else
    (umask 077 && openssl rand -hex 16 > "$HOME/.jupyter_token")
    echo "created"
fi

printf '\nCluster ready.\n'
