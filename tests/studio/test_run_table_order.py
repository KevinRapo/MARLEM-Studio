"""The run table's order by arm keeps an arm's runs together, seed by seed."""

from __future__ import annotations

import pandas as pd

from studio.components.run_table import by_arm


def _run(experiment: str, variant: str, seed: int) -> dict:
    return dict(
        target="taltech",
        experiment=experiment,
        algorithm="ppo",
        paradigm="dtde",
        variant=variant,
        seed=seed,
        key=f"{experiment}/{variant}_s{seed}",
    )


def test_an_arm_split_over_two_experiments_comes_together():
    table = pd.DataFrame(
        [
            _run("base_step2_at1920000", "lr1e3", 0),
            _run("base_step2_at1920000", "lr1e3", 1),
            _run("sec_e2_lr3e4", "salazar_lr3e4", 1),
            _run("sec_e2_lr3e4", "salazar_lr3e4", 0),
            _run("thesis_base_at1920000", "lr1e3", 3),
        ]
    )

    found = by_arm(table)

    assert list(found.variant) == ["lr1e3"] * 3 + ["salazar_lr3e4"] * 2
    assert list(found.seed) == [0, 1, 3, 0, 1]


def test_a_table_without_the_arm_fields_keeps_its_order():
    table = pd.DataFrame({"key": ["b", "a"]})

    assert list(by_arm(table).key) == ["b", "a"]
