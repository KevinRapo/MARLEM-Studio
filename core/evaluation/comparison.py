"""Comparing arms of runs on their evaluation days (RP-7p): what the Studio's Compare
section, the notebooks and the thesis's tables show.

An **arm** is a set of runs that differ only in their training seed: one version of a
configuration. Runs are grouped into arms by **what they ran**, not by what they are
called: two runs are in one arm when their settings (``run_content``: the arm's saved
experiment and scenario, the algorithm, the paradigm, the budget evaluated) are the
same, whatever their experiment or variant name. What two arms differ in decides what
may be compared between them (RP-7q, ``SETTING_CLASSES``):

    learner, agent    the learner's settings, the observation and reward: everything
                      compares
    world             the scenario (prices, fees, PV, participants, network): the VTI
                      compares (each run against its own references), money, hours and
                      a seed-by-seed difference do not
    test              the test days or how they are played: refused (``run_totals``)
    validation        the validation days: Learning's curves do not compare

A **comparison** puts arms side by side on the same evaluation days:

    Arm(name, runs, content)         one arm: its name, runs (``RunRef``), settings
    arms_by_content(refs)            the runs that trained, grouped into arms by their
                                     settings
    differences(arms)                what the arms differ in, setting by setting
    Comparison.load(arms)            read the runs, total each over its days, check
    comparison.runs                  a row per arm, seed and policy: the totals
    comparison.table(indicators)     a row per arm, policy and indicator: the mean
                                     over seeds with a 95 % bootstrap interval
    comparison.paired(reference)     each arm minus a reference, seed by seed
    run_totals(days, periods)        the totals of one long day table (no files read)

**How a run is totalled.** A run's money, energy and hours are summed over its
evaluation days, its peaks are their highest, and the participants better off is the
mean daily count. The VTI is then a ratio of these sums (``indicators.py``): the
policy's money minus that of ``non_p2p``, over the ceiling's energy money minus that of
``non_p2p``, each run against its own references. With ``periods`` (a name per day,
from the runs' ``heldout_episodes``) the VTI is also given per period.

**The spread is over seeds** (RP-7b): a seed is one number, its total over the days;
an arm's interval is a 95 % percentile bootstrap of the mean over its seeds, and a
paired difference is taken seed by seed, with the same seeds on both sides.

**What a comparison refuses** (``ComparisonError``, naming the runs; never a silent
fix):

- runs whose evaluation days differ, or whose days do not all start from the initial
  state alike: the VTI's denominator changes with the days;
- an arm whose runs have different budgets (the environment steps of the policy
  evaluated), or one seed twice;
- a paired difference without the same seeds on both sides;
- a day with an indicator twice, or an indicator on some of a run's days but not all.

An indicator a policy has on none of its days stays undefined (NaN), not zero: the
ceiling has no money after fees, so no VTI after fees.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Mapping, Optional, Sequence

import numpy as np
import pandas as pd

from core.evaluation import results
from core.evaluation.results import RunRef
from core.market.indicators import CEILING, NON_P2P, TRAINED
from core.runner import registry

BOOTSTRAPS = 10_000
# How a run's day values become one number
SUMMED = (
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
)
HIGHEST = ("highest_trafo_loading", "highest_voltage", "highest_line_loading")
DAILY_MEAN = ("participants_better",)
# The columns of a run's totals that identify it
KEYS = ["arm", "seed", "policy"]


class ComparisonError(ValueError):
    """The runs cannot be compared as asked; the message says which and why."""


@dataclass(frozen=True)
class Arm:
    """One version of a configuration: its name, its runs (one per seed) and their
    settings (``run_content``; empty for an arm made by hand, ``Arm.of``)."""

    name: str
    runs: tuple[RunRef, ...]
    content: Mapping[str, str] = field(default_factory=dict, compare=False)

    def world(self) -> str:
        """The settings of class ``world`` as one text: arms with the same are played
        in the same world (empty without ``content``)."""
        found = {k: v for k, v in self.content.items() if setting_class(k) == "world"}

        return json.dumps(found, sort_keys=True)

    @classmethod
    def of(
        cls,
        name: str,
        refs: Sequence[RunRef],
        experiments: Sequence[str],
        variant: Optional[str] = None,
        paradigm: Optional[str] = None,
    ) -> "Arm":
        """The arm ``name``: the runs of ``refs`` in ``experiments`` with this
        ``variant`` and ``paradigm`` (as their run names say; None: any)."""
        picked = []

        for ref in refs:
            head = _name_parts(ref.run)

            if ref.experiment not in experiments or head is None:
                continue

            if variant is not None and head["variant"] != variant:
                continue

            if paradigm is not None and head["paradigm"] != paradigm:
                continue

            picked.append(ref)

        return cls(name, tuple(picked))


# --------------------------------------------------------------------------------------
# What a run ran: its settings, and their classes
# --------------------------------------------------------------------------------------
# The saved experiment's fields that say how a run was run, not what it ran (and
# ``scenario``, the file's name: its content is read from ``scenario.json``)
NOT_CONTENT = (
    "name",
    "description",
    "algorithms",
    "paradigms",
    "seeds",
    "variants",
    "scenario",
    "budget",
    "eval_points",
    "eval_episodes",
    "max_parallel",
    "resources",
    "torch_threads",
    "num_env_runners",
    "ray_thread_caps",
    "test",
)
# What a setting is, by its first part: what may differ between arms compared
SETTING_CLASSES = {
    "test_days": "test",
    "test_periods": "test",
    "heldout_carry": "test",
    "validation_periods": "validation",
    "env_config": "agent",
    "scenario": "world",
    "env": "world",
}
CLASS_ORDER = ("learner", "agent", "world", "test", "validation")


def setting_class(name: str) -> str:
    """The class of a setting of ``run_content``: ``learner`` (the algorithm, the
    paradigm, the budget, the training settings, the model, the training days),
    ``agent`` (the environment: observation, reward), ``world`` (the scenario),
    ``test`` (the test days and how they are played) or ``validation``."""
    return SETTING_CLASSES.get(name.split(".", 1)[0], "learner")


def _flat(prefix: str, value: object, into: dict[str, str]) -> None:
    """``value`` setting by setting, a dict's keys joined by dots."""
    if isinstance(value, dict) and value:
        for key, inner in value.items():
            _flat(f"{prefix}.{key}" if prefix else str(key), inner, into)
    else:
        into[prefix] = results._same(value).strip('"')


