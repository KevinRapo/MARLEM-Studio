# Sourced by the SLURM scripts (jupyter.slurm, probes.slurm) after REPO is set: the
# environment of MARLEM_CLUSTER_PYTHON, the python the runner's jobs use, so every job
# on the cluster runs in the same one. The setting comes from the job's environment
# (`hpc start` passes this PC's), else the checkout's .env, else the default.
python="${MARLEM_CLUSTER_PYTHON:-}"

if [ -z "$python" ] && [ -f "$REPO/.env" ]; then
    python=$(sed -n 's/^[[:space:]]*MARLEM_CLUSTER_PYTHON[[:space:]]*=//p' "$REPO/.env" | tail -n 1 | tr -d "[:space:]\"'")
fi

python="${python:-$HOME/miniforge3/envs/marlem/bin/python}"
python="${python/#\~/$HOME}"
env_dir="$(dirname "$(dirname "$python")")"   # <conda>/envs/<name>/bin/python
conda_dir="$(dirname "$(dirname "$env_dir")")"

if [ -f "$conda_dir/etc/profile.d/conda.sh" ]; then
    source "$conda_dir/etc/profile.d/conda.sh"
    conda activate "$env_dir"
else
    export PATH="$env_dir/bin:$PATH"  # an environment outside a conda: its bin first
fi

echo "environment: $env_dir"
