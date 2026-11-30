"""Evaluation: the results of finished runs, read from their folders.

The runner (``core/runner/``) starts the runs and writes their files under
``runs/``; this package only reads them: the Studio's Results and RL probes pages,
the notebooks and ``analysis/`` all go through it. Nothing here starts Ray, builds a
market or connects to a cluster. It imports the runner (where the runs are) and the
market's scoring (``core/market/indicators.py``, ``ceiling.py``); the runner never
imports it.

    results.py     the runs' saved tables (``find_runs``, ``load_runs``, ``RunResult``)
    comparison.py  arms of runs compared on the same evaluation days (``Comparison``)
    probe_runs.py  the RL probe runs: what each probe is and what it scored
"""
