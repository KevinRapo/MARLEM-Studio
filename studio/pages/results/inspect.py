"""Results → Inspect: what exactly happened? One run, a day at a time (RP-7p).

Opened from a cell of Days (that arm's median seed on that day) or by picking a run.
Step by step: the market (energy traded, prices, the peer share, the grid balance, the
trades) and the grid (loading, voltages, the upstream exchange, losses, the limits
broken), a second run drawn over it if asked, and one participant with its orders and
partners. Then each participant per day, the peer trades and who traded with whom,
and the network replayed step by step.
"""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd
from nicegui import run, ui

from studio.adapters.results_service import ResultsService
from studio.components.cards import section
from studio.components.charts import TradedChart, VoltageChart
from studio.components.memory import remember
from studio.components.run_table import labels_of
from studio.pages.results.common import ParticipantChart, Selection, Tab, has
from studio.pages.results.widgets.replay import Replay
from studio.pages.results.widgets.steps import StepView
from studio.pages.results.widgets.trades import TradeMatrix, trade_card


# --------------------------------------------------------------------------------------
# Step by step: the charts
# --------------------------------------------------------------------------------------
def traded(rows: pd.DataFrame, other: Optional[pd.DataFrame], key: str) -> TradedChart:
    """The day's energy traded per step, stacked (the stage-1 part of the peer
    trades apart), the peer price on the right; the compared run's peer energy
    dotted."""
    zero = pd.Series(0.0, index=rows.index)
    dso = rows.get("bought_from_dso_kwh", zero) + rows.get("sold_to_dso_kwh", zero)
    return TradedChart(
        x=rows.step,
        p2p=rows.p2p_kwh.fillna(0.0),
        dso=dso.fillna(0.0),
        price=rows.get("peer_price", zero),
        stage1=rows.preference_kwh.fillna(0.0) if has(rows, "preference_kwh") else None,
        compared=None if other is None else (other.step, other.p2p_kwh.fillna(0.0)),
        x_title="step",
    )


MARKET_CHARTS = [
    traded,
    ("prices, per kWh", ["peer_price", "feed_in_tariff", "utility_price"]),
    ("peer share of the energy traded", ["peer_share"], "bars"),
    ("grid balance, kWh", ["grid_balance_kwh"], "bars"),
    ("peer trades", ["peer_trades"], "bars"),
]
GRID_CHARTS = [
    (
        "line loading, %",
        [
            "max_line_loading_percent",
            "mean_line_loading_percent",
            "max_trafo_loading_percent",
        ],
    ),
    ("upstream exchange, kWh", ["grid_import_kwh", "grid_export_kwh"]),
    ("losses, kWh", ["grid_losses_kwh", "trade_losses_kwh"]),
    ("limits broken", ["voltage_violations", "loading_violations"]),
]
PERSON_CHARTS = [
    ("kWh", ["demand_kwh", "generation_kwh", "order_kwh", "bought_kwh", "sold_kwh"]),
    ("battery and reward", ["soc", "reward"]),
]
# The amounts per participant and day (``heldout_agents.csv``), in the order offered;
# those whose sign says better or worse are drawn on a scale centred on 0.
PARTICIPANT_METRICS = [
    "return",
    "bill",
    "profit",
    "bought_kwh",
    "sold_kwh",
    "preference_kwh",
    "deferred_demand_kwh",
    "deferred_supply_kwh",
]
SIGNED = {"return", "bill", "profit"}
# A participant's orders and partner choice in a day (``heldout_agent_steps``).
TRACE_COLUMNS = [
    ("step", "Step"),
    ("side", "Side"),
    ("order_kwh", "Order kWh"),
    ("order_price", "Price"),
    ("partner", "Partner"),
    ("partner_mutual", "Mutual"),
    ("preference_kwh", "Stage 1 kWh"),
    ("bought_kwh", "Bought kWh"),
    ("sold_kwh", "Sold kWh"),
    ("reward", "Reward"),
]


def _orders(person: pd.DataFrame) -> None:
    """A participant's orders and partners in a day, as a table."""
    shown = [(f, label) for f, label in TRACE_COLUMNS if f in person]
    rows = person[[f for f, _ in shown]]
    ui.label(
        "Orders and partners: the partner named (a participant or none; older runs "
        "also DSO), whether it named this participant back on the other side (1/0), "
        "and the energy traded in stage 1"
    ).classes("mls-card-caption")
    ui.table(
        columns=[
            {"name": f, "label": label, "field": f, "align": "left"}
            for f, label in shown
        ],
        rows=rows.round(4).astype(object).where(rows.notna(), "").to_dict("records"),
        row_key="step",
    ).props("dense flat").classes("w-full")


