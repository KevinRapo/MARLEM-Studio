"""Results → Days: where does an arm win or lose? (RP-7p)

The one place for values per evaluation day: one indicator as a grid of the arms
(rows) by the days (columns, a gap between two evaluation periods, each named above
its days), each cell the mean over
the arm's seeds (``Comparison.per_day``), as values or as the difference from one arm.
A click on a cell opens that day in Inspect, on the arm's median seed by team money
(``Comparison.median_run``). Under it the VTI after fees per evaluation period.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from nicegui import ui

from core.evaluation.comparison import Comparison, ComparisonError
from core.market.indicators import INDICATORS
from studio.components.cards import section
from studio.components.memory import remember
from studio.components.tables import data_table
from studio.pages.results.common import (
    ArmTab,
    ParticipantChart,
    period_labels,
    period_starts,
)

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


GAP = "gap "  # an empty column between two periods: ``gap 1``, ``gap 2``, ...


def with_gaps(days: list[str], values: np.ndarray) -> tuple[list[str], np.ndarray]:
    """The days with an empty column (``GAP``, all NaN) between two evaluation
    periods, and the values with it."""
    starts = period_starts(days)
    columns, cells = [], []

    for i, day in enumerate(days):
        if i and starts[day] != starts[days[i - 1]]:
            columns.append(f"{GAP}{len(columns)}")
            cells.append(np.full(values.shape[0], np.nan))

        columns.append(day)
        cells.append(values[:, i])

    return columns, np.column_stack(cells) if cells else values


class DayGrid(ParticipantChart):
    """The arms by the evaluation days: a gap between two evaluation periods, each
    period named above its days, the days by weekday and date. Options: ``rows``,
    ``days``, ``numbers`` (rows × days), ``periods`` (day -> name; else a period is
    named by its dates), ``title``, ``centred``."""

    def draw(self) -> None:
        o = self.o
        days = list(o.days)

        if not days:
            return

        columns, cells = with_gaps(days, np.asarray(o.numbers, dtype=float))
        o.update(columns=columns, cells=cells)
        super().draw()
        self.height = max(240, 34 * len(o.rows) + 170)
        names = [
            "" if c.startswith(GAP) else pd.Timestamp(c).strftime("%a %d %b")
            for c in columns
        ]
        self.fig.update_xaxes(tickvals=columns, ticktext=names, tickangle=-60)
        self.fig.update_xaxes(showgrid=False)
        starts = period_starts(days)
        dates = period_labels(days)

        for first in dict.fromkeys(starts[d] for d in days):
            mine = [d for d in days if starts[d] == first]
            name = (o.get("periods") or {}).get(mine[0]) or dates[first]
            self.fig.add_annotation(
                x=mine[len(mine) // 2],
                y=1,
                yref="paper",
                yanchor="bottom",
                text=f"<b>{name}</b>",
                showarrow=False,
                font_size=12,
            )

        self.after(margin_t=40)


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
                "periods": {},
            }

        return {
            "error": None,
            "arms": [arm.name for arm in found.arms],
            "arm_list": found.arms,
            "runs": found.runs,
            "days": found.days,
            "periods": dict(found.periods),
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

        found = Comparison(
            data["arm_list"], data["runs"], data["days"], data["periods"]
        )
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
            "A row per arm, a column per evaluation day (a gap between two periods, "
            "each named above its days); a cell is the mean over the arm's seeds. "
            "Click one to inspect that day.",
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
                        days=[str(d) for d in table.columns],
                        numbers=table.to_numpy(float),
                        periods=data["periods"],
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

        arm, day = points[0].get("y"), str(points[0].get("x"))

        if arm not in {a.name for a in found.arms} or day.startswith(GAP):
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
