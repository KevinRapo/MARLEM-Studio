"""A run's references, computed once and stored in its folder.

The VTI measures a run against references the policy never played: the ceiling and
the non-P2P reference of its test days, both with the market's power flow
(``ceiling.references``), and each validation day's own programs
(``ceiling.day_references``). They take about a minute per scenario (1,344 power
flows for 28 test days), so they are computed where the run is evaluated and saved
next to its tables, and the readers (``results.py``) only read them:

    <run>/references/references.json     what they were computed from (``key``)
    <run>/references/heldout_*.csv        the test days' references
    <run>/references/validation_*.csv     the validation days' references

CSV like the run's other tables; each table's index is written as its first columns
(``index`` in the record names them) and the numbers read back exactly
(``float_precision="round_trip"``).

A stored reference is used while the files it was computed from are unchanged
(their size and time, the ``stamp``), or, when they changed, while their ``key``
(``ceiling.reference_key``: the scenario, the days' profiles and tariffs, the
batteries' start) is the one stored; otherwise the reader computes it as before.
Neither covers the code: after a change to how references are computed, store them
again (``--force``).

    python -m core.evaluation.references <folder> ...           store what is missing
    python -m core.evaluation.references <folder> ... --force   store again

A folder is a run or an experiment (every run in it). The run's job stores them at
the end of its evaluation (``core/runner/launch.py``); runs from before then are
filled in with the command. Runs that share a key (the seeds and arms of one
scenario and set of days) share one computation.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from core.evaluation import results
from core.files import write_json

FOLDER = "references"
RECORD = "references.json"
# The parts of each kind, as ``ceiling.References`` and ``day_references`` give them
HELDOUT = ("ceiling", "alone", "alone_team", "day_ceiling", "day_alone")
VALIDATION = ("day_ceiling", "day_alone")


# --------------------------------------------------------------------------------------
# What a run's tables give: the inputs, their files' stamp and their key
# --------------------------------------------------------------------------------------
# The files each kind is computed from
SOURCES = {
    "heldout": ("heldout_agent_steps", "heldout_steps", "scenario", "experiment"),
    "validation": ("validation_agent_steps", "validation_steps", "scenario"),
}


def stamp(folder: Path, kind: str) -> list:
    """The size and time of the files ``kind`` is computed from (0 for a missing
    one): unchanged files give the same references, without reading them."""
    found = []

    for name in SOURCES[kind]:
        if name in ("scenario", "experiment"):
            path = Path(folder) / f"{name}.json"
        else:
            path = results._table_path(Path(folder), name)

        try:
            info = path.stat()
            found.append([name, info.st_size, info.st_mtime_ns])
        except OSError:
            found.append([name, 0, 0])

    return found


def heldout_inputs(folder: Path) -> Optional[tuple]:
    """``(agent_steps, steps, scenario, daily)`` of the run's test days, as the
    readers use them, or None without the tables or the scenario."""
    tables = results._held_out(folder)
    scenario = results._scenario(folder)

    if tables[3] is None or tables[2] is None or not scenario:
        return None

    return tables[3], tables[2], scenario, results._daily(folder)


def validation_inputs(folder: Path) -> Optional[tuple]:
    """``(agent_steps, steps, scenario)`` of the run's validation days, or None."""
    steps = results._table(results._table_path(folder, "validation_steps"))
    agent_steps = results._table(results._table_path(folder, "validation_agent_steps"))
    scenario = results._scenario(folder)

    if steps is None or agent_steps is None or not scenario:
        return None

    return agent_steps, steps, scenario


def heldout_key(inputs: Optional[tuple]) -> Optional[str]:
    from core.market.ceiling import reference_key  # scipy, only when used

    return reference_key(*inputs) if inputs else None


def validation_key(inputs: Optional[tuple]) -> Optional[str]:
    """The validation days' key: every day its own horizon (``keep_end`` off)."""
    from core.market.ceiling import reference_key

    return reference_key(*inputs, daily=True) if inputs else None


# --------------------------------------------------------------------------------------
# Reading what is stored
# --------------------------------------------------------------------------------------
def _record(folder: Path) -> dict:
    path = Path(folder) / FOLDER / RECORD

    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _parts(folder: Path, kind: str, names: tuple, key: Optional[str]) -> Optional[list]:
    """The stored parts of ``kind``: for ``key``, or without it while the files
    they were computed from are unchanged; a part stored as missing is None."""
    record = _record(folder).get(kind)

    if not record:
        return None

    if key is None and record.get("stamp") != stamp(folder, kind):
        return None

    if key is not None and record.get("key") != key:
        return None

    found = []

    for name in names:
        path = Path(folder) / FOLDER / f"{kind}_{name}.csv"

        if name in record.get("missing", []):
            found.append(None)
        elif path.is_file():
            found.append(_read(path, record.get("index", {}).get(name, [None])))
        else:
            return None

    return found


