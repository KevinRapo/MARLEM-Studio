"""Known answers of the market's formulas that no other test holds.

Each case checks behaviour that a plausible mistake would break and the invariants
(``test_invariants.py``) would not catch. Several share their numbers with the worked
examples of ``notebooks/market/market_1_worked_examples.ipynb``: the notebook explains,
this file checks.
"""

from types import SimpleNamespace

import pytest

from core.config.scenario import BatterySetup, DsoSetup
from core.grid.contract import GridPath
from core.market.agent.battery import Battery
from core.market.agent.der import Participant
from core.market.clearing import Clearing, ClearingRules
from core.market.clearing_price import ClearingMechanism
from core.market.dso import DSO_ID, Dso
from core.market.order import Order, Trade
from core.market.reputation import ReputationHandler

# 10 kWh at 5 kWh, window 1-9 kWh, 95 % each way, 10 kW
BATTERY = BatterySetup(
    capacity_kwh=10.0,
    min_soc=0.1,
    max_soc=0.9,
    charge_efficiency=0.95,
    discharge_efficiency=0.95,
    initial_soc=0.5,
    max_power_kw=10.0,
)


# --------------------------------------------------------------------------------------
# Participants: the partner, the power at the bus
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "weight, chosen",
    [
        (0.0, "near"),  # distance only
        (0.5, "near"),  # all three score exactly 0.5: the tie goes to the nearest
        (0.8, "far"),  # scores 0.2, 0.5, 0.8
        (1.0, "far"),  # reputation only
    ],
)
def test_the_partner_score_and_its_tie(weight, chosen):
    """M-11: w · standing + (1 − w) · closeness, each scaled to 0-1
    over the candidates; the highest wins, a tie goes to the nearer. The nearest
    comes last and every score is exact in binary, so only the tie-break can pick
    it at w = 0.5."""
    km = {"far": 0.75, "middle": 0.5, "near": 0.25}
    reputation = {"far": 0.75, "middle": 0.5, "near": 0.25}
    me = Participant("A", "bus", [], [0.0], [0.0], None)

    assert me.choose_partner(list(km), km.get, reputation, weight) == chosen


def test_the_power_flow_sees_what_was_done_not_what_was_traded():
    """Worked example §2, in a quarter-hour step so kWh and kW differ: G = 4, D = 1 kWh,
    sold 5 kWh, so the battery gave 2: 6 kWh produced in 0.25 h is 24 kW, 1 kWh
    consumed is 4 kW."""
    battery = Battery(BATTERY, step_hours=0.25)  # 10 kW: up to 2.5 kWh a step
    me = Participant("A", "bus 7", [], [4.0], [1.0], battery)
    outcome = me.settle(0, [Trade("X", "A", 0.15, 5.0, 0.0)])
    power = me.injection(outcome, 0.25)

    assert outcome.discharge_kwh == pytest.approx(2.0)
    assert power.production_kw == pytest.approx(24.0)
    assert power.consumption_kw == pytest.approx(4.0)
    assert power.net_injection_kw == pytest.approx(20.0)
    assert power.bus_id == "bus 7"


# --------------------------------------------------------------------------------------
# Clearing: the three stages, the price of a matched pair
# --------------------------------------------------------------------------------------
def test_the_three_stages_share_out_the_orders():
    """Worked example §1 ([P1] Algorithm 1): a mutual pair trades first, the auction
    matches bids from the highest and asks from the lowest with partial fills and
    stops where they no longer cross, the DSO takes the rest at its tariffs."""
    orders = [
        Order("1", "S1", 0.10, 2.0, False, 0.0, partner_id="B1"),
        Order("2", "B1", 0.25, 1.5, True, 1.0, partner_id="S1"),
        Order("3", "S2", 0.15, 3.0, False, 2.0),
        Order("4", "B2", 0.20, 2.0, True, 3.0),
        Order("5", "B3", 0.12, 1.0, True, 4.0),
    ]
    dso = Dso(DsoSetup(prices={"utility": 0.30, "feed_in": 0.08}))
    clearing = Clearing(ClearingRules("average", dso, reference_price=0.19))

    stage_1 = clearing.preferences(orders)
    stage_2 = clearing.double_auction(stage_1.remaining)
    stage_3 = clearing.dso(stage_2.remaining)

    def trades(result):
        # seller, buyer, kWh and price, rounded off float noise
        return [
            (t.seller_id, t.buyer_id, round(t.quantity, 9), round(t.price, 9))
            for t in result.trades
        ]

    assert trades(stage_1) == [("S1", "B1", 1.5, 0.175)]
    assert trades(stage_2) == [
        ("S1", "B2", 0.5, 0.15),
        ("S2", "B2", 1.5, 0.175),
    ]  # then B3's 0.12 is below S2's 0.15
    assert trades(stage_3) == [("S2", DSO_ID, 1.5, 0.08), (DSO_ID, "B3", 1.0, 0.30)]
    assert not stage_3.remaining


