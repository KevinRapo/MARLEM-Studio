"""RL probes: for a probe run, what the probe is and what it scored.

The runs are picked in the same table as on the Results page
(``studio/components/run_table.py``), with two more columns for a probe run: its
probe and its result. For the ticked probe runs, a summary (probe × paradigm, each
run's result: PASS or FAIL with its worst error over its tolerance, or 8b's share
of coordinating pairs), then one probe run at a time: what the probe tests, its
setup, the exact answer, what a correct learner shows, the market feature it
stands for (``core/evaluation/probe_runs.py``), and its checks (``checks.csv``:
expected against what the trained networks give). A run is scored by
``probe_check.score_to_file``. Under it, how the ticked runs of that probe learned:
the learner's metrics over training (losses, the critic's fit, entropy, KL, gradient
norm; ``studio/components/learner.py``) and each action part's entropy (a
categorical part's entropy, a continuous part's log σ), a line per run, so a FAIL
can be read next to the paradigms or seeds that pass. The rest of a run's learning
(its evaluation curves, the parts' means, timing) is on Results → Learning.
"""

from __future__ import annotations

from typing import Any

from nicegui import ui

from core.evaluation.probe_runs import ProbeRunInfo
from studio.adapters.results_service import ResultsService
from studio.adapters.validation_service import ValidationService
from studio.components.cards import fill, key_values, placeholder, section
from studio.components.charts import SeriesChart
from studio.components.learner import LearnerChart, learner_tables
from studio.components.memory import remember
from studio.components.run_table import RUN_COLUMNS, RunTable, labels_of
from studio.components.tables import data_table
from studio.layout import shell
from studio.state import services
from studio.theme import SERIES

# The run table's columns: what the run was, its probe and result, its state and start.
COLUMNS = (
    RUN_COLUMNS[:7] + [("probe", "Probe"), ("result", "Result")] + RUN_COLUMNS[7:9]
)
LEARNER_RUNS = 12  # most runs of one probe drawn on the learner's charts


# --------------------------------------------------------------------------------------
# The probes: a summary of the ticked probe runs, one run's probe and checks
# --------------------------------------------------------------------------------------
def _result_text(info: ProbeRunInfo) -> str:
    """``PASS 0.42``, ``FAIL 2.66``, ``share 0.50`` (8b), or why there is no result
    (``incomplete``, ``no checkpoint here`` ...)."""
    if info.result is None:
        return info.status

    if info.result == "MEASURED":
        return f"share {info.worst:.2f}"

    return f"{info.result} {info.worst:.2f}"


def _probe_order(probe: str) -> tuple[int, str]:
    return int(probe.rstrip("ab")), probe


def _summary(found: dict[str, ProbeRunInfo]) -> None:
    """Probe × paradigm: every ticked run's result, by seed (and budget scale)."""
    cells: dict[tuple[str, str], list[tuple[float, int, str]]] = {}
    names = {}

    for info in found.values():
        tag = f"s{info.seed}" + ("" if info.scale == 1 else f" ×{info.scale:g}")
        cells.setdefault((info.probe, info.paradigm), []).append(
            (info.scale, info.seed, f"{_result_text(info)} ({tag})")
        )
        names[info.probe] = info.about.name if info.about else ""

    paradigms = sorted({p for _, p in cells})
    rows = [
        {"probe": f"{probe} · {names[probe]}"}
        | {
            p: " · ".join(text for *_, text in sorted(cells.get((probe, p), [])))
            for p in paradigms
        }
        for probe in sorted(names, key=_probe_order)
    ]
    data_table(
        rows,
        [("probe", "Probe")] + [(p, p.upper()) for p in paradigms],
        row_key="probe",
        pagination=15,
    )
    ui.label(
        "PASS or FAIL with the worst error over its tolerance (above 1 fails; inf: "
        "a wrong category); 8b: the share of pairs that coordinate (measured, not "
        "judged). ×2, ×4: an escalated run with that many times the budget."
    ).classes("mls-card-caption")


