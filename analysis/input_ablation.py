"""What the base policies act on: their inputs replaced at evaluation (thesis §7, E1).

The base arm's five runs (DTDE, paper observation, bill reward, lr 1e-3, 1.92M steps)
play the 28 test days again, greedy as in the held-out evaluation, with one group of
the actor's inputs replaced. The market plays as always; only what the actor reads
changes:

    unmodified     the replay as recorded: must reproduce the thesis's numbers per seed
    kpi_mean       the 10 KPI inputs at their mean over the unmodified replay's inputs
                   (pooled over agents, steps and days): the KPIs carry no information
    kpi_shuffled   the KPI inputs of a random other (day, step) of that replay: their
                   values kept, their link to the current state broken (a state the
                   policy never saw, e.g. midday KPIs at 1 am, so it overstates)
    market_mean    as kpi_mean, for the 12 market signals that ``agent_market`` adds
                   over ``agent`` (``MARKET_OBS`` without ``PUBLIC_OBS``): the control

    python analysis/input_ablation.py play [processes]
    python analysis/input_ablation.py score

``play`` needs each run's policy at 1.92M steps, which the sync leaves on the cluster
(``core/runner/remote.py``, ``PULL_SKIP``): copy the cluster's
``runs/<experiment>/<run>/checkpoints/1920000.0`` of the five runs to
``runs/input_ablation/checkpoints/<run>/`` (8.4 MB each). The run records are the
mirror's ``<experiment>_at1920000`` folders. It writes
``runs/input_ablation/<condition>/<run>`` (the records and the held-out tables, so
``core.evaluation.results`` reads each condition as an experiment), and per run the
unmodified inputs (``inputs_<run>.npz``) and how far each change moves the actions
(``actions_<run>.json``).

``score`` scores the conditions as the thesis does (``comparison.Comparison``: the
VTI after fees and team money over the 28 test days, each run against its own
references) and writes ``out/input_ablation_vti.csv``, ``_money.csv`` (per seed and
condition), ``_actions.csv`` (the action changes) and ``_inputs.csv`` (each replaced
input as the actor sees it, scaled).

Result (22 Nov 2026), the VTI after fees: kpi_mean 0.500 against 0.501 unmodified
(change per seed −0.055 to +0.036), although about 11 % of the agent-steps change
side; the change from unmodified is −0.063 on average for kpi_shuffled and −0.223 for
market_mean (−0.17 to −0.25 per seed), negative in every seed.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).parent / "out"
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYTHONHASHSEED", "0")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from core.env.market_env import KPI_OBS, MARKET_OBS, PUBLIC_OBS  # noqa: E402
from core.evaluation import comparison, results  # noqa: E402
from core.runner.spec import runs_root  # noqa: E402

STEPS = 1_920_000
# The base arm at lr 1e-3 (analysis/thesis_results.py, SETS["lr1e3"]): run -> experiment
RUNS = {
    "ppo_dtde_s0_lr1e3": "base_step2",
    "ppo_dtde_s1_lr1e3": "base_step2",
    "ppo_dtde_s2_lr1e3": "base_step2",
    "ppo_dtde_s3_lr1e3": "thesis_base",
    "ppo_dtde_s4_lr1e3": "thesis_base",
}
CONDITIONS = ("unmodified", "kpi_mean", "kpi_shuffled", "market_mean")
MARKET_ONLY = tuple(name for name in MARKET_OBS if name not in PUBLIC_OBS)
SHUFFLE_SEED = 12345
HERE = runs_root() / "input_ablation"


# --------------------------------------------------------------------------------------
# Play
# --------------------------------------------------------------------------------------
class Recorder:
    """The policy with its input changed by ``change`` (``None``: unchanged); keeps
    every input it was given and every action, call by call."""

    def __init__(self, policy, change=None):
        self.policy, self.change = policy, change
        self.inputs, self.actions = [], []

    def __call__(self, obs: dict) -> dict:
        if self.change is not None:
            obs = self.change(obs)

        action = self.policy(obs)
        self.inputs.append({a: np.asarray(v, dtype=np.float32).copy() for a, v in obs.items()})
        self.actions.append(action)

        return action


def _parts(actions: list[dict], agents: list[str]) -> dict[str, np.ndarray]:
    """Side, partner, quantity and price as (calls, agents) arrays."""
    return {
        part: np.array(
            [[float(np.asarray(step[a][part]).reshape(-1)[0]) for a in agents]
             for step in actions]
        )
        for part in ("side", "partner", "quantity", "price")
    }


def _set(index: list[int], values: np.ndarray):
    """A change that sets the inputs at ``index`` to ``values`` for every agent."""

    def change(obs: dict) -> dict:
        out = {}

        for agent, v in obs.items():
            v = np.asarray(v, dtype=np.float32).copy()
            v[index] = values
            out[agent] = v

        return out

    return change


def _shuffled(index: list[int], inputs: np.ndarray, agents: list[str], seed: int):
    """A change that gives each agent the inputs at ``index`` of a random (day, step)
    of ``inputs`` (calls, agents, inputs); the current one is drawn with chance 1/calls."""
    rng = np.random.default_rng(seed)

    def change(obs: dict) -> dict:
        j = int(rng.integers(inputs.shape[0]))
        out = {}

        for i, agent in enumerate(agents):
            v = np.asarray(obs[agent], dtype=np.float32).copy()
            v[index] = inputs[j, i, index]
            out[agent] = v

        return out

    return change


def _records(run: str) -> Path:
    """The run's records: the mirror's ``<experiment>_at<STEPS>/<run>``."""
    experiment = f"{RUNS[run]}_at{STEPS}"

    for ref in results.find_runs():
        if ref.experiment == experiment and ref.run == run:
            return Path(ref.folder)

    raise SystemExit(f"{experiment}/{run}: not synced")


def play(run: str) -> str:
    """The four conditions of one run."""
    from ray.rllib.core.rl_module.multi_rl_module import MultiRLModule

    from core.rl import evaluation
    from core.rl.policy import Policy
    from core.rl.train import _load_class
    from core.runner.launch import heldout_env_config
    from core.runner.spec import Experiment

    source = _records(run)
    folder = HERE / "checkpoints" / run
    # named 1920000 or, by the runs of 17-18 Nov 2026, 1920000.0 (train.checkpoint_path)
    found = [folder / n for n in (str(STEPS), f"{float(STEPS)}") if (folder / n).exists()]

    if not found:
        raise SystemExit(f"{folder}: copy the checkpoint from the cluster first (docstring)")

    checkpoint = found[0]

    record = json.loads((source / "run.json").read_text(encoding="utf-8"))
    saved = json.loads((source / "experiment.json").read_text(encoding="utf-8"))
    experiment = Experiment.from_dict(saved, check_files=False)
    env_class = _load_class(record["env_class"])
    modules = MultiRLModule.from_checkpoint(str(checkpoint.resolve()))
    # train.load_policy, except the scenario: run.json names the cluster's path, the
    # run folder holds the same scenario
    env = env_class(record["env_config"] | {"scenario": str(source / "scenario.json")})
    policy = Policy(modules, record["paradigm"], env)
    agents, names = list(env.agents_id), list(env.obs_names)
    kpi = [names.index(n) for n in KPI_OBS]
    market = [names.index(n) for n in MARKET_ONLY]
    arm = experiment.arm(None)
    seeds = [seed for seed, _ in arm.heldout_episodes()]
    options = arm.heldout_options()

    def held_out(condition: str, change) -> Recorder:
        dest = HERE / condition / run
        dest.mkdir(parents=True, exist_ok=True)

        for path in source.iterdir():
            if path.is_file() and not path.name.startswith("heldout"):
                shutil.copy2(path, dest / path.name)

        config = heldout_env_config(experiment, dest, None, record)
        recorder = Recorder(policy, change)
        found = evaluation(
            env_class, config, {"trained": recorder}, seeds, options=options, by_step=True
        )

        for name, frame in (
            ("heldout", found.summary),
            ("heldout_agents", found.agents),
            ("heldout_episodes", found.episodes),
            ("heldout_steps", found.steps),
            ("heldout_agent_steps", found.agent_steps),
        ):
            frame.to_csv(dest / f"{name}.csv", index=False)

        for name, frame in found.tables.items():
            frame.to_csv(dest / f"heldout_{name}.csv.gz", index=False)

        return recorder

    base = held_out("unmodified", None)
    inputs = np.stack([np.stack([o[a] for a in agents]) for o in base.inputs])
    np.savez(HERE / f"inputs_{run}.npz", inputs=inputs, names=np.array(names),
             agents=np.array(agents))
    kpi_mean = inputs[:, :, kpi].mean(axis=(0, 1))
    market_mean = inputs[:, :, market].mean(axis=(0, 1))

    def changes(seed: int) -> dict:
        return {
            "kpi_mean": _set(kpi, kpi_mean),
            "kpi_shuffled": _shuffled(kpi, inputs, agents, seed),
            "market_mean": _set(market, market_mean),
        }

    played = {c: held_out(c, change) for c, change in changes(SHUFFLE_SEED).items()}

    # How far each change moves the actions: on the unmodified replay's own inputs
    # (the greedy policy is a function of its input), and along the condition's own
    # play, where the market's states have diverged
    before = _parts(base.actions, agents)
    moved = {}

    for condition, change in changes(SHUFFLE_SEED + 1).items():
        same = _parts([policy(change(o)) for o in base.inputs], agents)
        own = _parts(played[condition].actions, agents)
        moved[condition] = {
            "side_changed": float((before["side"] != same["side"]).mean()),
            "partner_changed": float((before["partner"] != same["partner"]).mean()),
            "quantity_change": float(np.abs(before["quantity"] - same["quantity"]).mean()),
            "price_change": float(np.abs(before["price"] - same["price"]).mean()),
            "played_side_changed": float((before["side"] != own["side"]).mean()),
            "played_quantity_change": float(
                np.abs(before["quantity"] - own["quantity"]).mean()
            ),
            "played_price_change": float(np.abs(before["price"] - own["price"]).mean()),
        }

    (HERE / f"actions_{run}.json").write_text(json.dumps(moved, indent=2))

    return run


def play_all(processes: int) -> None:
    HERE.mkdir(parents=True, exist_ok=True)

    with ProcessPoolExecutor(processes) as pool:
        for run in pool.map(play, RUNS):
            print(f"{run}: done", flush=True)


# --------------------------------------------------------------------------------------
# Score
# --------------------------------------------------------------------------------------
def _seed(path: Path) -> int:
    return int(path.stem.split("_s")[1].split("_")[0])


def score() -> None:
    refs = results.find_runs(where={"local": HERE})
    arms = [
        comparison.Arm(c, tuple(r for r in refs if r.experiment == c))
        for c in CONDITIONS
        if any(r.experiment == c for r in refs)
    ]
    runs = comparison.Comparison.load(arms).runs
    trained = runs[runs.policy == "trained"]
    OUT.mkdir(exist_ok=True)

    for value, name in (("vti_after_fees", "vti"), ("team_money", "money")):
        table = trained.pivot(index="seed", columns="arm", values=value)
        table = table[[c for c in CONDITIONS if c in table]]
        table.loc["mean"] = table.mean()
        table.to_csv(OUT / f"input_ablation_{name}.csv")
        print(f"\n{value}\n{table.round(4).to_string()}")

    moved = pd.DataFrame(
        [
            {"seed": _seed(path), "condition": c, **d}
            for path in sorted(HERE.glob("actions_*.json"))
            for c, d in json.loads(path.read_text()).items()
        ]
    )
    moved.to_csv(OUT / "input_ablation_actions.csv", index=False)
    print("\nactions moved, mean over seeds\n",
          moved.groupby("condition").mean(numeric_only=True).drop(columns="seed")
          .round(3).to_string())
    rows = []

    for path in sorted(HERE.glob("inputs_*.npz")):
        data = np.load(path)
        inputs, names = data["inputs"], list(data["names"])

        for name in (*KPI_OBS, *MARKET_ONLY):
            x = inputs[:, :, names.index(name)]
            rows.append({
                "seed": _seed(path),
                "input": name,
                "group": "kpi" if name in KPI_OBS else "market",
                "mean": x.mean(),
                "std": x.std(),
                "min": x.min(),
                "max": x.max(),
                "share_zero": float((x == 0).mean()),
                "share_at_clip": float((np.abs(x) >= 10.0 - 1e-6).mean()),
                "spread_across_agents": float(x.std(axis=1).mean()),
            })

    pd.DataFrame(rows).to_csv(OUT / "input_ablation_inputs.csv", index=False)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""

    if command == "play":
        play_all(int(sys.argv[2]) if len(sys.argv) > 2 else len(RUNS))
    elif command == "score":
        score()
    else:
        raise SystemExit(__doc__)
