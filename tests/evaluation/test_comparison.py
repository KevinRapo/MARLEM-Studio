"""The comparison of arms (core/evaluation/comparison.py, RP-7p): how a run is totalled
over its days, and every refusal."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from core.evaluation import comparison
from core.evaluation.comparison import Arm, Comparison, ComparisonError, run_totals
from core.evaluation.results import RunRef

DAYS = ("2016-02-15", "2016-02-16")
# A day's energy money per policy (the ceiling the most, non_p2p the least)
ENERGY = {"trained": 6.0, "net_position": 2.0, "non_p2p": 0.0, "ceiling": 10.0}


def day_rows(arm="A", seed=0, days=DAYS, shift=0.0, key=None):
    """The long day table of one run: each policy's energy money, team money after a
    fee of 1, and an hour over a limit, on every day; the ceiling has no team money."""
    key = key or f"t/{arm}/ppo_dtde_s{seed}"
    rows = []

    for policy, energy in ENERGY.items():
        for day in days:
            values = {"energy_money": energy + shift, "hours_over_limit": 1.0}

            if policy != "ceiling":
                values["team_money"] = energy + shift - 1.0

            for indicator, value in values.items():
                rows.append(
                    dict(
                        arm=arm,
                        seed=seed,
                        policy=policy,
                        key=key,
                        day=day,
                        indicator=indicator,
                        value=value,
                    )
                )

    return rows


def test_a_run_is_summed_over_its_days_and_its_vti_is_a_ratio_of_sums():
    totals = run_totals(pd.DataFrame(day_rows())).set_index("policy")

    assert totals.loc["trained", "energy_money"] == 12.0
    assert totals.loc["trained", "hours_over_limit"] == 2.0
    assert totals.loc["trained", "days"] == 2
    assert totals.loc["trained", "vti"] == pytest.approx(0.6)
    assert totals.loc["trained", "vti_after_fees"] == pytest.approx(0.5)
    assert totals.loc["ceiling", "vti"] == pytest.approx(1.0)


def test_money_a_reference_does_not_have_stays_undefined_not_zero():
    totals = run_totals(pd.DataFrame(day_rows())).set_index("policy")

    assert np.isnan(totals.loc["ceiling", "team_money"])
    assert np.isnan(totals.loc["ceiling", "vti_after_fees"])
    assert totals.loc["non_p2p", "vti"] == pytest.approx(0.0)
    assert np.isnan(totals.loc["non_p2p", "vti_after_fees"])


def test_the_vti_is_given_per_period():
    periods = {DAYS[0]: "winter", DAYS[1]: "spring"}
    rows = day_rows()

    for row in rows:  # spring's trained money is higher
        if row["policy"] == "trained" and row["day"] == DAYS[1]:
            row["value"] += 2.0

    totals = run_totals(pd.DataFrame(rows), periods).set_index("policy")

    assert totals.loc["trained", "vti_after_fees_winter"] == pytest.approx(0.5)
    assert totals.loc["trained", "vti_after_fees_spring"] == pytest.approx(0.7)


def test_runs_on_different_days_are_refused():
    rows = day_rows(seed=0) + day_rows(seed=1, days=(DAYS[0], "2016-02-17"))

    with pytest.raises(ComparisonError, match="same evaluation days"):
        run_totals(pd.DataFrame(rows))


def test_an_indicator_twice_on_one_day_is_refused():
    rows = day_rows()

    with pytest.raises(ComparisonError, match="twice"):
        run_totals(pd.DataFrame(rows + rows[:1]))


def test_an_indicator_missing_on_some_days_is_refused():
    rows = [
        r
        for r in day_rows()
        if not (r["policy"] == "trained" and r["indicator"] == "fees")
    ]
    rows += [
        dict(
            arm="A",
            seed=0,
            policy="trained",
            key="t/A/ppo_dtde_s0",
            day=DAYS[0],
            indicator="fees",
            value=1.0,
        )
    ]

    with pytest.raises(ComparisonError, match="missing on some days"):
        run_totals(pd.DataFrame(rows))


def compared(seeds_a=(0, 1, 2), seeds_b=(0, 1, 2)) -> Comparison:
    rows = [r for s in seeds_a for r in day_rows("A", s, shift=s)]
    rows += [r for s in seeds_b for r in day_rows("B", s, shift=s + 1.0)]
    arms = [Arm("A", ()), Arm("B", ())]

    return Comparison(arms, run_totals(pd.DataFrame(rows)))


def test_an_arm_is_its_mean_over_seeds_with_an_interval_for_the_trained_policy():
    table = compared().table(["energy_money"]).set_index(["arm", "policy"])

    assert table.loc[("A", "trained"), "mean"] == pytest.approx(14.0)
    assert table.loc[("A", "trained"), "values"] == [12.0, 14.0, 16.0]
    assert (
        table.loc[("A", "trained"), "low"]
        <= 14.0
        <= table.loc[("A", "trained"), "high"]
    )
    assert np.isnan(table.loc[("A", "net_position"), "low"])


def test_a_paired_difference_is_taken_seed_by_seed():
    paired = compared().paired("A", ["energy_money"]).set_index("arm")

    assert paired.loc["B", "values"] == [2.0, 2.0, 2.0]
    assert paired.loc["B", "low"] == paired.loc["B", "high"] == pytest.approx(2.0)


def test_a_paired_difference_can_be_against_a_played_reference():
    paired = compared().paired("A", ["energy_money"], policy="net_position")

    assert set(paired.arm) == {"B"}  # the reference arm itself is not repeated
    # B's trained (2 days of 7 + seed) minus A's rule (2 days of 2 + seed)
    assert paired.iloc[0]["values"] == [10.0, 10.0, 10.0]


def test_a_paired_difference_without_the_same_seeds_is_refused():
    with pytest.raises(ComparisonError, match="same seeds"):
        compared(seeds_b=(0, 1)).paired("A", ["energy_money"])


# --------------------------------------------------------------------------------------
# What Comparison.load refuses (the run folders replaced by what results would read)
# --------------------------------------------------------------------------------------
def ref(arm, seed):
    return RunRef("t", arm, f"ppo_dtde_s{seed}", Path(f"/{arm}/{seed}"))


@pytest.fixture()
def saved(monkeypatch):
    """What each run says: its budget, whether its days start from the initial
    state, whether it has an evaluation."""
    runs = {}

    def load_runs(refs):
        return [
            SimpleNamespace(
                key=r.key,
                ref=r,
                settings={"seed": int(r.run.split("_s")[1]), **runs.get(r.key, {})},
                table=lambda name: None,
            )
            for r in refs
        ]

    def day_indicators(loaded):
        rows = [
            row
            for r in loaded
            if runs.get(r.key, {}).get("evaluated", True)
            for row in day_rows(r.ref.experiment, r.settings["seed"], key=r.key)
        ]
        return pd.DataFrame(rows)

    monkeypatch.setattr(comparison.results, "load_runs", load_runs)
    monkeypatch.setattr(comparison.results, "day_indicators", day_indicators)
    monkeypatch.setattr(
        comparison.results,
        "_daily",
        lambda folder: runs.get(
            f"t/{folder.parts[-2]}/ppo_dtde_s{folder.name}", {}
        ).get("daily", True),
    )

    def set_run(arm, seed, **settings):
        runs[ref(arm, seed).key] = {"budget": 100} | settings

    for arm in ("A", "B"):
        for seed in (0, 1):
            set_run(arm, seed)

    return set_run


def arms(**extra):
    return [Arm(a, tuple(ref(a, s) for s in (0, 1)) + extra.get(a, ())) for a in "AB"]


def test_arms_load_with_their_budget(saved):
    loaded = Comparison.load(arms())

    assert set(loaded.runs.budget) == {100}
    assert sorted(loaded.runs.arm.unique()) == ["A", "B"]


def test_an_arm_mixing_budgets_is_refused(saved):
    saved("B", 1, budget=50)

    with pytest.raises(ComparisonError, match="mixes budgets"):
        Comparison.load(arms())


def test_one_seed_twice_in_an_arm_is_refused(saved):
    twice = RunRef("t", "A", "ppo_dtde_s1", Path("/A/1b"))

    with pytest.raises(ComparisonError, match="twice"):
        Comparison.load(arms(A=(twice,)))


def test_a_run_without_an_evaluation_is_refused_not_dropped(saved):
    saved("A", 1, evaluated=False)

    with pytest.raises(ComparisonError, match="without an evaluation"):
        Comparison.load(arms())


def test_runs_differing_in_how_a_day_starts_are_refused(saved):
    saved("B", 0, daily=False)

    with pytest.raises(ComparisonError, match="initial state"):
        Comparison.load(arms())


def test_an_arm_without_runs_is_refused(saved):
    with pytest.raises(ComparisonError, match="no runs"):
        Comparison.load([Arm("A", ())])


def test_a_run_without_its_references_is_refused():
    rows = [r for r in day_rows() if r["policy"] != "non_p2p"]

    with pytest.raises(ComparisonError, match="without their references"):
        run_totals(pd.DataFrame(rows))


def test_the_median_run_and_the_values_per_day():
    found = compared()
    found.days = pd.DataFrame(
        [r for s in (0, 1, 2) for r in day_rows("A", s, shift=s)]
        + [r for s in (0, 1, 2) for r in day_rows("B", s, shift=s + 1.0)]
    )

    assert found.median_run("A") == "t/A/ppo_dtde_s1"
    table = found.per_day("energy_money")
    assert list(table.index) == ["A", "B"] and list(table.columns) == list(DAYS)
    assert table.loc["B", DAYS[0]] == pytest.approx(8.0)  # 6 + 1 + mean seed shift 1


# --------------------------------------------------------------------------------------
# Arms by what the runs ran (RP-7q)
# --------------------------------------------------------------------------------------
def saved_run(
    experiment, seed, variant=None, lr=1e-3, prices="p", algorithm="ppo", trained=True
):
    """A run as the reader gives it, with the files ``run_content`` reads; one that
    has not ``trained`` has no ``metrics`` table."""
    ref = RunRef(
        "t",
        experiment,
        f"{algorithm}_dtde_s{seed}_{variant}",
        Path(f"/{experiment}/{algorithm}{seed}{variant}"),
    )
    settings = {
        "algorithm": algorithm,
        "paradigm": "dtde",
        "budget": 100,
        "variant": variant,
        "seed": seed,
    }
    files = {
        "experiment.json": {
            "name": experiment,
            "seeds": [0, 1],
            "budget": 999,
            "training": {"ppo": {"lr": lr}},
            "env_config": {"reward": "bill"},
            "test_days": ["d1", "d2"],
        },
        "scenario.json": {"name": experiment, "dso": {"prices": prices}},
    }
    tables = {"metrics"} if trained else set()

    return SimpleNamespace(
        ref=ref,
        key=ref.key,
        settings=settings,
        files=files,
        has=lambda name: name in tables,
    )


@pytest.fixture()
def runs_saved(monkeypatch):
    found = {}

    def load_runs(refs):
        return [found[r.key] for r in refs]

    def read_json(path):
        for run in found.values():
            if path.parent == run.ref.folder:
                return run.files.get(path.name)
        return None

    monkeypatch.setattr(comparison.results, "load_runs", load_runs)
    monkeypatch.setattr(comparison.registry, "read_json", read_json)

    def add(*runs):
        for run in runs:
            found[run.key] = run
        return [run.ref for run in runs]

    return add


def test_a_run_is_what_it_ran_setting_by_setting(runs_saved):
    run = saved_run("e", 0, "x")
    runs_saved(run)
    content = comparison.run_content(run)

    assert content["training.ppo.lr"] == "0.001"
    assert content["scenario.dso.prices"] == "p"
    assert content["budget"] == "100"  # the budget evaluated, not the file's
    assert "seeds" not in content and "scenario.name" not in content


def test_runs_that_ran_the_same_are_one_arm_whatever_their_names(runs_saved):
    refs = runs_saved(
        saved_run("step2", 0, "lr1e3"),
        saved_run("rest", 1, "lr1e3"),
        saved_run("other", 0, "slow", lr=3e-4),
        saved_run("other", 1, "lr1e3_again"),  # the same as lr1e3 under another name
    )
    found = {a.name: len(a.runs) for a in comparison.arms_by_content(refs)}

    assert found == {"lr1e3 / lr1e3_again dtde": 3, "slow dtde": 1}


def test_a_run_that_never_trained_is_in_no_arm(runs_saved):
    # The old run of seed 0, stopped before training, and the run that replaced it
    # in another experiment, with the same settings: one arm, seed 0 once.
    refs = runs_saved(
        saved_run("old", 0, "x", trained=False),
        saved_run("new", 0, "x"),
        saved_run("new", 1, "x"),
    )
    (arm,) = comparison.arms_by_content(refs)

    assert [r.experiment for r in arm.runs] == ["new", "new"]
    assert arm.name == "x dtde"


def test_one_name_for_two_contents_is_two_arms_told_apart_by_experiment(runs_saved):
    refs = runs_saved(saved_run("a", 0, "x"), saved_run("b", 0, "x", lr=3e-4))
    found = sorted(a.name for a in comparison.arms_by_content(refs))

    assert found == ["x dtde (a)", "x dtde (b)"]


def test_two_algorithms_are_two_arms_named_by_their_algorithm(runs_saved):
    refs = runs_saved(saved_run("e", 0, "x"), saved_run("e", 0, "x", algorithm="sac"))
    found = sorted(a.name for a in comparison.arms_by_content(refs))

    assert found == ["ppo x dtde", "sac x dtde"]


def test_each_setting_has_a_class():
    assert comparison.setting_class("training.ppo.lr") == "learner"
    assert comparison.setting_class("paradigm") == "learner"
    assert comparison.setting_class("env_config.observation") == "agent"
    assert comparison.setting_class("scenario.dso.prices") == "world"
    assert comparison.setting_class("test_days") == "test"
    assert comparison.setting_class("validation_periods.winter") == "validation"


def test_the_arms_differ_in_their_settings_named_with_their_class(runs_saved):
    refs = runs_saved(
        saved_run("e", 0, "x"), saved_run("e", 0, "y", lr=3e-4, prices="q")
    )
    table = comparison.differences(comparison.arms_by_content(refs)).set_index("arm")

    assert list(table.columns) == [
        "learner · training.ppo.lr",
        "world · scenario.dso.prices",
    ]
    assert table.loc["y dtde", "world · scenario.dso.prices"] == "q"


def test_a_difference_is_taken_only_within_one_world():
    world = lambda prices: {"scenario.dso.prices": prices}  # noqa: E731
    rows = [r for s in (0, 1) for r in day_rows("A", s)]
    rows += [r for s in (0, 1) for r in day_rows("B", s, shift=1.0)]
    rows += [r for s in (0, 1) for r in day_rows("C", s, shift=2.0)]
    arms = [
        Arm("A", (), world("p")),
        Arm("B", (), world("p")),
        Arm("C", (), world("q")),
    ]
    found = Comparison(arms, run_totals(pd.DataFrame(rows)))

    assert found.worlds() == {"A": 1, "B": 1, "C": 2}
    paired = found.paired("A", ["energy_money"]).set_index("arm")
    assert paired.loc["B", "same_world"] and paired.loc["B", "mean"] == pytest.approx(
        2.0
    )
    assert not paired.loc["C", "same_world"] and np.isnan(paired.loc["C", "mean"])


def test_arms_validated_on_other_days_are_told():
    days = lambda week: {"validation_periods.winter": week}  # noqa: E731
    assert comparison.validation_alike(
        [Arm("A", (), days("w1")), Arm("B", (), days("w1"))]
    )
    assert not comparison.validation_alike(
        [Arm("A", (), days("w1")), Arm("B", (), days("w2"))]
    )
