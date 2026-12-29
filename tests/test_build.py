from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def make(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["make", "--no-print-directory", *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def test_default_is_help() -> None:
    result = make()
    assert result.returncode == 0 and result.stdout == make("help").stdout
    assert "no infrastructure executor" in result.stdout


@pytest.mark.parametrize("kind", ["compute", "database", "bucket"])
def test_apply_is_validation_only(kind: str) -> None:
    result = make("apply", f"PYTHON={sys.executable}", f"INPUT=examples/{kind}.json")
    assert result.returncode == 0
    report = json.loads(result.stdout)
    assert report["valid"] is True and report["execution_enabled"] is False
    assert report["resource"]["kind"] == kind.capitalize()


@pytest.mark.parametrize("payload", ["{}", "{"])
def test_invalid_apply_failure(payload: str, tmp_path: Path) -> None:
    source = tmp_path / "invalid.json"
    source.write_text(payload)
    result = make("apply", f"PYTHON={sys.executable}", f"INPUT={source}")
    assert result.returncode != 0 and source.read_text() == payload


def test_missing_input_failure(tmp_path: Path) -> None:
    assert (
        make("apply", f"PYTHON={sys.executable}", f"INPUT={tmp_path / 'absent.json'}").returncode
        != 0
    )


def test_paths_with_spaces_and_source_preservation(tmp_path: Path) -> None:
    source = tmp_path / "resource with spaces.json"
    original = (ROOT / "examples/compute.json").read_bytes()
    source.write_bytes(original)
    interpreter = tmp_path / "python with spaces"
    interpreter.write_text("#!/bin/sh\nexec " + shlex.quote(sys.executable) + ' "$@"\n')
    interpreter.chmod(0o700)
    result = make("apply", f"PYTHON={interpreter}", f"INPUT={source}")
    assert result.returncode == 0 and json.loads(result.stdout)["execution_enabled"] is False
    assert source.read_bytes() == original
    assert set(tmp_path.iterdir()) == {source, interpreter}


@pytest.mark.parametrize(
    "target,marker",
    [("serve", "local listener stopped"), ("reconcile", "zero corrections executed")],
)
def test_transient_demo_targets(target: str, marker: str) -> None:
    result = make(target, f"PYTHON={sys.executable}")
    assert result.returncode == 0 and result.stderr == "" and marker in result.stdout
    assert "fixture-only-" not in result.stdout


@pytest.mark.parametrize("target", ["apply", "serve", "reconcile", "check"])
def test_tool_failure_propagates(target: str) -> None:
    assert make(target, "PYTHON=/usr/bin/false").returncode != 0
