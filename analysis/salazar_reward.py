"""Why the Salazar reward fails on this market (thesis §6.7.3 and §7, E2).

Reads the recorded test days of E2 (DTDE, paper observation, Salazar reward, lr 1e-3,
1.92M steps) and of the base arm (the same with the bill reward), five seeds each, and
writes:

    out/salazar_reward_terms.csv    the reward and each recorded term per agent-step,
                                    mean over the five runs, trained policy and rule
    out/salazar_reward_corr.csv     each term's correlation with the household's money
                                    (``bill``, positive for net earnings), and that of
                                    a least-squares fit of the money on the terms
    out/salazar_reward_owners.csv   the five battery owners (none has PV): their money,
                                    what they buy from the DSO, trade with one another
                                    and at what price, per arm

The correlations use the trained policy's records only, pooled over the five runs, at
two levels: per agent-step and per household and day (the terms summed over the day).
A term that is not computed at a step (``NaN``: the components are not computed when
the agent places no order, the no-trade penalty only then) counts as 0, its value in
the reward. The fit uses the terms that carry a weight or a constant of their own:
the five base components and the two penalties (DSO and no-trade); the cooperation
boost is a function of the base components, and the demand penalty is not used.

    python analysis/salazar_reward.py

Result (25 Nov 2026), trained policy: the terms correlate with the money from -0.20 to
+0.21 per agent-step and household-day; the fit reaches 0.24 per agent-step and 0.31
per household and day. The battery owners trade 3 843 kWh with one another at EUR
0.26/kWh (bill: 5 kWh at EUR 0.10).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).parent / "out"
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.evaluation import results  # noqa: E402

# The runs, cut at the budget (analysis/heldout_at.py), as in analysis/thesis_results.py
ARMS = {
    "salazar": ("thesis_e2_at1920000",),
    "bill": ("base_step2_at1920000", "thesis_base_at1920000"),
}
RATE = "lr1e3"  # base_step2 also holds the lr 3e-4 runs
OWNERS = ["P2", "P4", "P6", "P10", "P13"]  # the battery owners of 1-LV-rural1--2-sw
NIGHT = 6  # steps 0-5: midnight to 6 am
TERMS = [
    "reward_grid",
    "reward_resource",
    "reward_trading",
    "reward_stability",
    "reward_economic",
    "reward_boost",
    "reward_dso_penalty",
    "reward_no_trades",
]
FITTED = [t for t in TERMS if t != "reward_boost"]
LEVELS = {"agent-step": ["run", "day", "step", "agent"], "household-day": ["run", "day", "agent"]}


def _folders(arm: str) -> list[Path]:
    found = [
        r.folder
        for r in results.find_runs()
        if r.experiment.split("/")[-1] in ARMS[arm] and (arm == "salazar" or RATE in r.run)
    ]

    if len(found) != 5:
        raise SystemExit(f"{arm}: {len(found)} runs, expected 5")

    return sorted(found)


def _steps(arm: str) -> pd.DataFrame:
    frames = []

    for i, folder in enumerate(_folders(arm)):
        steps = pd.read_csv(folder / "heldout_agent_steps.csv")
        steps["run"] = i
        frames.append(steps)

    steps = pd.concat(frames, ignore_index=True)
    steps[TERMS] = steps[TERMS].fillna(0.0)
    return steps


def terms(steps: pd.DataFrame) -> pd.DataFrame:
    per_run = steps.groupby(["policy", "run"])[["reward", *TERMS, "bill"]].mean()
    return per_run.groupby("policy").mean()


def correlations(steps: pd.DataFrame) -> pd.DataFrame:
    trained = steps[steps.policy == "trained"]
    rows = []

    for level, keys in LEVELS.items():
        summed = trained.groupby(keys)[[*TERMS, "bill"]].sum()

        for term in TERMS:
            rows.append(dict(level=level, term=term, r=summed[term].corr(summed.bill)))

        x = np.column_stack([summed[FITTED].to_numpy(), np.ones(len(summed))])
        y = summed.bill.to_numpy()
        beta, *_ = np.linalg.lstsq(x, y, rcond=None)
        rows.append(dict(level=level, term="fit", r=np.corrcoef(x @ beta, y)[0, 1]))

    return pd.DataFrame(rows)


def owners(arm: str) -> pd.DataFrame:
    rows = []

    for folder in _folders(arm):
        steps = pd.read_csv(folder / "heldout_agent_steps.csv")
        steps = steps[steps.policy == "trained"]
        own = steps[steps.agent.isin(OWNERS)]
        dso = own.bought_kwh - own.peer_bought_kwh
        trades = pd.read_csv(folder / "heldout_trades.csv.gz")
        trades = trades[(trades.policy == "trained") & (trades.stage < 3)]  # peer trades
        between = trades[trades.buyer.isin(OWNERS) & trades.seller.isin(OWNERS)]
        bought = trades[trades.buyer.isin(OWNERS)]
        rows.append(
            dict(
                arm=arm,
                run=folder.name,
                owners_money=own.bill.sum(),
                owners_dso_kwh=dso.sum(),
                owners_dso_night_kwh=dso[own.step < NIGHT].sum(),
                between_owners_kwh=between.kwh.sum(),
                between_owners_price=(between.price * between.kwh).sum() / between.kwh.sum(),
                owners_peer_bought_kwh=bought.kwh.sum(),
                owners_peer_buy_price=(bought.price * bought.kwh).sum() / bought.kwh.sum(),
                untraded_export_kwh=steps.deferred_supply_kwh.sum(),
            )
        )

    return pd.DataFrame(rows)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    steps = _steps("salazar")
    table = terms(steps)
    table.to_csv(OUT / "salazar_reward_terms.csv")
    corr = correlations(steps)
    corr.to_csv(OUT / "salazar_reward_corr.csv", index=False)
    own = pd.concat([owners("salazar"), owners("bill")], ignore_index=True)
    own.to_csv(OUT / "salazar_reward_owners.csv", index=False)

    print(table.round(2).T.to_string())
    print(corr.pivot(index="term", columns="level", values="r").round(3).to_string())
    print(own.groupby("arm").mean(numeric_only=True).round(3).T.to_string())


if __name__ == "__main__":
    main()