def run_content(result: results.RunResult) -> dict[str, str]:
    """What a run ran, setting by setting (``name -> text``): its algorithm, paradigm
    and the budget it was evaluated at (``run.json``), its arm's experiment
    (``experiment.json``, but what only says how it was run, ``NOT_CONTENT``) and its
    scenario (``scenario.json``, under ``scenario.``, without its name). A run saved
    without its arm's experiment is told apart by its variant's name."""
    settings = result.settings
    flat = {
        "algorithm": str(settings["algorithm"]),
        "paradigm": str(settings["paradigm"]),
        "budget": str(settings["budget"]),
    }
    spec = registry.read_json(result.ref.folder / "experiment.json")

    if spec:
        for key, value in spec.items():
            if key not in NOT_CONTENT:
                _flat(key, value, flat)
    else:
        flat["variant"] = str(settings["variant"])

    scenario = registry.read_json(result.ref.folder / "scenario.json")

    if not scenario and isinstance(settings.get("scenario"), dict):
        scenario = settings["scenario"]

    if scenario:
        _flat("scenario", {k: v for k, v in scenario.items() if k != "name"}, flat)

    return flat


def arms_by_content(refs: Sequence[RunRef]) -> list[Arm]:
    """``refs`` grouped into arms by what they ran (``run_content``), in the order of
    their first run. An arm is named by its runs' variant names and paradigm (the
    algorithm first when there are several); two arms that would share a name add
    their experiments.

    A run that never trained (no ``metrics.csv``: stopped before its first progress
    report) is in no arm: it has nothing to show, and left in, it would take a seed
    from the run that replaced it. A run still training is in its arm."""
    groups: dict[str, list] = {}

    for result in results.load_runs(refs):
        if not result.has("metrics"):
            continue

        content = run_content(result)
        key = json.dumps(content, sort_keys=True)
        groups.setdefault(key, [content, []])[1].append(result)

    several = len({c["algorithm"] for c, _ in groups.values()}) > 1
    named = []

    for content, runs in groups.values():
        variants = sorted({str(r.settings["variant"] or "base") for r in runs})
        parts = [content["algorithm"]] if several else []
        parts += [" / ".join(variants), content["paradigm"]]
        experiments = sorted({r.ref.experiment for r in runs})
        named.append((" ".join(parts), experiments, content, runs))

    counts = defaultdict(int)

    for name, *_ in named:
        counts[name] += 1

    arms = []

    for name, experiments, content, runs in named:
        if counts[name] > 1:
            name = f"{name} ({', '.join(experiments)})"

        arms.append(Arm(name, tuple(r.ref for r in runs), content))

    return arms


