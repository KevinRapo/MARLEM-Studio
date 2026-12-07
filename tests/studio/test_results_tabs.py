"""Every Results tab draws, on runs with and without the step tables."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from nicegui.testing import user_simulation

from core.evaluation import results
from studio.adapters.results_service import ResultsService
from studio.pages.results.common import Selection
from studio.pages.results.compare import CompareTab
from studio.pages.results.days import DaysTab
from studio.pages.results.learning import LearningTab
from studio.pages.results.inspect import InspectTab
from studio.pages.results.widgets.steps import StepView
from tests.evaluation.test_results import where  # noqa: F401 (the fixture)

TABS = (CompareTab, LearningTab, DaysTab, InspectTab)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
@pytest.mark.parametrize("tab", TABS)
async def test_a_tab_draws_a_run_from_before_the_step_tables(tab, where):  # noqa: F811
    service = ResultsService(where)
    keys = ["local/grid/ppo_dtde_s0", "local/grid/ppo_dtde_s1"]
    built = []

    async def root() -> None:
        shown = tab(service, Selection(open=lambda label: None))
        shown.build(keys, shown.read(keys))
        built.append(shown)

    async with user_simulation(root) as user:
        await user.open("/")
        assert built


PEOPLE = [
    {"id": "P1", "owns": ["Load 1", "SGen 1"], "battery": None},
    {"id": "P2", "owns": ["Load 2", "SGen 2"], "battery": {"capacity": 5}},
    {"id": "P3", "owns": ["Load 3"], "battery": None},
]


def run_with(people, bills: dict[str, tuple[float, float]]):
    """A run's reader with a scenario of ``people``; ``bills``: per agent, its bill
    under the trained policy and under net_position."""
    table = pd.DataFrame(
        {
            "policy": ["trained", "net_position"] * len(bills) * 2,
            "day": [d for d in ("d1", "d2") for _ in range(2 * len(bills))],
            "agent": [a for a in bills for _ in range(2)] * 2,
            "bill": [b for one in bills.values() for b in one] * 2,
        }
    )

    return SimpleNamespace(
        key="k",
        settings={"scenario": people},
        table=lambda name: table if name == "heldout_agents" else None,
    )


def test_participants_are_grouped_by_what_they_own():
    result = run_with({"participants": PEOPLE}, {})
    assert results.participant_groups(result) == {
        "P1": "PV",
        "P2": "battery",
        "P3": "other",
    }
    assert results.participant_groups(run_with("scenario.json", {})) == {}


def test_a_participant_gains_its_bill_over_its_own(monkeypatch):
    """The gain is the trained bill minus the participant's non-P2P money."""
    alone = pd.DataFrame(
        {
            "day": ["d1", "d2"] * 2,
            "agent": ["P1", "P1", "P2", "P2"],
            "bill": [-4.0, -4.0, -2.0, -2.0],
        }
    )
    monkeypatch.setattr(results, "non_p2p_of", lambda result: alone)
    bills = {"P1": (-1.0, -9.0), "P2": (-3.0, -9.0)}
    found = results.participant_gains([run_with({"participants": PEOPLE}, bills)])
    assert list(found.key) == ["k", "k"]
    assert list(found.agent) == ["P1", "P2"]
    assert list(found.group) == ["PV", "battery"]
    assert list(found.gain) == [3.0, -1.0]
    other = results.participant_gains([run_with("scenario.json", bills)])
    assert list(other.group) == [results.UNKNOWN_GROUP] * 2
    assert results.participant_gains([]).empty


# --------------------------------------------------------------------------------------
# The plots chosen from the gallery
# --------------------------------------------------------------------------------------


def trade_rows() -> pd.DataFrame:
    rows = [
        ("trained", "d1", 0, "P2", "P1", 0.2, 2.0, 1),
        ("trained", "d1", 0, "P3", "P1", 0.3, 1.0, 2),
        ("trained", "d2", 1, "P1", "P10", 0.25, 4.0, 2),
        ("trained", "d2", 1, "DSO", "P1", 0.4, 5.0, 3),
        ("net_position", "d1", 0, "P2", "P3", 0.2, 9.0, 2),
    ]
    frame = pd.DataFrame(
        rows,
        columns=["policy", "day", "step", "seller", "buyer", "price", "kwh", "stage"],
    )
    return frame.assign(key="k", band=0.5)


