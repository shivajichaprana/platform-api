"""Frozen typed values produced from the versioned local resource schema."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal, cast

from jsonschema import Draft202012Validator

from api.jsonio import read_document

API_VERSION = "platform.local/v1alpha1"
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema/resource-v1alpha1.schema.json"
Environment = Literal["sandbox", "development", "test"]
Size = Literal["small", "medium"]
Engine = Literal["postgresql", "mysql"]
Kind = Literal["Compute", "Database", "Bucket"]


class ResourceError(ValueError):
    """The supplied value does not satisfy the local resource contract."""


@lru_cache(maxsize=1)
def _validator() -> Draft202012Validator:
    schema = read_document(SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _validate(document: object) -> None:
    try:
        if not _validator().is_valid(document):
            raise ResourceError("Invalid resource declaration.")
    except (RecursionError, ArithmeticError) as exc:
        raise ResourceError("Invalid resource declaration.") from exc


@dataclass(frozen=True)
class Metadata:
    name: str
    team: str
    environment: Environment


@dataclass(frozen=True)
class ComputeSpec:
    size: Size
    replicas: int
    image_alias: str
    port: int


@dataclass(frozen=True)
class DatabaseSpec:
    engine: Engine
    size: Size
    storage_gib: int


@dataclass(frozen=True)
class BucketSpec:
    storage_gib: int
    retention_days: int
    versioning: bool
    access: Literal["private"] = "private"


@dataclass(frozen=True)
class Resource:
    metadata: Metadata
    spec: ComputeSpec | DatabaseSpec | BucketSpec

    def __post_init__(self) -> None:
        _validate(self.to_document())

    @property
    def kind(self) -> Kind:
        if isinstance(self.spec, ComputeSpec):
            return "Compute"
        if isinstance(self.spec, DatabaseSpec):
            return "Database"
        if isinstance(self.spec, BucketSpec):
            return "Bucket"
        raise ResourceError("Unsupported resource type.")

    @property
    def reference(self) -> str:
        return f"{self.metadata.team}/{self.metadata.environment}/{self.kind}/{self.metadata.name}"

    def to_document(self) -> dict[str, object]:
        spec: dict[str, object]
        if isinstance(self.spec, ComputeSpec):
            spec = {
                "size": self.spec.size,
                "replicas": self.spec.replicas,
                "imageAlias": self.spec.image_alias,
                "port": self.spec.port,
            }
        elif isinstance(self.spec, DatabaseSpec):
            spec = {
                "engine": self.spec.engine,
                "size": self.spec.size,
                "storageGiB": self.spec.storage_gib,
            }
        elif isinstance(self.spec, BucketSpec):
            spec = {
                "access": self.spec.access,
                "storageGiB": self.spec.storage_gib,
                "retentionDays": self.spec.retention_days,
                "versioning": self.spec.versioning,
            }
        else:
            raise ResourceError("Unsupported resource type.")
        return {
            "apiVersion": API_VERSION,
            "kind": self.kind,
            "metadata": {
                "name": self.metadata.name,
                "team": self.metadata.team,
                "environment": self.metadata.environment,
            },
            "spec": spec,
        }


def parse_resource(document: object) -> Resource:
    """Validate all fields before constructing values; never mutate the caller."""
    _validate(document)
    row = cast(dict[str, object], document)
    metadata = cast(dict[str, object], row["metadata"])
    scope = Metadata(
        cast(str, metadata["name"]),
        cast(str, metadata["team"]),
        cast(Environment, metadata["environment"]),
    )
    data = cast(dict[str, object], row["spec"])
    spec: ComputeSpec | DatabaseSpec | BucketSpec
    if row["kind"] == "Compute":
        spec = ComputeSpec(
            cast(Size, data["size"]),
            int(cast(int, data["replicas"])),
            cast(str, data["imageAlias"]),
            int(cast(int, data["port"])),
        )
    elif row["kind"] == "Database":
        spec = DatabaseSpec(
            cast(Engine, data["engine"]),
            cast(Size, data["size"]),
            int(cast(int, data["storageGiB"])),
        )
    else:
        spec = BucketSpec(
            int(cast(int, data["storageGiB"])),
            int(cast(int, data["retentionDays"])),
            cast(bool, data["versioning"]),
        )
    return Resource(scope, spec)
