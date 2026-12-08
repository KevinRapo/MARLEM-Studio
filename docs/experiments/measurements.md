# Cluster measurements

What runs cost on TalTech and why the runner's defaults are what they are, measured
from 13 October to 5 November 2026. They are dated: the market, the settings and the
cluster have changed since (blackwell1 moved from `short` to the `mig-test` partition
on 20 November 2026).
What to set today is in [Resources and parallelism](../using/running/hpc/resources.md).

## Market runs

### Time per paradigm

`base_long_p13`, 5 November 2026: blackwell1, `lv_rural3_p13` (13 participants,
power flow, hourly steps), PPO with batch 4000, minibatches of 500 and 10 epochs, 8
env runners and 10 CPUs per run, nine runs at once. Seconds per training iteration
of 4000 environment steps (RLlib's `sampling_s_mean` and `learner_call_s_mean` in
`metrics.csv`, the mean of the last 50 iterations), and what that makes per 1000
steps and per run:

| Paradigm | Sampling | Learning | s per 1000 steps | Hours per 1M steps | 1.2M steps, wall clock |
|---|---:|---:|---:|---:|---|
| CTCE | 14.0 | 3.9 | 4.6 | 1.3 | 1 h 29 – 1 h 32 |
| DTDE | 18.2 | 13.7 | 8.0 | 2.2 | about 2 h 40 |
| CTDE | 18.9 | 19.7 | 9.7 | 2.7 | about 3 h 10 |

- **Sampling** is the market: 8 runners each play 500 steps per iteration, about
  30 ms per step with the power flow and the policy's inference. CTCE samples a
  little faster: one network answers for all 13 agents.
- **Learning** is what separates the paradigms. CTCE trains one network on one
  sample per market step. DTDE trains 13 (an actor and a critic per agent), each on
  its own agent's samples, so 13 times the rows. CTDE trains the same 13 actors as
  DTDE, but each critic reads every agent's observation (13 × 42 inputs instead of
  42): DTDE plus wider critics, so the slowest.
- The held-out evaluation at the end adds about a minute.
- The speed changes of 5 November (`da36bc0`) took sampling from 20–24 s to 14–19 s
  per iteration against `results_format-moreUpd` (3 November, same scenario and
  settings, twelve runs at once); learning did not change.

### Time against the number of participants

`scale_p13`, `scale_p26`, `scale_p43`, 27 October 2026, before those speed changes:
PPO with RP-6b's batch 500, minibatches of 64 and 10 epochs (8 times the gradient
steps per sample of the table above), 8 env runners, 192,000 steps. Seconds per 1000
environment steps:

| Participants | CTCE | DTDE | CTDE |
|---:|---:|---:|---:|
| 13 | 7.1 | 14.5 | 18.0 |
| 26 | 11.4 | 27.0 | 43.8 |
| 43 | 17.9 | 43.7 | 204 (on green20) |

