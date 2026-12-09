"""Standalone SDK schema decorators, including optional aspect resolution."""

import json

import pytest
from pydantic import BaseModel, Field, ValidationError, model_validator

from ivcap_client import (
    ASPECT_RESOLVER_CONTEXT_KEY,
    IVCAP,
    AspectUrn,
    make_aspect_resolver,
    with_schema,
)

SCHEMA = "urn:example:schema:request.1"


@with_schema(SCHEMA)
class Request(BaseModel):
    amount: int = Field(gt=0)
    aspect_urn: AspectUrn | None = None


def test_schema_default_serialization_and_validation():
    request = Request(amount=2)
    assert request.schema_ == SCHEMA
    assert request.model_dump()["$schema"] == SCHEMA
    assert json.loads(request.model_dump_json())["$schema"] == SCHEMA
    assert Request.model_validate({"amount": 2, "$schema": SCHEMA}) == request
    assert Request.model_validate({"amount": 2, "schema_": SCHEMA}) == request
    with pytest.raises(ValidationError, match="\\$schema must be"):
        Request.model_validate({"amount": 2, "$schema": "urn:wrong"})
    assert Request.__name__ == "Request"


def test_resolves_nested_aspect_values_and_skips_aspect_urns(tmp_path):
    ivcap = IVCAP.local(base_dir=tmp_path)
    aspect = ivcap.add_aspect(
        entity="urn:test:entity",
        aspect={"$schema": "urn:test:schema", "values": [3, 5]},
    )
    calls = []

    def fetch(client, urn):
        calls.append(urn)
        return client.get_aspect(urn).content

    resolver = make_aspect_resolver(ivcap, fetch=fetch)
    context = {ASPECT_RESOLVER_CONTEXT_KEY: resolver}
    request = Request.model_validate(
        {"amount": f"{aspect.id}#/values/0", "aspect_urn": aspect.id}, context=context
    )
    assert request.amount == 3
    assert request.aspect_urn == aspect.id

    class Nested(BaseModel):
        values: list[int]

    @with_schema(SCHEMA)
    class WithNested(BaseModel):
        nested: Nested

    nested = WithNested.model_validate(
        {"nested": {"values": [f"{aspect.id}#/values/1"]}}, context=context
    )
    assert nested.nested.values == [5]
    assert calls == [aspect.id]


def test_resolution_happens_before_model_validator_and_enforces_constraints():
    seen = []

    @with_schema(SCHEMA)
    class Checked(BaseModel):
        amount: int = Field(gt=0)

        @model_validator(mode="before")
        @classmethod
        def observe(cls, data):
            seen.append(data["amount"])
            return data

    reference = "urn:ivcap:aspect:example#/value"
    context = {ASPECT_RESOLVER_CONTEXT_KEY: lambda _: -1}
    with pytest.raises(ValidationError, match="greater than 0"):
        Checked.model_validate({"amount": reference}, context=context)
    assert seen == [-1]


def test_aspect_refs_opt_out_and_no_context():
    reference = "urn:ivcap:aspect:example#/value"

    @with_schema(SCHEMA, aspect_refs=False)
    class WithoutRefs(BaseModel):
        value: str

    context = {ASPECT_RESOLVER_CONTEXT_KEY: lambda _: "resolved"}
    assert (
        WithoutRefs.model_validate({"value": reference}, context=context).value
        == reference
    )
    with pytest.raises(ValidationError):
        Request.model_validate({"amount": reference})
