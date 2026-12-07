"""Where the Studio keeps its data: the network cache, the scenario and the
experiment being worked on, and per-browser state.

The workspace is the git-ignored folder ``.studio`` in the repository, next to
``runs/``, so a checkout holds everything of its own and its cache matches its code.
The setting ``MARLEM_HOME`` (the environment or ``.env``, see ``core/settings.py``)
puts it elsewhere; the tests use that.

    <home>/cache/networks/   built networks, so they open at once
    <home>/scenarios/        the scenario the Studio edits (current.json) and the
                             saved file it came from (origin.json)
    <home>/experiments/      the experiment the Studio prepares (selected.json)
    <home>/studio-state/     the Studio's per-browser state
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from core import settings as machine

ROOT = Path(__file__).resolve().parents[2]


# --------------------------------------------------------------------------------------
# Where the workspace is
# --------------------------------------------------------------------------------------
def built_in_home() -> Path:
    """The workspace folder when ``MARLEM_HOME`` is not set: ``<repo>/.studio``."""
    return ROOT / ".studio"


def home_source() -> str:
    """What chose the workspace: "environment" (``MARLEM_HOME``) or "default"."""
    return "environment" if machine.get("MARLEM_HOME") else "default"


def default_home() -> Path:
    """The workspace folder in use: ``MARLEM_HOME``, else ``<repo>/.studio``."""
    home = machine.get("MARLEM_HOME")

    if home:
        return Path(home).expanduser()

    return built_in_home()


def is_synced_folder(path: Path) -> bool:
    """True inside OneDrive (or a folder it syncs), where the cache should not live."""
    resolved = Path(path).expanduser().resolve()
    roots = [os.environ.get(k) for k in ("OneDrive", "OneDriveConsumer")]

    for root in filter(None, roots):
        if resolved.is_relative_to(Path(root).resolve()):
            return True

    return any(
        part.lower() == "onedrive" or part.lower().startswith("onedrive - ")
        for part in resolved.parts
    )


# --------------------------------------------------------------------------------------
# The workspace and its folders
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Workspace:
    """The workspace folder and its subfolders.

    Attributes:
        home: The workspace folder.
    """

    home: Path

    @classmethod
    def default(cls) -> Workspace:
        """The workspace in use (``default_home()``)."""
        return cls(default_home())

    @property
    def network_cache(self) -> Path:
        """``<home>/cache/networks``: built networks, so they open at once."""
        return self.home / "cache" / "networks"

    @property
    def experiment_file(self) -> Path:
        """``<home>/experiments/selected.json``: the experiment the Studio prepares."""
        return self.home / "experiments" / "selected.json"

    @property
    def scenario_file(self) -> Path:
        """``<home>/scenarios/current.json``: the scenario the Studio edits."""
        return self.home / "scenarios" / "current.json"
