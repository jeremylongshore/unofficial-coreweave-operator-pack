"""Installed JSON entrypoints refuse special, linked and oversized evidence files."""

from datetime import datetime, timedelta, timezone
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
REVIEWERS = {
    "core-workflow-a": "review-inference.py",
    "core-workflow-b": "review-training.py",
    "ci-integration": "review-workflow.py",
    "cks-provisioning": "review-plan.py",
    "caios-stage-model": "review-transfer.py",
    "workload-health": "check-health.py",
    "observability": "review-telemetry.py",
    "enterprise-rbac": "review-access.py",
    "incident-runbook": "review-incident.py",
}
ENTRIES = [
    (ROOT / f"skills/coreweave-{name}/scripts/{script}", "cases.json", 4_000_000) for name, script in REVIEWERS.items()
]
ENTRIES += [
    (ROOT / "skills/coreweave-enterprise-rbac/scripts/review-identity.py", "identity-cases.json", 4_000_000),
    (ROOT / "skills/coreweave-enterprise-rbac/scripts/review-pod-security.py", "pod-security-cases.json", 4_000_000),
    (ROOT / "skills/coreweave-incident-runbook/scripts/review-triage.py", "triage-cases.json", 4_000_000),
]
COSTS = [ROOT / "shared/review-cost-plan.py"] + sorted(ROOT.glob("skills/*/scripts/review-cost-plan.py"))
ENTRIES += [(path, None, 2_000_000) for path in COSTS]
IDS = [str(path.relative_to(ROOT)) for path, _, _ in ENTRIES]
EVIDENCE_ENTRIES = [(path, cases) for path, cases, _ in ENTRIES if cases]


@pytest.mark.parametrize("script,cases", EVIDENCE_ENTRIES)
@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999", "-1e999"])
def test_nonfinite_json_is_a_structured_refusal_even_in_unused_fields(script, cases, token, tmp_path):
    data = evidence(script, cases)
    data["untrusted_text"] = "NUMERIC_SECRET_CANARY"
    path = tmp_path / "nonfinite.json"
    path.write_text(json.dumps(data)[:-1] + ', "unused_numeric_field": ' + token + "}")
    result = invoke(script, cases, path, data)
    assert result.returncode == 2, result.stdout + result.stderr
    report = json.loads(result.stdout)
    assert report["status"] == "blocked"
    assert "invalid-input" in {finding["code"] for finding in report["findings"]}
    assert not result.stderr
    assert "NUMERIC_SECRET_CANARY" not in result.stdout


@pytest.mark.parametrize("script,cases", EVIDENCE_ENTRIES)
def test_finite_scientific_notation_remains_valid_json(script, cases, tmp_path):
    data = evidence(script, cases)
    path = tmp_path / "finite.json"
    path.write_text(json.dumps(data)[:-1] + ', "unused_numeric_field": 1.25e2}')
    result = invoke(script, cases, path, data)
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "reviewed"
    assert not result.stderr


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity", "1e999", "-1e999"])
def test_inference_nonfinite_gpu_limit_does_not_traceback(token, tmp_path):
    script = ROOT / "skills/coreweave-core-workflow-a/scripts/review-inference.py"
    data = evidence(script, "cases.json")
    data["manifest"]["spec"]["predictor"]["model"]["resources"]["limits"]["nvidia.com/gpu"] = "NUMERIC_TOKEN"
    path = tmp_path / "invalid-gpu.json"
    path.write_text(json.dumps(data).replace('"NUMERIC_TOKEN"', token))
    result = invoke(script, "cases.json", path, data)
    assert result.returncode == 2, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "blocked"
    assert not result.stderr


def evidence(script, cases):
    if cases:
        values = json.loads((script.parent.parent / "tests/fixtures" / cases).read_text())
        return next(case["input"] for case in values if case["expected_status"] == "reviewed")
    now = datetime.now(timezone.utc)
    return {
        "schema": "coreweave-cost-plan/v1",
        "owner": "fixture-owner",
        "organization": "fixture-org",
        "context": "fixture-cks",
        "namespace": "fixture",
        "currency": "USD",
        "rate_source": "synthetic test, not a vendor price",
        "valid_from": (now - timedelta(minutes=1)).isoformat(),
        "expires_at": (now + timedelta(minutes=10)).isoformat(),
        "all_charge_categories_reviewed": True,
        "budget_ceiling": "20",
        "resources": [
            {
                "id": "fixture/job/check",
                "kind": "Job",
                "name": "check",
                "action": "create",
                "artifact_sha256": "a" * 64,
                "gpu_type": "fixture-gpu",
                "gpu_count": 1,
                "gpu_hourly_rate": "1",
                "duration_hours": 1,
                "other_charges": [{"category": "storage", "basis": "synthetic", "amount": "0"}],
                "teardown_command": "fixture-only teardown description",
                "retained_data": "preserve existing data",
            }
        ],
    }


