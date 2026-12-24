"""Typed local declarations; Resource and parse_resource validate the contract."""

from api.resources.models import (
    API_VERSION,
    BucketSpec,
    ComputeSpec,
    DatabaseSpec,
    Metadata,
    Resource,
    ResourceError,
    parse_resource,
)

__all__ = [
    "API_VERSION",
    "BucketSpec",
    "ComputeSpec",
    "DatabaseSpec",
    "Metadata",
    "Resource",
    "ResourceError",
    "parse_resource",
]
