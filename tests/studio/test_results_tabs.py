"""Every Results tab draws, on runs with and without the step tables."""

import asyncio
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from nicegui.testing import user_simulation

from core.evaluation import results
from core.grid.contract import BranchView, BusView, TopologyView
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


@pytest.mark.anyio
@pytest.mark.parametrize("tab", TABS)
async def test_a_live_refresh_reaches_the_charts(tab, where):  # noqa: F811
    service = ResultsService(where)
    keys = ["local/grid/ppo_dtde_s0", "local/grid/ppo_dtde_s1"]
    done = []

    async def root() -> None:
        shown = tab(service, Selection(open=lambda label: None))
        shown.build(keys, shown.read(keys))
        shown.update(shown.read(keys))
        done.append(True)

    async with user_simulation(root) as user:
        await user.open("/")
        assert done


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


@pytest.mark.anyio
async def test_quick_changes_leave_one_set_of_charts(tmp_path):
    steps = pd.DataFrame(
        {
            "policy": ["trained"] * 4,
            "day": ["d1", "d1", "d2", "d2"],
            "step": [0, 1, 0, 1],
            "p2p_kwh": [1.0, 2.0, 3.0, 4.0],
        }
    )

    class Tables:
        def table(self, key, name):
            return steps if name == "heldout_steps" else None

    views = []
    selection = Selection(open=lambda label: None)

    async def root() -> None:
        views.append(StepView(Tables(), {"a": "a"}, selection, [("kWh", ["p2p_kwh"])]))

    async with user_simulation(root) as user:
        await user.open("/")
        view = views[0]
        await asyncio.gather(view.draw(), view.draw(), view.draw())
        await asyncio.sleep(0.1)
        assert len(view.box.default_slot.children) == 1


# --------------------------------------------------------------------------------------
# The plots chosen from the gallery
# --------------------------------------------------------------------------------------
def small_network() -> TopologyView:
    buses = tuple(BusView(b, 0.0 + i, 0.0, "load", 0.4) for i, b in enumerate("ABC"))
    lines = (BranchView("L1", "A", "B", "line"), BranchView("L2", "B", "C", "line"))
    return TopologyView(buses, lines, "A")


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


def test_a_box_per_run_or_version_of_the_peer_trades():
    from studio.pages.results.widgets.trades import TradeBoxChart

    trades = trade_rows().assign(variant="v")
    chart = TradeBoxChart(
        trades=trades, labels={"k": "run"}, metric="kwh", by="variant", policy="trained"
    )
    boxes = chart.figure().data
    assert [b.name for b in boxes] == ["v"]
    assert sorted(boxes[0].y) == [1.0, 2.0, 4.0]  # peers only, one policy
    empty = TradeBoxChart(
        trades=pd.DataFrame(), labels={}, metric="kwh", by="key", policy="all"
    )
    assert not empty.figure().data


def test_the_network_colours_its_lines_and_links_its_trades():
    from studio.components.charts import NetworkChart

    class Linked(NetworkChart):
        def draw(self) -> None:
            self.trade_links(
                [("P1", "P2", 1.0, 0.2, 2), ("DSO", "P2", 1.0, 0.4, 3)],
                {"P1": "B", "P2": "C"},
            )

    chart = Linked(topology=small_network(), loading={"L1": 90.0, "L2": float("nan")})
    names = [t.name for t in chart.figure().data]
    assert "Peer trade" in names and "DSO trade" in names
    assert len([t for t in chart.fig.data if t.text in ("L1: 90 %", "L2")]) == 2
    plain = NetworkChart(topology=small_network())
    assert not any(t.text == "L2" for t in plain.figure().data)


def test_a_step_view_row_is_the_mean_over_the_days():
    from studio.pages.results.widgets.steps import StepView, with_peer_share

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


