"""Results → Days: where does an arm win or lose? (RP-7p)

The one place for values per evaluation day: one indicator as a grid of the arms
(rows) by the days (columns, the evaluation periods apart), each cell the mean over
the arm's seeds (``Comparison.per_day``), as values or as the difference from one arm.
A click on a cell opens that day in Inspect, on the arm's median seed by team money
(``Comparison.median_run``). Under it the VTI after fees per evaluation period.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from nicegui import ui

from core.market.indicators import INDICATORS
from core.runner.comparison import Comparison, ComparisonError
from studio.components.cards import section
from studio.components.memory import remember
from studio.components.tables import data_table
from studio.pages.results.common import ArmTab, ParticipantChart, period_starts
from studio.theme import MUTED

LABELS = {i.name: i for i in INDICATORS}
# What a day can show, in the order offered: the day's own indices first, then the
# day's sums and peaks
DAY_INDICATORS = (
    "vti_day_after_fees",
    "vti_day",
    "team_money",
    "energy_money",
    "fees",
    "gain_net_position",
    "participants_better",
    "hours_over_limit",
    "hours_voltage_limit",
    "hours_loading_limit",
    "highest_trafo_loading",
    "highest_voltage",
    "p2p_kwh",
    "self_sufficiency_index",
    "peak_to_average",
)
# Indicators whose sign says better or worse: a colour scale centred on 0
SIGNED = {
    "vti_day_after_fees",
    "vti_day",
    "team_money",
    "energy_money",
    "gain_net_position",
}
VALUES = ""  # the "Show" choice for the values themselves


def titled(name: str) -> str:
    found = LABELS.get(name)

    if found is None:
        return name.replace("_", " ")

    return f"{found.label} ({found.unit})" if found.unit else found.label


class DayGrid(ParticipantChart):
    """The arms by the evaluation days, a line between two evaluation periods and the
    days named by weekday and date. Options as ``ParticipantChart``."""

    def draw(self) -> None:
        super().draw()
        days = list(self.o.columns)

        if not days:
            return

        self.height = max(220, 34 * len(self.o.rows) + 140)
        starts = period_starts(days)
        names = [pd.Timestamp(d).strftime("%a %d %b") for d in days]
        self.fig.update_xaxes(tickvals=days, ticktext=names, tickangle=-60)

        for i in range(1, len(days)):
            if starts[days[i]] != starts[days[i - 1]]:
                self.fig.add_vline(x=i - 0.5, line_color=MUTED, line_width=2)


class DaysTab(ArmTab):
    """One indicator per arm and evaluation day; the VTI per evaluation period."""

    label, icon = "Days", "calendar_month"
    question = (
        "Where does an arm win or lose? One indicator on every evaluation day, the "
        "mean over each arm's seeds. Click a cell to inspect that day."
    )

    def read(self, keys: list[str]) -> dict[str, Any]:
        try:
            found = self.service.comparison(keys)
        except ComparisonError as error:
            return {
                "error": str(error),
                "arms": [],
                "arm_list": [],
                "runs": pd.DataFrame(),
                "days": pd.DataFrame(),
            }

        return {
            "error": None,
            "arms": [arm.name for arm in found.arms],
            "arm_list": found.arms,
            "runs": found.runs,
            "days": found.days,
        }

    def empty(self, data: dict[str, Any]) -> bool:
        return data["days"].empty and not data["error"]

    def fill(self, data: dict[str, Any]) -> None:
        if data["error"]:
            with ui.row().classes("items-center gap-2 text-negative"):
                ui.icon("block")
                ui.label("Not compared: " + data["error"])
            return

        if data["days"].empty:
            ui.label("No evaluated runs among those ticked.").classes(
                "mls-card-caption"
            )
            return

        found = Comparison(data["arm_list"], data["runs"], data["days"])
        present = set(data["days"].indicator)
        worlds = found.worlds()

        if len(set(worlds.values())) > 1:
            ui.label(
                "These arms are played in different worlds (Compare, What the arms "
                "differ in): the day's VTI compares across them, money, hours and "
                "peaks only within one, and a difference only from an arm of the "
                "same world."
            ).classes("text-warning")

        with section(
            "Each day",
            "A row per arm, a column per evaluation day (a line between two periods); "
            "a cell is the mean over the arm's seeds. Click one to inspect that day.",
            "calendar_view_month",
        ):
            # Controls: indicator | show
            with ui.row().classes("w-full items-center gap-3"):
                indicator = ui.select(
                    {n: titled(n) for n in DAY_INDICATORS if n in present},
                    value=next(n for n in DAY_INDICATORS if n in present),
                    label="Indicator",
                ).classes("w-80")
                show = ui.select(
                    {VALUES: "Values"}
                    | {a: f"Difference from {a}" for a in data["arms"]},
                    value=VALUES,
                    label="Show",
                ).classes("w-96")

            remember(indicator, "results_Days_indicator")
            remember(
                show, "results_Days_show", lambda v: v == VALUES or v in data["arms"]
            )
            box = ui.column().classes("w-full")

            def draw() -> None:
                table = found.per_day(indicator.value)
                centred = indicator.value in SIGNED

                if show.value and show.value in table.index:
                    same = [a for a in table.index if worlds[a] == worlds[show.value]]
                    table = (table - table.loc[show.value]).loc[same]
                    centred = True

                box.clear()

                with box:
                    if table.empty:
                        ui.label("Nothing to show.").classes("mls-card-caption")
                        return

                    chart = DayGrid(
                        rows=list(table.index),
                        columns=list(table.columns),
                        cells=table.to_numpy(float),
                        title=titled(indicator.value),
                        centred=centred,
                    ).show()
                    chart.plot.on("plotly_click", lambda e: self._inspect(found, e))

            for field in (indicator, show):
                field.on_value_change(draw)

            draw()

        with section(
            "Per evaluation period",
            "The VTI after fees over each evaluation period's days, the mean over the "
            "arm's seeds (each period's money summed before the ratio is taken)",
            "date_range",
        ):
            self._periods(found)

    def _inspect(self, found: Comparison, event: Any) -> None:
        """Open the clicked day in Inspect, on the arm's median seed."""
        points = (event.args or {}).get("points") or []

        if not points:
            return

        arm, day = points[0].get("y"), points[0].get("x")

        if arm not in {a.name for a in found.arms}:
            return

        self.selection.run = found.median_run(arm)
        self.selection.day = str(day)
        self.selection.open("Inspect")

    @staticmethod
    def _periods(found: Comparison) -> None:
        trained = found.runs[found.runs.policy == "trained"]
        columns = [c for c in trained if c.startswith("vti_after_fees_")]

        if not columns:
            ui.label("The evaluation names no periods.").classes("mls-card-caption")
            return

        means = trained.groupby("arm", sort=False)[columns].mean()
        means = means.reindex([a.name for a in found.arms])
        rows = []

        for i, (arm, row) in enumerate(means.iterrows()):
            cells = {c: "" if np.isnan(v) else f"{v:.3f}" for c, v in row.items()}
            rows.append({"_row": i, "arm": arm} | cells)

        names = [(c, c.removeprefix("vti_after_fees_")) for c in columns]
        data_table(rows, [("arm", "Arm"), *names], row_key="_row", pagination=0)
