"""The Experiments page's JSON follows what was loaded last."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from nicegui.testing.user_simulation import user_simulation

from core.config import store
from studio.adapters.run_service import RunService
from studio.adapters.scenario_service import ScenarioService
from studio.pages import experiments

REPO = Path(__file__).resolve().parents[2]
LIBRARY = REPO / "config" / "scenarios"
FILE = "config/scenarios/thesis_rural1.json"
SMOKE = str(REPO / "config" / "experiments" / "smoke.json")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def in_editor(form: experiments.ExperimentForm):
    return json.loads(form.editor.value)["scenario"]


@pytest.mark.anyio
async def test_the_json_follows_the_active_scenario_and_a_chosen_file(
    monkeypatch, tmp_path
):
    path = REPO / FILE
    scenario = ScenarioService(tmp_path / "current.json", LIBRARY)
    scenario.open(store.load(path), path.name, path)
    runs = RunService(selected=tmp_path / "selected.json")
    monkeypatch.setattr(
        experiments, "services", lambda: SimpleNamespace(scenario=scenario)
    )
    forms: list[experiments.ExperimentForm] = []

    async def root() -> None:
        forms.append(experiments.ExperimentForm(runs, [("local", "This PC")]))
        await forms[0].show()

    async with user_simulation(root) as user:
        await user.open("/")
        form = forms[0]
        assert form.active.value is True
        assert in_editor(form) == FILE

        scenario.current().market.seed = 7  # edited on the Scenario page
        form._changed()
        assert in_editor(form)["name"] == "thesis_rural1-mod"
        assert form.record["experiment"].scenario["market"]["seed"] == 7

        form.template.set_value(SMOKE)  # the file decides again
        form._template_chosen()  # also when it was the first file already
        written = json.loads(Path(SMOKE).read_text("utf-8"))["scenario"]
        assert form.active.value is False
        assert in_editor(form) == written

        form.active.set_value(True)
        assert in_editor(form)["name"] == "thesis_rural1-mod"
        assert form.record["experiment"].scenario["market"]["seed"] == 7
