"""Results → Compare: which configuration is better, and by how much? (RP-7p)

The section opened first. The ticked runs are grouped into arms (an arm: one version,
its runs differing only in the seed) and compared on their evaluation days by the
core (``core/evaluation/comparison.py``): a row per arm with the mean over its seeds
and a 95 % interval, each seed's value on demand, the difference from any arm chosen
as the reference (seed by seed, or against a policy it played such as
``net_position``), the references (``ceiling``, ``net_position``, ``non_p2p``) only
when asked for. Under it one indicator per seed, who gains per participant and what
the arms differ in.

Runs that cannot be compared (other evaluation days, mixed budgets, a run without
its evaluation, ...) are not compared: the section says which and why.
"""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
from nicegui import ui

from core.evaluation.comparison import Comparison, ComparisonError, bootstrap
from core.market.indicators import INDICATORS
from studio.components.cards import section
from studio.components.charts import Chart
from studio.components.memory import remember
from studio.components.tables import data_table
from studio.pages.results.common import ArmTab, ParticipantChart, by_number
from studio.theme import MUTED, SERIES

# The headline columns, in this order (their labels and units from INDICATORS)
HEADLINES = (
    "vti_after_fees",
    "vti",
    "team_money",
    "fees",
    "participants_better",
    "hours_over_limit",
    "highest_trafo_loading",
    "highest_voltage",
    "p2p_kwh",
    "grid_losses_kwh",
)
REFERENCES = ("ceiling", "net_position", "non_p2p")  # from the top of the scale down
NOTHING = ""
LABELS = {i.name: i for i in INDICATORS}


def heading(name: str) -> str:
    """An indicator's column heading: its label and unit."""
    found = LABELS.get(name)

    if found is None:
        return name.replace("_", " ")

    return f"{found.label} ({found.unit})" if found.unit else found.label


DIGITS = {"EUR": 0, "kWh": 0, "%": 0, "h": 1, "participants": 1, "pu": 3}


def number(value: float, name: str = "") -> str:
    """A value rounded by its indicator's unit (``DIGITS``): money and energy in
    whole units, hours and participants to one decimal, an index to three."""
    if value is None or not np.isfinite(value):
        return ""

    found = LABELS.get(name)
    digits = DIGITS.get(found.unit if found else "", 3)

    return f"{value:,.{digits}f}"


def interval(row: pd.Series, name: str = "", sign: bool = False) -> str:
    """A mean with its interval when it has one; ``sign`` adds a + and how many seeds
    share the mean's sign."""
    mean = number(row["mean"], name)

    if sign and row["mean"] > 0:
        mean = "+" + mean

    text = mean

    if pd.notna(row.get("low")):
        text += f" [{number(row['low'], name)}, {number(row['high'], name)}]"

    if sign:
        values = np.asarray(row["values"], dtype=float)
        same = int((np.sign(values) == np.sign(row["mean"])).sum())
        text += f" · {same}/{len(values)}"

    return text


