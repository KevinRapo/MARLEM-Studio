#!/bin/bash
# Set up this tool on the cluster, or check an existing setup: uv, the checkout, its
# environment (.venv, built by uv sync), the checkout's .env and the Jupyter token.
# Each step is skipped when already done; an existing checkout is only fast-forwarded
# when it is clean, and nothing changes while you have SLURM jobs (they use .venv).
# Running it again is safe. Nothing outside these touches ~/.bashrc or a conda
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
KEEP=""   # set when running jobs mean the checkout and .venv must stay as they are
if [ -e "$REPO/.git" ]; then   # a file in a worktree, a folder in a clone
    at=$(git -C "$REPO" log -1 --format=%h)
    on=$(git -C "$REPO" rev-parse --abbrev-ref HEAD)
    # Your SLURM jobs use this .venv. If squeue fails, running jobs cannot be ruled out.
    jobs=""
    if command -v squeue >/dev/null 2>&1 && ! jobs=$(squeue -h -u "${USER:-$(id -un)}" 2>/dev/null); then
        jobs="unknown"
    fi
    if [ "$jobs" = "unknown" ]; then
        KEEP=1
        echo "present, at $at; squeue failed, so running jobs cannot be ruled out: checkout and .venv left as they are"
    elif [ -n "$jobs" ]; then
        KEEP=1
        echo "present, at $at; SLURM jobs running: checkout and .venv left as they are (git pullc once they finish)"
    elif [ "$on" != "$BRANCH" ]; then
        echo "present, on branch $on (not $BRANCH): left as it is"
    elif ! git -C "$REPO" fetch -q origin "$BRANCH"; then
        echo "present, at $at; git fetch failed: left as it is"
    else
        behind=$(git -C "$REPO" rev-list --count HEAD..FETCH_HEAD)
        ahead=$(git -C "$REPO" rev-list --count FETCH_HEAD..HEAD)
        dirty=$(git -C "$REPO" status --porcelain --untracked-files=no)   # set -e: a failure stops here
        if [ "$behind" = 0 ]; then
            echo "present, at $at, up to date"
        elif [ -n "$dirty" ] || [ "$ahead" != 0 ]; then
            echo "present, at $at; $behind behind, but with local changes or commits: left as it is"
        else
            git -C "$REPO" merge -q --ff-only FETCH_HEAD
            echo "present, at $at; $behind behind, clean: pulled to $(git -C "$REPO" log -1 --format=%h)"
        fi
    fi
elif [ -e "$REPO" ]; then
    echo "$REPO exists but is not a git checkout: move it away, or choose another folder name"
    exit 1
else
    git clone -q -b "$BRANCH" "$URL" "$REPO"
    echo "cloned, at $(git -C "$REPO" log -1 --format=%h)"
fi

step "Environment ($REPO/.venv: a few minutes the first time, seconds when up to date)"
if [ -n "$KEEP" ]; then
    echo "left as it is (see the checkout above)"
else
    "$UV" sync --project "$REPO"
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