def test_a_column_of_nothing_is_not_drawn():
    from studio.pages.results.common import has
    from studio.pages.results.widgets.steps import StepChart

    rows = pd.DataFrame({"step": [0, 1], "a": [1.0, 2.0], "b": [np.nan, np.nan]})
    assert has(rows, "a") and not has(rows, "b") and not has(rows, "c")
    assert not has(None, "a")
    chart = StepChart(rows=rows, other=None, columns=["a", "b"], title="t")
    assert [t.name for t in chart.figure().data] == ["a"]


def test_a_step_chart_draws_bars_with_the_compared_run_beside():
    from studio.pages.results.widgets.steps import StepChart

    rows = pd.DataFrame({"step": [0, 1], "a": [1.0, 2.0]})
    fig = StepChart(
        rows=rows, other=rows, columns=["a"], title="t", kind="bars"
    ).figure()
    assert [t.type for t in fig.data] == ["bar", "bar"]
    assert fig.data[1].name == "a (compared)" and fig.data[1].opacity == 0.45
    line = StepChart(rows=rows, other=None, columns=["a"], title="t").figure()
    assert line.data[0].type == "scatter"  # lines by default


@pytest.mark.anyio
async def test_the_day_selector_offers_the_mean_over_the_days():
    steps = pd.DataFrame(
        {
            "policy": ["trained"] * 4,
            "day": ["d1", "d1", "d2", "d2"],
            "step": [0, 1, 0, 1],
            "p2p_kwh": [1.0, 2.0, 3.0, 4.0],
        }
    )

    class Tables:
        def table(self, key, name):
            return steps if name == "heldout_steps" else None

    views, selection = [], Selection(open=lambda label: None)

    async def root() -> None:
        views.append(StepView(Tables(), {"a": "a"}, selection, [("kWh", ["p2p_kwh"])]))

    async with user_simulation(root) as user:
        await user.open("/")
        view = views[0]
        await view.draw()
        assert list(view.day.options)[0] == "all" and view.day.value == "d1"
        view.day.value = "all"
        await asyncio.sleep(0.1)
        assert selection.day == "d1"  # the mean is no day to share
        assert len(view.box.default_slot.children) == 1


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


@pytest.mark.anyio
async def test_the_replay_steps_through_a_day(monkeypatch):
    from studio.pages.results.widgets import replay

    grid = pd.DataFrame(
        {
            "policy": "trained",
            "day": "d1",
            "step": [0, 1, 2],
            "bus_voltage/B": [1.0, 0.99, 0.98],
            "line_loading/L1": [10.0, 50.0, 90.0],
        }
    )
    trades = trade_rows().query("policy == 'trained' and day == 'd1'")

    class Tables:
        def table(self, key, name):
            return {"heldout_grid": grid, "heldout_trades": trades}.get(name)

        def network(self, key):
            return "code", {"P1": "B", "P2": "C"}

    topology = small_network()
    fake = SimpleNamespace(grid=SimpleNamespace(topology=lambda ref: topology))
    monkeypatch.setattr(replay, "services", lambda: fake)
    views, selection = [], Selection(open=lambda label: None)

    async def root() -> None:
        views.append(replay.Replay(Tables(), {"k": "k"}, selection))

    async with user_simulation(root) as user:
        await user.open("/")
        view = views[0]
        await asyncio.sleep(0.3)  # the draw the page starts itself
        assert view.day.value == "d1" and selection.day == "d1"
        assert (view.step.props["min"], view.step.props["max"]) == (0, 2)  # numbers
        names = [t.name for t in view.chart.figure().data]
        assert "Peer trade" not in names  # no lines by default: the markers say it
        buyer = next(t for t in view.chart.fig.data if t.name == "Bought from peers")
        assert list(buyer.text) == [
            "P1 buys 3.00 kWh: 3.00 with peers, 0.00 with the DSO"
        ]
        view._focus("B")  # a click on P1's bus: its peer trades as lines
        assert "Peer trade" in [t.name for t in view.chart.fig.data]
        view._focus("B")  # again: off
        assert view.chart.o.focus == set()
        view.chart.set(all_links=True)
        assert "Peer trade" in [t.name for t in view.chart.fig.data]
        view.step.value = 2  # dragged: the network waits for the slider's release
        assert view.chart.o.loading["L1"] == 10.0
        view._show()  # released
        assert view.chart.o.loading["L1"] == 90.0 and view.chart.o.trades == []
        view._move(1)  # by hand: not past the day's last step
        assert view.step.value == 2
        view._move(-1)
        assert view.step.value == 1 and view.chart.o.loading["L1"] == 50.0
        view._move(-5)
        assert view.step.value == 0
        view._move(2)
        view._toggle()
        assert view.clock.active
        view._advance()
        view._stop()
        assert not view.clock.active


