# Resources and parallelism

There are two levels: **independent runs** side by side, and the **work inside one
run**. The experiment spec controls both: `max_parallel` limits independent runs,
and `num_env_runners` sets remote sampling processes inside each run. SLURM
resources are requested separately. Every field and its default is in
[Configuration](../../../reference/config.md#resources); the measurements behind the numbers below
are in [Cluster measurements](../../../experiments/measurements.md).

## The cluster

The nodes and partitions our runs use, as `sinfo` gave them on 30 November 2026,
blackwell1 on 8 December (TalTech's [overview](https://docs.hpc.taltech.ee/) does not
say which green node is in which partition).

| Nodes | Per node | Partitions |
|---|---|---|
| green1–3, green31–32 | Xeon Gold 6148 (Skylake): 40 cores, 80 threads (78 for SLURM), 95 GB | `short` |
| green4–7 | the same | `short`, `green-ib` |
| green8–18 | the same | `short`, `common`, `green-ib` |
| green19–24, green28–30 | the same | `short`, `common` |
| ada1–2, amp1–2 | GPU nodes, 128–256 threads | `short` |
| blackwell1 | AMD EPYC 9755: 512 threads (510 for SLURM), 1.1 TB, 4 GPUs; about 2.5 times a green node's speed per run | `mig-test` (until 19 November 2026: `short`) |

| Partition | Limit | For our runs |
|---|---|---|
| `short` (default) | 4 h | Test runs and runs under 4 h; can land on any node above but blackwell1 |
| `common` | 8 days | Runs over 4 h |
| `green-ib` | 8 days | A long run pinned to green4–7, which `common` does not have (the "ib" is InfiniBand, which only jobs spanning several nodes use) |
| `mig-test` | 4 h | A run pinned to blackwell1 (`"node": "blackwell1"`), its only node. A test partition: TalTech may change or close it without notice; open to every account, billed as `short` |

- **How the runner chooses** ([targets.toml](../../../../hpc/targets.toml), which lists
  these four in this order): the first partition whose limit allows
  `resources.minutes`; with `resources.node`, only the partitions that hold that node.
  So a run that is not pinned never goes to `green-ib` or `mig-test`, and a pinned one
  waits for its node. When TalTech moves a node to a partition the file does not list,
  the check refuses a run pinned to it ("none of which the target lists"); add the
  partition to the file to use the node again.
- The target's check (`python -m core.runner check --target taltech`, also run by
  `start` and by the Studio's Experiments page) lists the nodes and refuses a spec the
  cluster cannot give: a node it does not have, or more minutes than its partitions
  allow. `sinfo` shows each node's state: `idle` and `mixed` take jobs, `drained` and
  `down` do not.
- SLURM counts hyper-threads: `-c 78` is 39 physical cores.
- No per-user cap on jobs, CPUs or submits (`normal` QOS); the limit that matters is
  **4096 threads and processes per user per node** ([below](#how-many-runs-fit-at-once)).
- Compute nodes have internet; install on `base` anyway.
- A CPU hour costs 0.008 EUR, a GPU hour 0.62 EUR
  ([billing](https://docs.hpc.taltech.ee/billing.html)). Money is not the limit: a
  CTDE run of 1.2M steps at 13 participants cost about 0.26 EUR.

## Runs side by side

An experiment expands to algorithms × paradigms × seeds × variants, each one an
independent run with its own model, seed, metrics and checkpoint.

```mermaid
flowchart TD
    E["Experiment: nine runs"] --> S["max_parallel = 3"]
    S --> A["Run A: 4 CPUs, 4 GB"]
    S --> B["Run B: 4 CPUs, 4 GB"]
    S --> C["Run C: 4 CPUs, 4 GB"]
    S --> Q["The other runs wait"]
    A --> L["Local learner and its own Ray instance<br/>Sampling locally or on num_env_runners actors"]
```

| Target | Who schedules | One run is |
|---|---|---|
| `local` | The worker (`launch.work`): at most `max_parallel` runs, started 10 s apart | A job process on this PC |
| `taltech` | SLURM: one array, at most `max_parallel` tasks at once | One array task, on a node SLURM picks |

Both call the same [`launch.job`](../../../../core/runner/launch.py). A slot refills as
soon as its run ends. `max_parallel` is per experiment, not across experiments. On this
PC `resources` is ignored (no reservation, no time limit).

## Inside one run

`num_env_runners` is the number of remote sampler processes, each with its own copy of
the market; 0 samples in the run's own process. There is one learner, in the run's
process, on the CPU.

- At zero runners a run is essentially one busy core. Raising `resources.cpus` alone
  does not make it faster; it does spread runs over more nodes.
- With runners, PPO alternates: sampling, with every runner busy, then learning, with
  only the learner busy. `resources.cpus` of `num_env_runners` + 2 keeps sampling from
  waiting; more adds nothing.
- The market's participants are agents inside the one environment, not processes.
- `budget` counts environment steps (one market step for all agents), summed over the
  runners, and is checked after each training iteration, so a run can overshoot it.

For example, three remote samplers per run and four SLURM CPUs for the samplers and
the driver/learner:

```json
{
  "num_env_runners": 3,
  "max_parallel": 3,
  "resources": {"cpus": 4, "mem_gb": 4, "minutes": 120}
}
```

With three runs active, this gives nine training samplers and reserves twelve SLURM
CPUs. Use a new experiment name when changing this setting for an existing
experiment.

## How many runs fit at once

On TalTech the limit on runs at once is **threads per node**, not CPUs or memory. Each
run starts its own Ray instance, whose thread pools are sized by the node's hardware;
with the runner's caps (`ray_thread_caps`, on by default) a run holds about
165 + 24 $k$ threads, without them about 480 + 75 $k$, with $k$ = `num_env_runners`,
and about 60 more in a runner job (the SLURM step and submitit). The paradigm, the
number of agents and the CPUs allocated change nothing.

Runs per green node, from 4096 less about 200 for other processes, the runner job's
overhead included:

| `num_env_runners` | Runs per node, capped | Runs per node, without caps |
|---:|---:|---:|
| 0 | **16** | 7 |
| 1 | **15** | 6 |
| 3 | **12** | 5 |
| 6 | **10** | 3 |
| 8 | **10** (measured on blackwell1) | |

SLURM does not know this limit: it packs tasks onto as few nodes as fit by CPU and
memory, and tasks over the limit start and crash in `ray.init` (`pthread_create
failed: Resource temporarily unavailable`, `can't start new thread`), shown as `lost`,
or hang at 0 steps while the others of their wave advance. Stop such a run and `start`
the experiment again once the rest end. Your own other jobs on the node (a Jupyter
session, a second experiment) count against the same 4096. On a large node (amp, ada)
far more tasks fit by CPU, so the thread limit decides alone.

## Sizing an experiment

**Runs at once.** Pick one of two settings, with $n$ = the runs per node from the table
above:

1. **Everything on one node:** `max_parallel` ≤ $n$. Always safe, whatever the CPUs
   per run. More runs than $n$ wait for a free slot.
2. **More at once, spread over nodes:** ask for so many CPUs per run that at most $n$
   fit on a green node by CPU, `resources.cpus` more than 78 / ($n$ + 1), and keep the
   runs on green nodes with `resources.minutes` above 240, which selects `common`.
   Then `max_parallel` has no thread limit. This reserves CPUs a run does not use, and
   a large request can wait longer in the queue.

Memory has to fit as well: $n$ × `mem_gb` ≤ 95, so 16 runs on a node take at most
5 GB each. For nine runs with $k = 3$, all nine fit on one node:

```json
"max_parallel": 9,
"resources": {"cpus": 4, "mem_gb": 6, "minutes": 240}
```

**CPUs and memory per run.** Size from what an earlier run of the same scenario and
runner count used, not from a round number: an unused reservation holds the node from
other jobs. At 13 participants and $k = 8$ a run peaked at 8.3–9.2 GB, about 1 GB per
process (the driver and each sampler, with its own market and network): request the
peak plus about a third, `mem_gb` 12 for that run, and `num_env_runners` + 2 CPUs.
Read the peak from the job's cgroup or TalTech's Jobs Overview, not from `sacct`'s
MaxRSS, which counts shared pages once per process
([operations](operations.md#watching-jobs)). A larger batch, or more participants,
needs more: measure a short run of a new scenario size before longer ones.

**Time.** There are no intermediate checkpoints: a run killed by its time limit loses
everything, and a restarted run starts from scratch. Size `resources.minutes` to the
slowest paradigm. As a historical extrapolation: `lv_rural3_p13` with eight samplers
and batch 4000 / minibatch 500 took 1.3, 2.2 and 2.7 hours per 1M environment steps
in CTCE, DTDE and CTDE on blackwell1, so roughly 3, 5.5 and 7 on a green node (about
2.5 × slower); the defaults' batch 500 / minibatch 64 takes more gradient steps per
sample ([measurements](../../../experiments/measurements.md#time-per-paradigm)).
Remeasure for another configuration: the test profile
([Configuration](../../../reference/config.md#test)) only proves the pipeline, so time
a short full-size run, and read the first full run's peak (`seff <jobid>` once it
ends).

## Shared Ray

[train.py](../../../../core/rl/train.py) joins an existing Ray instance when
`RAY_ADDRESS` is set, instead of starting its own. The probe notebook uses this to run
many short runs in one Jupyter job ([sizing such a job](../../../experiments/measurements.md#the-probe-notebook));
the runner does not.
