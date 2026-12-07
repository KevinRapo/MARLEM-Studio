"""The rules every market step keeps, checked from outside the market.

Validation, like ``probes.py``: each day is played, then every step's record is
checked against rules that must hold whatever the market's settings: who trades with
whom and at which price, energy and money adding up, the battery recomputed from its
charges, the fees and losses, reputation. A rule that breaks names its first
failures (day, step, what).

    play_days(scenario, days)    each day played on its own, from the scenario's start
    check_days(scenario, played) one row per rule: how often it was checked, PASS or
                                 FAIL, its first failures

``notebooks/market/market_3_days.ipynb`` shows the table on the test days and explains
the rules; ``tests/market/test_invariants.py`` asserts that every rule holds on every
saved scenario.

The participants must bid with the market's rule (``rule_based_bid``), as the
scenario's own participants do: "nothing left untraded" holds only because the rule
orders a participant's whole surplus or deficit. A learned policy may leave energy
untraded, which the market then settles with the DSO.

Two rules are not checked because they hold by definition: *satisfied + deferred =
demand* and the balance ``B`` are computed that way in ``ParticipantOutcome``. The
battery is checked from outside instead, its energy recomputed step by step.
"""

from __future__ import annotations

from copy import deepcopy
from typing import NamedTuple, Sequence

import pandas as pd

from core.config.scenario import Scenario
from core.grid.powerflow import SimBenchGrid
from core.market.dso import DSO_ID
from core.market.lem import LocalEnergyMarket, StepRecord
from core.market.order import Trade

TOL = 1e-6
GROUPS = {
    "clearing": [
        "every order cleared",
        "no self-trade",
        "DSO only in stage 3",
        "DSO trades at the step's tariffs",
        "peer price between ask and bid",
        "traded = order quantity",
        "no trade without an order",
    ],
    "energy": [
        "bought and sold = the trades",
        "battery recomputed from charge and discharge",
        "battery inside its window",
        "never charge and discharge at once",
    ],
    "money": [
        "money adds up (participants + DSO = 0)",
        "DSO balance = sold - bought (eq. 7)",
        "DSO balance = -B_grid",
        "fee = sum of its parts",
        "fee paid once",
        "no negative fee",
    ],
    "grid and fees": [
        "power flow converges",
        "loss = d q kappa (eq. 18)",
        "DSO trade runs to the transformer, no zone bonus",
    ],
    "reputation": [
        "reputation in 0-1",
        "reputation = decay blend of the step's score",
    ],
    "bidding rule": ["nothing left untraded"],
}


class PlayedDay(NamedTuple):
    """One day of the market: the day, the market after it, every step's record."""

    day: str
    market: LocalEnergyMarket
    records: list[StepRecord]


# --------------------------------------------------------------------------------------
# Playing the days
# --------------------------------------------------------------------------------------
def play_days(scenario: Scenario, days: Sequence[str]) -> list[PlayedDay]:
    """Each of ``days`` played on its own with a copy of ``scenario``: batteries at
    their initial charge and reputations at their start every day."""
    played = []

    for day in days:
        copy = deepcopy(scenario)
        copy.grid.day = day
        market = LocalEnergyMarket(copy)
        market.reset()
        played.append(PlayedDay(day, market, market.run_to_end()))

    return played


# --------------------------------------------------------------------------------------
# The rules
# --------------------------------------------------------------------------------------
class _Rules:
    """How often each rule was checked, and where it failed."""

    def __init__(self) -> None:
        names = [name for group in GROUPS.values() for name in group]
        self.checked = {name: 0 for name in names}
        self.failures: dict[str, list[str]] = {name: [] for name in names}

    def rule(self, name: str, ok: bool, where: str, text: str = "") -> None:
        self.checked[name] += 1

        if not ok:
            self.failures[name].append(f"{where}: {text}" if text else where)

    def table(self) -> pd.DataFrame:
        rows = [
            {
                "group": group,
                "check": name,
                "checked": self.checked[name],
                "result": "FAIL" if self.failures[name] else "PASS",
                "first failures": "; ".join(self.failures[name][:3]),
            }
            for group, names in GROUPS.items()
            for name in names
        ]
        return pd.DataFrame(rows).set_index(["group", "check"])


def _traded_by(trades: list[Trade], pid: str, as_buyer: bool) -> float:
    """The kWh participant ``pid`` bought (``as_buyer``) or sold in ``trades``."""
    if as_buyer:
        return sum(t.quantity for t in trades if t.buyer_id == pid)

    return sum(t.quantity for t in trades if t.seller_id == pid)


