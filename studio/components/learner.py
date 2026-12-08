"""The learner's metrics of a few runs, over environment steps: what PPO's losses,
the critic's fit, the entropy, the KL and the gradient norm did while a run trained
(``core/evaluation/results.learner_metrics``, grouped as ``LEARNER_GROUPS``).

Results → Learning (its Diagnostics) and the RL probes page draw them.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import numpy as np
import pandas as pd

from studio.components.charts import SeriesChart
from studio.theme import SERIES

# A dash per metric, when a chart shows more than one
DASHES = ["solid", "dot", "dash", "dashdot", "longdash", "longdashdot"]


# --------------------------------------------------------------------------------------
# Which runs, and what a line stands for
# --------------------------------------------------------------------------------------
def rows_of(rows: pd.DataFrame, keys: Optional[Sequence[str]]) -> pd.DataFrame:
    """The rows of the runs ``keys`` (all with None)."""
    if keys is None or rows.empty or "key" not in rows:
        return rows

    return rows[rows.key.isin(keys)]


def line_units(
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


# --------------------------------------------------------------------------------------
# The chart and its tables
# --------------------------------------------------------------------------------------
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
        metrics = rows_of(o.metrics, o.get("runs"))
        rows = metrics[(metrics.part == "") & metrics.metric.isin(o.names)]
        units = line_units(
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
    group (``agent.part``), the agent named in the part. CTCE's group of agents that
    each have one ``Box`` (probes 1-5) names a part by its agent alone: that part is
    ``action``, as the agent's own module names it in CTDE and DTDE."""
    if "." in part:
        agent, name = part.split(".", 1)
        return agent, name

    if module == "group":  # core.rl.ctce.GROUP (core/rl is not imported here)
        return part, "action"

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