def _name_parts(run: str) -> Optional[dict]:
    """A run name's algorithm, paradigm, seed and variant (``spec.expand``), None if
    it is not one."""
    found = results._RUN_NAME.match(run)

    if found is None:
        return None

    variant = run[found.end() + 1 :] or None

    return {
        "algorithm": found["algorithm"],
        "paradigm": found["paradigm"],
        "seed": int(found["seed"]),
        "variant": variant,
    }


# --------------------------------------------------------------------------------------
# A run's totals over its days
# --------------------------------------------------------------------------------------
def run_totals(
    days: pd.DataFrame, periods: Optional[Mapping[str, str]] = None
) -> pd.DataFrame:
    """The totals of every run in ``days`` (the long table of
    ``results.day_indicators`` with an ``arm`` column): a row per arm, seed and
    policy, with the summed, highest and daily-mean indicators, ``vti``,
    ``vti_after_fees``, ``days`` and, with ``periods``, ``vti_after_fees_<period>``.
    Refuses (``ComparisonError``) duplicate or partly missing day values and runs on
    different days."""
    keys = KEYS + ["key"]
    doubled = days.duplicated(keys + ["day", "indicator"])

    if doubled.any():
        runs = sorted(days[doubled].key.unique())
        raise ComparisonError(f"an indicator appears twice on one day in {runs}")

    table = days.pivot(index=keys + ["day"], columns="indicator", values="value")
    _check_days(table)
    used = [c for c in (*SUMMED, *HIGHEST, *DAILY_MEAN) if c in table]
    groups = table.groupby(level=keys)
    count = groups.size()
    _check_complete(groups[used].count(), count)
    totals = pd.concat(
        [
            groups[[c for c in SUMMED if c in table]].sum(min_count=1),
            groups[[c for c in HIGHEST if c in table]].max(),
            groups[[c for c in DAILY_MEAN if c in table]].mean(),
        ],
        axis=1,
    )
    totals["days"] = count
    _check_references(totals)
    totals["vti"] = _vti(totals, "energy_money")
    totals["vti_after_fees"] = _vti(totals, "team_money")

    if periods:
        named = table.reset_index()
        named["period"] = named.day.map(periods)

        if named.period.isna().any():
            missing = sorted(named[named.period.isna()].day.unique())
            raise ComparisonError(f"days without a period: {missing}")

        money = named.groupby(keys + ["period"])[["energy_money", "team_money"]]
        money = money.sum(min_count=1)

        for name in dict.fromkeys(periods.values()):
            part = money.xs(name, level="period")
            totals[f"vti_after_fees_{name}"] = _vti(part, "team_money")

    return totals.reset_index()


def _check_days(table: pd.DataFrame) -> None:
    """Every run and policy has the same evaluation days."""
    played = table.reset_index().groupby(["key", "policy"]).day.agg(frozenset)

    if played.nunique() > 1:
        common = played.value_counts().index[0]
        odd = sorted({key for (key, _), d in played.items() if d != common})
        raise ComparisonError(
            f"the runs are not on the same evaluation days: {odd} differ from the "
            f"{len(common)} days of the others"
        )


def _check_complete(present: pd.DataFrame, count: pd.Series) -> None:
    """A totalled indicator is on all of a run's days or on none (then undefined):
    ``present`` counts its days per run and policy, ``count`` the run's days."""
    partial = present.ne(0) & present.lt(count, axis=0)

    if partial.any().any():
        where = partial.stack()
        where = where[where]
        found = sorted({f"{k[3]} ({k[2]}): {k[-1]}" for k in where.index})
        raise ComparisonError(f"an indicator is missing on some days: {found}")


