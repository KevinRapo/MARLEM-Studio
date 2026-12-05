"""Probe 6: distinguish its optimal-value target from the final policy's value.

Read a refresh folder's checks and final distribution statistics, without Ray or
checkpoints. Probe 6 has constant observation and a one-step additive reward, so
the sampled policy's expected return is available analytically. A modal category
must be correct before its logged top probability can be used as its hit rate.
The probe's original pass/fail results are left unchanged.
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path


def clipped_square_error(mean: float, sigma: float, target: float) -> float:
    """E[(clip(X, -1, 1) - target)^2] for X ~ Normal(mean, sigma^2)."""
    a, b = (-1 - mean) / sigma, (1 - mean) / sigma
    cdf = lambda x: (1 + math.erf(x / math.sqrt(2))) / 2
    pdf = lambda x: math.exp(-x * x / 2) / math.sqrt(2 * math.pi)
    probability = cdf(b) - cdf(a)
    first = mean * probability + sigma * (pdf(a) - pdf(b))
    second = (
        (mean * mean + sigma * sigma) * probability
        + 2 * mean * sigma * (pdf(a) - pdf(b))
        + sigma * sigma * (a * pdf(a) - b * pdf(b))
    )
    tails = (-1 - target) ** 2 * cdf(a) + (1 - target) ** 2 * (1 - cdf(b))
    return tails + second - 2 * target * first + target * target * probability


def analyse(folder: Path) -> list[dict]:
    checks = list(csv.DictReader((folder / "checks.csv").open()))
    metrics = list(csv.DictReader((folder / "metrics.csv").open()))[-1]
    choices = [c for c in checks if c["output"].endswith(" choice")]
    if not choices or any(c["ok"] != "True" for c in choices):
        return []

    grouped = "value group" in {c["output"] for c in checks}
    returns = {}
    for check in checks:
        if not check["output"].endswith(" level"):
            continue
        _, agent, _ = check["output"].split()
        level = f"group/{agent}.level" if grouped else f"{agent}/level"
        choice = f"group/{agent}.choice" if grouped else f"{agent}/choice"
        error = clipped_square_error(
            float(metrics[f"{level}/mean"]),
            math.exp(float(metrics[f"{level}/log_std"])),
            float(check["expected"]),
        )
        returns[agent] = float(metrics[f"{choice}/top"]) + 1 - error

    result = []
    for check in checks:
        if not check["output"].startswith("value "):
            continue
        agent = check["output"].split()[1]
        expected = sum(returns.values()) if grouped else returns[agent]
        value = float(check["got"])
        result.append(
            {
                "run": folder.name,
                "critic": agent,
                "optimal_target": float(check["expected"]),
                "policy_return": expected,
                "value": value,
                "fit_error": value - expected,
                "optimality_gap": float(check["expected"]) - expected,
                "original_check_passed": check["ok"],
            }
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    rows = [
        row
        for folder in sorted(args.folder.glob("ppo_*_p6_s*"))
        if (folder / "checks.csv").exists()
        for row in analyse(folder)
    ]
    if not rows:
        raise SystemExit("No completed probe 6 runs with correct modal categories")
    output = args.folder / "value_expectations.csv"
    with output.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(output)
    for row in rows:
        if row["original_check_passed"] == "False":
            print(row)


if __name__ == "__main__":
    main()
