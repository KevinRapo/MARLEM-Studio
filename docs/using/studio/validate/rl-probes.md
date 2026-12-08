# RL probes

**Check the learner on small problems with a known answer**, before trusting it on
the market ([The RL probes](../../../methodology/validation/probes.md)). A probe run is
an ordinary run of an experiment named `probes_<preset>`.

- **The run table:** as on Results ([run table](../experiments/results/index.md#the-run-table)),
  with two more columns, the probe and its result, and a filter for each of Probe,
  Paradigm and Result (e.g. every FAIL of probe 6, or every run without a result).
- **Tick probe runs** to see a summary: each probe against each paradigm, PASS or
  FAIL with the worst error relative to its tolerance.
- **One probe run at a time:** what the probe tests, its setup, the exact answer,
  what a correct learner shows, the market feature it stands for, and its checks:
  expected against what the trained networks give.
- **How it learned:** under the chosen run, the learner's metrics over training for
  the ticked runs of the same probe (the chosen one first, at most 12): policy and
  value loss, the critic's fit, entropy, KL, clip fraction and gradient norm, a
  colour per run, as on [Results → Learning](../experiments/results/learning.md)'s
  Diagnostics; then each action part's entropy (a categorical part's entropy, a
  continuous part's log σ), a line per run, or per run and agent. A FAIL reads next
  to the paradigms and seeds that pass: a critic that never fits, a part that stops
  exploring too early or never settles, updates that stop.

A run without checks says why in its Result, and its card says what to do (the
probe command, `python core/rl/scripts/probe_ppo.py`, which trains a run that is not
finished and only scores one that is):

| Result | Means |
|---|---|
| *running* | Still training; scored when it finishes |
| *incomplete* | It never finished (its process died, or it failed) |
| *no checkpoint here* | It finished on a cluster and was synced: *Sync results* copies no checkpoints, so score it on the cluster, then sync |
| *not scored* | It finished here and has its checkpoint, but was not scored |
| *unreadable* | `score.csv` or `checks.csv` is there but cannot be read |

How any run's training went is on
[Results → Learning](../experiments/results/learning.md).
