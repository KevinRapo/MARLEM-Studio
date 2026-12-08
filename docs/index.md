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

## Find what you need

| I want to… | Go to |
|---|---|
| Install it, on this PC and the cluster | [Setup](getting-started/setup.md) |
| Try the whole workflow once | [First steps](getting-started/first-steps.md) |
| Play a market by hand, stage by stage | The Studio's [Validate → Market](using/studio/validate/market.md); what each stage computes: [the market step](methodology/market/step.md) |
| Train an experiment, here or on the cluster | [Starting and following runs](using/running/runs.md); for the cluster also [TalTech HPC](using/running/hpc/index.md) |
| Read a run's results | The Studio's [Results](using/studio/experiments/results/index.md); what the numbers mean: [Evaluation](methodology/evaluation/index.md) |
| Understand what the model computes, and why | [Method](methodology/index.md), then [the full cycle](methodology/full-cycle.md) |
| Look up a setting, a saved file or a term | [Configuration](reference/config.md), [What a run saves](reference/files.md), [Glossary](getting-started/glossary.md) |
| Find or change code | [Architecture](architecture/index.md) |
| Know what it cannot do yet | [Limitations](using/limitations.md) |
| See what was wrong in the original MARLEM, and what was run here | The [issue register](original/issues/register.md); [Experiments](experiments/index.md) |

The tabs at the top hold the same pages by kind: **Start** (setting up), **Use**
(doing things), **Method** (what is computed), **Reference** (looked up, not read
through), **Research record** (the original and the experiments). **Temp** holds
the plans and open items of the work in progress and is removed when it is finished.
