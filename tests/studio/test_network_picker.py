"""The network picker when the server stops while it reads the catalog."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from nicegui.testing.user_simulation import user_simulation

from studio.components import network


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_a_read_ended_by_the_server_stopping_changes_nothing(monkeypatch):
    pickers: list = []

    async def stopping(*_) -> None:  # NiceGUI's answer while the server stops
        return None

    async def on_pick(_) -> None:
        pass

    def root() -> None:
        services = SimpleNamespace(grid=SimpleNamespace(list_networks=None))
        pickers.append(network.NetworkPicker(services, network.DEFAULT_SOURCE, on_pick))

    monkeypatch.setattr(network, "run", SimpleNamespace(io_bound=stopping))

    async with user_simulation(root) as user:
        await user.open("/")
        await pickers[0]._on_source()
        assert pickers[0].networks == []


def _net(code: str, scenario: int) -> SimpleNamespace:
    return SimpleNamespace(
        ref=SimpleNamespace(code=code),
        label=code,
        voltage_level="LV",
        category="rural",
        scenario=scenario,
        switches=True,
    )


@pytest.mark.anyio
async def test_shared_filters_narrow_both_pickers(monkeypatch):
    networks = [_net("today", 0), _net("future", 1)]
    pickers: list = []

    async def now(fn, *args):
        return fn(*args)

    async def on_pick(_) -> None:
        pass

    def root() -> None:
        services = SimpleNamespace(
            grid=SimpleNamespace(list_networks=lambda _: networks)
        )
        filters = network.NetworkFilters()
        for _ in range(2):
            pickers.append(
                network.NetworkPicker(
                    services, network.DEFAULT_SOURCE, on_pick, filters=filters
                )
            )

    monkeypatch.setattr(network, "run", SimpleNamespace(io_bound=now))

    async with user_simulation(root) as user:
        await user.open("/")
        for picker in pickers:
            await picker._on_source()

        pickers[0].filters.scenario.value = 1  # set once, for both

        for picker in pickers:
            assert list(picker.network.options) == ["future"]
            assert picker.count.text == "1 networks"
