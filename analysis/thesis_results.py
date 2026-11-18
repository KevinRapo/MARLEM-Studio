"""The thesis experiments' numbers (thesis §4.5 and chapter 6; decision RP-6d).

    python analysis/thesis_results.py select          Step 2: learning rate and budget
    python analysis/thesis_results.py curves <set>    each arm's validation curve
    python analysis/thesis_results.py score <set>     the arms of a set (lr1e3, the
                                                      primary; lr3e4, the secondary) cut
                                                      at its budget: per run, per arm,
                                                      paired differences

``select`` reads the synced ``base_step2`` runs' validation tables
(``results.validation_scores``), prints each rate's mean curve of the validation VTI
after fees over its three seeds and applies the rule fixed in RP-6d. Writes
``out/step2_curves.csv``.

Step 2 chose lr 1e-3 at 1.92M steps (RP-6d): that is the primary set; the arms at
lr 3e-4, trained to the same budget, are the secondary set.

``score`` reads a set's synced experiments cut at its budget (``analysis/heldout_at.py``:
``<experiment>_at<steps>``), pools every run's 28 test days (each day on its own, its
references too, MP-1c) and writes ``out/thesis_runs_<set>.csv`` (a row per run),
``out/thesis_arms_<set>.csv`` (a row per arm: mean and 95 % bootstrap interval over
seeds) and ``out/thesis_paired_<set>.csv`` (each arm minus the base, seed by seed).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).parent / "out"
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.runner import comparison, results  # noqa: E402

RATES = {"lr3e4": 3e-4, "lr1e3": 1e-3}
RISE = 0.01  # RP-6d: "rises by less than 0.01 ..."
WINDOW = 480_000  # "... over the next 480k steps"
LAST = 1_920_000
SEEDS = range(5)  # every arm's training seeds
TEST_DAYS = 28
BASE = "base (DTDE, paper, bill)"
# A set: its budget, and its arms: (experiments, without the "_at<steps>" suffix;
# variant; paradigm)
SETS = {
    "lr3e4": (
        1_920_000,
        {
            BASE: (("base_step2", "sec_base_lr3e4"), "lr3e4", "dtde"),
            "E1 agent": (("sec_e1_agent_lr3e4",), "obs_agent_lr3e4", "dtde"),
            "E1 agent_market": (("sec_e1_market_lr3e4",), "obs_market_lr3e4", "dtde"),
            "E2 salazar": (("sec_e2_lr3e4",), "salazar_lr3e4", "dtde"),
            "E3 CTDE": (("sec_e3_ctde_lr3e4",), "lr3e4", "ctde"),
            "E3 CTCE": (("sec_e3_ctce_lr3e4",), "lr3e4", "ctce"),
        },
    ),
    "lr1e3": (
        1_920_000,
        {
            BASE: (("base_step2", "thesis_base"), "lr1e3", "dtde"),
            "E1 agent": (("thesis_e1_agent",), "obs_agent_lr1e3", "dtde"),
            "E1 agent_market": (("thesis_e1_market",), "obs_market_lr1e3", "dtde"),
            "E2 salazar": (("thesis_e2",), "salazar_lr1e3", "dtde"),
            "E3 CTDE": (("thesis_e3",), "lr1e3", "ctde"),
            "E3 CTCE": (("thesis_e3_ctce",), "lr1e3", "ctce"),
        },
    ),
}
# Sets scored from each run's own end-of-training evaluation instead of a replay cut at
# the budget (``analysis/heldout_at.py``): their runs were trained to exactly the budget,
# and a replay of the saved policy matches that evaluation (thesis section 6.4: violation
# hours identical, team return within 1.5e-4, for the 30 runs of the primary set)
UNCUT = {"lr3e4"}
STEP2 = ("base_step2",)
SEASONS = {2: "winter", 5: "spring", 8: "summer", 11: "autumn"}  # the test weeks
SUMMED = [
    "energy_money",
    "team_money",
    "fees",
    "loss_charge",
    "hours_over_limit",
    "hours_loading_limit",
    "hours_voltage_limit",
    "grid_losses_kwh",
    "p2p_kwh",
    "battery_throughput_kwh",
    "grid_import_kwh",
    "grid_export_kwh",
]
HIGHEST = ["highest_trafo_loading", "highest_voltage", "highest_line_loading"]


# --------------------------------------------------------------------------------------
# Step 2: the learning rate and the budget
# --------------------------------------------------------------------------------------
SUFFIX = ""


def _name(experiment: str) -> str:
    return experiment


def plateau(curve: pd.Series) -> int:
    """The first point after which the curve rises by less than ``RISE`` at every
    point of the next ``WINDOW`` steps; the last point if none (RP-6d). The whole
    window must have been trained: a point closer than ``WINDOW`` to the last one
    has too few later points to show a plateau (a first version accepted a shorter
    window and gave lr 3e-4 a budget of 1.68M on one later point; RP-6d)."""
    points = [p for p in curve.index if p > 0]

    for point in points:
        if point + WINDOW > points[-1]:
            break

        later = [q for q in points if point < q <= point + WINDOW]

        if max(curve[q] - curve[point] for q in later) < RISE:
            return int(point)

    return int(points[-1])


def select() -> None:
    runs = [r for r in results.find_runs() if r.experiment in {_name(e) for e in STEP2}]
    rows = []

    for ref in runs:
        scores = results.validation_scores(ref.folder)

        if scores is None:
            print(f"{ref.run}: no validation tables")
            continue

        rate = ref.run.rsplit("_", 1)[-1]
        seed = int(ref.run.split("_s")[1].split("_")[0])
        part = scores[scores.period == "all"].assign(rate=rate, seed=seed)
        rows.append(part)

    table = pd.concat(rows)
    seeds = (
        table[table.policy == "trained"].groupby(["rate", "env_steps"]).seed.nunique()
    )

    if (seeds != 3).any():
        raise SystemExit(f"Step 2 is incomplete: {seeds[seeds != 3].to_dict()}")
    OUT.mkdir(exist_ok=True)
    table.to_csv(OUT / f"step2_curves{SUFFIX}.csv", index=False)
    trained = table[table.policy == "trained"]
    curves = trained.groupby(["rate", "env_steps"]).vti_after_fees.agg(
        ["mean", "count"]
    )
    print(curves.unstack("rate").round(3).to_string())
    rule = table[table.policy == "net_position"].vti_after_fees.mean()
    print(f"\nnet_position on the validation days: VTI after fees {rule:.3f}")
    found = {}

    for rate, part in curves["mean"].groupby(level="rate"):
        curve = part.droplevel("rate")
        budget = plateau(curve)
        found[rate] = (budget, float(curve[budget]))
        print(f"{rate}: budget {budget}, mean VTI after fees {curve[budget]:.3f}")

    (a, (ba, va)), (b, (bb, vb)) = found.items()

    if abs(va - vb) < RISE and ba != bb:
        chosen = a if ba < bb else b
    else:  # clearly apart, or level at the same budget: the higher mean
        chosen = a if va > vb else b

    print(f"\nchosen: {chosen} at {found[chosen][0]} steps")


# --------------------------------------------------------------------------------------
# The arms on the test weeks: through the core's comparison (core/runner/comparison.py)
# --------------------------------------------------------------------------------------
SHOWN = [
    "vti_after_fees",
    "vti",
    "team_money",
    "energy_money",
    "fees",
    "participants_better",
    "hours_over_limit",
    "hours_loading_limit",
    "hours_voltage_limit",
    "highest_trafo_loading",
    "highest_voltage",
    "p2p_kwh",
] + [f"vti_after_fees_{s}" for s in SEASONS.values()]
PAIRED = ["vti_after_fees", "vti", "team_money", "hours_over_limit"]


def compared(name: str) -> comparison.Comparison:
    """The set ``name``'s arms, cut at its budget, compared on the test days; every
    arm must have the trained policy of seeds 0-4 (RP-6d)."""
    steps, arms_of_set = SETS[name]
    refs = results.find_runs()
    arms = [
        comparison.Arm.of(
            arm,
            refs,
            [e if name in UNCUT else f"{e}_at{steps}" for e in experiments],
            variant,
            paradigm,
        )
        for arm, (experiments, variant, paradigm) in arms_of_set.items()
    ]
    found = comparison.Comparison.load(arms)
    trained = found.runs[found.runs.policy == "trained"]

    for arm in arms_of_set:
        seeds = sorted(trained[trained.arm == arm].seed)

        if seeds != list(SEEDS):
            raise SystemExit(f"{arm}: seeds {seeds}, expected {list(SEEDS)}")

    if len(set(found.runs.days)) != 1 or found.runs.days.iloc[0] != TEST_DAYS:
        raise SystemExit(f"not every run has the {TEST_DAYS} test days")

    return found


def score(name: str) -> None:
    found = compared(name)
    OUT.mkdir(exist_ok=True)
    found.runs.to_csv(OUT / f"thesis_runs_{name}.csv", index=False)
    table = found.table([c for c in SHOWN if c in found.runs])
    arms = []

    for (arm, policy), part in table.groupby(["arm", "policy"], sort=False):
        row = {"arm": arm, "policy": policy, "seeds": int(part.seeds.iloc[0])}

        for item in part.itertuples():
            row[item.indicator] = item.mean

            if policy == "trained" and item.indicator in ("vti_after_fees", "vti"):
                row[f"{item.indicator}_low"] = item.low
                row[f"{item.indicator}_high"] = item.high
                row[f"{item.indicator}_seeds"] = " ".join(
                    f"{v:.3f}" for v in item.values
                )

        arms.append(row)

    arms = pd.DataFrame(arms)
    arms.to_csv(OUT / f"thesis_arms_{name}.csv", index=False)
    paired = found.paired(BASE, PAIRED)
    paired["per_seed"] = paired["values"].map(lambda v: " ".join(f"{d:.3f}" for d in v))
    paired = paired.rename(columns={"mean": "mean_difference"}).drop(
        columns=["values", "same_world"]
    )
    paired.to_csv(OUT / f"thesis_paired_{name}.csv", index=False)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 40)
    print(arms.round(3).to_string())
    print(paired.round(3).to_string())


def curves(name: str) -> None:
    """Each arm's validation curve (mean VTI after fees over the validation days at
    every evaluation point), per seed -> ``out/thesis_curves_<set>.csv``. A learning
    diagnostic in money, whichever reward the arm was trained on."""
    _, arms = SETS[name]
    rows = []

    for arm, (experiments, variant, paradigm) in arms.items():
        for ref in results.find_runs():
            if ref.experiment not in experiments or not ref.run.endswith(variant):
                continue

            if ref.run.split("_")[1] != paradigm:
                continue

            scores = results.validation_scores(ref.folder)
            seed = int(ref.run.split("_s")[1].split("_")[0])
            part = scores[(scores.period == "all") & (scores.policy == "trained")]
            rows.append(part.assign(arm=arm, seed=seed, experiment=ref.experiment))

    table = pd.concat(rows)
    OUT.mkdir(exist_ok=True)
    table.to_csv(OUT / f"thesis_curves_{name}.csv", index=False)
    print(
        table.groupby(["arm", "env_steps"])
        .vti_after_fees.mean()
        .unstack("arm")
        .round(3)
    )


if __name__ == "__main__":
    if sys.argv[1] == "select":
        select()
    elif sys.argv[1] == "curves":
        curves(sys.argv[2])
    else:
        score(sys.argv[2])
