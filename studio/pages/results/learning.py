"""Results → Learning: can the numbers be trusted? Did each arm learn, and was its
budget enough? (RP-7p)

A filter bar on top picks the runs by their dimensions (algorithm, paradigm, variant,
seed; ``comparison.md``) and what a line stands for: an arm, its seeds pooled (the
mean with a band of their min to max), or each run. Every section follows it.

Then, per arm: the validation curves (the trained policy on the validation days at
every evaluation point, ``comparison.validation_curves``), the mean over the seeds and
each seed. On the training days: the training return next to the periodic evaluation
(on seeds training did not use), in return or money, with the baselines of step 0; the
action parts of an arm (its seeds' mean) or a run over training, over the agents and
agent by agent; what training cost (``comparison.costs``). Collapsed under them, the
diagnostics: from ``metrics.csv`` (``core/evaluation/results.
learner_metrics``), for any environment, per module the policy and value losses, the
critic's explained variance, the entropy, the KL of each update and the gradient norm
against the run's clip; and the Timing panel (``timing.py``), where the time goes.
Every chart follows the live view.
"""

from __future__ import annotations

from typing import Any, Callable, Optional, Sequence

import numpy as np
import pandas as pd
from nicegui import run, ui

from core.evaluation.results import RunResult
from studio.components.cards import placeholder, section, working
from studio.components.charts import SeriesChart
from studio.components.memory import remember
from studio.components.run_table import cell, labels_of
from studio.components.tables import data_table
from studio.pages.results.common import ArmTab, ParticipantChart, by_number
from studio.pages.results.widgets.timing import build_timing
from studio.theme import MUTED, SERIES

# --------------------------------------------------------------------------------------
# Which runs the tab shows: a filter by the dimensions of a run
# --------------------------------------------------------------------------------------
# A run's dimensions (docs: How runs are compared), one filter each
DIMENSIONS = {
    "algorithm": "Algorithm",
    "paradigm": "Paradigm",
    "variant": "Variant",
    "seed": "Seed",
}
# What a line stands for
LINES = {"arm": "Arm (seeds pooled)", "key": "Run"}


def dimensions(results: Sequence[RunResult]) -> dict[str, dict[str, Any]]:
    """Each run's dimensions, key -> {dimension: value}; no variant is ``base``."""
    return {
        r.key: {d: r.settings.get(d) for d in DIMENSIONS}
        | {"variant": r.settings.get("variant") or "base"}
        for r in results
    }


def shown_keys(
    found: dict[str, dict[str, Any]], picked: dict[str, Sequence[Any]]
) -> list[str]:
    """The runs whose every dimension is among the values picked (none picked: any)."""
    return [
        key
        for key, values in found.items()
        if all(not chosen or values[d] in chosen for d, chosen in picked.items())
    ]


def _shown(rows: pd.DataFrame, keys: Optional[Sequence[str]]) -> pd.DataFrame:
    """The rows of the runs ``keys`` (all with None)."""
    if keys is None or rows.empty or "key" not in rows:
        return rows

    return rows[rows.key.isin(keys)]


# --------------------------------------------------------------------------------------
# Figures: the curve
# --------------------------------------------------------------------------------------
# What the curve can show: column of ``learning_curves`` -> the y axis.
CURVES = {
    "team_return_mean": "return (team)",
    "per_participant": "return (per participant)",
    "team_money": "money (team, EUR per day)",
}


# What the arms' validation curves can show
ARM_CURVES = {
    "vti_after_fees": "VTI after fees",
    "vti": "VTI on energy money",
    "team_money": "team money (EUR, validation days)",
}


