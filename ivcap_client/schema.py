#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
"""Pydantic decorator for IVCAP models identified by an aspect schema URN."""

from typing import Any

from pydantic import BaseModel, Field, field_validator

from .aspect_ref import aspect_refs_namespace


def with_schema(schema_uri: str, *, aspect_refs: bool = True):
    """Add a ``$schema`` field fixed to ``schema_uri`` to a Pydantic model.

    By default, resolve aspect references in input when a ``resolve_aspect``
    callable is provided in the Pydantic validation context. Pass
    ``aspect_refs=False`` to leave all references unchanged.
    """

    def decorator(cls: type[BaseModel]) -> type[BaseModel]:
        class _SchemaField(BaseModel):
            schema_: str = Field(default=schema_uri, alias="$schema")
            model_config = {"populate_by_name": True, "serialize_by_alias": True}

            @field_validator("schema_")
            @classmethod
            def _check_schema(cls, value: str) -> str:
                if value != schema_uri:
                    raise ValueError(f"$schema must be {schema_uri!r}, got {value!r}")
                return value

        namespace: dict[str, Any] = {"__module__": cls.__module__}
        if aspect_refs:
            namespace.update(aspect_refs_namespace())
        wrapped = type(cls.__name__, (cls, _SchemaField), namespace)
        wrapped.__qualname__ = getattr(cls, "__qualname__", cls.__name__)
        return wrapped

    return decorator