@pytest.mark.parametrize(
    "mechanism, reference, price",
    [
        ("buyer", 0.25, 0.30),
        ("seller", 0.25, 0.10),
        ("bid_ask_spread", 0.25, 0.20),
        ("nash_bargaining", 0.25, 0.20),  # eq. 10
        ("proportional_surplus", 0.25, 0.15),  # eq. 11: the buyer's share 0.05 / 0.20
        ("proportional_surplus", 0.35, 0.10),  # reference above the bid: share 0
    ],
)
def test_the_price_of_a_pair(mechanism, reference, price):
    """A bid of 0.30 and an ask of 0.10. The average (eq. 9) is
    checked with the three stages above."""
    buy = Order("b", "B", 0.30, 1.0, True, 0.0)
    sell = Order("s", "S", 0.10, 1.0, False, 0.0)

    got = ClearingMechanism(mechanism).calculate_price(buy, sell, reference)

    assert got == pytest.approx(price)


# --------------------------------------------------------------------------------------
# Fees and reputation
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "grid_balance, imbalance",
    [
        (4.0, 0.15 * (1.0 / 4.0) * 0.30),  # selling into excess supply worsens it
        (-4.0, 0.0),  # selling into excess demand helps: no fee
    ],
)
def test_the_imbalance_fee_of_a_dso_trade(grid_balance, imbalance):
    """Worked example §3 (eq. 8h, MP-4b): the DSO sells 1 kWh at 0.30; the fee is
    f_imb · min(q / |B_grid|, 1) · v when the trade worsens the balance."""
    dso = Dso(DsoSetup())
    dso.observe(
        SimpleNamespace(
            line_loading_percent={"L1": 95.0},
            max_trafo_loading_percent=None,
            slack_voltage_pu=None,
            bus_voltage_pu={},
        )
    )
    up = GridPath(0.2, ("L1",), "feeder 1", "feeder 1", "bus P", "transformer")
    trade = dso.assess(Trade("P", DSO_ID, 0.30, 1.0, 0.0, stage=3), up)

    [charged] = dso.charge([trade], lambda a, b: up, grid_balance_kwh=grid_balance)

    assert charged.fee_parts.imbalance == pytest.approx(imbalance)


def test_the_reputation_components():
    """Worked example §4 (eq. 12): A offered 2 kWh, 1.5 went to a peer at 0.18 and 0.5
    to the DSO; clearing price 0.20, excess supply B_grid = +3."""
    order = Order("a", "A", 0.15, 2.0, False, 0.0)
    trades = [
        Trade("B", "A", 0.18, 1.5, 0.0, stage=2),
        Trade(DSO_ID, "A", 0.08, 0.5, 0.0, stage=3),
    ]
    record = SimpleNamespace(
        trades=trades, orders=[order], clearing_price=0.20, grid_balance_kwh=3.0
    )
    agent = SimpleNamespace(id="A", reputation=0.5)

    u = ReputationHandler(0.3, 0.2, 0.5, decay=0.8).update_reputation(agent, record)

    assert u.reliability == pytest.approx(0.75)  # peers matched 1.5 of 2 kWh
    assert u.fairness == pytest.approx(0.9)  # 10 % below the clearing price
    assert u.grid == pytest.approx(0.375)  # mean(-0.5, 0) mapped to 0-1
    assert u.score == pytest.approx(0.5925)
    assert u.reputation == pytest.approx(0.8 * 0.5 + 0.2 * 0.5925)