All on blackwell1, except CTDE at 43 participants, which SLURM put on a green node.
Learning grows with the participants in DTDE (one network more per agent) and
faster in CTDE (one network more, and every critic's input wider); sampling grows
slowly (2.0 to 3.4 s per 500-step iteration in CTCE).

### Memory, CPUs and threads per run

The same runs of 5 November (8 env runners, 13 participants):

| | Measured | What to request |
|---|---|---|
| Memory | 8.3–9.2 GB at the job's peak (the cgroup's `memory.max_usage_in_bytes`; TalTech's Jobs Overview page shows the same curve), flat from the first minutes | `mem_gb` 12 |
| CPUs | 3.6–3.9 cores busy on average of the 10 allocated (`sacct` TotalCPU over Elapsed) | `num_env_runners` + 2 |
| Threads | about 340 per run (nine runs held 3084) | at most 10 such runs per node |

- `sacct`'s MaxRSS reports 12.6 GB for the same runs (15.4 GB with batch 8000): it
  adds up the resident memory of every process in the job, counting shared pages
  once per process. The cgroup counts each page once, and it is the cgroup's limit
  that ends a job. A larger batch does use more memory.
- PPO alternates: during sampling the runners are busy (9 processes), during
  learning only the learner (1). The average is low, but fewer CPUs than runners
  would slow every sampling phase.
- Twelve such runs at once broke the thread limit on 5 November: three crashed at
  start (`RuntimeError: can't start new thread`) and one hung at 0 steps.

### Cost

A CTDE run of 1.2M steps at 13 participants: 3.2 h × 10 CPUs × 0.008 EUR ≈ 0.26 EUR;
nine runs ≈ 2 EUR. TalTech's [billing table](https://docs.hpc.taltech.ee/billing.html)
bills per CPU *core* hour and adds a memory rate above 6 GB per core; how a job of
hyper-threads is billed was not checked.

## Threads per run

On TalTech the limit on runs at once is the **4096 threads and processes per user per
node** (`ulimit -u`), not CPUs, memory or a quota (checked 19 October and 5 November
2026). Each run starts its own Ray instance: Ray's services, the driver/learner and one
process per sampler, and Ray sizes several gRPC thread pools in **each** process by the
node's hardware threads (80 on green), not by the CPUs SLURM gave the run. Almost all
of them sleep, but the limit counts every thread that exists.

Measured with
[thread_probe.py](https://github.com/KevinRapo/MARLEM-Studio/blob/90839c2/core/rl/scripts/thread_probe.py)
(removed 24 October 2026) on green nodes (SLURM jobs 1043952, 1044568,
1044587–1044591; 19–20 October 2026): one short market run with one setting changed
(base: PPO, DTDE, 5 agents), counting the threads of the run's process tree once a
second. "Capped" sets Ray's pools to one thread (below).

| What changes | Value | Peak, default | Peak, capped |
|---|---|---:|---:|
| `num_env_runners` | 0 | 480 | 169 |
| | 1 | 556 | 191 |
| | 3 | 700–707 | 236–244 |
| | 6 | | 309 |
| Paradigm ($k = 3$) | CTCE / CTDE / DTDE | | 237 / 236 / 240 |
| Agents ($k = 3$) | 5 / 13 / 40 | | 240 / 236 / 236 |
| CPUs allocated ($k = 3$) | 4 / 6 / 8 | 706 / 705 / 700 | |

- Only the number of processes counts: about 480 + 75 $k$ threads by default and
  165 + 24 $k$ capped, with $k$ = `num_env_runners`. The paradigm, the number of
  agents and the CPUs allocated change nothing.
- A run in a runner job has about 60 more (the SLURM step and submitit): five runs
  on 19 October held 3815 threads, 763 each, against 705 measured alone.
- On blackwell1 with $k = 8$ (5 November, capped): nine runs held 3084 threads,
  about 340 per run. Twelve at once broke the limit.

### Capping Ray's thread pools

Ray reads its settings from `RAY_<name>` environment variables in every process it
starts. The runner sets these in every job (`RAY_THREAD_CAPS` in
[launch.py](../../core/runner/launch.py), since 20 October 2026; `"ray_thread_caps":
false` in a spec turns them off):

| Variable | What it sizes |
|---|---|
| `RAY_num_server_call_thread` | Incoming gRPC calls in each Ray process |
| `RAY_worker_num_grpc_internal_threads`, `RAY_num_grpc_internal_threads` | gRPC's own threads in workers and the other processes |
| `RAY_gcs_server_rpc_server_thread_num`, `RAY_gcs_server_rpc_client_thread_num` | The control server's gRPC server and client |
| `RAY_object_manager_rpc_threads_num` | The object manager's gRPC threads |
| `RAY_enable_metrics_collection=0` | The metrics exporter, off |
| `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1` | Math-library threads per process |

What is left (about 24 per process) has no setting. The caps do not slow training
(4 CPUs, $k = 3$, DTDE, job 1044568, two runs each): 706 and 707 threads in 154 s and
157 s by default, 243 and 243 in 143 s and 146 s capped. At zero samplers PPO sampled
41 steps/s capped against 34 default (job 1044587).

### When SLURM packed too many runs on one node

SLURM packs tasks by CPU and memory and does not know the thread limit. On 19 October
a nine-run experiment with `max_parallel: 9`, `num_env_runners: 3` and 6 CPUs per run
put all nine tasks on green31 (54 of 78 CPUs). Four failed in their first minute
(`pthread_create failed: Resource temporarily unavailable`, `Failed to register worker
to Raylet`); five ran.

## Node types

Measured 20–21 October 2026 with a benchmark script on `MarketEnv`
(`validate_market`, first week of June), the PPO settings in use then, one torch
thread, no remote samplers. Seconds per 1000 environment steps; one measurement
each. The absolute times are out of date; the ratios between the nodes are what these
tables are for.

### Blackwell1 against a green node

Both jobs at the same time, 4 CPUs each.

| | green24 (Xeon Gold 6148) | blackwell1 (EPYC 9755) | Speed-up |
|---|---|---|---|
| PPO CTCE | 29.7 | 10.1 | 2.96 × |
| PPO CTDE | 32.6 | 12.1 | 2.69 × |
| PPO DTDE | 34.0 | 12.7 | 2.69 × |

The market and power flow took about 10 s on blackwell1 and 24–32 s on green (about
3 ×). At the same price per core-hour, a run on blackwell1 cost about half as much.

### GPU against CPU

amp1, one A100, the same job for both:

| | CPU | GPU | CPU learning | GPU learning |
|---|---|---|---|---|
| PPO CTCE | 21.0 | 18.8 | 0.65 | 0.74 |
| PPO CTDE | 23.6 | 23.6 | 2.25 | 2.68 |
| PPO DTDE | 23.4 | 23.4 | 2.18 | 2.58 |

No gain: the networks are small (2 × 256), and the market is CPU bound; use CPU
nodes.

## The probe notebook

The probe notebook ([probe_paradigms.ipynb](../../notebooks/rl/probe_paradigms.ipynb))
runs many short runs in one Jupyter job, all joining one Ray instance:

| Where | Runs at once | Ray | Total |
|---|---|---|---|
| This PC, 13 Oct | 3 | one per run | about 91 min; 4 of 45 failed (Ray start-up, memory) |
| green28, 16 Oct | 16 | one per run | 27 min, capped by the thread limit |
| green24, 23 Oct (PPO, probes 1-10 × 3 paradigms, `"fast"`) | 30 | one shared | 301 s for all 30; with `escalate` (failures again at 2×, 4×, 8×) 1 h 05 min; peak memory 22 GB on `-c 78 --mem=60G` (job 1047329) |

- A probe run is one process on one core (about 95 % CPU) and about 0.75 GB.
- Ray sizes its thread pools by the machine's cores: about 1000 threads per
  instance on blackwell1, about 175 with every pool at one thread. 38 instances
  broke the 4096 limit (`Resource temporarily unavailable`, `Failed to connect to
  GCS`). The notebook therefore starts one Ray instance and sets `RAY_ADDRESS`, and
  [train.py](../../core/rl/train.py) joins it; each run still samples and learns
  in its own process (started with `spawn`). Workers: one per physical core less
  one, at most (4096 − 1000) / 80.
- Ray's `Failed to establish connection to the ... metrics exporter agent` lines
  are harmless.

Sizing such a job:

- CPUs = 2 × (runs at once + 1); memory about 1–1.5 GB × runs at once.
- 30–38 runs: `-c 78 --mem=60G`. One probe's 9 runs: `-c 20 --mem=16G`.
- Time limit: the slowest run plus a margin; a whole probe set takes about 20–30 min.
- After a job, `seff <jobid>` shows the real CPU efficiency and peak memory.