def _read(path: Path, index: list) -> pd.DataFrame:
    """A stored part, its first ``len(index)`` columns its index, named ``index``."""
    part = pd.read_csv(
        path, index_col=list(range(len(index))), float_precision="round_trip"
    )
    part.index.names = index

    return part


def saved_heldout(folder: Path, key: Optional[str] = None) -> Optional[Any]:
    """The run's stored test-day references (``ceiling.References``) for ``key``
    (without: for its unchanged files), or None."""
    from core.market.ceiling import References

    found = _parts(folder, "heldout", HELDOUT, key)

    if found is None:
        return None

    return References(found[0], found[1], found[2], (found[3], found[4]))


def saved_validation(folder: Path, key: Optional[str] = None) -> Optional[tuple]:
    """The run's stored validation-day references ``(ceiling, alone)`` for ``key``
    (without: for its unchanged files), or None."""
    found = _parts(folder, "validation", VALIDATION, key)

    return None if found is None else (found[0], found[1])


# --------------------------------------------------------------------------------------
# Storing
# --------------------------------------------------------------------------------------
def _write(folder: Path, kind: str, names: tuple, parts: list, key: str) -> None:
    """Write the parts, then the record that names them (last, so a record always
    describes files that are complete)."""
    place = Path(folder) / FOLDER
    place.mkdir(exist_ok=True)
    missing, index = [], {}

    for name, part in zip(names, parts):
        if part is None:
            missing.append(name)
            continue

        index[name] = list(part.index.names)  # None: an unnamed index
        labels = [
            n if n is not None else f"index_{i}" for i, n in enumerate(index[name])
        ]
        part.to_csv(place / f"{kind}_{name}.csv", index_label=labels)

    record = _record(folder)
    record[kind] = {
        "key": key,
        "stamp": stamp(folder, kind),
        "missing": missing,
        "index": index,
        "written": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    write_json(place / RECORD, record)


def store(folder: Path, force: bool = False, shared: Optional[dict] = None) -> dict:
    """Compute the run's references that are not stored for its current key (all
    with ``force``) and store them. ``shared`` (key -> parts) lets runs with the same
    key share one computation.

    Returns:
        Per kind, ``"stored"``, ``"kept"`` (already stored for this key) or
        ``"none"`` (the run lacks the tables).
    """
    from core.market.ceiling import day_references, references

    folder, shared = Path(folder), {} if shared is None else shared
    done = {}

    inputs = heldout_inputs(folder)
    key = heldout_key(inputs)

    if key is None:
        done["heldout"] = "none"
    elif not force and saved_heldout(folder, key) is not None:
        done["heldout"] = "kept"
    else:
        if ("heldout", key) not in shared:
            agent_steps, steps, scenario, daily = inputs
            found = references(agent_steps, steps, scenario, daily=daily)
            shared[("heldout", key)] = [*found[:3], *found.by_day]

        _write(folder, "heldout", HELDOUT, shared[("heldout", key)], key)
        done["heldout"] = "stored"

    inputs = validation_inputs(folder)
    key = validation_key(inputs)

    if key is None:
        done["validation"] = "none"
    elif not force and saved_validation(folder, key) is not None:
        done["validation"] = "kept"
    else:
        if ("validation", key) not in shared:
            shared[("validation", key)] = list(day_references(*inputs, keep_end=False))

        _write(folder, "validation", VALIDATION, shared[("validation", key)], key)
        done["validation"] = "stored"

    return done


def run_folders(folder: Path) -> list[Path]:
    """The runs in ``folder``: itself, if it is a run, else the runs in it."""
    folder = Path(folder)

    if (folder / "run.json").is_file():
        return [folder]

    return sorted(p for p in folder.iterdir() if (p / "run.json").is_file())


def main(argv: Optional[list[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folders", nargs="+", type=Path, help="runs or experiments")
    parser.add_argument("--force", action="store_true", help="store again")
    args = parser.parse_args(argv)
    shared: dict = {}

    for folder in args.folders:
        for run in run_folders(folder):
            started = time.perf_counter()
            done = store(run, args.force, shared)
            took = time.perf_counter() - started
            print(f"{run}: {done} ({took:.1f} s)", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