def invoke(script, cases, path, data, extra=()):
    args = [sys.executable, str(script), "--input" if cases else "--plan", str(path)]
    if cases:
        args += ["--as-of", data["captured_at"]]
    return subprocess.run(
        [*args, *extra],
        capture_output=True,
        text=True,
        timeout=3,
        env={"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"},
    )


@pytest.mark.parametrize("script,cases,limit", ENTRIES, ids=IDS)
def test_regular_fixture_still_has_its_review_contract(script, cases, limit, tmp_path):
    data = evidence(script, cases)
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(data))
    result = invoke(script, cases, path, data)
    assert result.returncode == 0, result.stdout + result.stderr
    expected = "reviewed" if cases else "needs_human_confirmation"
    assert json.loads(result.stdout)["status"] == expected
    assert not result.stderr


@pytest.mark.parametrize("script,cases,limit", ENTRIES, ids=IDS)
@pytest.mark.parametrize("kind", ["fifo", "symlink", "device", "oversize"])
def test_invalid_file_boundary_refuses_without_waiting_or_echo(script, cases, limit, kind, tmp_path):
    data = evidence(script, cases)
    valid = tmp_path / "valid.json"
    valid.write_text(json.dumps(data))
    path = tmp_path / "private-canary-input"
    if kind == "fifo":
        os.mkfifo(path)
    elif kind == "symlink":
        path.symlink_to(valid)
    elif kind == "device":
        path = Path("/dev/zero")
    else:
        path.write_bytes(valid.read_bytes() + b" " * (limit + 1))
    result = invoke(script, cases, path, data)
    assert result.returncode == 2, result.stdout + result.stderr
    assert json.loads(result.stdout)["status"] == "blocked"
    assert "private-canary-input" not in result.stdout + result.stderr
    assert not result.stderr


@pytest.mark.parametrize("script", COSTS, ids=[str(p.relative_to(ROOT)) for p in COSTS])
def test_confirmation_file_has_the_same_nonblocking_boundary(script, tmp_path):
    data = evidence(script, None)
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(data))
    confirmation = tmp_path / "confirmation.json"
    os.mkfifo(confirmation)
    result = invoke(script, None, plan, data, ["--approval", str(confirmation)])
    assert result.returncode == 2 and json.loads(result.stdout)["status"] == "blocked"
    assert not result.stderr


@pytest.mark.parametrize("entry", [ENTRIES[5], (COSTS[0], None, 2_000_000)])
def test_deeply_nested_json_is_a_qualified_refusal(entry, tmp_path):
    script, cases, _ = entry
    path = tmp_path / "nested.json"
    path.write_text("[" * 2000 + "0" + "]" * 2000)
    data = {"captured_at": "2026-11-05T12:00:00Z"}
    result = invoke(script, cases, path, data)
    assert result.returncode == 2 and json.loads(result.stdout)["status"] == "blocked"
    assert not result.stderr


@pytest.mark.parametrize("kind", ["growth", "replacement"])
@pytest.mark.parametrize(
    "source,reader", [("shared/review_common.py", "read_input"), ("shared/review-cost-plan.py", "read")]
)
def test_concurrent_change_invalidates_the_observed_file(source, reader, kind, tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("boundary_reader", ROOT / source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "evidence.json"
    path.write_bytes(b"{}")
    original_read = os.read
    changed = False

    def read_then_change(fd, count):
        nonlocal changed
        value = original_read(fd, count)
        if not changed:
            changed = True
            if kind == "growth":
                with path.open("ab") as writer:
                    writer.write(b" ")
            else:
                replacement = tmp_path / "replacement.json"
                replacement.write_bytes(b"{}")
                replacement.replace(path)
        return value

    monkeypatch.setattr(os, "read", read_then_change)
    with pytest.raises(ValueError, match="input changed"):
        getattr(module, reader)(path)


@pytest.mark.parametrize(
    "source,reader", [("shared/review_common.py", "read_input"), ("shared/review-cost-plan.py", "read")]
)
def test_regular_files_work_without_optional_posix_flags(source, reader, tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("portable_boundary_reader", ROOT / source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "evidence.json"
    path.write_bytes(b"{}")
    for flag in ("O_NOFOLLOW", "O_NONBLOCK"):
        monkeypatch.delattr(os, flag, raising=False)
    assert getattr(module, reader)(path) == (b"{}" if reader == "read_input" else {})
    link = tmp_path / "linked.json"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="regular bounded"):
        getattr(module, reader)(link)