@pytest.mark.anyio
async def test_the_replay_of_an_old_run_is_a_caption():
    from studio.pages.results.widgets import replay

    class Tables:
        def table(self, key, name):
            return None

        def network(self, key):
            return None, {}

    views = []

    async def root() -> None:
        views.append(replay.Replay(Tables(), {"k": "k"}, Selection(open=print)))

    async with user_simulation(root) as user:
        await user.open("/")
        await views[0].draw()
        await user.should_see("Not recorded")


class WaitingTab:
    """A tab whose data arrives on the second read."""

    label, icon, watched, waiting = "Validation", "x", [], False

    def __init__(self) -> None:
        self.ready, self.built, self.updated = False, 0, 0

    def read(self, keys):
        return {"ok": self.ready}

    def empty(self, data) -> bool:
        return not data["ok"]

    def build(self, keys, data) -> None:
        self.built += 1

    def update(self, data) -> None:
        self.updated += 1


@pytest.mark.anyio
async def test_the_live_view_follows_a_finished_experiment_once_more_and_builds_a_waiting_tab(
    where,  # noqa: F811
):
    from studio.pages.results.page import ResultsView

    followed, states = [], {"state": "running"}

    class Runs:
        def target_names(self):
            return [("cluster", None)]

        def experiments(self, target, _):
            return [{"name": "x", "runs": [SimpleNamespace(state=states["state"])]}]

        def follow_experiment(self, target, name):
            followed.append((target, name))

    service = ResultsService(where)
    views, tab = [], WaitingTab()

    async def root() -> None:
        view = ResultsView(service, Runs())
        view.tabs = {view.bar.value: tab}  # the open tab
        view.live.value = True
        views.append(view)

    async with user_simulation(root) as user:
        await user.open("/")
        view = views[0]
        for _ in range(100):  # the tick that switching Live on starts
            await asyncio.sleep(0.02)

            if followed and not view._ticking:
                break

        followed.clear()
        view.table.selected = ["local/grid/ppo_dtde_s0"]  # after its restore
        await view.show()
        built = tab.built
        assert tab.waiting
        await view.tick()  # still nothing to show: no rebuild
        assert tab.built == built and followed == [("cluster", "x")]
        tab.ready, states["state"] = True, "completed"
        await view.tick()  # data here, and the experiment has just finished
        assert tab.built == built + 1 and not tab.waiting
        assert followed == [("cluster", "x")] * 2  # one last sync
        await view.tick()
        assert followed == [("cluster", "x")] * 2  # and no more
        assert tab.updated == 1


def test_the_arm_tabs_wait_for_their_data_but_not_for_a_refusal():
    service = ResultsService({})
    tab = Selection(open=print)
    nothing, some = pd.DataFrame(), pd.DataFrame({"a": [1]})
    learning = LearningTab(service, tab)
    assert learning.empty({"has_metrics": False, "arm_curves": nothing})
    assert not learning.empty({"has_metrics": True, "arm_curves": nothing})
    assert not learning.empty({"has_metrics": False, "arm_curves": some})
    assert CompareTab(service, tab).empty({"runs": nothing, "error": None})
    assert not CompareTab(service, tab).empty({"runs": nothing, "error": "refused"})
    assert DaysTab(service, tab).empty({"days": nothing, "error": None})