def test_the_matrix_sums_the_peer_trades_of_a_policy():
    from studio.pages.results.widgets.trades import trade_matrix

    kwh = trade_matrix(trade_rows(), "trained", "kwh")
    assert list(kwh.index) == ["P1", "P2", "P3", "P10"]  # P2 before P10
    assert kwh.loc["P1", "P2"] == 2.0 and kwh.loc["P10", "P1"] == 4.0
    assert np.isnan(kwh.loc["P2", "P3"])  # the other policy's, and no trade
    assert trade_matrix(trade_rows(), "trained", "money").loc["P1", "P3"] == 0.3
    assert trade_matrix(trade_rows(), "trained", "count").loc["P1", "P2"] == 1
    every = trade_matrix(trade_rows(), "trained", "kwh", ["P7", "P2"])
    assert list(every.index) == ["P1", "P2", "P3", "P7", "P10"]  # P7 never traded
    assert every.loc["P7"].isna().all() and every["P7"].isna().all()


def test_a_step_view_row_is_the_mean_over_the_days():
    from studio.pages.results.widgets.steps import with_peer_share

    steps = pd.DataFrame(
        {
            "policy": ["trained"] * 4,
            "day": ["d1", "d1", "d2", "d2"],
            "step": [0, 1, 0, 1],
            "p2p_kwh": [1.0, 0.0, 3.0, 0.0],
            "sold_to_dso_kwh": [1.0, 0.0, 0.0, 0.0],
            "bought_from_dso_kwh": [0.0, 0.0, 1.0, 0.0],
        }
    )
    one = StepView._of_day(steps, "d1", "trained")
    assert list(one.peer_share.round(2).fillna(-1)) == [0.5, -1]
    mean = StepView._of_day(steps, "all", "trained")
    assert list(mean.step) == [0, 1]
    assert mean.peer_share[0] == pytest.approx(4 / 6)  # the ratio of the sums
    assert with_peer_share(None) is None
    assert "peer_share" not in with_peer_share(steps.drop(columns="p2p_kwh"))


def test_an_arm_pools_its_seeds_on_the_return_curve():
    from studio.pages.results.learning import CurveChart

    rows = [
        (key, seed, step, value)
        for key, seed, values in (("a0", 0, (1.0, 2.0)), ("a1", 1, (3.0, 6.0)))
        for step, value in zip((0, 100), values)
    ]
    curves = pd.DataFrame(rows, columns=["key", "seed", "env_steps", "v"])
    curves = curves.assign(
        policy="trained", target="t", experiment="e", paradigm="ctde", variant=None
    ).rename(columns={"v": "team_return_mean"})
    labels = {"a0": "run 0", "a1": "run 1"}
    kept = dict(
        curves=curves,
        training=pd.DataFrame(),
        labels=labels,
        value="team_return_mean",
        train=False,
    )
    own = CurveChart(**kept)
    assert [t.name for t in own.figure().data if t.name] == ["run 0", "run 1"]
    arm = dict(
        by="arm", arm_of={"a0": "base ctde", "a1": "base ctde"}, arms=["base ctde"]
    )
    pooled = CurveChart(**kept, **arm)
    line = [t for t in pooled.figure().data if t.name][0]
    assert line.name == "base ctde (2 seeds)" and list(line.y) == [2.0, 4.0]
    band = [t for t in pooled.fig.data if t.fill == "toself"][0]
    assert max(band.y) == 6.0 and min(band.y) == 1.0
    one = CurveChart(**kept, **arm, runs=["a1"])
    line = [t for t in one.figure().data if t.name][0]
    assert line.name == "base ctde (1 seed)" and list(line.y) == [3.0, 6.0]


