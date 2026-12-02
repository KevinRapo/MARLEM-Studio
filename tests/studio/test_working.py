"""The top bar's spinner is on while a handler works, and off after."""

from __future__ import annotations

import asyncio

import pytest
from nicegui import ui
from nicegui.testing.user_simulation import user_simulation

from studio.components import cards


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_the_spinner_is_on_only_while_the_work_runs():
    seen: dict = {}

    def root() -> None:
        seen["spinner"] = cards.Working()

        def work() -> None:  # what the spinner looks like during the work
            seen["during"] = "mls-working-on" in seen["spinner"].spinner.classes

        ui.button("Go", on_click=lambda: cards.working(work))

    async with user_simulation(root) as user:
        await user.open("/")
        user.find("Go").click()
        await user.should_see("Go")

        for _ in range(50):  # the handler sleeps FLUSH_S before the work
            if "during" in seen:
                break
            await asyncio.sleep(0.02)

        assert seen["during"] is True
        assert "mls-working-on" not in seen["spinner"].spinner.classes
        assert seen["spinner"].under_way == 0


@pytest.mark.anyio
async def test_without_the_top_bar_the_work_just_runs():
    done: list = []

    def root() -> None:
        ui.button("Go", on_click=lambda: cards.working(lambda: done.append(1)))

    async with user_simulation(root) as user:
        await user.open("/")
        user.find("Go").click()

        for _ in range(50):
            if done:
                break
            await asyncio.sleep(0.02)

        assert done == [1]
