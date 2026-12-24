from __future__ import annotations

import copy
import json
import os
import socket
import subprocess
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import cast

import pytest
from jsonschema import Draft202012Validator

from api.jsonio import decode_document, read_document
from api.resources import (
    BucketSpec,
    ComputeSpec,
    DatabaseSpec,
    Metadata,
    Resource,
    ResourceError,
    parse_resource,
)

ROOT = Path(__file__).resolve().parents[1]
KINDS = ["compute", "database", "bucket"]


def example(kind: str = "compute") -> dict[str, object]:
    return cast(dict[str, object], read_document(ROOT / "examples" / f"{kind}.json"))


def set_field(document: dict[str, object], section: str, field: str, value: object) -> None:
    cast(dict[str, object], document[section])[field] = value


@pytest.mark.parametrize("kind", KINDS)
def test_schema_typed_round_trip_and_frozen_values(kind: str) -> None:
    document = example(kind)
    before = copy.deepcopy(document)
    schema = read_document(ROOT / "schema/resource-v1alpha1.schema.json")
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(document)
    resource = parse_resource(document)
    assert resource.to_document() == before == document
    assert isinstance(resource.spec, (ComputeSpec, DatabaseSpec, BucketSpec))
    assert resource.reference == f"team-demo/sandbox/{kind.capitalize()}/sample-{kind}"
    assert parse_resource(resource.to_document()) == resource
    with pytest.raises(FrozenInstanceError):
        setattr(resource, "metadata", Metadata("changed", "other-team", "test"))  # noqa: B010
    with pytest.raises(FrozenInstanceError):
        setattr(resource.spec, "size", "other")  # noqa: B010
    exported = resource.to_document()
    set_field(exported, "metadata", "name", "changed")
    assert resource.metadata.name == f"sample-{kind}"
    set_field(document, "metadata", "team", "changed")
    assert resource.metadata.team == "team-demo"


@pytest.mark.parametrize("value", [None, True, [], "", 1, {}, {"kind": "Compute"}])
def test_non_resource_values(value: object) -> None:
    with pytest.raises(ResourceError, match="Invalid resource declaration"):
        parse_resource(value)


@pytest.mark.parametrize("field", ["apiVersion", "kind", "metadata", "spec"])
def test_required_envelope(field: str) -> None:
    document = example()
    del document[field]
    with pytest.raises(ResourceError):
        parse_resource(document)


@pytest.mark.parametrize("section", ["envelope", "metadata", "spec"])
def test_unknown_fields_never_become_authority(section: str) -> None:
    document = example()
    if section == "envelope":
        document["status"] = {"approved": True}
    else:
        set_field(document, section, "extra", "untrusted-marker")
    with pytest.raises(ResourceError):
        parse_resource(document)


@pytest.mark.parametrize(
    "field,value",
    [
        ("apiVersion", "platform.local/v2"),
        ("apiVersion", None),
        ("kind", "compute"),
        ("kind", "Unknown"),
        ("kind", True),
    ],
)
def test_version_and_discriminator(field: str, value: object) -> None:
    document = example()
    document[field] = value
    with pytest.raises(ResourceError):
        parse_resource(document)


@pytest.mark.parametrize("field", ["name", "team"])
@pytest.mark.parametrize(
    "value", ["", "A-name", "a--b", "a-", "-a", "a/b", "a_b", "a\n", "é", "a" * 33, None, True]
)
def test_alias_rejections(field: str, value: object) -> None:
    document = example()
    set_field(document, "metadata", field, value)
    with pytest.raises(ResourceError):
        parse_resource(document)


@pytest.mark.parametrize("value", ["a", "a-b", "a" * 32])
def test_alias_boundaries(value: str) -> None:
    document = example()
    for field in ["name", "team"]:
        set_field(document, "metadata", field, value)
    assert parse_resource(document).metadata.name == value


@pytest.mark.parametrize("value", ["sandbox", "development", "test"])
def test_nonproduction_scope(value: str) -> None:
    document = example()
    set_field(document, "metadata", "environment", value)
    assert parse_resource(document).metadata.environment == value


@pytest.mark.parametrize("value", ["production", "staging", "prod", "", None])
def test_unsupported_scope(value: object) -> None:
    document = example()
    set_field(document, "metadata", "environment", value)
    with pytest.raises(ResourceError):
        parse_resource(document)


@pytest.mark.parametrize(
    "kind,field,minimum,maximum",
    [
        ("compute", "replicas", 1, 5),
        ("compute", "port", 1024, 65535),
        ("database", "storageGiB", 10, 500),
        ("bucket", "storageGiB", 1, 1000),
        ("bucket", "retentionDays", 1, 365),
    ],
)
def test_numeric_bounds_and_schema_integer_semantics(
    kind: str,
    field: str,
    minimum: int,
    maximum: int,
) -> None:
    for valid in [minimum, maximum, float(minimum)]:
        document = example(kind)
        set_field(document, "spec", field, valid)
        normalized = cast(dict[str, object], parse_resource(document).to_document()["spec"])
        assert normalized[field] == valid
        assert type(normalized[field]) is int
    for invalid in [minimum - 1, maximum + 1, minimum + 0.5, True, False, str(minimum), None]:
        document = example(kind)
        set_field(document, "spec", field, invalid)
        with pytest.raises(ResourceError):
            parse_resource(document)