def test_the_filter_keeps_the_runs_of_every_dimension_picked():
    from studio.pages.results.learning import shown_keys

    found = {
        "a": {"paradigm": "dtde", "seed": 0},
        "b": {"paradigm": "ctde", "seed": 0},
        "c": {"paradigm": "ctde", "seed": 1},
    }
    assert shown_keys(found, {"paradigm": [], "seed": []}) == ["a", "b", "c"]
    assert shown_keys(found, {"paradigm": ["ctde"], "seed": []}) == ["b", "c"]
    assert shown_keys(found, {"paradigm": ["ctde"], "seed": [0]}) == ["b"]


# --- Evaluation periods: a week at a time -------------------------------------------
WEEKS = [f"2016-01-{d}" for d in range(11, 18)] + [
    f"2016-04-{d}" for d in range(11, 15)
]


def test_the_test_days_come_in_periods_of_consecutive_dates():
    from studio.pages.results.common import period_labels, period_starts

    starts = period_starts(WEEKS + WEEKS)  # twice: a day of two runs is one day
    assert set(starts[WEEKS[:7]]) == {"2016-01-11"} and set(starts[WEEKS[7:]]) == {
        "2016-04-11"
    }
    assert period_labels(WEEKS) == {
        "2016-01-11": "11 – 17 Jan 2016",
        "2016-04-11": "11 – 14 Apr 2016",
    }
    assert period_labels(["2016-12-30", "2016-12-31", "2017-01-01"]) == {
        "2016-12-30": "30 Dec 2016 – 01 Jan 2017"
    }
    # days that are not dates are one period, and none is none
    assert set(period_starts(["d1", "d2"])) == {"d1"}
    assert period_labels([]) == {}


def test_an_arm_pools_its_seeds_and_modules_on_a_learner_chart():
    from studio.pages.results.learning import LearnerChart

    # Two seeds of one arm, two modules each: seed a0 at 1 and 3, seed a1 at 5 and 7
    rows = [
        (key, module, step, value + step)
        for key, values in (("a0", (1.0, 3.0)), ("a1", (5.0, 7.0)))
        for module, value in zip(("P1", "P2"), values)
        for step in (0, 10)
    ]
    metrics = pd.DataFrame(rows, columns=["key", "module", "env_steps", "value"])
    metrics = metrics.assign(part="", metric="entropy")
    kept = dict(
        metrics=metrics,
        names=["entropy"],
        labels={"a0": "run 0", "a1": "run 1"},
        by="arm",
        arm_of={"a0": "base dtde", "a1": "base dtde"},
        arms=["base dtde"],
    )
    pooled = LearnerChart(**kept, mean=True)
    line = [t for t in pooled.figure().data if t.name][0]
    assert line.name == "base dtde (2 seeds) · mean" and list(line.y) == [4.0, 14.0]
    band = [t for t in pooled.fig.data if t.fill == "toself"][0]
    assert min(band.y) == 2.0 and max(band.y) == 16.0
    modules = LearnerChart(**kept, mean=False)
    names = [t.name for t in modules.figure().data if t.name]
    assert names == ["base dtde (2 seeds) · P1", "base dtde (2 seeds) · P2"]
    assert list(modules.fig.data[0].y) == [3.0, 13.0]


def test_the_return_shows_the_evaluation_and_the_training_return_apart():
    from studio.pages.results.learning import CurveChart

    curves = pd.DataFrame(
        {"key": "a0", "env_steps": [0, 100], "team_return_mean": [1.0, 2.0]}
    ).assign(policy="trained")
    training = pd.DataFrame(
        {"key": "a0", "env_steps": [50, 100], "team_return_mean": [0.5, 1.5]}
    )
    kept = dict(curves=curves, training=training, labels={"a0": "run 0"})
    kept |= dict(value="team_return_mean")

    def names(**switches) -> list[str]:
        chart = CurveChart(**kept, **switches)
        return [t.name for t in chart.figure().data if t.name]

    assert names(train=True) == ["run 0", "run 0 (training)"]
    assert names(train=True, evaluation=False) == ["run 0 (training)"]
    assert names(train=False, evaluation=True) == ["run 0"]