class ArmCurveChart(SeriesChart):
    """Each arm's validation curve: the mean over its seeds (thick) and each seed
    (thin). Options: ``curves`` (``comparison.validation_curves``), ``arms`` (in
    order: an arm's colour), ``value`` (an ``ARM_CURVES`` column), ``seeds`` (draw
    each seed), ``runs`` (the runs shown)."""

    height = 380
    x_title = "environment steps"

    def draw(self) -> None:
        o = self.o
        curves = o.curves

        if curves is None or curves.empty or o.value not in curves:
            return

        curves = _shown(curves, o.get("runs"))
        self.titles(y=f"validation {ARM_CURVES[o.value]}")

        for i, arm in enumerate(o.arms):
            color = SERIES[i % len(SERIES)]
            rows = curves[curves.arm == arm]

            if rows.empty:
                continue

            if o.get("seeds"):
                for seed, part in rows.groupby("seed"):
                    part = part.sort_values("env_steps")
                    self.line(
                        part.env_steps,
                        part[o.value],
                        f"{arm} s{seed}",
                        color,
                        width=0.8,
                        opacity=0.4,
                        legend=False,
                    )

            mean = rows.groupby("env_steps")[o.value].mean()
            self.line(mean.index, mean.values, arm, color, width=2.4)


def _units(
    keys: Sequence[str],
    labels: dict[str, str],
    by: str,
    arm_of: dict[str, str],
    arms: Sequence[str],
) -> dict[str, tuple[list, str]]:
    """What a line stands for, name -> (its run keys, its colour): each run, or each
    arm (its seeds pooled, in the arm's colour, as on the validation curves)."""
    keys = list(dict.fromkeys(keys))

    if by != "arm":
        return {labels[k]: ([k], SERIES[i % len(SERIES)]) for i, k in enumerate(keys)}

    units = {}

    for i, arm in enumerate(arms):
        mine = [k for k in keys if arm_of.get(k) == arm]

        if mine:
            seeds = f"{len(mine)} seed{'s' if len(mine) > 1 else ''}"
            units[f"{arm} ({seeds})"] = (mine, SERIES[i % len(SERIES)])

    return units


def _spread(rows: pd.DataFrame, value: str) -> pd.DataFrame:
    """A column's mean, min and max over the rows of each environment step."""
    return rows.groupby("env_steps")[value].agg(["mean", "min", "max"])


class CurveChart(SeriesChart):
    """Each run's (or arm's) trained policy over environment steps, and its
    baselines at step 0, dashed in its colour (one grey level when every line has the
    same); with ``train``, in return, its training return too, dotted. An arm pools
    its seeds: their mean with a band of their min to max.

    Options: ``curves``, ``training`` (``learning_curves`` / ``training_curves``),
    ``labels`` (run key -> name), ``value`` (a column of ``CURVES``), ``evaluation``
    (the periodic evaluation, solid; default on), ``train``,
    ``by`` (a key of ``LINES``), ``arm_of`` (run key -> arm) and ``arms`` (in order),
    ``runs`` (the runs shown).
    """

    height = 380
    x_title = "environment steps"

    def draw(self) -> None:
        o = self.o
        curves = _shown(o.curves, o.get("runs"))

        if curves.empty or o.value not in curves:
            return

        self.titles(y=CURVES[o.value])
        units = _units(
            curves.key,
            o.labels,
            o.get("by", "key"),
            o.get("arm_of") or {},
            o.get("arms") or [],
        )
        training = o.training if o.value in o.training else None

        for unit, (keys, color) in units.items():
            if o.get("evaluation", True):
                rows = curves[curves.key.isin(keys) & (curves.policy == "trained")]
                self._curve(rows, unit, color, markers=True)

            if o.train and training is not None and not training.empty:
                own = training[training.key.isin(keys)]
                self._curve(own, f"{unit} (training)", color, dash="dot")

        start = curves[(curves.env_steps == 0) & (curves.policy != "trained")]

        for policy, rows in start.groupby("policy"):
            if rows[o.value].round(9).nunique() == 1:  # the same for every line
                self.level(rows[o.value].iloc[0], f"{policy} (step 0)", color=MUTED)
                continue

            for unit, (keys, color) in units.items():
                own = rows[rows.key.isin(keys)][o.value]
                end = curves[curves.key.isin(keys)].env_steps.max()
                self.line(
                    [0, end],
                    [own.mean()] * 2,
                    f"{unit}: {policy}",
                    color,
                    dash="dash",
                    width=1,
                )

    def _curve(self, rows: pd.DataFrame, name: str, color: str, **look) -> None:
        """One line: the mean over the keys of ``rows``, with a band when it pools."""
        found = _spread(rows, self.o.value)
        pooled = rows.key.nunique() > 1
        band = (found["min"], found["max"]) if pooled else None
        self.line(found.index, found["mean"], name, color, band=band, **look)