@pytest.mark.parametrize("kind", KINDS)
def test_all_spec_fields_required_and_kind_bound(kind: str) -> None:
    for field in cast(dict[str, object], example(kind)["spec"]):
        document = example(kind)
        del cast(dict[str, object], document["spec"])[field]
        with pytest.raises(ResourceError):
            parse_resource(document)
    for other in KINDS:
        if other != kind:
            document = example(kind)
            document["spec"] = example(other)["spec"]
            with pytest.raises(ResourceError):
                parse_resource(document)


@pytest.mark.parametrize(
    "kind,field,value",
    [
        ("compute", "size", "large"),
        ("compute", "imageAlias", "registry.invalid/a:latest"),
        ("database", "size", "large"),
        ("database", "engine", "unknown"),
        ("bucket", "access", "public"),
        ("bucket", "versioning", 1),
        ("bucket", "versioning", "true"),
    ],
)
def test_enum_and_boolean_contracts(kind: str, field: str, value: object) -> None:
    document = example(kind)
    set_field(document, "spec", field, value)
    with pytest.raises(ResourceError):
        parse_resource(document)


def test_exact_json_fraction_cannot_round_into_valid_replica() -> None:
    payload = json.dumps(example()).replace('"replicas": 2', '"replicas": 2.00000000000000000001')
    with pytest.raises(ResourceError):
        parse_resource(decode_document(payload.encode()))
    payload = payload.replace("2.00000000000000000001", "2.0")
    assert cast(ComputeSpec, parse_resource(decode_document(payload.encode())).spec).replicas == 2


def test_direct_resource_construction_validates_before_return() -> None:
    metadata = Metadata("sample", "team-demo", "test")
    with pytest.raises(ResourceError):
        Resource(metadata, ComputeSpec("small", 0, "sample-image", 8080))
    with pytest.raises(ResourceError):
        Resource(metadata, BucketSpec(1001, 30, False))
    with pytest.raises(ResourceError):
        Resource(Metadata("bad/name", "team-demo", "test"), DatabaseSpec("mysql", "small", 20))


def test_schema_resolution_is_local(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: object, **kwargs: object) -> object:
        raise AssertionError("Network use is forbidden for local contract parsing.")

    monkeypatch.setattr(socket, "create_connection", forbidden)
    schema = read_document(ROOT / "schema/resource-v1alpha1.schema.json")
    stack = [schema]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "$ref":
                    assert isinstance(value, str) and value.startswith("#/")
                stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)
    for kind in KINDS:
        assert parse_resource(example(kind)).kind == kind.capitalize()


def cli(source: Path, directory: Path) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ, PYTHONPATH=str(ROOT))
    return subprocess.run(
        [sys.executable, "-m", "api.resources", str(source)],
        cwd=directory,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
    )


@pytest.mark.parametrize("kind", KINDS)
def test_cli_reports_only_local_declaration(kind: str, tmp_path: Path) -> None:
    source = tmp_path / "request with spaces.json"
    source.write_text(json.dumps(example(kind)))
    before = source.read_bytes()
    result = cli(source, tmp_path)
    assert result.returncode == 0 and result.stderr == ""
    report = json.loads(result.stdout)
    assert report["valid"] is True and report["execution_enabled"] is False
    assert report["resource"] == example(kind)
    assert report["reference"] == parse_resource(example(kind)).reference
    assert source.read_bytes() == before and list(tmp_path.iterdir()) == [source]


def test_cli_invalid_contract_and_bad_input_exits(tmp_path: Path) -> None:
    source = tmp_path / "input.json"
    source.write_text('{"untrusted-marker":"untrusted-marker"}')
    result = cli(source, tmp_path)
    assert result.returncode == 1 and result.stderr == ""
    assert json.loads(result.stdout) == {
        "valid": False,
        "error": "invalid_resource",
        "execution_enabled": False,
    }
    assert "untrusted-marker" not in result.stdout
    for payload in [b'{"kind":1,"kind":2}', b"NaN", b"1e13", b"\xff", b"{"]:
        source.write_bytes(payload)
        result = cli(source, tmp_path)
        assert result.returncode == 2 and result.stdout == ""
        assert result.stderr == "Cannot read supported local JSON input.\n"
    result = cli(tmp_path / "missing.json", tmp_path)
    assert result.returncode == 2 and result.stdout == ""


def test_requirement_runtime_pin_matches_development() -> None:
    runtime = (ROOT / "requirements.txt").read_text().splitlines()
    development = (ROOT / "requirements-dev.txt").read_text().splitlines()
    assert runtime and all(line in development for line in runtime)
