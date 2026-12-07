# Sourced by the SLURM scripts (jupyter.slurm, probes.slurm) after REPO is set: the
# environment of MARLEM_CLUSTER_PYTHON, the python the runner's jobs use, so every job
# on the cluster runs in the same one. The setting comes from the job's environment
# (`hpc start` passes this PC's), else the checkout's .env; without it, the checkout's
# .venv (uv sync).
python="${MARLEM_CLUSTER_PYTHON:-}"

if [ -z "$python" ] && [ -f "$REPO/.env" ]; then
    python=$(sed -n 's/^[[:space:]]*MARLEM_CLUSTER_PYTHON[[:space:]]*=//p' "$REPO/.env" | tail -n 1 | tr -d "[:space:]\"'")
fi

python="${python:-$REPO/.venv/bin/python}"
python="${python/#\~/$HOME}"
env_dir="$(dirname "$(dirname "$python")")"   # <environment>/bin/python

if [ -f "$env_dir/bin/activate" ]; then
    source "$env_dir/bin/activate"
else
    export PATH="$env_dir/bin:$PATH"  # no activate script: its bin first
fi

echo "environment: $env_dir"
