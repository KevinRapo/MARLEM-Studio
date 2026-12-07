"""Coming back to a page: each visit builds it anew, and what the browser chose comes
back (``studio/components/memory.py``). A second ``user.open`` is that visit."""

from __future__ import annotations


import pytest
from nicegui import app, ui
from nicegui.testing.user_simulation import user_simulation

from studio.components.memory import remember


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_a_choice_comes_back_on_the_next_visit():
    built: list = []

    def root() -> None:
        built.append(remember(ui.select(["a", "b"], value="a"), "t_choice"))

    async with user_simulation(root) as user:
        await user.open("/")
        assert built[-1].value == "a"
        built[-1].set_value("b")

        await user.open("/")
        assert len(built) == 2 and built[-1].value == "b"


@pytest.mark.anyio
async def test_a_choice_no_longer_offered_is_the_default_not_a_crash():
    built: list = []

    def root() -> None:
        app.storage.user["t_gone"] = "deleted"
        built.append(remember(ui.select(["a", "b"], value="a"), "t_gone"))

    async with user_simulation(root) as user:
        await user.open("/")
        assert built[-1].value == "a"