# --------------------------------------------------------------------------------------
# The table
# --------------------------------------------------------------------------------------
class CompareView:
    """The controls, the arms' table, the per-seed chart.

    Args:
        tab: The tab.
        data: What ``CompareTab.read`` read.
    """

    def __init__(self, tab: "CompareTab", data: dict[str, Any]) -> None:
        self.tab = tab
        self.data = data

        # Controls: difference from | seeds | references
        with ui.row().classes("w-full items-center gap-3"):
            self.reference = ui.select(
                {NOTHING: "Nothing"}, value=NOTHING, label="Difference from"
            ).classes("w-96")
            self.seeds = ui.switch("Each seed")
            self.references = ui.switch("References")

        remember(self.seeds, "results_compare_seeds")
        remember(self.references, "results_compare_references")

        for field in (self.reference, self.seeds, self.references):
            field.on_value_change(lambda _: self.draw())

        self.box = ui.column().classes("w-full gap-2")
        self.chart: Optional[SeedChart] = None  # set by the tab, under the table
        self.draw()

    def seed_chart(self) -> None:
        """The per-seed chart and its indicator, where the page is building; it
        follows the table's arms and its References switch."""
        with ui.row().classes("w-full items-center gap-3"):
            choice = ui.select(
                {n: heading(n) for n in HEADLINES},
                value=HEADLINES[0],
                label="Indicator",
            ).classes("w-80")

        remember(choice, "results_compare_indicator")
        self.chart = SeedChart(indicator=choice.value).show()
        choice.on_value_change(lambda e: self.chart.set(indicator=e.value))
        self.draw()

    def set(self, **changes: Any) -> None:
        """What was read again by the live view."""
        self.data = self.data | changes
        self.draw()

    @property
    def comparison(self) -> Optional[Comparison]:
        runs = self.data["runs"]

        if self.data["error"] or runs.empty:
            return None

        return Comparison(self.data["arm_list"], runs)

    def draw(self) -> None:
        self.box.clear()
        found = self.comparison
        names = self.data["arms"]
        options = {NOTHING: "Nothing"}

        for name in names:
            options[f"{name}|trained"] = name

            for policy in ("net_position",):
                options[f"{name}|{policy}"] = f"{name} · {policy}"

        reference = self.reference.value if self.reference.value in options else NOTHING
        self.reference.set_options(options, value=reference)

        if self.chart is not None:
            self.chart.set(
                runs=found.runs if found else None,
                arms=names,
                references=self.references.value,
            )

        with self.box:
            if self.data["error"]:
                with ui.row().classes("items-center gap-2 text-negative"):
                    ui.icon("block")
                    ui.label("Not compared: " + self.data["error"])
                return

            if found is None:
                ui.label("No evaluated runs among those ticked.").classes(
                    "mls-card-caption"
                )
                return

            try:
                rows = self._rows(found, reference)
            except ComparisonError as error:
                ui.label("No difference: " + str(error)).classes("text-negative")
                rows = self._rows(found, NOTHING)

            worlds = found.worlds()
            columns = [("arm", "Arm"), ("seeds", "Seeds"), ("budget", "Budget")]

            if len(set(worlds.values())) > 1:
                columns.append(("world", "World"))
                ui.label(
                    f"These arms are played in {len(set(worlds.values()))} worlds: "
                    "they differ in the scenario (What the arms differ in, class "
                    "world). The VTI compares across worlds, each run against its own "
                    "references; money, hours and peaks compare only within a world, "
                    "and a difference is taken only within one."
                ).classes("text-warning")

            columns += [(n, heading(n)) for n in HEADLINES if n in found.runs]
            data_table(rows, columns, row_key="_row", pagination=0)
            days = int(found.runs.days.iloc[0])
            ui.label(
                f"Every run on the same {days} evaluation days. A cell: the mean over "
                "the seeds and its 95 % bootstrap interval; with a difference, each "
                "arm minus the reference seed by seed, and how many seeds have the "
                "sign of the mean."
            ).classes("mls-card-caption")

    def _rows(self, found: Comparison, reference: str) -> list[dict[str, Any]]:
        """The table's rows: the arms (with their seeds), then the references."""
        shown = [n for n in HEADLINES if n in found.runs]
        table = found.table(shown).set_index(["arm", "policy", "indicator"])
        paired = None

        if reference:
            arm, policy = reference.split("|")
            paired = found.paired(arm, shown, policy=policy)
            paired = paired.set_index(["arm", "indicator"])

        budgets = found.runs.groupby("arm").budget.first()
        seeds = found.runs[found.runs.policy == "trained"]
        worlds = found.worlds()
        rows = []

        for name in self.data["arms"]:
            row = {"arm": name, "budget": f"{budgets[name]:,}", "world": worlds[name]}
            mine = paired is not None and name in paired.index.get_level_values("arm")

            for indicator in shown:
                if mine and not paired.loc[(name, indicator), "same_world"]:
                    row[indicator] = "other world"
                elif mine:
                    row[indicator] = interval(
                        paired.loc[(name, indicator)], indicator, sign=True
                    )
                else:
                    row[indicator] = interval(
                        table.loc[(name, "trained", indicator)], indicator
                    )

            if paired is not None and not mine:
                row["arm"] = f"{name} (reference)"

            row["seeds"] = len(seeds[seeds.arm == name])
            rows.append(row)

            if self.seeds.value:
                for _, seed in seeds[seeds.arm == name].sort_values("seed").iterrows():
                    each = {"arm": f"   seed {seed.seed}", "seeds": "", "budget": ""}
                    each |= {n: number(seed[n], n) for n in shown}
                    rows.append(each)

        if self.references.value:
            rows += self._references(found, shown)

        return [{"_row": i} | row for i, row in enumerate(rows)]

    def _references(self, found: Comparison, shown: list[str]) -> list[dict]:
        """A row per reference policy, once when every arm has it alike (the same
        days, prices and participants), else once per arm."""
        runs = found.runs[found.runs.policy.isin(REFERENCES)]
        means = runs.groupby(["policy", "arm"])[shown].mean()
        rows = []

        for policy in REFERENCES:
            if policy not in means.index.get_level_values("policy"):
                continue

            part = means.xs(policy, level="policy")
            alike = bool(
                np.allclose(
                    part.to_numpy(float), part.iloc[[0]].to_numpy(float), equal_nan=True
                )
            )
            arms = [None] if alike else list(part.index)

            for arm in arms:
                values = part.iloc[0] if arm is None else part.loc[arm]
                name = policy if arm is None else f"{arm} · {policy}"
                rows.append(
                    {"arm": name, "seeds": "", "budget": ""}
                    | {n: number(values[n], n) for n in shown}
                )

        return rows