# --------------------------------------------------------------------------------------
# Figures: the learner
# --------------------------------------------------------------------------------------
DASHES = ["solid", "dot", "dash", "dashdot", "longdash", "longdashdot"]
# What the heatmap of an action part can show (a part has some of them).
GRID_STATISTICS = ("mean", "log_std", "entropy", "top")


class LearnerChart(SeriesChart):
    """Module metrics over environment steps: a colour per run, or per arm (its
    seeds' mean, in the arm's colour); one line per module, or their mean (an arm's
    with a band of its seeds' min to max); a dash per metric. With ``clip``, each
    run's (arm's) gradient clip as a level in its colour.

    Options: ``metrics`` (``learner_metrics``), ``names`` (the metrics),
    ``labels``, ``mean`` (the mean over modules), ``clip`` (run key -> clip),
    ``runs`` (the runs shown), ``by`` (a key of ``LINES``), ``arm_of`` and ``arms``.
    """

    x_title = "environment steps"
    layout = {"showlegend": True}  # also with one line: which run it is

    def draw(self) -> None:
        o = self.o
        metrics = _shown(o.metrics, o.get("runs"))
        rows = metrics[(metrics.part == "") & metrics.metric.isin(o.names)]
        units = _units(
            metrics.key,
            o.labels,
            o.get("by", "key"),
            o.get("arm_of") or {},
            o.get("arms") or [],
        )

        for unit, (keys, color) in units.items():
            own = rows[rows.key.isin(keys)]

            for dash, name in zip(DASHES, o.names):
                frame = own[own.metric == name]
                suffix = "" if len(o.names) == 1 else f" {name}"

                if o.mean:  # each run's mean over modules, then over the runs
                    runs = frame.groupby(
                        ["key", "env_steps"], observed=True
                    ).value.mean()
                    found = runs.groupby("env_steps").agg(["mean", "min", "max"])
                    band = (found["min"], found["max"]) if len(keys) > 1 else None
                    self.line(
                        found.index,
                        found["mean"],
                        f"{unit} · mean{suffix}",
                        color,
                        dash=dash,
                        width=1.5,
                        band=band,
                    )
                    continue

                for module, f in frame.groupby("module", observed=True):
                    line = f.groupby("env_steps").value.mean()
                    name_ = f"{unit} · {module}{suffix}"
                    self.line(line.index, line, name_, color, dash=dash, width=1.5)

            clips = [(o.get("clip") or {}).get(k) for k in keys]

            if clips and clips[0] is not None:
                self.level(clips[0], color=color)


def _agent_part(module: str, part: str) -> tuple[str, str]:
    """An action part's agent and name: the module and the part, or, for CTCE's
    group (``agent.part``), the agent named in the part."""
    if "." in part:
        agent, name = part.split(".", 1)
        return agent, name

    return module, part


def _with_names(rows: pd.DataFrame) -> pd.DataFrame:
    """Action-part rows with their ``agent`` and ``base``, the part's name
    (``_agent_part``): worked out once per distinct (module, part), not per row."""
    pairs = pd.MultiIndex.from_arrays([rows.module, rows.part])
    distinct = pairs.unique()
    named = [_agent_part(str(m), str(p)) for m, p in distinct]
    at = distinct.get_indexer(pairs)

    return rows.assign(
        agent=np.array([a for a, _ in named], dtype=object)[at],
        base=np.array([b for _, b in named], dtype=object)[at],
    )


def learner_tables(metrics: pd.DataFrame, groups: Sequence[tuple]) -> dict[str, Any]:
    """The learner table (``learner_metrics``, millions of rows) split once per read,
    so that a filter change touches only what each chart shows:

    - ``parts``: the action-part rows, with their agent and part's name;
    - ``learner:<title>``: a group's module metrics, for each of ``groups``
      (``LEARNER_GROUPS``) that has metrics here;
    - ``learner_groups``: those groups, ``(title, metrics present, note)``;
    - ``modules``: how many modules (agents, or CTCE's group) there are.
    """
    found: dict[str, Any] = {"parts": metrics, "learner_groups": [], "modules": 0}

    if metrics.empty:
        return found

    found["parts"] = _with_names(metrics[metrics.part != ""])
    found["modules"] = metrics[metrics.module != ""].module.nunique()
    own = metrics[metrics.part == ""]
    by_metric = {name: rows for name, rows in own.groupby("metric", observed=True)}

    for title, names, note in groups:
        present = [n for n in names if n in by_metric]

        if present:
            found["learner_groups"].append((title, present, note))
            found[f"learner:{title}"] = pd.concat([by_metric[n] for n in present])

    return found