@pytest.mark.anyio
async def test_the_selection_comes_back_on_the_next_visit():
    from nicegui import app

    found = []

    async def root() -> None:
        first = Selection.recalled(print, "results_selection")
        first.run, first.agent = "k", "P2"
        found.append(app.storage.user["results_selection_agent"])
        again = Selection.recalled(print, "results_selection")
        found.append((again.run, again.agent, again.policy))
        Selection(open=print).run = "x"  # without memory: nothing kept
        found.append(app.storage.user["results_selection_run"])

    async with user_simulation(root) as user:
        await user.open("/")
        assert found == ["P2", ("k", "P2", "trained"), "k"]


@pytest.mark.anyio
async def test_the_timing_panel_draws_and_follows_a_live_refresh():
    from studio.pages.results.widgets import timing

    def frame(steps: int) -> pd.DataFrame:
        n = np.arange(1, steps + 1)
        return pd.DataFrame(
            {
                "env_steps": n * 500,
                "key": "a",
                "runners_s": 6.0,
                "sampling_overhead_s": 1.0,
                "learner_call_s_mean": 2.0,
                "unaccounted_s": 0.5,
                "train_call_s": 9.5,
                "sampling_s_mean": 7.0,
                "sampled_steps_per_train_s": 50.0,
            }
        )

    stages = pd.DataFrame(
        {"key": ["a"], **{c: [1.0] for c in timing.STAGES}},
    )
    shown = SimpleNamespace(watched=[])
    shown.watch = lambda chart, **options: shown.watched.append((chart, options))
    charts = []

    async def root() -> None:
        data = {"timing": frame(3), "stages": pd.DataFrame()}
        timing.build_timing(shown, data, {"a": "run a"})
        charts.extend(c for c, _ in shown.watched)

    async with user_simulation(root) as user:
        await user.open("/")
        assert [type(c).__name__ for c in charts] == [
            "CallSplitChart",
            "TimerChart",
            "ThroughputChart",
            "StagesChart",
        ]
        split = charts[0]
        assert [t.name for t in split.figure().data] == list(timing.CALL_PARTS.values())
        split.set(share=True)
        assert split.figure().data[0].groupnorm == "percent"
        charts[1].set(timing=frame(5))
        assert len(charts[1].figure().data[0].x) == 5
        assert not charts[3].figure().data  # no run has finished
        charts[3].set(stages=stages)
        assert len(charts[3].figure().data) == len(timing.STAGES)


def test_a_live_refresh_redraws_only_charts_whose_data_changed():
    from studio.pages.results.common import Tab

    class Seen:
        def __init__(self):
            self.calls = 0

        def set(self, **options):
            self.calls += 1

    tab = Tab(service=None, selection=None)
    a, b, timing = Seen(), Seen(), Seen()
    tab.watch(a, table="a")
    tab.watch(b, table="b")
    tab.watch(timing, timing="timing")  # its panel not read: never redrawn
    one, two = pd.DataFrame({"x": [1.0]}), pd.DataFrame({"x": [2.0]})

    tab.update({"a": one, "b": one})  # the first refresh after a build: all
    tab.update({"a": one.copy(), "b": two})  # the same values for a
    assert (a.calls, b.calls, timing.calls) == (1, 2, 0)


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


def test_the_trade_matrix_and_boxes_take_a_period():
    from studio.pages.results.widgets.trades import TradeBoxChart, trade_matrix

    trades = pd.DataFrame(
        {
            "policy": "trained",
            "stage": 2,
            "buyer": "P1",
            "seller": "P2",
            "price": 0.2,
            "kwh": [1.0, 2.0],
            "day": ["2016-01-11", "2016-04-11"],
            "key": "a",
            "band": 0.5,
        }
    )
    assert trade_matrix(trades, "trained", "kwh").loc["P1", "P2"] == 3.0
    assert (
        trade_matrix(trades, "trained", "kwh", period="2016-04-11").loc["P1", "P2"]
        == 2.0
    )
    box = TradeBoxChart(
        trades=trades,
        metric="kwh",
        by="key",
        policy="trained",
        labels={"a": "a"},
        period="2016-01-11",
    ).figure()
    assert list(box.data[0].y) == [1.0]


