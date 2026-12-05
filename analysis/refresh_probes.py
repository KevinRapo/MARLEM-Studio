"""Run the short probe protocol with a thesis experiment's PPO settings.

Uses the existing probe trainer and scoring unchanged. The probe's discount and
small environment replace the market's; its budget is four times the original
probe budget (12k--96k steps). Sampling stays in the driver for these small tasks.

Example (one SLURM array task per run, seeds 0--2)::

    python analysis/refresh_probes.py --seeds 0 1 2 --count
    python analysis/refresh_probes.py --seeds 0 1 2 --index 0

Without --index, score one seed with --seed. Existing completed runs are reused.
Choose a new --label for another code version so earlier evidence is preserved.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYTHONHASHSEED", "0")

from core.rl.scripts import probe_check, probe_ppo  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", default="config/experiments/thesis_base.json")
    parser.add_argument("--variant", default="lr1e3")
    parser.add_argument("--label", default="refresh_20261202_lr1e3")
    args, remaining = parser.parse_known_args()
    spec = json.loads((ROOT / args.source).read_text(encoding="utf-8"))
    variant = spec.get("variants", {})[args.variant]
    training = spec["training"]["ppo"] | variant.get("training", {}).get("ppo", {})
    model = spec.get("model", {}) | variant.get("model", {})
    probe_check.PRESETS[args.label] = {
        "model": model,
        "training": training,
        "budget_scale": 4.0,
    }
    sys.argv = [sys.argv[0], "--preset", args.label, *remaining]
    return probe_ppo.main()


if __name__ == "__main__":
    sys.exit(main())