def _check_references(totals: pd.DataFrame) -> None:
    """Every run has the energy money of both references, which the VTI divides by
    (a run from before the references, or one whose scenario cannot be read, has
    not)."""
    found = totals.reset_index()
    money = found.get("energy_money", pd.Series(np.nan, index=found.index))
    have = found[money.notna()].groupby("key").policy.agg(set)
    keys = sorted(found.key.unique())
    lacking = [k for k in keys if not {CEILING, NON_P2P} <= have.get(k, set())]

    if lacking:
        raise ComparisonError(
            f"runs without their references (ceiling, non_p2p): {lacking}"
        )


def _vti(totals: pd.DataFrame, money: str) -> pd.Series:
    """``money`` against each run's own references, before fees (``indicators.py``):
    (money - non_p2p) / (ceiling - non_p2p), on the energy money of the references.
    After fees (``team_money``), ``non_p2p`` has none: its own money after fees
    against its own money before fees is not a score."""
    by = [k for k in totals.index.names if k != "policy"]
    refs = totals["energy_money"].unstack("policy")
    floor = refs[NON_P2P].rename("floor")
    gap = (refs[CEILING] - refs[NON_P2P]).rename("gap")
    joined = totals[[money]].join(floor, on=by).join(gap, on=by)
    vti = (joined[money] - joined.floor) / joined.gap

    if money == "energy_money":
        return vti

    return vti.where(totals.index.get_level_values("policy") != NON_P2P)


# --------------------------------------------------------------------------------------
# The comparison
# --------------------------------------------------------------------------------------
def bootstrap(values: np.ndarray, seed: int = 0) -> tuple[float, float]:
    """A 95 % percentile interval of the mean of ``values`` (one per seed)."""
    rng = np.random.default_rng(seed)
    means = rng.choice(values, (BOOTSTRAPS, len(values))).mean(axis=1)

    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


