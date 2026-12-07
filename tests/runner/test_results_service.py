"""The Studio's ResultsService (``studio/adapters/results_service.py``) over the
hand-written run folders of ``test_results.py``."""

from __future__ import annotations

from studio.adapters.results_service import ResultsService
from tests.evaluation.test_results import make_run


def test_an_experiment_in_a_folder_is_a_run_like_any_other(tmp_path):
    root = tmp_path / "runs"
    make_run(root / "plain", "ppo_dtde_s0", 0, [-1, -1])
    make_run(root / "test" / "moved", "ppo_dtde_s0", 0, [-1, -1])
    make_run(root / "@cluster" / "theirs", "ppo_dtde_s0", 0, [-1, -1])
    make_run(root / "@cluster" / "test" / "moved", "ppo_dtde_s0", 0, [-1, -1])
    make_run(root / "@cluster" / "test" / "one" / "deep", "ppo_dtde_s0", 0, [-1, -1])
    service = ResultsService({"local": root, "cluster": root / "@cluster"})

    assert sorted(service.overview().key) == [
        "cluster/test/moved/ppo_dtde_s0",
        "cluster/test/one/deep/ppo_dtde_s0",
        "cluster/theirs/ppo_dtde_s0",
        "local/plain/ppo_dtde_s0",
        "local/test/moved/ppo_dtde_s0",
    ]  # the mirror's runs once, under its target
    assert len(service.table("local/test/moved/ppo_dtde_s0", "heldout")) == 2  # no zero
    service.refresh([("local", "test/moved")])
    assert "local/test/moved/ppo_dtde_s0" in {r.key for r in service.results()}


# --------------------------------------------------------------------------------------
# What the Results page shows (its helpers, without a browser)
# --------------------------------------------------------------------------------------


def test_baselines_are_each_runs_own_unless_they_are_the_same():
    import pandas as pd

    from studio.pages.results.learning import CurveChart

    def curves(zero_a, zero_b):
        rows = []

        for key, zero in (("t/x/a", zero_a), ("t/x/b", zero_b)):
            rows += [
                {
                    "key": key,
                    "env_steps": 0,
                    "policy": "net_position",
                    "team_return_mean": zero,
                },
                {
                    "key": key,
                    "env_steps": 0,
                    "policy": "trained",
                    "team_return_mean": -5,
                },
                {
                    "key": key,
                    "env_steps": 100,
                    "policy": "trained",
                    "team_return_mean": -3,
                },
            ]

        frame = pd.DataFrame(rows)

        return frame.assign(per_participant=frame.team_return_mean / 2)

    labels = {"t/x/a": "x/a", "t/x/b": "x/b"}

    def figure(frame):
        chart = CurveChart(
            curves=frame,
            training=pd.DataFrame(),
            labels=labels,
            value="team_return_mean",
            train=False,
        )
        return chart.figure()

    shared = figure(curves(-10, -10))
    assert len(shared.data) == 2 and len(shared.layout.shapes) == 1  # one grey line
    own = figure(curves(-10, -20))
    names = [t.name for t in own.data]
    assert (
        "x/a: net_position" in names and "x/b: net_position" in names
    )  # each run's own
    assert len(own.layout.shapes) == 0
