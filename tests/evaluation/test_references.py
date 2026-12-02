"""A run's references stored in its folder (``core/evaluation/references.py``): read
instead of computed while what they were computed from is unchanged."""

import json
import os

import pandas as pd
import pytest

from core.evaluation import references, results
from core.market import ceiling


def _validation_run(folder, demand=2.0):
    """Two validation days of two participants, one with a battery (as in
    ``test_validation_scores``)."""
    battery = dict(
        capacity_kwh=10.0,
        min_soc=0.0,
        max_soc=1.0,
        charge_efficiency=1.0,
        discharge_efficiency=1.0,
        initial_soc=0.5,
        max_power_kw=100.0,
    )
    scenario = {
        "grid": {"step_hours": 1.0},
        "participants": [
            {"id": "P1", "battery": None},
            {"id": "P2", "battery": battery},
        ],
    }
    (folder / "scenario.json").write_text(json.dumps(scenario), encoding="utf-8")
    profiles = {"d1": (2.0, 0.0), "d2": (0.0, demand)}
    pd.DataFrame(
        [
            {
                "env_steps": 0,
                "policy": "net_position",
                "period": "w",
                "day": day,
                "step": 0,
                "agent": agent,
                "generation_kwh": gen,
                "demand_kwh": need,
            }
            for day in ("d1", "d2")
            for agent, (gen, need) in (("P1", profiles[day]), ("P2", (0.0, 0.0)))
        ]
    ).to_csv(folder / "validation_agent_steps.csv", index=False)
    pd.DataFrame(
        [
            {
                "env_steps": 0,
                "policy": "net_position",
                "period": "w",
                "day": day,
                "step": 0,
                "feed_in_tariff": 0.1,
                "utility_price": 0.5,
            }
            for day in ("d1", "d2")
        ]
    ).to_csv(folder / "validation_steps.csv", index=False)
    pd.DataFrame(
        [
            {
                "env_steps": 0,
                "policy": "trained",
                "period": "w",
                "day": day,
                "agent": "P1",
                "bill": bill,
                "fees": 0.05,
            }
            for day, bill in (("d1", 0.6), ("d2", -0.3))
        ]
    ).to_csv(folder / "validation_agents.csv", index=False)


@pytest.fixture(autouse=True)
def fresh():
    """Every test reads the files anew."""
    for cache in (results._read_csv, results._validation_scores):
        cache.clear()


def test_stored_references_are_read_instead_of_computed(tmp_path, monkeypatch):
    _validation_run(tmp_path)
    computed = results.validation_scores(tmp_path)

    assert references.store(tmp_path) == {"heldout": "none", "validation": "stored"}
    assert references.store(tmp_path) == {"heldout": "none", "validation": "kept"}

    def no(*_, **__):
        raise AssertionError("computed although stored")

    monkeypatch.setattr(ceiling, "day_references", no)
    results._validation_scores.clear()
    pd.testing.assert_frame_equal(results.validation_scores(tmp_path), computed)


def test_a_file_rewritten_unchanged_still_uses_them_by_their_key(tmp_path, monkeypatch):
    _validation_run(tmp_path)
    references.store(tmp_path)
    _validation_run(tmp_path)  # the same tables written again: a new time
    path = tmp_path / "validation_steps.csv"
    info = path.stat()
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 10**9))

    def no(*_, **__):
        raise AssertionError("computed although stored for the same inputs")

    monkeypatch.setattr(ceiling, "day_references", no)
    assert results.validation_scores(tmp_path) is not None


def test_changed_inputs_compute_them_again(tmp_path):
    _validation_run(tmp_path)
    references.store(tmp_path)
    stored = results.validation_scores(tmp_path)
    _validation_run(tmp_path, demand=3.0)  # another day: other references
    results._validation_scores.clear()

    assert references.saved_validation(tmp_path) is None
    assert not results.validation_scores(tmp_path).equals(stored)