# --------------------------------------------------------------------------------------
# The charts
# --------------------------------------------------------------------------------------
class SeedChart(Chart):
    """One indicator per arm: each seed a light point, the mean with its interval a
    dark one; with ``references``, the references as horizontal lines. Options:
    ``runs`` (``Comparison.runs``), ``arms`` (in order), ``indicator``,
    ``references``."""

    height = 360
    layout = {"hovermode": "closest", "showlegend": False}

    def draw(self) -> None:
        o = self.o
        runs = o.get("runs")

        if runs is None or runs.empty or o.indicator not in runs:
            return

        self.titles(y=heading(o.indicator))
        trained = runs[runs.policy == "trained"]

        for i, arm in enumerate(o.arms):
            values = trained[trained.arm == arm].sort_values("seed")
            points = values[o.indicator].to_numpy(float)

            if not len(points) or np.isnan(points).all():
                continue

            low, high = _interval(points)
            self.fig.add_scatter(
                x=i + np.linspace(-0.15, 0.15, len(points)) - 0.1,
                y=points,
                mode="markers",
                marker=dict(color=MUTED, size=8, opacity=0.6),
                text=[f"seed {s}" for s in values.seed],
                hovertemplate="%{text}: %{y:.3f}<extra></extra>",
            )
            self.fig.add_scatter(
                x=[i + 0.18],
                y=[points.mean()],
                mode="markers",
                marker=dict(color=SERIES[0], size=11, symbol="diamond"),
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=[high - points.mean()],
                    arrayminus=[points.mean() - low],
                ),
                hovertemplate=f"{arm}: mean %{{y:.3f}}<extra></extra>",
            )

        self.fig.update_xaxes(
            tickvals=list(range(len(o.arms))), ticktext=list(o.arms), showgrid=False
        )

        if o.get("references"):
            refs = runs[runs.policy.isin(REFERENCES)].groupby("policy")[o.indicator]

            for policy, level in refs.mean().items():
                if np.isfinite(level):
                    self.fig.add_hline(
                        y=level,
                        line_dash="dot",
                        line_color=MUTED,
                        annotation_text=policy,
                        annotation_font_color=MUTED,
                    )


