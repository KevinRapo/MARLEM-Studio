"""ValidationService: what the RL probes page reads.

A thin wrapper over the RL probes' runs: for the runs of ``ResultsService``, which
probe each is and what it scored (``core/evaluation/probe_runs.py``, which does not
load Ray).

The pages call it through ``run.io_bound``.
"""

from __future__ import annotations

import pandas as pd

from core.evaluation.probe_runs import ProbeRunInfo, read_probe_run
from studio.adapters.results_service import ResultsService


class ValidationService:
    """The RL probe runs among the finished runs.

    Args:
        results: The finished runs (the Results service).
    """

    def __init__(self, results: ResultsService) -> None:
        self.results = results

    def probe_runs(self, keys: list[str]) -> dict[str, ProbeRunInfo]:
        """The probe runs among the runs ``keys``, by key (``read_probe_run``)."""
        found = {
            r.key: read_probe_run(r.ref.folder) for r in self.results.results(keys)
        }
        return {k: info for k, info in found.items() if info is not None}

    def rl_overview(self) -> pd.DataFrame:
        """The Results overview with each probe run's ``probe`` and ``result``: PASS,
        FAIL, MEASURED or why it has none (``ProbeRunInfo.status``); empty for other
        runs."""
        table = self.results.overview()

        if table.empty:
            return table

        found = self.probe_runs(list(table.key))
        table = table.copy()
        table["probe"] = [found[k].probe if k in found else "" for k in table.key]
        table["result"] = [found[k].status if k in found else "" for k in table.key]

        return table
