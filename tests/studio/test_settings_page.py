"""The Studio's workspace folder: where it is, and the Settings card that shows it."""

from __future__ import annotations


from studio.adapters import workspace


def test_the_workspace_is_studio_in_the_repository(monkeypatch):
    monkeypatch.delenv("MARLEM_HOME", raising=False)
    monkeypatch.setattr(workspace.machine, "get", lambda key, default=None: default)

    assert workspace.default_home() == workspace.ROOT / ".studio"
    assert (workspace.ROOT / "core").is_dir()
    assert workspace.home_source() == "default"


def test_marlem_home_puts_it_elsewhere(monkeypatch, tmp_path):
    monkeypatch.setenv("MARLEM_HOME", str(tmp_path))

    assert workspace.default_home() == tmp_path
    assert workspace.home_source() == "environment"