def _interval(points: np.ndarray) -> tuple[float, float]:
    """The bootstrap interval of the mean, the comparison's (the mean itself below
    two seeds)."""
    if len(points) < 2:
        return float(points.mean()), float(points.mean())

    return bootstrap(points)


def gains_by_arm(gains: pd.DataFrame, members: dict[str, list[str]]) -> pd.DataFrame:
    """Each participant's gain over its own non-P2P money (per test day, after fees),
    the mean over an arm's seeds: a row per participant, a column per arm."""
    if gains.empty:
        return pd.DataFrame()

    arm_of = {key: arm for arm, keys in members.items() for key in keys}
    gains = gains.assign(arm=gains.key.map(arm_of)).dropna(subset=["arm"])
    table = gains.pivot_table(index="agent", columns="arm", values="gain")
    order = sorted(table.index, key=by_number)

    return table.reindex(index=order, columns=[a for a in members if a in table])


# --------------------------------------------------------------------------------------
# The tab
# --------------------------------------------------------------------------------------
class CompareTab(ArmTab):
    """The arms side by side, each seed of one indicator, who gains, what differs."""

    label, icon = "Compare", "compare_arrows"
    question = (
        "Which configuration is better, and by how much? The ticked runs as arms, each "
        "over its seeds, on the same evaluation days."
    )

    def read(self, keys: list[str]) -> dict[str, Any]:
        s = self.service
        data: dict[str, Any] = {
            "error": None,
            "arms": [],
            "arm_list": [],
            "members": {},
        }

        try:
            found = s.comparison(keys)
            data["runs"] = found.runs
            data["arms"] = [arm.name for arm in found.arms]
            data["arm_list"] = found.arms
            data["members"] = {
                arm.name: [r.key for r in arm.runs] for arm in found.arms
            }
        except ComparisonError as error:
            data["runs"] = pd.DataFrame()
            data["error"] = str(error)

        data["gains"] = gains_by_arm(s.participant_gains(keys), data["members"])
        data["differs"] = s.arm_differences(keys)

        return data

    def empty(self, data: dict[str, Any]) -> bool:
        return data["runs"].empty and not data["error"]

    def fill(self, data: dict[str, Any]) -> None:
        with section(
            "The arms",
            "A row per arm: the headline indicators over the evaluation days",
            "table_chart",
        ):
            view = CompareView(self, data)

        self.watch(view, runs="runs", arms="arms", error="error")

        with section(
            "Each seed",
            "One indicator: every seed of every arm (light) and the arm's mean with its "
            "interval (dark); with References on, the references as dotted lines.",
            "scatter_plot",
        ):
            view.seed_chart()

        with section(
            "Who gains",
            "Each participant's gain over trading alone with the retailer, in EUR per "
            "evaluation day after fees, the mean over the arm's seeds (blue: better "
            "off, red: worse).",
            "groups",
        ):
            gains = data["gains"]

            if gains.empty:
                ui.label("No participant gains in these runs.").classes(
                    "mls-card-caption"
                )
            else:
                ParticipantChart(
                    rows=list(gains.index),
                    columns=list(gains.columns),
                    cells=gains.to_numpy(float),
                    title="EUR / day",
                ).show()

        with section(
            "What the arms differ in",
            "The settings not the same in every arm, as the runs saved them, each "
            "with its class: learner and agent compare fully, world only in the VTI "
            "(How runs are compared, in the docs)",
            "rule",
        ):
            differs = data["differs"]

            if differs.shape[1] <= 1:
                ui.label("Nothing but the seed.").classes("mls-card-caption")
            else:
                columns = [(c, c.replace("_", " ")) for c in differs.columns]
                rows = [
                    {"_row": i} | row
                    for i, row in enumerate(differs.to_dict("records"))
                ]
                data_table(rows, columns, row_key="_row", pagination=0)
