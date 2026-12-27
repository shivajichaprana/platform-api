"""Standalone runtime-only checks for the documented local resource CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.jsonio import read_document  # noqa: E402
from api.resources import parse_resource  # noqa: E402


def main() -> None:
    environment = dict(os.environ, PYTHONPATH=str(ROOT))
    with TemporaryDirectory(prefix="platform-contract-") as temporary:
        directory = Path(temporary)

        def run(path: Path, expected: int) -> subprocess.CompletedProcess[str]:
            result = subprocess.run(
                [sys.executable, "-m", "api.resources", str(path)],
                cwd=directory,
                env=environment,
                capture_output=True,
                text=True,
                check=False,
                timeout=20,
            )
            assert result.returncode == expected, (path.name, result.returncode)
            return result

        for name in ["compute", "database", "bucket"]:
            path = ROOT / "examples" / f"{name}.json"
            before = path.read_bytes()
            report = json.loads(run(path, 0).stdout)
            assert report["valid"] is True and report["execution_enabled"] is False
            resource = parse_resource(read_document(path))
            assert report["resource"] == resource.to_document()
            assert report["reference"] == resource.reference
            assert path.read_bytes() == before
        invalid = directory / "invalid with spaces.json"
        invalid.write_text('{"untrusted-marker":true}')
        report = json.loads(run(invalid, 1).stdout)
        assert report == {"valid": False, "error": "invalid_resource", "execution_enabled": False}
        invalid.write_text('{"kind":1,"kind":2}')
        result = run(invalid, 2)
        assert result.stdout == "" and result.stderr == "Cannot read supported local JSON input.\n"
        result = run(directory / "missing.json", 2)
        assert result.stdout == ""
    result = subprocess.run(
        [sys.executable, str(ROOT / "examples/request_demo.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert result.returncode == 0 and result.stderr == ""
    assert "local listener stopped" in result.stdout
    assert "fixture-only-" not in result.stdout
    policy = subprocess.run(
        [sys.executable, str(ROOT / "examples/policy_demo.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert policy.returncode == 0 and policy.stderr == ""
    assert "Synthetic quota/review contracts passed" in policy.stdout
    reconciliation = subprocess.run(
        [sys.executable, str(ROOT / "examples/reconcile_demo.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )
    assert reconciliation.returncode == 0 and reconciliation.stderr == ""
    assert "zero corrections executed" in reconciliation.stdout
    print(
        "All synthetic resource CLI and loopback HTTP contracts passed; execution stays disabled."
    )


if __name__ == "__main__":
    main()
