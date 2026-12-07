# MARLEM Studio

[![Docs](https://img.shields.io/badge/docs-online-blue.svg)](https://kevinrapo.github.io/MARLEM-Studio/)
[![License: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](environment.yml)

A tool for studying **local energy markets with multi-agent reinforcement learning**
on real low-voltage networks.

- Households with loads, PV and batteries trade energy with each other and with the
  distribution system operator (DSO), step by step through a day.
- The DSO charges grid fees from the network's state, computed by an AC power flow
  (pandapower) on a [SimBench](https://simbench.de/) network.
- The agents learn their orders with PPO (Ray RLlib) in three paradigms: centralised
  (CTCE), centralised training with decentralised execution (CTDE), and independent
  (DTDE).
- The **Studio**, a browser interface, covers the whole workflow: networks and
  profiles, scenarios, stepping through the market, starting runs on this PC or a
  SLURM cluster, and reading their results.

## Based on MARLEM

This is a reconstruction and extension of **MARLEM** by Salazar-Peña, Tabares and
González-Mancera ([paper](https://doi.org/10.1016/j.apenergy.2026.127546),
[code](https://github.com/salazarna/marlem)). The market and the learning method
are theirs. This version:

- checks every part of the market and the learning layer, against the papers and on
  cases with known answers;
- corrects the defects found in the published code, listed in the
  [issue register](https://kevinrapo.github.io/MARLEM-Studio/original/issues/register/);
- states every modelling choice the papers leave open;
- adds the SimBench networks with a power flow;
- adds the Studio and a runner for local and cluster experiments.

## Quick start

On Windows, in PowerShell, **from the folder that should hold the code**. This installs
what is missing (Git, Miniforge, VS Code), clones the code into `marlem-studio` and
builds the environment, and on request sets up the TalTech HPC cluster as well:

```
irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1 | iex
```

To try it on this PC only, without the cluster:

```
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/KevinRapo/MARLEM-Studio/marlem-studio/setup.ps1))) -LocalOnly
```

The [setup page](https://kevinrapo.github.io/MARLEM-Studio/getting-started/setup/) lists
every option.

With Git and conda already installed, on any system:

```
git clone -b marlem-studio https://github.com/KevinRapo/MARLEM-Studio.git marlem-studio
cd marlem-studio
conda env create -f environment.yml
conda activate marlem
pytest tests/market
python run_studio.py
```

The Studio opens at [http://localhost:8091](http://localhost:8091). The
[setup page](https://kevinrapo.github.io/MARLEM-Studio/getting-started/setup/)
has the details, then go on with
[First steps](https://kevinrapo.github.io/MARLEM-Studio/getting-started/first-steps/).

## Documentation

**[https://kevinrapo.github.io/MARLEM-Studio/](https://kevinrapo.github.io/MARLEM-Studio/)**, built from [docs/](docs/):

| Tab                       | For                                                                                      |
| ------------------------- | ---------------------------------------------------------------------------------------- |
| **Start**           | Setup, the cluster setup, a first run, the glossary                                      |
| **Use**             | Data, running experiments here or on the cluster, the Studio                             |
| **Method**          | What the model computes and why: market, environment, learning, evaluation, validation   |
| **Reference**       | Every setting, every saved file, the architecture and the API                            |
| **Research record** | The original as published, what was wrong with its release, and the experiments run here |

## Repository

| Folder         | Holds                                                                                             |
| -------------- | ------------------------------------------------------------------------------------------------- |
| `core/`      | Everything that computes: `grid/`, `market/`, `env/`, `rl/`, `runner/`, `evaluation/` |
| `studio/`    | The Studio (NiceGUI), on top of `core/`                                                         |
| `config/`    | Scenarios and experiment specs                                                                    |
| `notebooks/` | Validation and analysis, calling `core/`                                                        |
| `tests/`     | The test suite (pytest)                                                                           |
| `hpc/`       | The cluster: run targets, the Jupyter job, the setup script for the cluster                       |
| `docs/`      | The documentation                                                                                 |

Two branches: **`marlem-studio`** (this one, the default) and **`main`**, the
original MARLEM as published, kept for reference.

## Context

Developed for a master's thesis at Tallinn University of Technology (TalTech), 2026.
When using this work, please also cite the original:

> N. Salazar-Peña, A. Tabares, A. González-Mancera. *MARLEM: A multi-agent
> reinforcement learning simulation framework for implicit cooperation in
> decentralized local energy markets.* Applied Energy 412 (2026) 127546.
> [doi:10.1016/j.apenergy.2026.127546](https://doi.org/10.1016/j.apenergy.2026.127546)

## License

[GNU Affero General Public License v3.0](LICENSE), the license of the original MARLEM.