@dataclass
class Comparison:
    """Arms side by side on the same evaluation days.

    Attributes:
        arms: The arms, in the order given.
        runs: A row per arm, seed and policy: the run's ``key``, the totals over the
            days (``run_totals``) and its ``budget``.
        days: The day values the totals are made of: a row per arm, seed, policy,
            run ``key``, ``day`` and ``indicator``, with ``value`` (None when the
            comparison was made from totals alone).
        periods: Each evaluation day's period, day -> name (``heldout_episodes``;
            empty when the runs name none).
    """

    arms: list[Arm]
    runs: pd.DataFrame
    days: Optional[pd.DataFrame] = None
    periods: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def load(cls, arms: Sequence[Arm], periods: bool = True) -> "Comparison":
        """Read the arms' runs and total them over their evaluation days; with
        ``periods``, also per named period of the evaluation (``heldout_episodes``).
        Refuses what ``run_totals`` refuses, an arm without runs, one seed twice in an
        arm, an arm with different budgets, and runs whose days differ in starting
        from the initial state."""
        arms = list(arms)
        frames, budgets, named = [], {}, {}
        daily = {}

        for arm in arms:
            if not arm.runs:
                raise ComparisonError(f"the arm {arm.name!r} has no runs")

            loaded = results.load_runs(arm.runs)
            seeds = [r.settings["seed"] for r in loaded]
            twice = sorted({s for s in seeds if seeds.count(s) > 1})

            if twice:
                raise ComparisonError(f"the arm {arm.name!r} has seed(s) {twice} twice")

            budget = {r.settings["budget"] for r in loaded}

            if len(budget) > 1:
                raise ComparisonError(
                    f"the arm {arm.name!r} mixes budgets {sorted(budget, key=str)}"
                )

            days = results.day_indicators(loaded)
            found = set(days.key) if not days.empty else set()
            missing = sorted(r.key for r in loaded if r.key not in found)

            if missing:
                raise ComparisonError(f"runs without an evaluation: {missing}")

            frames.append(days.assign(arm=arm.name))
            budgets[arm.name] = budget.pop()

            for result in loaded:
                daily[result.key] = results._daily(result.ref.folder)

                if periods:
                    named |= _periods(result)

        if len(set(daily.values())) > 1:
            odd = sorted(k for k, v in daily.items() if v != daily[next(iter(daily))])
            raise ComparisonError(
                f"the runs differ in whether every day starts from the initial state: {odd}"
            )

        days = pd.concat(frames, ignore_index=True)
        days = days[KEYS + ["key", "day", "indicator", "value"]]
        totals = run_totals(days, named)
        totals["budget"] = totals.arm.map(budgets)

        return cls(arms, totals, days, named)

    def per_day(self, indicator: str, policy: str = TRAINED) -> pd.DataFrame:
        """``indicator`` of ``policy`` on every evaluation day, the mean over each
        arm's seeds: a row per arm (in order), a column per day."""
        rows = self.days[
            (self.days.indicator == indicator) & (self.days.policy == policy)
        ]
        table = rows.groupby(["arm", "day"]).value.mean().unstack("day")

        return table.reindex([a.name for a in self.arms if a.name in table.index])

    def median_run(self, arm: str, indicator: str = "team_money") -> str:
        """The key of the arm's run whose trained ``indicator`` is the median of its
        seeds (the lower of the two middle ones for an even number): the run to look
        at in depth."""
        runs = self.runs[(self.runs.arm == arm) & (self.runs.policy == TRAINED)]
        ordered = runs.sort_values([indicator, "seed"])

        return str(ordered.key.iloc[(len(ordered) - 1) // 2])

    def table(self, indicators: Optional[Sequence[str]] = None) -> pd.DataFrame:
        """A row per arm, policy and indicator (default: every total): ``seeds``,
        ``mean``, the 95 % interval ``low`` and ``high`` over seeds (the trained
        policy only) and the seeds' ``values`` in seed order."""
        apart = (*KEYS, "key", "budget")
        indicators = indicators or [c for c in self.runs if c not in apart]
        rows = []

        for (arm, policy), part in self._groups():
            part = part.sort_values("seed")

            for name in indicators:
                values = part[name].to_numpy(dtype=float)
                row = {"arm": arm, "policy": policy, "indicator": name}
                row |= {"seeds": len(values), "mean": values.mean()}

                if policy == TRAINED and not np.isnan(values).any():
                    row["low"], row["high"] = bootstrap(values)

                row["values"] = values.tolist()
                rows.append(row)

        return pd.DataFrame(rows)

    def paired(
        self,
        reference: str,
        indicators: Sequence[str],
        policy: str = TRAINED,
    ) -> pd.DataFrame:
        """Each other arm's trained policy minus the arm ``reference``'s ``policy``
        (its trained one, or a reference it played such as ``net_position``), seed by
        seed: a row per arm and indicator with ``seeds``, ``mean``, ``low``, ``high``
        and the per-seed ``values``, and ``same_world``. An arm played in another world
        than the reference (``Arm.world``) has no difference (NaN): its seed is not the
        same draw of the same days. Refuses arms without the same seeds."""
        runs = self.runs.set_index(["arm", "policy", "seed"]).sort_index()
        base = runs.xs((reference, policy), level=("arm", "policy"))
        worlds = {arm.name: arm.world() for arm in self.arms}
        rows = []

        for arm in self.arms:
            if arm.name == reference:
                continue

            if worlds[arm.name] != worlds[reference]:
                nothing = {"seeds": 0, "mean": np.nan, "low": np.nan, "high": np.nan}
                rows += [
                    {"arm": arm.name, "indicator": name, "same_world": False}
                    | nothing
                    | {"values": []}
                    for name in indicators
                ]
                continue

            mine = runs.xs((arm.name, TRAINED), level=("arm", "policy"))

            if set(mine.index) != set(base.index):
                raise ComparisonError(
                    f"{arm.name!r} has seeds {sorted(mine.index)} and {reference!r} "
                    f"{sorted(base.index)}: a paired difference needs the same seeds"
                )

            for name in indicators:
                diff = (mine[name] - base.loc[mine.index, name]).to_numpy(float)
                low, high = bootstrap(diff)
                rows.append(
                    {
                        "arm": arm.name,
                        "indicator": name,
                        "seeds": len(diff),
                        "mean": diff.mean(),
                        "low": low,
                        "high": high,
                        "values": diff.tolist(),
                        "same_world": True,
                    }
                )

        return pd.DataFrame(rows)

    def worlds(self) -> dict[str, int]:
        """Each arm's world, numbered from 1 in the order the worlds first appear:
        arms with one number are played in the same world (``Arm.world``)."""
        found: dict[str, int] = {}
        numbers = {}

        for arm in self.arms:
            world = arm.world()
            numbers.setdefault(world, len(numbers) + 1)
            found[arm.name] = numbers[world]

        return found

    def _groups(self):
        """The runs by arm (in the arms' order) and policy."""
        order = {arm.name: i for i, arm in enumerate(self.arms)}
        runs = self.runs.assign(_order=self.runs.arm.map(order))

        for key, part in runs.sort_values(["_order", "policy"]).groupby(
            ["arm", "policy"], sort=False
        ):
            yield key, part.drop(columns="_order")


def _periods(result: results.RunResult) -> dict[str, str]:
    """A run's evaluation days and the period each belongs to (``heldout_episodes``),
    empty if the run has none."""
    episodes = result.table("heldout_episodes")

    if episodes is None or "period" not in episodes:
        return {}

    pairs = episodes[["day", "period"]].drop_duplicates()

    return dict(zip(pairs.day.astype(str), pairs.period.astype(str)))


# --------------------------------------------------------------------------------------
# What the arms differ in
# --------------------------------------------------------------------------------------
def differences(arms: Sequence[Arm]) -> pd.DataFrame:
    """What the arms differ in: a row per arm, a column per setting not the same in
    every arm (``Arm.content``), named ``<class> · <setting>`` (``setting_class``) and
    ordered by class. An arm without content shows nothing."""
    names = sorted({k for arm in arms for k in arm.content})
    differ = [n for n in names if len({arm.content.get(n) for arm in arms}) > 1]
    differ.sort(key=lambda n: (CLASS_ORDER.index(setting_class(n)), n))
    rows = []

    for arm in arms:
        row = {"arm": arm.name}
        row |= {
            f"{setting_class(n)} · {n}": arm.content.get(n, "not set") for n in differ
        }
        rows.append(row)

    return pd.DataFrame(rows)


def validation_alike(arms: Sequence[Arm]) -> bool:
    """Whether every arm was validated on the same days (its settings of class
    ``validation``), so that their validation curves compare."""
    seen = {
        json.dumps(
            {k: v for k, v in arm.content.items() if setting_class(k) == "validation"},
            sort_keys=True,
        )
        for arm in arms
    }

    return len(seen) <= 1


# --------------------------------------------------------------------------------------
# Learning: the arms over training, and what training cost
# --------------------------------------------------------------------------------------
def validation_curves(arms: Sequence[Arm]) -> pd.DataFrame:
    """Each run's trained policy on the validation days at every evaluation point
    (``results.validation_scores``, all validation days): a row per arm, seed and
    ``env_steps`` with ``vti``, ``vti_after_fees`` and ``team_money``. Runs without
    validation tables are left out (older runs evaluated on training days only)."""
    rows = []

    for arm in arms:
        for result in results.load_runs(arm.runs):
            scores = results.validation_scores(result.ref.folder)

            if scores is None:
                continue

            mine = scores[(scores.period == "all") & (scores.policy == TRAINED)]
            rows.append(
                mine.assign(arm=arm.name, seed=result.settings["seed"], key=result.key)
            )

    if not rows:
        return pd.DataFrame()

    return pd.concat(rows, ignore_index=True)


def costs(arms: Sequence[Arm]) -> pd.DataFrame:
    """What each arm's training cost: a row per arm with its ``runs``, the mean
    ``hours`` of a run (``run.json``'s ``duration_s``), the ``env_steps`` trained and
    the ``steps_per_s``. A run cut at a shorter budget keeps the record of the run it
    was cut from, so its hours are those of the full training."""
    rows = []

    for arm in arms:
        found = [registry.read_json(ref.folder / "run.json") or {} for ref in arm.runs]
        seconds = [r["duration_s"] for r in found if r.get("duration_s")]
        steps = [r["env_steps"] for r in found if r.get("duration_s")]
        row = {"arm": arm.name, "runs": len(arm.runs)}

        if seconds:
            row["hours"] = float(np.mean(seconds)) / 3600
            row["env_steps"] = float(np.mean(steps))
            row["steps_per_s"] = float(np.sum(steps) / np.sum(seconds))

        rows.append(row)

    return pd.DataFrame(rows)