def _probe_card(label: str, info: ProbeRunInfo) -> None:
    about = info.about

    # One card: what the probe tests, then its check table and a note
    with section(
        f"Probe {info.probe}" + (f" · {about.name}" if about else ""),
        f"{label}: {info.paradigm.upper()}, seed {info.seed}"
        + ("" if info.scale == 1 else f", ×{info.scale:g} budget")
        + f" · {_result_text(info)}",
        "science",
    ):
        if about:
            key_values(
                {
                    "Tests": about.tests,
                    "Setup": about.setup,
                    "Exact answer": about.answer,
                    "A correct learner": about.expect,
                    "In the market": about.market,
                }
            )

        if info.checks is None:
            ui.markdown(f"**No checks: {info.status}.** {info.next_step() or ''}")
            return

        rows = [
            {
                "n": n,
                "state": row.state,
                "output": row.output,
                "expected": round(float(row.expected), 4),
                "got": round(float(row.got), 4),
                "tolerance": round(float(row.tolerance), 4),
                "result": "PASS" if bool(row.ok) else "FAIL",
                "result_color": "positive" if bool(row.ok) else "negative",
            }
            for n, row in enumerate(info.checks.itertuples())
        ]
        data_table(
            rows,
            [
                ("state", "State"),
                ("output", "Output"),
                ("expected", "Expected"),
                ("got", "Trained network"),
                ("tolerance", "Tolerance"),
                ("result", "Result"),
            ],
            row_key="n",
            pagination=15,
            badge_columns={"result": "result_color"},
        )
        ui.label(
            "Read from the trained networks in the probe's check states, not from "
            "the return. A tolerance of 0 is a category, which must be exact."
        ).classes("mls-card-caption")


def _short_labels(found: dict[str, ProbeRunInfo], keys: list[str]) -> dict[str, str]:
    """A line's name for runs of one probe: ``CTDE s0`` (``×2`` for an escalated
    run), the run's full label when two of them would read the same (runs of two
    experiments)."""
    short = {
        k: f"{found[k].paradigm.upper()} s{found[k].seed}"
        + ("" if found[k].scale == 1 else f" ×{found[k].scale:g}")
        for k in keys
    }

    if len(set(short.values())) < len(short):
        return labels_of(keys)

    return short


class PartEntropyChart(SeriesChart):
    """One action part's entropy over training, a colour per run: a categorical
    part's entropy; a continuous part's log σ (its Gaussian's entropy less a
    constant, 1.42), which falls as the part stops exploring. The mean over the
    agents, or a line per agent.

    Options: ``parts`` (``learner_tables``), ``part`` (its name), ``labels`` (run key
    -> name, in order), ``mean``.
    """

    x_title = "environment steps"
    layout = {"showlegend": True}

    def draw(self) -> None:
        o = self.o
        rows = o.parts[o.parts.base == o.part]
        metric = "entropy" if (rows.metric == "entropy").any() else "log_std"
        rows = rows[rows.metric == metric]
        self.titles(y="entropy" if metric == "entropy" else "log σ")

        for i, (key, label) in enumerate(o.labels.items()):
            own = rows[rows.key == key]
            color = SERIES[i % len(SERIES)]

            if own.empty:
                continue

            if o.mean:
                line = own.groupby("env_steps").value.mean()
                self.line(line.index, line, label, color, width=1.5)
                continue

            for agent, found in own.groupby("agent"):
                line = found.groupby("env_steps").value.mean()
                self.line(line.index, line, f"{label} · {agent}", color, width=1.5)


def _learner(data: dict[str, Any], labels: dict[str, str]) -> None:
    """The learner's metric groups, then each action part's entropy, a chart each,
    a line per run (and module or agent)."""
    mean = ui.switch("Mean over modules and agents", value=False)
    remember(mean, "rl_probes_learner_mean")
    charts = []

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
                ).show()
                charts.append(chart)

    parts = data["parts"]
    names = sorted(set(parts.base)) if not parts.empty else []

    if names:
        ui.label(
            "Action parts, read in the same fixed states at every report: a "
            "categorical part's entropy (0: one category for sure; ln 3 = 1.10 for "
            "three equally likely), a continuous part's log σ (lower: less "
            "exploring)."
        ).classes("mls-card-caption")

        # Two columns of cards, one per action part
        with ui.grid(columns=2).classes("w-full gap-4"):
            for name in names:
                with section(f"Action part · {name}"):
                    chart = PartEntropyChart(
                        parts=parts, part=name, labels=labels, mean=mean.value
                    ).show()
                    charts.append(chart)

    mean.on_value_change(lambda e: [c.set(mean=e.value) for c in charts])


