"""What holds in every step of every saved scenario, whatever the market's settings.

Each scenario in ``config/scenarios`` is played for its day with the bidding rule
(``core/market/baseline.py``), and every step is checked for what no setting may
break: energy and money are conserved, no fee is negative, batteries stay inside
their packs, the power flow converges. A new scenario, or a new market feature that
a scenario switches on, is checked here without a test of its own.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.config import store
from core.market import baseline
from core.market.lem import LocalEnergyMarket

SCENARIOS = sorted(
    (Path(__file__).resolve().parents[2] / "config/scenarios").glob("*.json")
)
TOL = 1e-6


@pytest.fixture(scope="module", params=SCENARIOS, ids=lambda p: p.stem)
def day(request):
    """The scenario's day, played with the rule: (market, its step records)."""
    market = LocalEnergyMarket(baseline.rule_scenario(store.load(request.param)))
    market.reset()

    return market, market.run_to_end()


def test_the_day_is_played_to_the_end(day):
    market, records = day
    assert len(records) == market.n_steps > 0


def test_every_trade_has_two_sides_a_quantity_and_no_negative_fee(day):
    _, records = day

    for record in records:
        for t in (*record.trades, *record.untraded):
            assert t.buyer_id != t.seller_id, (record.step, t)
            assert t.quantity > 0, (record.step, t)
            assert t.fees >= -TOL, (record.step, t)


def test_the_energy_no_trade_covered_is_settled_with_the_dso(day):
    """Own generation, purchases and battery discharge cover demand, sales and
    charging; what is left over or missing is settled with the DSO, every step."""
    _, records = day

    for record in records:
        for pid, o in record.participants.items():
            supply = o.generation_kwh + o.bought_kwh + o.discharge_kwh
            use = o.demand_kwh + o.sold_kwh + o.charge_kwh
            exported = sum(t.quantity for t in record.untraded if t.seller_id == pid)
            imported = sum(t.quantity for t in record.untraded if t.buyer_id == pid)
            assert supply - use == pytest.approx(exported - imported, abs=TOL), (
                record.step,
                pid,
            )


def test_what_a_participant_bought_and_sold_is_its_trades(day):
    _, records = day

    for record in records:
        for pid, o in record.participants.items():
            bought = sum(t.quantity for t in record.trades if t.buyer_id == pid)
            sold = sum(t.quantity for t in record.trades if t.seller_id == pid)
            assert (bought, sold) == pytest.approx(
                (o.bought_kwh, o.sold_kwh), abs=TOL
            ), (record.step, pid)


def test_money_between_participants_and_the_dso_adds_up(day):
    """Peer payments cancel: what the participants gain in their trades, the DSO
    loses, and the other way round."""
    _, records = day

    for record in records:
        participants = sum(o.profit for o in record.participants.values())
        assert participants + record.dso.profit == pytest.approx(
            0.0, abs=TOL
        ), record.step


def test_batteries_stay_inside_their_packs(day):
    market, records = day
    capacity = {
        pid: p.battery.setup.capacity_kwh
        for pid, p in market.participants.items()
        if p.battery is not None
    }

    for record in records:
        for pid, o in record.participants.items():
            if o.soc_kwh is not None:
                assert -TOL <= o.soc_kwh <= capacity[pid] + TOL, (record.step, pid)


def test_the_power_flow_converges(day):
    _, records = day
    assert all(r.grid.converged for r in records)
