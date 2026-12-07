"""The Studio's RunService (``studio/adapters/run_service.py``) over a temporary
``runs/`` that ``$MARLEM_RUNS`` points at, and over fake targets: it lists the
experiments newest first, hands the calls to the target it is given and returns the
runner's records as they are. No training, no cluster, no browser.

Run with ``python -m pytest tests/runner -q`` in the ``marlem`` conda env.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from core.config import store
from core.runner import targets
from core.runner.registry import RunState
from core.runner.spec import REPO, Experiment
from studio.adapters.scenario_service import ScenarioService
from studio.adapters.run_service import (
    PRESET_KEYS,
    RunService,
    apply_preset,
    apply_settings,
    editable,
    quick_settings,
)


def make_run(exp_dir, name, **status):
    run_dir = exp_dir / name
    run_dir.mkdir(parents=True)
    (run_dir / "status.json").write_text(json.dumps(status), encoding="utf-8")

    return run_dir


@pytest.fixture()
def runs_root(tmp_path, monkeypatch):
    monkeypatch.setenv("MARLEM_RUNS", str(tmp_path))
    return tmp_path


class FakeTarget:
    """What the service calls on a target; every call is recorded in ``calls``."""

    def __init__(self, name, entries=(), copied=None):
        self.name = name
        self.entries = list(entries)
        self.calls: list[tuple] = []
        self.closed = False
        self.copied = copied  # files the last sync copied; None for a LocalTarget

    def contact(self):
        return "the contact"

    def ping(self, quiet_s=0):
        self.calls.append(("ping", quiet_s))

    def overview(self, recent=None):
        self.calls.append(("overview",))
        return list(self.entries)

    def check(self, spec_path=None):
        self.calls.append(("check", spec_path))
        return {"target": self.name, "ok": True}

    def fit_problems(self, spec, nodes, profile="full"):
        self.calls.append(("fit_problems", spec, nodes))
        return ["no node"] if nodes == {} else []

    def start(self, spec_path, profile="full"):
        self.calls.append(("start", spec_path, profile))
        return "x--test" if profile == "test" else "x"

    def start_new(self, spec, profile="full"):
        self.calls.append(("start_new", spec, profile))
        return "x-20261018-120000"

    def restart(self, experiment):
        self.calls.append(("restart", experiment))
        return experiment

    def stop(self, experiment, run=None):
        self.calls.append(("stop", experiment, run))
        return {"cancelled": ["7"], "stopped": ["a"]}

    def sync(self, experiment):
        self.calls.append(("sync", experiment))
        return Path("mirror") / experiment

    def close(self):
        self.closed = True


@pytest.fixture()
def fakes(monkeypatch):
    """``targets.get`` hands out one fake per name; ``made`` records each call."""
    found = {
        "local": FakeTarget("local"),
        "taltech": FakeTarget("taltech", copied=3),
    }
    made: list[tuple] = []

    def get(name="local", root=None, path=None):
        made.append((name, root))
        return found[name]

    monkeypatch.setattr(targets, "get", get)
    found["made"] = made

    return found


# --------------------------------------------------------------------------------------
# This PC's runs
# --------------------------------------------------------------------------------------
def test_overview_of_this_pc_has_the_runs_newest_first(runs_root):
    make_run(runs_root / "old", "a", state="completed", budget=100, index=0)
    make_run(runs_root / "new", "b", state="queued", budget=100, index=1)
    make_run(runs_root / "new", "a", state="stopped", budget=100, index=0)
    os.utime(runs_root / "old", (1_000_000, 1_000_000))  # older than `new`
    (runs_root / "new" / "experiment.json").write_text('{"description": "hi"}')

    found = RunService().experiments("local")
    assert [e["name"] for e in found] == ["new", "old"]
    assert found[0]["spec"] == {"description": "hi"} and found[1]["spec"] is None
    assert found[0]["summary"]["counts"] == {"queued": 1, "stopped": 1}
    runs = found[0]["runs"]
    assert all(isinstance(r, RunState) for r in runs)
    assert [(r.name, r.state) for r in runs] == [("a", "stopped"), ("b", "queued")]
    folder, copied = RunService().sync_experiment("local", "new")
    assert (folder, copied) == (runs_root / "new", 0)  # the files are here already


def test_stop_marks_queued_runs_stopped(runs_root):
    exp = runs_root / "x"
    make_run(exp, "a", state="queued", budget=100, index=0)
    make_run(exp, "b", state="queued", budget=100, index=1)

    service = RunService()

    def states():
        (entry,) = service.experiments("local")
        return [r.state for r in entry["runs"]]

    assert service.stop_experiment("local", "x", "a") == {
        "killed": [],
        "stopped": ["a"],
    }
    assert states() == ["stopped", "queued"]
    assert service.stop_experiment("local", "x")["stopped"] == ["b"]
    assert set(states()) == {"stopped"}

    with pytest.raises(FileNotFoundError):
        service.stop_experiment("local", "missing")


# --------------------------------------------------------------------------------------
# Targets
# --------------------------------------------------------------------------------------


def test_a_target_is_made_once_and_closed_with_the_service(fakes, tmp_path):
    service = RunService(root=tmp_path)
    assert service.target("local") is fakes["local"]
    assert service.target("local") is fakes["local"]
    assert service.target("taltech") is fakes["taltech"]
    # This PC's folder is `root`; a cluster keeps its own copy of the results.
    assert fakes["made"] == [("local", tmp_path), ("taltech", None)]
    service.close()
    assert fakes["local"].closed and fakes["taltech"].closed
    service.target("local")
    assert len(fakes["made"]) == 3  # made again after closing


def test_check_start_stop_and_sync_go_to_the_target_asked(fakes):
    service = RunService()
    assert service.check_target("taltech") == {"target": "taltech", "ok": True}
    service.check_target("taltech", "experiments/x.json")
    assert (
        service.start_experiment("taltech", "experiments/x.json", "test") == "x--test"
    )
    assert service.start_experiment("local", Path("experiments/x.json")) == "x"
    assert service.stop_experiment("taltech", "x", "a") == {
        "cancelled": ["7"],
        "stopped": ["a"],
    }
    assert service.stop_experiment("taltech", "x")["stopped"] == ["a"]
    assert service.sync_experiment("taltech", "x") == (Path("mirror") / "x", 3)
    assert service.sync_experiment("local", "x") == (
        Path("mirror") / "x",
        0,
    )  # nothing copied
    assert fakes["taltech"].calls == [
        ("check", None),
        ("check", "experiments/x.json"),
        ("start", "experiments/x.json", "test"),
        ("stop", "x", "a"),
        ("stop", "x", None),
        ("sync", "x"),
    ]
    assert fakes["local"].calls == [
        ("start", Path("experiments/x.json"), "full"),
        ("sync", "x"),
    ]


# --------------------------------------------------------------------------------------
# Experiment specs
# --------------------------------------------------------------------------------------


def test_a_spec_that_does_not_load_says_why(tmp_path):
    good = json.loads(
        (REPO / "config" / "experiments" / "smoke.json").read_text("utf-8")
    )
    (tmp_path / "a_good.json").write_text(json.dumps(good), encoding="utf-8")
    (tmp_path / "b_not_json.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "c_unknown.json").write_text(
        json.dumps(good | {"colour": "red"}), encoding="utf-8"
    )
    (tmp_path / "d_no_scenario.json").write_text(
        json.dumps(good | {"scenario": "config/scenarios/missing.json"}),
        encoding="utf-8",
    )
    (tmp_path / "notes.txt").write_text("not a spec", encoding="utf-8")

    found = RunService(specs=tmp_path).spec_files()
    assert [r["path"].name for r in found] == [
        "a_good.json",
        "b_not_json.json",
        "c_unknown.json",
        "d_no_scenario.json",
    ]
    assert found[0]["error"] is None and found[0]["name"] == "a_good"

    for record, message in zip(found[1:], ["not valid JSON", "colour", "not found"]):
        assert message in record["error"]
        assert record["runs"] is None and record["resources"] is None
        assert record["name"] == record["path"].stem

    assert RunService(specs=tmp_path / "nowhere").spec_files() == []


# --------------------------------------------------------------------------------------
# The experiment text edited on the Experiments page
# --------------------------------------------------------------------------------------
def test_describe_turns_edited_text_into_the_experiment():
    (smoke,) = [r for r in RunService().spec_files() if r["name"] == "smoke"]
    assert smoke["text"] == smoke["path"].read_text(encoding="utf-8")
    assert smoke["experiment"] == Experiment.load(smoke["path"])
    data = json.loads(smoke["text"]) | {"name": "smoke_more", "seeds": [0, 1, 2]}
    record = RunService().describe(json.dumps(data))
    assert record["error"] is None and record["runs"] == 3
    assert record["experiment"].name == "smoke_more"
    unnamed = RunService().describe(smoke["text"], "smoke")  # the file has no name
    assert unnamed["experiment"] == smoke["experiment"]

    for change, message in (
        ({"seeds": []}, "seeds"),
        ({"colour": "red"}, "colour"),
        ({"scenario": "config/scenarios/missing.json"}, "not found"),
    ):
        record = RunService().describe(json.dumps(json.loads(smoke["text"]) | change))
        assert message in record["error"] and record["experiment"] is None

    for text in ("{half", "", "[1]"):
        record = RunService().describe(text)
        assert record["error"] and record["experiment"] is None


def test_the_presets_rewrite_the_run_size_and_keep_every_other_edit():
    for record in RunService().spec_files():
        name, template = record["path"].stem, record["text"]
        edited = json.loads(template)
        edited["training"] = {"ppo": {"lr": 0.123}}  # an edit the presets keep
        edited["seeds"] = [7, 8, 9]  # a run size setting: a preset overwrites it
        text = json.dumps(edited)
        test_text = apply_preset(text, "test", template, name)
        test = Experiment.from_dict(json.loads(test_text), name)
        expected = Experiment.from_dict(
            json.loads(template) | {"training": edited["training"]}, name
        ).test_version()
        assert test == expected, record["path"]  # the template's test version
        assert apply_preset(test_text, "test", template, name) == test_text  # twice
        full_text = apply_preset(test_text, "full", template, name)
        given = {k: v for k, v in json.loads(template).items() if v is not None}
        assert json.loads(full_text) == given | {"training": edited["training"]}


def test_preset_keys_are_the_settings_the_test_version_changes():
    for record in RunService().spec_files():
        full = record["experiment"].to_dict()
        test = record["experiment"].test_version().to_dict()
        changed = {key for key in full if full[key] != test[key]}
        changed -= {"test", "test_days"}  # test_days follows from test_periods
        assert changed <= set(PRESET_KEYS), record["path"]


def test_quick_settings_read_and_rewrite_the_editors_json():
    """The Experiments page's fields: the paradigms, seeds, budget, PPO settings,
    workers and cluster resources are read from the editor's JSON and written back
    into it, every other setting keeping its edit; None removes a setting (its
    default then applies), and the result is still an experiment."""
    text = editable(
        (REPO / "config" / "archive" / "experiments" / "market_ppo.json").read_text(
            "utf-8"
        )
    )
    values = quick_settings(text)
    assert values["paradigms"] == ["ctce", "ctde", "dtde"]
    assert values["lr"] == 0.0003 and values["num_env_runners"] == 3
    changed = apply_settings(
        text,
        {
            "paradigms": ["ctde"],
            "seeds": [0, 1],
            "budget": 4800,
            "lr": 0.001,
            "num_env_runners": 2,
            "cpus": 6,
            "clip_param": None,
        },
    )
    data = json.loads(changed)
    assert data["paradigms"] == ["ctde"] and data["seeds"] == [0, 1]
    assert data["budget"] == 4800 and data["num_env_runners"] == 2
    assert data["training"]["ppo"]["lr"] == 0.001
    assert "clip_param" not in data["training"]["ppo"]
    assert data["resources"]["cpus"] == 6
    assert data["test_periods"] == json.loads(text)["test_periods"]  # untouched
    experiment = Experiment.from_dict(data, "x")
    assert [r.name for r in experiment.expand()] == ["ppo_ctde_s0", "ppo_ctde_s1"]
    per_algorithm = apply_settings(to_text_budget(text), {"budget": 900})
    assert json.loads(per_algorithm)["budget"] == {"ppo": 900}

    with pytest.raises(ValueError, match="unknown quick setting"):
        apply_settings(text, {"sac_alpha": 1})


def to_text_budget(text: str) -> str:
    data = json.loads(text)
    data["budget"] = {"ppo": 100}
    return json.dumps(data)


def test_the_selected_experiment_plays_the_active_scenario(tmp_path):
    service = RunService(selected=tmp_path / "selected.json")
    assert service.selected() is None
    text = (REPO / "config" / "experiments" / "smoke.json").read_text("utf-8")
    active = store.load(REPO / "config" / "scenarios" / "validate_market.json")
    active.market.mechanism = "buyer"  # unsaved: it runs all the same
    service.save_selected("smoke.json", text, True)
    selected = service.selected(active)
    assert (selected["template"], selected["error"]) == ("smoke.json", None)
    assert selected["experiment"].scenario["market"]["mechanism"] == "buyer"
    service.save_selected("smoke.json", text, False)
    assert isinstance(service.selected(active)["experiment"].scenario, str)  # its file


def test_opening_an_experiment_file_selects_it_with_its_own_scenario(tmp_path):
    service = RunService(selected=tmp_path / "selected.json")
    assert service.selected_name() is None
    path = REPO / "config" / "experiments" / "smoke.json"
    service.open_experiment(str(path), path.read_text("utf-8"))
    selected = service.selected()
    assert service.selected_name() == "smoke"
    assert (selected["template"], selected["active"]) == (str(path), False)
    assert selected["error"] is None
    assert isinstance(selected["experiment"].scenario, str)  # the file's


def test_an_edited_experiment_is_unsaved_until_the_file_is_opened_again(tmp_path):
    service = RunService(selected=tmp_path / "selected.json")
    assert service.selected_unsaved() is False  # nothing selected
    path = REPO / "config" / "experiments" / "smoke.json"
    service.open_experiment(str(path), path.read_text("utf-8"))
    assert service.selected_unsaved() is False

    saved = service.selected()
    edited = json.loads(saved["text"]) | {"description": "changed"}
    service.save_selected(saved["template"], json.dumps(edited), False, saved["origin"])
    assert service.selected_unsaved() is True
    service.play_active()  # the origin survives
    assert service.selected_unsaved() is True

    plain = json.dumps(json.loads(saved["text"]))
    service.save_selected(saved["template"], plain, False, saved["origin"])
    assert service.selected_unsaved() is False  # layout alone is no change

    service.open_experiment(str(path), path.read_text("utf-8"))
    assert service.selected_unsaved() is False


def test_opening_a_scenario_makes_the_selected_experiment_play_it(tmp_path):
    service = RunService(selected=tmp_path / "selected.json")
    service.play_active()  # no experiment yet: nothing to change
    assert service.selected() is None
    text = (REPO / "config" / "experiments" / "smoke.json").read_text("utf-8")
    service.save_selected("smoke.json", text, False)
    service.play_active()
    assert service.selected()["active"] is True


def test_a_scenario_is_unsaved_until_it_matches_its_file(tmp_path):
    service = ScenarioService(tmp_path / "current.json", tmp_path)
    assert service.unsaved()  # no file yet
    service.save_as("mine")
    assert not service.unsaved()
    service.current().market.seed = 7
    assert service.unsaved()
    assert service.played().name == "mine-mod"
    assert service.current().name == "mine"
    service.save_as("mine")  # its own file can be replaced
    assert not service.unsaved()
    assert service.shown_name() == "mine"
    assert store.load(tmp_path / "mine.json").market.seed == 7
    reopened = ScenarioService(tmp_path / "current.json", tmp_path)
    assert not reopened.unsaved()  # also after a restart

    with pytest.raises(ValueError, match="exists already"):
        store.save(reopened.current(), tmp_path / "other.json")
        reopened.save_as("other")
