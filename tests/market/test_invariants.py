"""The rules every market step keeps (``core/market/rules.py``), on every saved scenario.

Each scenario in ``config/scenarios`` is played for its day with the bidding rule
(``baseline.rule_scenario``) and every step is checked: who trades with whom and at
which price, energy and money adding up, batteries, fees and losses, reputation;
and, with the network's own loads and generators off, the power flow's energy balance
against the participants' injections. A new scenario, or a market feature a scenario switches on, is checked here without a
test of its own. ``notebooks/market/market_3_days.ipynb`` shows the same rules on the
test days.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.config import store
from core.market import baseline, rules

SCENARIOS = sorted(
    (Path(__file__).resolve().parents[2] / "config/scenarios").glob("*.json")
)


@pytest.fixture(scope="module", params=SCENARIOS, ids=lambda p: p.stem)
def table(request):
    """The rules' table for the scenario's day, played with the rule."""
    scenario = baseline.rule_scenario(store.load(request.param))
    played = rules.play_days(scenario, [scenario.grid.day])

    return rules.check_days(scenario, played)


def test_every_rule_holds_on_every_step(table):
    failed = table[table.result == "FAIL"]
    assert failed.empty, "\n" + failed["first failures"].to_string()


def test_the_rules_were_checked(table):
    """A rule never checked proves nothing: only the battery's need a battery."""
    unchecked = table[table.checked == 0].index.get_level_values("check")
    assert set(unchecked) <= {
        "battery recomputed from charge and discharge",
        "battery inside its window",
    }


@pytest.mark.parametrize("path", SCENARIOS, ids=lambda p: p.stem)
def test_the_network_balances_what_the_participants_did(path):
    """With the network's own loads and generators off, the upstream grid covers the
    losses and what the participants did not supply, every step: E_upstream = losses
    - sum of the injections x step length. Two independent sides, pandapower's
    exchange and the market's injections, so an injection with the wrong sign or in
    the wrong unit shows. The power flow rounds to 3 decimals, hence 0.01 kWh."""
    scenario = baseline.rule_scenario(store.load(path))
    scenario.grid.background = "off"  # only the participants on the network
    h = scenario.grid.step_hours
    [(_, market, records)] = rules.play_days(scenario, [scenario.grid.day])

    for r in records:
        injected = sum(
            market.participants[pid].injection(out, h).net_injection_kw * h
            for pid, out in r.participants.items()
        )
        expected = r.grid.losses_kwh - injected
        assert r.grid.external_grid_kwh == pytest.approx(expected, abs=0.01), r.step
