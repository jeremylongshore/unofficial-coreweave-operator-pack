"""Identity evidence cannot execute credentials or turn an HTTP error into a grant."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

SKILL = Path(__file__).resolve().parents[1] / "skills/coreweave-enterprise-rbac"


def invoke(script, source, *, env=None, replay=True):
    args = [sys.executable, str(script), "--input", str(source)]
    if replay:
        args += ["--as-of", "2026-11-05T12:01:00Z"]
    return subprocess.run(args, env=env, capture_output=True, text=True, timeout=10)


def test_identity_inspection_never_opens_external_files_or_executes_plugins(tmp_path):
    evidence = json.loads((SKILL / "tests/fixtures/identity-example.json").read_text())
    protected = tmp_path / "private-credential"
    protected.write_text("SECRET_CANARY")
    marker = tmp_path / "should-not-exist"
    user = evidence["kubeconfig"]["users"][0]["user"]
    user.update(tokenFile=str(protected), exec={"command": "/bin/sh", "args": ["-c", "touch " + str(marker)]})
    evidence["kubeconfig"]["clusters"][0]["cluster"]["certificate-authority"] = str(protected)
    source = tmp_path / "input.json"
    source.write_text(json.dumps(evidence))
    (tmp_path / "sitecustomize.py").write_text(
        "import sys\ndef guard(event,args):\n"
        " if event in ('socket.connect','socket.getaddrinfo','subprocess.Popen','os.system'):\n"
        "  raise RuntimeError('forbidden side effect')\n"
        f" if event == 'open' and str(args[0]) == {str(protected)!r}:\n"
        "  raise RuntimeError('external credential file opened')\n"
        "sys.addaudithook(guard)\n"
    )
    env = {"PATH": os.defpath, "PYTHONPATH": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    result = invoke(SKILL / "scripts/review-identity.py", source, env=env)
    assert result.returncode == 2 and not result.stderr
    assert not marker.exists()
    assert protected.read_text() == "SECRET_CANARY"
    assert "SECRET_CANARY" not in result.stdout
    assert {f["code"] for f in json.loads(result.stdout)["findings"]} >= {
        "credential-plugin",
        "external-credential-file",
        "external-trust-file",
    }


def test_isolated_installed_skill_needs_no_account_or_other_skill(tmp_path):
    installed = tmp_path / "installed-skill"
    shutil.copytree(SKILL, installed, ignore=shutil.ignore_patterns("__pycache__"))
    env = {"PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"}
    result = invoke(
        installed / "scripts/review-identity.py", installed / "tests/fixtures/identity-example.json", env=env
    )
    assert result.returncode == 0 and not result.stderr
    assert json.loads(result.stdout)["status"] == "reviewed"


@pytest.mark.parametrize(
    "raw",
    [
        '{"schema": "coreweave-evidence/v1", "http_status": NaN}',
        '{"schema": null, "schema": "SECRET_CANARY"}',
        "[" * 1500 + "]" * 1500,
    ],
)
def test_malformed_or_deep_evidence_fails_without_echo(raw, tmp_path):
    source = tmp_path / "input.json"
    source.write_text(raw)
    result = invoke(SKILL / "scripts/review-identity.py", source)
    assert result.returncode == 2 and not result.stderr
    assert json.loads(result.stdout)["status"] == "blocked"
    assert "SECRET_CANARY" not in result.stdout


def test_old_fixture_cannot_pass_without_explicit_historical_replay():
    result = invoke(SKILL / "scripts/review-identity.py", SKILL / "tests/fixtures/identity-example.json", replay=False)
    assert result.returncode != 0
    assert "evidence-age" in {f["code"] for f in json.loads(result.stdout)["findings"]}


def test_oversize_input_is_bounded(tmp_path):
    source = tmp_path / "input.json"
    source.write_bytes(b" " * 4_000_001)
    result = invoke(SKILL / "scripts/review-identity.py", source)
    assert result.returncode == 2 and not result.stderr


@pytest.mark.parametrize("group", ["*", "apps"])
def test_a_matching_decision_cannot_widen_the_requested_api_group(group, tmp_path):
    evidence = json.loads((SKILL / "tests/fixtures/identity-example.json").read_text())
    evidence["requested_permission"]["group"] = group
    evidence["authorization"]["review"]["spec"]["resourceAttributes"]["group"] = group
    source = tmp_path / "input.json"
    source.write_text(json.dumps(evidence))
    result = invoke(SKILL / "scripts/review-identity.py", source)
    assert result.returncode == 2 and not result.stderr
    report = json.loads(result.stdout)
    assert "permission-scope" in {f["code"] for f in report["findings"]}
    assert "minimum_permission_request" not in report["observations"]


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://@cks.fixture.invalid",
        "https://cks.fixture.invalid:invalid",
        "http://cks.fixture.invalid",
        "https://cks.fixture.invalid\n",
    ],
)
def test_matching_untrusted_endpoint_fields_do_not_pass(endpoint, tmp_path):
    evidence = json.loads((SKILL / "tests/fixtures/identity-example.json").read_text())
    evidence["expected_server"] = endpoint
    evidence["kubeconfig"]["clusters"][0]["cluster"]["server"] = endpoint
    evidence["authentication"]["server"] = endpoint
    evidence["authorization"]["server"] = endpoint
    source = tmp_path / "input.json"
    source.write_text(json.dumps(evidence))
    result = invoke(SKILL / "scripts/review-identity.py", source)
    assert result.returncode == 2 and not result.stderr
    report = json.loads(result.stdout)
    assert report["observations"].get("authorization") != "allowed in supplied decision"