# --------------------------------------------------------------------------------------
# Each participant per day
# --------------------------------------------------------------------------------------
def shown_participants(table: pd.DataFrame, column: str, text: str = "") -> list[str]:
    """The participants the heatmap shows: those whose name contains ``text`` (all
    without), the largest mean absolute ``column`` first."""
    sizes = table.groupby("agent")[column].apply(lambda v: v.abs().mean())

    if text:
        sizes = sizes[[text.lower() in str(a).lower() for a in sizes.index]]

    return list(sizes.sort_values(ascending=False).index)


def participants(
    service: ResultsService, labels: dict[str, str], selection: Selection
) -> None:
    """One run's trained policy, each participant on each evaluation day: a run, an
    amount and a name filter above the heatmap."""
    first = selection.run if selection.run in labels else next(iter(labels))

    # Filter row: run | amount | participant name filter
    with ui.row().classes("w-full items-center gap-3"):
        key = ui.select(labels, value=first, label="Run").classes("w-96")
        amount = ui.select(
            {m: m.replace("_", " ") for m in PARTICIPANT_METRICS},
            value="return",
            label="Amount",
        ).classes("w-56")
        text = ui.input(placeholder="Only participants containing").props(
            "dense clearable"
        )

    remember(amount, "results_Inspect_amount")
    remember(text, "results_Inspect_participants")
    box = ui.column().classes("w-full gap-1")  # the heatmap, redrawn by draw()

    async def draw() -> None:
        table = await run.io_bound(service.participant_days, key.value, amount.value)
        box.clear()

        with box:
            if table.empty or "trained" not in table:
                ui.label(
                    "Not recorded: a run from before the per-participant tables."
                ).classes("mls-card-caption")
                return

            agents = shown_participants(table, "trained", text.value or "")
            grid = table[table.agent.isin(agents)].pivot(
                index="agent", columns="day", values="trained"
            )
            ParticipantChart(
                rows=agents,
                columns=list(grid.columns),
                cells=grid.reindex(agents).to_numpy(),
                title=amount.value.replace("_", " "),
                centred=amount.value in SIGNED,
            ).show()

    for field in (key, amount, text):
        field.on_value_change(draw)

    ui.timer(0.01, draw, once=True)


# --------------------------------------------------------------------------------------
# The tab
# --------------------------------------------------------------------------------------
class InspectTab(Tab):
    """One run step by step, its participants per day, its trades, its network."""

    label, icon = "Inspect", "search"

    def read(self, keys: list[str]) -> dict[str, Any]:
        return {"trades": self.service.trade_table(keys)}

    def build(self, keys: list[str], data: dict[str, Any]) -> None:
        labels = labels_of(keys)
        ui.label(
            "What exactly happened? One run, a day at a time; opened from a cell of "
            "Days on that arm's median seed, or pick the run here."
        ).classes("text-body2")

        def voltages(rows, other, key: str) -> VoltageChart:
            """The day's lowest and highest bus voltage, the run's limits dashed."""
            return VoltageChart(
                x=rows.step,
                highest=rows.max_voltage_pu,
                lowest=rows.min_voltage_pu,
                limits=self.service.voltage_limits(key),
                compared=(
                    None
                    if other is None
                    else (other.step, other.max_voltage_pu, other.min_voltage_pu)
                ),
                x_title="step",
            )

        charts = [*MARKET_CHARTS, GRID_CHARTS[0], voltages, *GRID_CHARTS[1:]]

        with section(
            "Step by step",
            "One run, a day at a time (or each step's mean over the days): the market, "
            "then the grid, then one participant",
            "timeline",
        ):
            StepView(
                self.service,
                labels,
                self.selection,
                charts,
                PERSON_CHARTS,
                _orders,
            )

        with section(
            "Each participant per day",
            "One run's trained policy: an amount per participant and evaluation day, "
            "the largest on top; the filter narrows it by name",
            "groups",
        ):
            participants(self.service, labels, self.selection)

        trade_card(self, data, labels)

        with section(
            "Who trades with whom",
            "Peer trades of one run and policy over the evaluation days: a row per "
            "buyer, a column per seller.",
            "grid_on",
        ):
            TradeMatrix(
                self.service,
                labels,
                self.selection,
                data["trades"].day if has(data["trades"], "day") else (),
            )

        with section(
            "Network replay",
            "The network a step at a time: lines by loading, buses by voltage, the "
            "participants ringed. A participant that traded is marked: orange sold, "
            "blue bought, larger for more energy, filled when mostly with peers and "
            "hollow when with the DSO. Click one to draw its peer trades.",
            "play_circle",
        ):
            Replay(self.service, labels, self.selection)
