"""Retraining check (thesis section 6.1.4): the base arm with seed 0 trained three
times with the same settings, to 240k steps: runs a and b on one node
(``retrain_check_ab``), run c on a node of another CPU type (``retrain_check_c``).

    python analysis/retrain_check.py

Compares a with b and a with c:

1. the weights of the final checkpoint, every tensor of every module;
2. ``metrics.csv``, every iteration and column;
3. ``validation.csv`` at 0 and 240k steps: team return and each participant's return;
4. the held-out test days: VTI after fees, VTI, team money, fees, hours over a limit
   (``core/evaluation/comparison.py``, as in ``analysis/thesis_results.py``).

The checkpoints are not part of ``sync``: copy each run's
``checkpoint/learner_group/learner/rl_module`` from the cluster into the synced run
folder as ``rl_module`` first (scp). Writes ``out/retrain_check.csv``.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).parent / "out"
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.evaluation import comparison, results  # noqa: E402

MIRROR = ROOT / "runs" / "@taltech"
RUNS = {
    "a": ("retrain_check_ab", "ppo_dtde_s0_a"),
    "b": ("retrain_check_ab", "ppo_dtde_s0_b"),
    "c": ("retrain_check_c", "ppo_dtde_s0_c"),
}
if "--test" in sys.argv:  # the test profile's runs, to check this script
    RUNS = {k: (e + "--test", n) for k, (e, n) in RUNS.items()}
PAIRS = [("a", "b"), ("a", "c")]
HELDOUT = ["vti_after_fees", "vti", "team_money", "fees", "hours_over_limit"]


def folder(run: str) -> Path:
    experiment, name = RUNS[run]
    return MIRROR / experiment / name


def weights(run: str) -> dict[str, np.ndarray]:
    """Every tensor of every module of the run's final checkpoint, by
    ``<module>/<tensor>``."""
    from ray.rllib.core.rl_module.multi_rl_module import MultiRLModule

    modules = MultiRLModule.from_checkpoint(str((folder(run) / "rl_module").resolve()))
    found = {}

    for module_id in sorted(modules.keys()):
        for tensor, value in modules[module_id].state_dict().items():
            found[f"{module_id}/{tensor}"] = value.detach().cpu().numpy()

    return found


def compare_weights(x: str, y: str) -> dict:
    wx, wy = weights(x), weights(y)

    if set(wx) != set(wy):
        raise SystemExit(f"{x} and {y} have different tensors")
    diffs = {k: float(np.max(np.abs(wx[k] - wy[k]))) for k in wx}
    per_module = pd.Series(diffs).groupby(lambda k: k.split("/")[0]).max()
    total = sum(v.size for v in wx.values())

    return {
        "weights_tensors": len(wx),
        "weights_parameters": total,
        "weights_identical": all(np.array_equal(wx[k], wy[k]) for k in wx),
        "weights_max_abs_diff": max(diffs.values()),
        "weights_module_max_diff_min": float(per_module.min()),
        "weights_module_max_diff_max": float(per_module.max()),
        "weights_relative_l2": float(
            np.sqrt(sum(((wx[k] - wy[k]) ** 2).sum() for k in wx))
            / np.sqrt(sum((wx[k] ** 2).sum() for k in wx))
        ),
    }


def compare_metrics(x: str, y: str) -> dict:
    mx = pd.read_csv(folder(x) / "metrics.csv")
    my = pd.read_csv(folder(y) / "metrics.csv")
    timing = [c for c in mx if c.endswith("_s") or "_s_" in c or c.endswith("_s_mean")]
    timing += [c for c in mx if "elapsed" in c or "per_train_s" in c or "time" in c]
    columns = [
        c
        for c in mx.columns
        if c in my.columns and c not in timing and pd.api.types.is_numeric_dtype(mx[c])
    ]
    n = min(len(mx), len(my))
    a, b = mx[columns].iloc[:n].to_numpy(float), my[columns].iloc[:n].to_numpy(float)
    differs = ~np.isclose(a, b, rtol=0, atol=0, equal_nan=True)
    rows_differ = np.where(differs.any(axis=1))[0]
    first = int(mx.iteration.iloc[rows_differ[0]]) if len(rows_differ) else None
    team = (mx.team_return_mean.iloc[:n] - my.team_return_mean.iloc[:n]).abs()

    return {
        "metrics_iterations": n,
        "metrics_columns": len(columns),
        "metrics_identical": not differs.any(),
        "metrics_first_iteration_differing": first,
        "metrics_team_return_max_abs_diff": float(team.max()),
        "metrics_team_return_last_x": float(mx.team_return_mean.iloc[n - 1]),
        "metrics_team_return_last_y": float(my.team_return_mean.iloc[n - 1]),
    }


def compare_validation(x: str, y: str) -> dict:
    vx = pd.read_csv(folder(x) / "validation.csv")
    vy = pd.read_csv(folder(y) / "validation.csv")
    row = {}

    last = int(vx.env_steps.max())

    for steps in (0, last):
        tx = vx[(vx.env_steps == steps) & (vx.policy == "trained")].iloc[0]
        ty = vy[(vy.env_steps == steps) & (vy.policy == "trained")].iloc[0]
        participants = [c for c in vx if c.startswith("return/")]
        row[f"val{steps // 1000}k_team_x"] = float(tx.team_return_mean)
        row[f"val{steps // 1000}k_team_y"] = float(ty.team_return_mean)
        row[f"val{steps // 1000}k_participant_max_abs_diff"] = float(
            max(abs(tx[c] - ty[c]) for c in participants)
        )

    sx, sy = results.validation_scores(folder(x)), results.validation_scores(folder(y))

    for name, scores in (("x", sx), ("y", sy)):
        part = scores[
            (scores.period == "all")
            & (scores.policy == "trained")
            & (scores.env_steps == last)
        ]
        row[f"val{last // 1000}k_vti_after_fees_{name}"] = float(part.vti_after_fees.iloc[0])

    return row


def heldout() -> pd.DataFrame:
    refs = results.find_runs()
    arms = [
        comparison.Arm.of(run, refs, [experiment], run, "dtde")
        for run, (experiment, _) in RUNS.items()
    ]
    found = comparison.Comparison.load(arms, periods=False)
    trained = found.runs[found.runs.policy == "trained"]

    return trained.set_index("arm")[[c for c in HELDOUT if c in trained]]


def node(run: str) -> dict:
    import json

    record = json.loads((folder(run) / "run.json").read_text(encoding="utf-8"))

    return {"duration_s": record.get("duration_s"), "git": record.get("git")}


def main() -> None:
    test = heldout()
    rows = []

    for x, y in PAIRS:
        row = {"pair": f"{x} vs {y}"}
        row |= compare_weights(x, y)
        row |= compare_metrics(x, y)
        row |= compare_validation(x, y)

        for indicator in test.columns:
            row[f"test_{indicator}_x"] = float(test.loc[x, indicator])
            row[f"test_{indicator}_y"] = float(test.loc[y, indicator])
            row[f"test_{indicator}_abs_diff"] = abs(
                float(test.loc[x, indicator]) - float(test.loc[y, indicator])
            )
        rows.append(row)

    table = pd.DataFrame(rows).set_index("pair").T
    OUT.mkdir(exist_ok=True)
    table.to_csv(OUT / "retrain_check.csv")
    pd.set_option("display.max_rows", 200)
    print(table.to_string())

    for run in RUNS:
        print(run, node(run))


if __name__ == "__main__":
    main()