@pytest.mark.anyio
async def test_the_learning_filter_redraws_every_section(where):  # noqa: F811
    service = ResultsService(where)
    keys = ["local/grid/ppo_dtde_s0", "local/grid/ppo_dtde_s1"]
    built = []

    async def root() -> None:
        shown = LearningTab(service, Selection(open=lambda label: None))
        shown.build(keys, shown.read(keys))
        built.append(shown)

    async with user_simulation(root) as user:
        await user.open("/")
        tab = built[0]
        assert "seed" in tab.picked and tab.shown == keys
        tab.picked["seed"].value = [1]
        await asyncio.sleep(0.1)
        assert tab.shown == ["local/grid/ppo_dtde_s1"]
        tab.lines.value = "key"
        await asyncio.sleep(0.1)
        tab.picked["seed"].value = []
        await asyncio.sleep(0.1)
        assert tab.shown == keys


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


def test_the_day_grid_leaves_a_named_gap_between_two_periods():
    from studio.pages.results.days import DayGrid

    days = ["2016-02-15", "2016-02-16", "2016-05-16", "2016-05-17"]
    grid = DayGrid(
        rows=["base dtde"],
        days=days,
        numbers=np.array([[1.0, 2.0, 3.0, 4.0]]),
        periods={"2016-02-15": "winter", "2016-05-16": "spring"},
        title="x",
    )
    heat = grid.figure().data[0]
    assert list(heat.x) == [
        "2016-02-15",
        "2016-02-16",
        "gap 2",
        "2016-05-16",
        "2016-05-17",
    ]
    assert np.isnan(heat.z[0][2]) and heat.z[0][3] == 3.0
    assert [a.text for a in grid.fig.layout.annotations] == [
        "<b>winter</b>",
        "<b>spring</b>",
    ]


def test_the_learner_table_is_split_once_per_group_and_part():
    from studio.pages.results.learning import learner_tables

    metrics = pd.DataFrame(
        {
            "key": ["a", "a", "a", "a"],
            "module": ["P1", "P1", "P1", "group"],
            "part": ["", "", "side", "P2.price"],
            "metric": ["entropy", "policy_loss", "entropy", "mean"],
            "env_steps": [0, 0, 0, 0],
            "value": [1.0, 2.0, 3.0, 4.0],
        }
    ).astype({"module": "category", "part": "category", "metric": "category"})
    groups = [("Entropy", ["entropy"], ""), ("Missing", ["vf_loss"], "")]

    found = learner_tables(metrics, groups)

    assert found["learner_groups"] == [("Entropy", ["entropy"], "")]
    assert list(found["learner:Entropy"].value) == [1.0]  # no part rows
    parts = found["parts"]
    assert list(zip(parts.agent, parts.base)) == [("P1", "side"), ("P2", "price")]
    assert found["modules"] == 2


@pytest.mark.anyio
async def test_the_filter_redraws_the_action_parts(where, caplog):  # noqa: F811
    # Runs with action-part statistics, so the parts section follows the filter
    keys = ["local/grid/ppo_dtde_s0", "local/grid/ppo_dtde_s1"]

    for key in keys:
        pd.DataFrame(
            {
                "env_steps": [50, 100],
                "team_return_mean": [-11, -9],
                "P1/policy_loss": [-0.1, -0.2],
                "P1/side/entropy": [0.69, 0.2],
                "P1/side/top": [0.5, 0.9],
            }
        ).to_csv(
            where["local"] / "grid" / key.split("/")[-1] / "metrics.csv", index=False
        )

    service = ResultsService(where)
    built = []

    async def root() -> None:
        shown = LearningTab(service, Selection(open=lambda label: None))
        shown.build(keys, shown.read(keys))
        built.append(shown)

    async with user_simulation(root) as user:
        await user.open("/")
        tab = built[0]
        tab.picked["seed"].value = [1]  # the parts' follow runs with the filter
        await asyncio.sleep(0.1)
        assert tab.shown == ["local/grid/ppo_dtde_s1"]
        # A handler's error is only logged: none may be
        assert not [r for r in caplog.records if r.levelname == "ERROR"]