def _check_trades(rules, r, at, upstream, dso) -> None:
    """The step's trades; the DSO's against the tariffs the step was played at (flat,
    by the hour or by the date: ``StepInputs``)."""
    fit, utility = r.inputs.feed_in_tariff, r.inputs.utility_price
    orders = {o.agent_id: o for o in r.orders}

    for t in r.trades:
        where = f"{at} {t.seller_id}->{t.buyer_id}"
        rules.rule("no self-trade", t.buyer_id != t.seller_id, where)
        with_dso = DSO_ID in (t.buyer_id, t.seller_id)
        rules.rule(
            "DSO only in stage 3", with_dso == (t.stage == 3), where, f"stage {t.stage}"
        )

        if with_dso:
            # The DSO buys at the feed-in tariff and sells at the utility price
            if t.buyer_id == DSO_ID:
                tariff, pid = fit, t.seller_id
            else:
                tariff, pid = utility, t.buyer_id

            rules.rule(
                "DSO trades at the step's tariffs",
                abs(t.price - tariff) < TOL,
                where,
                f"{t.price} not {tariff}",
            )
            to_transformer = abs(t.distance - upstream[pid]) < TOL
            rules.rule(
                "DSO trade runs to the transformer, no zone bonus",
                to_transformer and t.fee_parts.zone == 0,
                where,
            )
        else:
            ask = orders[t.seller_id].price
            bid = orders[t.buyer_id].price
            rules.rule(
                "peer price between ask and bid",
                ask - TOL <= t.price <= bid + TOL,
                where,
            )

        loss = t.distance * t.quantity * dso.loss_factor
        rules.rule(
            "loss = d q kappa (eq. 18)", abs(t.transmission_loss - loss) < TOL, where
        )
        rules.rule(
            "fee = sum of its parts", abs(t.fees - t.fee_parts.total) < TOL, where
        )
        due = t.fees if dso.fees_charged else 0.0
        rules.rule("fee paid once", abs(t.buyer_fee + t.seller_fee - due) < TOL, where)

    for t in (*r.trades, *r.untraded):
        rules.rule(
            "no negative fee", t.fees >= -TOL, f"{at} {t.seller_id}->{t.buyer_id}"
        )

    still_open = [o for o in r.stages[-1].remaining if o.quantity > TOL]
    rules.rule("every order cleared", not still_open, at)

    for pid, o in orders.items():
        traded = _traded_by(r.trades, pid, o.is_buy)
        rules.rule(
            "traded = order quantity",
            abs(traded - o.quantity) < TOL,
            f"{at} {pid}",
            f"{traded:.4f} of {o.quantity:.4f}",
        )


def _check_participants(rules, r, at, setups, energy) -> None:
    """``energy``: each battery's stored kWh, recomputed step by step (updated here)."""
    ordered = {o.agent_id for o in r.orders}

    for pid, out in r.participants.items():
        where = f"{at} {pid}"
        bought = _traded_by(r.trades, pid, as_buyer=True)
        sold = _traded_by(r.trades, pid, as_buyer=False)
        rules.rule(
            "no trade without an order",
            pid in ordered or (bought == 0 and sold == 0),
            where,
        )
        rules.rule(
            "bought and sold = the trades",
            abs(out.bought_kwh - bought) < TOL and abs(out.sold_kwh - sold) < TOL,
            where,
        )
        rules.rule(
            "never charge and discharge at once",
            out.charge_kwh == 0 or out.discharge_kwh == 0,
            where,
        )
        b = setups[pid].battery

        if b:
            energy[pid] += (
                out.charge_kwh * b.charge_efficiency
                - out.discharge_kwh / b.discharge_efficiency
            )
            rules.rule(
                "battery recomputed from charge and discharge",
                abs(out.soc_kwh - energy[pid]) < TOL,
                where,
                f"{out.soc_kwh:.4f} vs {energy[pid]:.4f}",
            )
            low, high = b.min_soc * b.capacity_kwh, b.max_soc * b.capacity_kwh
            rules.rule(
                "battery inside its window",
                low - TOL <= out.soc_kwh <= high + TOL,
                where,
            )

        rules.rule(
            "nothing left untraded",
            abs(out.external_kwh) < TOL,
            where,
            f"external {out.external_kwh:+.4f}",
        )


def _check_money(rules, r, at) -> None:
    paid = r.dso.profit + sum(out.profit for out in r.participants.values())
    rules.rule(
        "money adds up (participants + DSO = 0)", abs(paid) < 1e-9, at, f"{paid:.2e}"
    )
    rules.rule(
        "DSO balance = sold - bought (eq. 7)",
        abs(r.dso.balance_kwh - (r.dso.sold_kwh - r.dso.bought_kwh)) < TOL,
        at,
    )
    rules.rule(
        "DSO balance = -B_grid", abs(r.dso.balance_kwh + r.grid_balance_kwh) < TOL, at
    )


def _check_reputation(rules, r, at, decay, reputation) -> None:
    """``reputation``: each participant's reputation before the step (updated here)."""
    for pid, u in r.reputation.items():
        where = f"{at} {pid}"
        rules.rule("reputation in 0-1", -TOL <= u.reputation <= 1 + TOL, where)
        expected = decay * reputation[pid] + (1 - decay) * u.score
        rules.rule(
            "reputation = decay blend of the step's score",
            abs(u.reputation - expected) < 1e-9,
            where,
        )
        reputation[pid] = u.reputation


def check_days(scenario: Scenario, played: Sequence[PlayedDay]) -> pd.DataFrame:
    """Every step of every played day against the rules: one row per rule (its group
    and name), how often it was checked, PASS or FAIL, and its first three failures.

    Args:
        scenario: The scenario the days were played with.
        played: The days, each played on its own (``play_days``).
    """
    dso, h = scenario.dso, scenario.grid.step_hours
    decay = scenario.market.reputation_decay**h
    setups = {p.id: p for p in scenario.participants}

    # Each participant's distance up to the transformer, from the network itself
    grid = SimBenchGrid(scenario.grid, {})
    grid.reset()
    upstream = {
        p.id: grid.path_upstream(p.bus).distance_km for p in scenario.participants
    }
    rules = _Rules()

    for day, _, records in played:
        # Every day starts afresh: batteries at their initial charge, reputation 0.5
        energy = {
            pid: s.battery.initial_soc * s.battery.capacity_kwh
            for pid, s in setups.items()
            if s.battery
        }
        reputation = {pid: 0.5 for pid in setups}

        for r in records:
            at = f"{day} step {r.step}"
            _check_trades(rules, r, at, upstream, dso)
            _check_participants(rules, r, at, setups, energy)
            _check_money(rules, r, at)
            rules.rule("power flow converges", r.grid.converged, at)
            _check_reputation(rules, r, at, decay, reputation)

    return rules.table()
