"""The rules every market step keeps (``core/market/rules.py``), on every saved scenario.

Each scenario in ``config/scenarios`` is played for its day with the bidding rule
(``baseline.rule_scenario``) and every step is checked: who trades with whom and at
which price, energy and money adding up, batteries, fees and losses, reputation. A
new scenario, or a market feature a scenario switches on, is checked here without a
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
