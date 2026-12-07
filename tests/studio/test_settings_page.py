"""The Studio's workspace folder: where it is, and the Settings card that shows it."""

from __future__ import annotations

import pytest
from nicegui.testing.user_simulation import user_simulation

from studio.adapters import workspace
from studio.pages import settings


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_the_workspace_is_studio_in_the_repository(monkeypatch):
    monkeypatch.delenv("MARLEM_HOME", raising=False)
    monkeypatch.setattr(workspace.machine, "get", lambda key, default=None: default)

    assert workspace.default_home() == workspace.ROOT / ".studio"
    assert (workspace.ROOT / "core").is_dir()
    assert workspace.home_source() == "default"


def test_marlem_home_puts_it_elsewhere(monkeypatch, tmp_path):
    monkeypatch.setenv("MARLEM_HOME", str(tmp_path))

    assert workspace.default_home() == tmp_path
    assert workspace.home_source() == "environment"


@pytest.mark.anyio
async def test_the_card_shows_the_folder_in_use(monkeypatch, tmp_path):
    monkeypatch.setenv("MARLEM_HOME", str(tmp_path))

    async with user_simulation(settings._workspace_section) as user:
        await user.open("/")
        await user.should_see(str(tmp_path))
        await user.should_see("Set by MARLEM_HOME")
