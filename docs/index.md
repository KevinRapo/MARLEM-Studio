# MARLEM Studio

A tool for studying **local energy markets with multi-agent reinforcement
learning** on real low-voltage networks.

- Households with loads, PV and batteries trade energy with each other and with the
  distribution system operator (DSO), one hour/15 minutes at a time.
- The DSO charges grid fees from the network's state, computed by an AC power flow
  on a [SimBench](using/data/simbench.md) network.
- The agents learn their orders with PPO, in three paradigms: centralised (CTCE),
  centralised training with decentralised execution (CTDE), and independent (DTDE).

The tool reconstructs and extends **MARLEM** (Salazar-Peña et al.). The market and
the learning method are theirs. This version:
- checks every part of the market and the learning layer, against the papers and on
  cases with known answers;
- corrects the defects found in the published code;
- states every modelling choice the papers leave open;
- adds the SimBench networks with a power flow;
- adds the Studio, an interface for the whole workflow, and a runner for local and
  cluster experiments.

## Start here

The tabs, from first contact to the record:

| Tab | For | Start with |
|---|---|---|
| **Start** | Installing it, a first run, the words | [Setup](getting-started/setup.md) and the [HPC setup](getting-started/hpc-setup.md), then [First steps](getting-started/first-steps.md); the [Glossary](getting-started/glossary.md) |
| **Use** | Data, running experiments here or on the cluster, the Studio | [Starting and following runs](using/running/runs.md), the [Studio](using/studio/index.md), the [Limitations](using/limitations.md) |
| **Method** | What the model computes and why: market, environment, learning, evaluation, validation | [Overview](methodology/index.md) and [the full cycle](methodology/full-cycle.md) |
| **Reference** | Looked up, not read through: every setting, every saved file, the code | [Configuration](reference/config.md), [What a run saves](reference/files.md), [Architecture](architecture/index.md) |
| **Research record** | The original as published and what was wrong with its release; what was run here | The [issue register](original/issues/register.md); [Experiments](experiments/index.md) |

The **Temp** tab holds plans and open items of the work in progress; it is
removed when the work is finished.