# --------------------------------------------------------------------------------------
# The page
# --------------------------------------------------------------------------------------
class ProbesView:
    """The run table and the ticked probe runs.

    Args:
        service: The Results service.
        validation: The Validation service (the probe runs' probe and score).
    """

    def __init__(self, service: ResultsService, validation: ValidationService) -> None:
        self.service = service
        self.validation = validation
        self._drawn = 0  # the latest draw
        self._learned = 0  # the latest draw of the learner

        # The run table at the top, with a tick box per run
        self.table = RunTable(
            service,
            self._selected,
            "rl_probes",
            columns=COLUMNS,
            read=validation.rl_overview,
            kind="probe",
            facets=[("probe", "Probe"), ("paradigm", "Paradigm"), ("result", "Result")],
        )

        # The ticked probe runs, drawn by _show_probes()
        self.probes = ui.column().classes("w-full gap-4")

    async def load(self) -> None:
        await self.table.load()
        await self._selected()  # the placeholders

    @property
    def selected(self) -> list[str]:
        return self.table.selected

    async def _selected(self) -> None:
        await self._show_probes()

    # --- Probes: the ticked probe runs ------------------------------------------------
    async def _show_probes(self) -> None:
        keys = list(self.selected)
        self._drawn += 1
        draw = self._drawn

        # The Probes tab, top to bottom: summary card, probe-run picker, that run's
        # probe card
        def show_probes(found: dict[str, ProbeRunInfo]) -> None:
            if not found:
                placeholder(
                    "Tick probe runs in the table (an experiment probes_<preset>) to "
                    "see their probes and checks; any run's learner is on Results → "
                    "Learning.",
                    "science",
                )
                return

            labels = labels_of(list(found))

            with section(
                "The ticked probe runs",
                f"{len(found)} of {len(keys)} ticked runs are probe runs",
                "grid_view",
            ):
                _summary(found)

            order = sorted(
                found,
                key=lambda k: (
                    _probe_order(found[k].probe),
                    found[k].paradigm,
                    found[k].seed,
                    found[k].scale,
                ),
            )
            options = {k: f"{labels[k]} · {_result_text(found[k])}" for k in order}
            chosen = ui.select(options, value=order[0], label="Probe run").classes(
                "w-full"
            )
            # The chosen run's probe card, then how the ticked runs of its probe
            # learned, both redrawn by show()
            card = ui.column().classes("w-full")
            learner = ui.column().classes("w-full gap-4")

            async def show() -> None:
                card.clear()

                with card:
                    _probe_card(labels[chosen.value], found[chosen.value])

                await self._show_learner(learner, found, chosen.value)

            remember(chosen, "rl_probes_run")
            chosen.on_value_change(show)
            ui.timer(0.01, show, once=True)

        await fill(
            self.probes,
            lambda: self.validation.probe_runs(keys),
            show_probes,
            "Reading the probes …",
            current=lambda: draw == self._drawn,
        )

    # --- Learner: how the ticked runs of one probe learned ----------------------------
    async def _show_learner(
        self, box: ui.element, found: dict[str, ProbeRunInfo], key: str
    ) -> None:
        """The learner's metrics of the ticked runs of ``key``'s probe, ``key``
        first (at most ``LEARNER_RUNS``)."""
        probe = found[key].probe
        same = [k for k in found if found[k].probe == probe and k != key]
        same.sort(key=lambda k: (found[k].paradigm, found[k].seed, found[k].scale))
        keys = ([key] + same)[:LEARNER_RUNS]
        left_out = 1 + len(same) - len(keys)
        self._learned += 1
        draw = self._learned

        def read() -> dict[str, Any]:
            metrics = self.service.learner_metrics(keys)
            clip = {
                r.key: r.settings.get("grad_clip") for r in self.service.results(keys)
            }

            return learner_tables(metrics, self.service.learner_groups) | {
                "clip": clip,
                "has_metrics": not metrics.empty,
            }

        def show(data: dict[str, Any]) -> None:
            caption = f"Probe {probe}, the {len(keys)} ticked run" + (
                "s" if len(keys) > 1 else ""
            ) + " of it, while training: a colour per run, a line per module " "(agent, or CTCE's group) or their mean." + (
                f" {left_out} more ticked; tick fewer to see them." if left_out else ""
            )

            with section("How it learned", caption, "psychology"):
                if not data["has_metrics"]:
                    ui.label("These runs have no learner metrics (metrics.csv).")
                    return

                _learner(data, _short_labels(found, keys))

        await fill(
            box,
            read,
            show,
            "Reading the learner …",
            current=lambda: draw == self._learned,
        )


def page() -> None:
    """The runs, read once when the page opens."""
    s = services()

    with shell(
        "rl_probes",
        "RL probes",
        "The RL probes' runs: what each probe is and what it scored. Runs of the "
        "clusters after Sync results on the Runs page; how a run learned is on "
        "Results → Learning.",
    ):
        view = ProbesView(s.results, s.validation)
        ui.timer(0.05, view.load, once=True)
