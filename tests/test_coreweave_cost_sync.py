"""A stale cost-copy registry cannot recreate a retired partial skill."""

import importlib.util
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cw_cost_sync", ROOT / "scripts/sync-cost-gates.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


@pytest.mark.parametrize("check", [False, True])
def test_missing_skill_stops_before_any_copy_or_directory_creation(tmp_path, monkeypatch, check):
    kept = tmp_path / "skills/coreweave-kept"
    kept.mkdir(parents=True)
    (kept / "SKILL.md").write_text("kept")
    target = kept / "references/cost-gate.md"
    target.parent.mkdir()
    target.write_text("retain this exact content")
    monkeypatch.setattr(sync, "ROOT", tmp_path)
    monkeypatch.setattr(sync, "BILLABLE", ("kept", "retired"))
    monkeypatch.setattr(sys, "argv", ["sync-cost-gates.py", *(["--check"] if check else [])])
    assert sync.main() == 1
    assert target.read_text() == "retain this exact content"
    assert not (tmp_path / "skills/coreweave-retired").exists()
    assert not (kept / "scripts").exists()
