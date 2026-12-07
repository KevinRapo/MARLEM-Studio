"""Every Studio page opens without an error, in a fresh workspace with no runs.

A new page in ``studio/app.py``'s ``ROUTES`` is checked here without a test of its
own. An error while the page is built fails the test, and so does one in what it
starts in the background (a timer, a read off the event loop) in its first second.
What a page computes belongs to ``core/`` and is tested there.
"""

from __future__ import annotations

import asyncio

import pytest
from nicegui import app as nicegui_app
from nicegui.testing.user_simulation import user_simulation

from studio import app, state


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def fresh(monkeypatch, tmp_path):
    """An empty workspace and runs folder, as on a new machine."""
    monkeypatch.setenv("MARLEM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("MARLEM_RUNS", str(tmp_path / "runs"))
    state.reset_services()
    yield
    state.reset_services()


@pytest.mark.anyio
@pytest.mark.parametrize("path", sorted(app.ROUTES))
async def test_the_page_opens(fresh, path):
    errors: list[Exception] = []

    async with user_simulation(app.ROUTES[path]) as user:
        nicegui_app.on_exception(errors.append)
        await user.open("/")
        await asyncio.sleep(1.0)
        # Read before leaving: as the test server stops, NiceGUI's run.io_bound
        # returns None to the reads still under way, an error only a test sees.
        seen = list(errors)

    assert seen == []