def _part_rows(parts: pd.DataFrame, keys: Sequence[str]) -> pd.DataFrame:
    """The action-part rows (``learner_tables``' ``parts``) of the runs ``keys``:
    one run, or an arm's seeds."""
    return parts[parts.key.isin(keys)]


def _part_grid(rows: pd.DataFrame, part: str, metric: str) -> pd.DataFrame:
    """One statistic of one part (from ``_part_rows``): environment steps × agents,
    the mean over the runs (an arm's seeds: an agent is the same participant in
    every seed)."""
    return _grid(rows[(rows.base == part) & (rows.metric == metric)])


def _grid(found: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Rows of one part's statistic as environment steps × agents (``_part_grid``)."""
    if found is None:
        return pd.DataFrame()

    return found.pivot_table(index="env_steps", columns="agent", values="value")


def part_statistics(parts: pd.DataFrame, keys: Sequence[str]) -> dict[str, list[str]]:
    """The action parts of the runs ``keys``, each with the ``GRID_STATISTICS`` it
    has."""
    rows = _part_rows(parts, keys)

    return {
        part: [s for s in GRID_STATISTICS if s in set(found.metric)]
        for part, found in rows.groupby("base")
    }


class PartsChart(SeriesChart):
    """Every action part of one run (or an arm, its seeds' mean) over environment
    steps, in panels stacked on one time axis: each statistic's mean over the
    agents, with a band of their min to max, a colour per statistic:

    - a continuous part: its mean (the bounds ±1 dashed), then its log σ (solid; σ
      itself in the hover) and the share of means outside [-1, 1] (dotted, right
      axis);
    - a categorical part: its entropy (solid) and its most likely category's
      probability (dashed).

    Options: ``parts`` (``learner_tables``), ``runs`` (the run, or the arm's runs),
    ``title``.
    """

    TITLES = {
        "mean": "{} · mean",
        "spread": "{} · log σ, share outside [-1, 1]",
        "categorical": "{} · entropy, top probability",
    }
    # A panel's statistics: (name, dash, on the right axis).
    LINES = {
        "mean": [("mean", "solid", False)],
        "spread": [("log_std", "solid", False), ("outside", "dot", True)],
        "categorical": [("entropy", "solid", False), ("top", "dash", False)],
    }
    COLORS = dict(zip(("mean", "log_std", "outside", "entropy", "top"), SERIES))

    def draw(self) -> None:
        rows = _part_rows(self.o.parts, self.o.runs)

        if rows.empty:
            return

        panels = []  # (part, kind)

        for part, found in rows.groupby("base"):
            if "mean" in set(found.metric):
                panels += [(part, "mean"), (part, "spread")]
            else:
                panels.append((part, "categorical"))

        self.panels(
            [self.TITLES[kind].format(part) for part, kind in panels],
            right=[kind == "spread" for _, kind in panels],
        )
        self.height = 230 * len(panels) + 80
        self.after(title=dict(text=self.o.title, font_size=13), showlegend=True)
        shown = set()  # statistics already in the legend
        # Each part's statistic's rows, split once rather than filtered per panel
        split = dict(tuple(rows.groupby(["base", "metric"], observed=True)))

        for row, (part, kind) in enumerate(panels, start=1):
            for metric, dash, right in self.LINES[kind]:
                grid = _grid(split.get((part, metric)))

                if grid.empty:
                    continue

                mean, trace = grid.mean(axis=1), {}

                if metric == "log_std":
                    trace = dict(
                        customdata=np.exp(mean.to_numpy()),
                        hovertemplate="log σ %{y:.2f} (σ %{customdata:.4f})"
                        "<extra>%{fullData.name}</extra>",
                    )

                self.line(
                    grid.index,
                    mean,
                    metric,
                    self.COLORS[metric],
                    dash,
                    band=(grid.min(axis=1), grid.max(axis=1)),
                    group=metric,
                    legend=metric not in shown,
                    right=right,
                    row=row,
                    **trace,
                )
                shown.add(metric)

            if kind == "mean":
                self.level(-1.0, row=row)
                self.level(1.0, row=row)
            elif kind == "spread":
                self.level(0.0, dash="dot", row=row)
                self.fig.update_yaxes(
                    range=[0, 1], showgrid=False, row=row, col=1, secondary_y=True
                )

        self.fig.update_xaxes(title="environment steps", row=len(panels), col=1)


class PartGrid(ParticipantChart):
    """One statistic of one action part, agent by agent over training. Options:
    ``parts`` (``learner_tables``), ``runs`` (the run, or the arm's runs: their
    mean), ``part``, ``metric``."""

    x_title = "environment steps"

    def draw(self) -> None:
        o = self.o
        grid = _part_grid(_part_rows(o.parts, o.runs), o.part, o.metric).T
        grid = grid.reindex(sorted(grid.index, key=by_number))
        o.update(
            rows=list(grid.index),
            columns=list(grid.columns),
            cells=grid.to_numpy(),
            title=o.metric,
            centred=o.metric == "mean",
        )
        super().draw()


# --------------------------------------------------------------------------------------
# The tab
# --------------------------------------------------------------------------------------
PANELS = ("Learner", "Timing")


class LearningTab(ArmTab):
    """The filter bar, then the arms over training (validation curves, return, action
    parts, cost), then the diagnostics, collapsed, in two panels: Learner (the
    learner's metrics) and Timing (where the time goes, ``timing.py``). Timing is read
    and built when it is first opened; from then on the live refresh reads it too
    (``timing_open``).

    The filter keeps the runs shown in ``shown`` and the line choice in ``lines``;
    every section adds what it redraws on a change to ``followers``."""

    label, icon = "Learning", "psychology"
    question = (
        "Can the numbers be trusted: did each arm learn, and was its budget enough? "
        "Pick the runs by their dimensions; a line is an arm (its seeds pooled) or a "
        "run."
    )
    timing_open = False  # Timing has been opened: its data is read with the rest

    def read(self, keys: list[str]) -> dict[str, Any]:
        results = self.service.results(keys)
        arms = self.service.arms(keys)
        curves, alike = self.service.arm_curves(keys)
        metrics = self.service.learner_metrics(keys)
        data = learner_tables(metrics, self.service.learner_groups) | {
            "has_metrics": not metrics.empty,
            "clip": {r.key: r.settings.get("grad_clip") for r in results},
            "curves": self.service.learning_curves(keys),
            "training": self.service.training_curves(keys),
            "arms": [arm.name for arm in arms],
            "arm_of": {ref.key: arm.name for arm in arms for ref in arm.runs},
            "dimensions": dimensions(results),
            "arm_curves": curves,
            "validated_alike": alike,
            "arm_costs": self.service.arm_costs(keys),
        }

        return data | (self.read_timing(keys) if self.timing_open else {})

    def read_timing(self, keys: list[str]) -> dict[str, Any]:
        """What the Timing panel shows."""
        return {
            "timing": self.service.iteration_timing(keys),
            "stages": self.service.run_timings(keys),
        }

    def empty(self, data: dict[str, Any]) -> bool:
        return not data["has_metrics"] and data["arm_curves"].empty

    def fill(self, data: dict[str, Any]) -> None:
        """The filter bar, then two collapsible parts, each remembered open or shut:
        Overview (the arms' sections, open) and Diagnostics (shut)."""
        self.followers: list[Callable[[], None]] = []
        self._filter_bar(data)

        # Two parts, each collapsible, so a long page is quick to move through
        overview = ui.expansion("Overview", icon="show_chart", value=True)
        overview.classes("w-full mls-card")
        remember(overview, "results_Learning_overview_open")

        with overview:
            self._validation(data)
            self._return(data)
            self._parts(data)
            self._cost(data)

        diagnostics = self.diagnostics = ui.expansion(
            "Diagnostics", icon="troubleshoot"
        )
        diagnostics.classes("w-full mls-card")
        remember(diagnostics, "results_Learning_diagnostics_open")

        with diagnostics:
            ui.label(
                "On the training days: the learner's losses, entropy and KL, per arm "
                "or run by run, and where the time goes."
            ).classes("mls-card-caption")
            self._diagnostics(self.keys, data)

    # --- The filter --------------------------------------------------------------------
    def _filter_bar(self, data: dict[str, Any]) -> None:
        """A multiple choice per dimension with more than one value, and what a line
        stands for; sets ``shown`` and ``lines`` before the sections are built."""
        found = self._found = data["dimensions"]
        self.picked: dict[str, ui.select] = {}

        with ui.row().classes("w-full items-center gap-3"):
            for name, label in DIMENSIONS.items():
                values = sorted({v[name] for v in found.values()}, key=str)

                if len(values) < 2:
                    continue

                box = ui.select(values, multiple=True, value=[], label=label)
                box.props("use-chips clearable").classes("min-w-40")
                remember(
                    box,
                    f"results_Learning_{name}",
                    lambda v, values=values: all(x in values for x in v or []),
                )
                box.on_value_change(lambda: working(self._refilter))
                self.picked[name] = box

            self.lines = ui.select(LINES, value="arm", label="Line per").classes("w-56")
            remember(self.lines, "results_Learning_lines")
            self.lines.on_value_change(lambda: working(self._refilter))

        ui.label("Nothing picked in a dimension: every value of it.").classes(
            "mls-card-caption"
        )
        self.shown = self._picked_keys(found)

    def _picked_keys(self, found: dict[str, dict[str, Any]]) -> list[str]:
        picked = {name: box.value or [] for name, box in self.picked.items()}

        return shown_keys(found, picked)

    def _refilter(self) -> None:
        """The filter changed: every section shows the runs picked."""
        self.shown = self._picked_keys(self._found)

        for follow in self.followers:
            follow()

    # --- The arms' sections ------------------------------------------------------------
    def _validation(self, data: dict[str, Any]) -> None:
        with section(
            "Validation curves",
            "Each arm's trained policy on the validation days at every evaluation "
            "point: the mean over its seeds, thick; with Each seed, every seed thin. "
            "A curve still rising at the end says the budget was short.",
            "show_chart",
        ):
            if data["arm_curves"].empty:
                ui.label(
                    "No validation tables in these runs (they evaluated on training "
                    "days only): see the return."
                ).classes("mls-card-caption")
                return

            if not data["validated_alike"]:
                ui.label(
                    "These arms were validated on different days: each curve is "
                    "right for its arm, but the curves do not compare."
                ).classes("text-warning")

            controls = ui.row().classes("w-full items-center gap-3")
            chart = ArmCurveChart(
                curves=data["arm_curves"],
                arms=data["arms"],
                value="vti_after_fees",
                runs=self.shown,
            )
            chart.memory = "results_Learning_arm_curves"
            chart.show()
            self.watch(chart, curves="arm_curves")
            self.followers.append(lambda: chart.set(runs=self.shown))

            with controls:
                chart.select("value", ARM_CURVES, "Show").classes("w-72")
                chart.switch("seeds", "Each seed")
                chart.hover_select().classes("w-40")

    def _return(self, data: dict[str, Any]) -> None:
        with section(
            "Return",
            "On the training days: the periodic evaluation, on seeds training did not "
            "use, next to the sampled episodes' return (with exploration, dotted), "
            "which is lower while the policy still explores. The baselines at step 0, "
            "dashed. An arm is the mean over its seeds, with a band of their min to "
            "max.",
            "show_chart",
        ):
            chart = CurveChart(
                curves=data["curves"],
                training=data["training"],
                labels=labels_of(self.keys),
                value="team_return_mean",
                evaluation=True,
                train=True,
                by=self.lines.value,
                arm_of=data["arm_of"],
                arms=data["arms"],
                runs=self.shown,
            )
            chart.memory = "results_Learning_return"
            controls = ui.row().classes("items-center gap-4")
            chart.show()
            self.watch(chart, curves="curves", training="training")
            self.followers.append(
                lambda: chart.set(runs=self.shown, by=self.lines.value)
            )

            with controls:
                chart.select("value", CURVES, "Show").classes("w-64")
                chart.hover_select().classes("w-40")
                chart.switch("evaluation", "Evaluation return")
                chart.switch("train", "Training return")

    def _parts(self, data: dict[str, Any]) -> None:
        """An arm's (its seeds' mean) or a run's action parts, and one statistic agent
        by agent under them."""
        parts, labels = data["parts"], labels_of(self.keys)
        with_parts = set(parts.key) if not parts.empty else set()

        def offered() -> dict[str, str]:
            """The arms, then the runs, among those shown that have part statistics."""
            mine = [k for k in self.keys if k in with_parts and k in self.shown]
            choices = {}

            for arm in data["arms"]:
                seeds = [k for k in mine if data["arm_of"].get(k) == arm]

                if seeds:
                    s = "s" if len(seeds) > 1 else ""
                    choices[f"arm:{arm}"] = f"{arm} (mean of {len(seeds)} seed{s})"

            return choices | {k: labels[k] for k in mine}

        def keys_of(choice: Optional[str]) -> list[str]:
            if not choice or not choice.startswith("arm:"):
                return [choice] if choice else []

            arm = choice[len("arm:") :]

            return [
                k
                for k in self.keys
                if k in with_parts and k in self.shown and data["arm_of"].get(k) == arm
            ]

        with section(
            "Action parts",
            "Every action part, read in the same fixed states every report: the mean "
            "over the agents, with a band of their min to max, of a continuous part's "
            "mean (network units: ±1 are its bounds), its log σ and the share of means "
            "outside the bounds; of a categorical part's entropy and its most likely "
            "category's probability. Under it, one statistic agent by agent. An arm is "
            "the mean over its seeds: an agent is the same participant in every seed.",
            "tune",
        ):
            choices = offered()

            if not with_parts:
                ui.label("No per-part statistics in these runs.").classes(
                    "mls-card-caption"
                )
                return

            picker = ui.select(
                choices, value=next(iter(choices), None), label="Arm or run"
            ).classes("w-full")
            remember(picker, "results_Learning_parts_pick")
            keys = keys_of(picker.value)
            chart = PartsChart(
                parts=parts, runs=keys, title=choices.get(picker.value, "")
            ).show()
            self.watch(chart, parts="parts")
            found = part_statistics(parts, keys)

            # Selector row: part | statistic
            with ui.row().classes("items-center gap-3"):
                part = ui.select(
                    list(found), value=next(iter(found), None), label="Part"
                ).classes("w-40")
                remember(part, "results_Learning_grid_part")
                names = found.get(part.value, [])
                statistic = ui.select(
                    names, value=next(iter(names), None), label="Statistic"
                ).classes("w-40")
                remember(statistic, "results_Learning_grid_statistic")

            grid = PartGrid(
                parts=parts, runs=keys, part=part.value, metric=statistic.value
            ).show()
            self.watch(grid, parts="parts")

        def follow() -> None:
            choices = offered()

            if picker.options != choices or picker.value not in choices:
                kept = picker.value if picker.value in choices else None
                picker.set_options(choices, value=kept or next(iter(choices), None))

            keys = keys_of(picker.value)
            offered = part_statistics(grid.o.parts, keys)
            kept = part.value if part.value in offered else next(iter(offered), None)
            part.set_options(list(offered), value=kept)
            names = offered.get(kept, [])
            named = statistic.value if statistic.value in names else None
            statistic.set_options(names, value=named or next(iter(names), None))
            chart.set(runs=keys, title=choices.get(picker.value, ""))
            grid.set(runs=keys, part=part.value, metric=statistic.value)

        for field in (picker, part, statistic):
            field.on_value_change(follow)

        self.followers.append(follow)

    def _cost(self, data: dict[str, Any]) -> None:
        with section(
            "Cost",
            "What a run of each arm took to train, from its record: the mean wall "
            "time and the environment steps per second over all its runs. Runs on "
            "different machines are not like for like.",
            "timer",
        ):
            box = ui.column().classes("w-full")

        def build() -> None:
            shown = {data["arm_of"].get(k) for k in self.shown}
            costs = data["arm_costs"]
            rows = [
                {
                    "_row": i,
                    "arm": row["arm"],
                    "runs": row["runs"],
                    "hours": cell(row.get("hours")),
                    "steps": (
                        f"{row['env_steps']:,.0f}"
                        if pd.notna(row.get("env_steps"))
                        else ""
                    ),
                    "rate": cell(row.get("steps_per_s")),
                }
                for i, row in enumerate(costs.to_dict("records"))
                if row["arm"] in shown
            ]
            box.clear()

            with box:
                data_table(
                    rows,
                    [
                        ("arm", "Arm"),
                        ("runs", "Runs"),
                        ("hours", "Hours per run"),
                        ("steps", "Environment steps"),
                        ("rate", "Steps per second"),
                    ],
                    row_key="_row",
                    pagination=0,
                )

        build()
        self.followers.append(build)

    # --- The diagnostics ---------------------------------------------------------------
    def _diagnostics(self, keys: list[str], data: dict[str, Any]) -> None:
        if not data["has_metrics"]:
            placeholder("The ticked runs have no metrics yet.", "hourglass_empty")
            return

        with ui.tabs().props("align=left no-caps dense").classes("w-full") as bar:
            ui.tab("Learner", icon="show_chart")
            ui.tab("Timing", icon="timer")

        remember(bar, "results_Learning_panel", PANELS)

        with ui.tab_panels(bar, value=bar.value).classes("w-full"):
            with ui.tab_panel("Learner").classes("p-0 gap-4"):
                self._learner(keys, data)

            with ui.tab_panel("Timing").classes("p-0 gap-4"):
                timing = ui.column().classes("w-full gap-4")

        async def open_timing() -> None:
            """Read and build Timing, once per build, when it is first shown."""
            if bar.value != "Timing" or timing.default_slot.children:
                return

            self.timing_open = True

            if "timing" not in data:
                data.update(await run.io_bound(self.read_timing, keys))

            with timing:
                build_timing(self, data, labels_of(keys))

        bar.on_value_change(open_timing)
        ui.timer(0.01, open_timing, once=True)  # remembered on Timing: at once

    def _learner(self, keys: list[str], data: dict[str, Any]) -> None:
        """The first panel: the learner's metrics, a card per group. A filter change
        while Diagnostics is shut redraws them when it is opened, not before."""
        labels = labels_of(keys)
        mean = ui.switch("Mean over modules", value=data["modules"] > 3)
        remember(mean, "results_Learning_mean")
        ui.label(
            "A colour per arm (its seeds' mean; with the mean over modules, a band of "
            "its seeds' min to max) or per run, as Line per says; one line per module "
            "(agent, or the group in CTCE) or their mean."
        ).classes("mls-card-caption")
        charts = []  # the module charts, which the switch and the filter change

        # Two columns of cards, one per group of learner metrics
        with ui.grid(columns=2).classes("w-full gap-4"):
            for title, present, note in data["learner_groups"]:
                gradient = "gradients_default_optimizer_global_norm" in present

                with section(title, note):
                    chart = LearnerChart(
                        metrics=data[f"learner:{title}"],
                        names=present,
                        labels=labels,
                        mean=mean.value,
                        clip=data["clip"] if gradient else None,
                        runs=self.shown,
                        by=self.lines.value,
                        arm_of=data["arm_of"],
                        arms=data["arms"],
                    ).show()
                    charts.append(self.watch(chart, metrics=f"learner:{title}"))

        mean.on_value_change(lambda e: [c.set(mean=e.value) for c in charts])
        stale = {"charts": False}  # the filter changed while Diagnostics was shut

        def redraw() -> None:
            stale["charts"] = False

            for chart in charts:
                chart.set(runs=self.shown, by=self.lines.value)

        def follow() -> None:
            if self.diagnostics.value:
                redraw()
            else:
                stale["charts"] = True

        def opened(e: Any) -> None:
            if e.value and stale["charts"]:
                redraw()

        self.diagnostics.on_value_change(opened)
        self.followers.append(follow)
