"""Evaluation: the results of finished runs, read from their folders.

The runner (``core/runner/``) starts the runs and writes their files under
``runs/``; this package reads them: the Studio's Results and RL probes pages, the
notebooks and ``analysis/`` all go through it. Nothing here starts Ray or connects to
a cluster. The one thing it writes is a run's references, computed once and kept in
the run's folder (``references.py``). It imports the runner (where the runs are) and
the market's scoring (``core/market/indicators.py``, ``ceiling.py``); the runner
imports it only inside a job, to store a finished run's references.

    results.py     the runs' saved tables (``find_runs``, ``load_runs``, ``RunResult``)
    comparison.py  arms of runs compared on the same evaluation days (``Comparison``)
    probe_runs.py  the RL probe runs: what each probe is and what it scored
    references.py  a run's references, stored in its folder; filled in for older runs
"""
