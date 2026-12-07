#!/bin/bash
# Set up this tool on the cluster, or check an existing setup: uv, the checkout, its
# environment (.venv, built by uv sync), the checkout's .env and the Jupyter token.
# Each step is skipped when already done, and uv sync only brings .venv up to date,
# so running it again is safe. Nothing outside these touches ~/.bashrc or a conda
# you set up before.
#
# setup.ps1 copies it to the cluster and runs it there. By hand, on the login node:
#   bash cluster-setup.sh [account] [checkout folder] [repository URL] [branch]
# Defaults: no account, ~/marlem-studio, the public repository, marlem-studio.
set -euo pipefail

ACCOUNT="${1:-}"
REPO="${2:-$HOME/marlem-studio}"
URL="${3:-https://github.com/KevinRapo/MARLEM-Studio.git}"
BRANCH="${4:-marlem-studio}"
UV="$HOME/.local/bin/uv"

step() { printf '\n== %s\n' "$*"; }

step "uv ($UV)"
if [ -x "$UV" ]; then
    echo "present, $("$UV" --version)"
else
    # The official installer, into ~/.local/bin; UV_NO_MODIFY_PATH leaves ~/.bashrc
    # and ~/.profile as they are: this script and the jobs call uv and .venv by path.
    wget -qO- https://astral.sh/uv/install.sh |
        env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh
    echo "installed, $("$UV" --version)"
fi

step "Checkout ($REPO, branch $BRANCH)"
if [ -d "$REPO/.git" ]; then
    echo "present, at $(git -C "$REPO" rev-parse --abbrev-ref HEAD) $(git -C "$REPO" log -1 --format=%h)"
else
    git clone -b "$BRANCH" "$URL" "$REPO"
fi

step "Environment ($REPO/.venv: a few minutes the first time, seconds when up to date)"
"$UV" sync --project "$REPO"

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
