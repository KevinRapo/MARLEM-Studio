"""What each RL probe is and what a probe run scored (``probe_runs.py``), and how the
Studio's ValidationService passes it on: hand-written run folders, no training."""

from __future__ import annotations

import json

import pandas as pd

from core.evaluation import probe_runs
from studio.adapters.results_service import ResultsService
from studio.adapters.validation_service import ValidationService


def _probe_run(folder, scored: bool = True, status: str = "completed"):
    folder.mkdir(parents=True)
    (folder / "run.json").write_text(
        json.dumps(
            {"algorithm": "ppo", "paradigm": "ctde", "seed": 1, "status": status}
        ),
        encoding="utf-8",
    )

    if scored:
        pd.DataFrame(
            [{"probe": "8a", "paradigm": "ctde", "result": "FAIL", "worst": 2.5}]
        ).to_csv(folder / "score.csv", index=False)
        pd.DataFrame(
            [
                {
                    "state": "obs 0",
                    "output": "action agent_1 side",
                    "expected": 0.0,
                    "got": 1.0,
                    "tolerance": 0.0,
                    "error": 1.0,
                    "ok": False,
                }
            ]
        ).to_csv(folder / "checks.csv", index=False)


def test_a_probe_run_is_read_from_its_name_and_files(tmp_path):
    _probe_run(tmp_path / "ppo_ctde_p8a_s1_x2")
    info = probe_runs.read_probe_run(tmp_path / "ppo_ctde_p8a_s1_x2")
    assert (info.probe, info.paradigm, info.seed, info.scale) == ("8a", "ctde", 1, 2)
    assert (info.result, info.worst) == ("FAIL", 2.5)
    assert len(info.checks) == 1 and info.about.name == "Mutual choice, coordination"
    _probe_run(tmp_path / "ppo_dtde_p3_s0", scored=False)
    unscored = probe_runs.read_probe_run(tmp_path / "ppo_dtde_p3_s0")
    assert unscored.result is None and unscored.checks is None
    assert probe_runs.read_probe_run(tmp_path / "ppo_dtde_s0") is None


def test_the_overview_names_the_probe_runs(tmp_path):
    _probe_run(tmp_path / "probes_fast" / "ppo_ctde_p8a_s1")
    _probe_run(tmp_path / "probes_fast" / "ppo_ctde_p9_s0", scored=False)
    _probe_run(tmp_path / "market" / "ppo_ctde_s0", scored=False)
    service = ValidationService(ResultsService({"local": tmp_path}))
    table = service.rl_overview().set_index("run")
    assert table.loc["ppo_ctde_p8a_s1", ["probe", "result"]].tolist() == ["8a", "FAIL"]
    assert table.loc["ppo_ctde_p9_s0", "result"] == "no checkpoint here"
    assert table.loc["ppo_ctde_s0", ["probe", "result"]].tolist() == ["", ""]
    assert set(service.probe_runs(list(table.key))) == {
        "local/probes_fast/ppo_ctde_p8a_s1",
        "local/probes_fast/ppo_ctde_p9_s0",
    }


def test_a_run_without_a_score_says_why(tmp_path):
    # Left "running" by a process that died (the 17 Nov batch): never finished.
    _probe_run(tmp_path / "ppo_dtde_p1_s0", scored=False, status="running")
    # Finished here, checkpoint present, scoring never ran.
    _probe_run(tmp_path / "ppo_dtde_p2_s0", scored=False)
    (tmp_path / "ppo_dtde_p2_s0" / "checkpoint").mkdir()
    # Synced from the cluster: finished, no checkpoint.
    _probe_run(tmp_path / "ppo_dtde_p3_s0", scored=False)
    # A score file that cannot be read is not the same as no score file.
    _probe_run(tmp_path / "ppo_dtde_p4_s0", scored=False)
    (tmp_path / "ppo_dtde_p4_s0" / "score.csv").write_text("", encoding="utf-8")
    found = {
        n: probe_runs.read_probe_run(tmp_path / f"ppo_dtde_p{n}_s0") for n in "1234"
    }
    assert {n: info.status for n, info in found.items()} == {
        "1": "incomplete",
        "2": "not scored",
        "3": "no checkpoint here",
        "4": "unreadable",
    }
    assert "--probes 3 --paradigms dtde --seed 0" in found["3"].next_step()
