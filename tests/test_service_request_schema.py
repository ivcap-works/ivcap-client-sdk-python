from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from ivcap_client.service import Service

SERVICE_ID = "urn:ivcap:service:7c9535e6-281b-4f81-8b2b-402a5c48b261"

REQUEST_SCHEMA = {
    "$defs": {
        "GuideTarget": {
            "properties": {"sequence": {"type": "string"}},
            "required": ["sequence"],
            "title": "GuideTarget",
            "type": "object",
        }
    },
    "properties": {
        "mismatches": {"default": 3, "title": "Mismatches", "type": "integer"},
        "targets": {
            "items": {"$ref": "#/$defs/GuideTarget"},
            "title": "Targets",
            "type": "array",
        },
    },
    "required": ["targets"],
    "type": "object",
}

FN_SCHEMA = {
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "type": "object",
}


class FakeIter:
    def __init__(self, items):
        self._items = list(items)

    def has_next(self):
        return len(self._items) > 0

    def __next__(self):
        return self._items.pop(0)

    def __iter__(self):
        return self


class FakeIvcap:
    """Returns canned aspects per schema and records the schemas requested."""

    def __init__(self, aspects_by_schema):
        self._aspects = aspects_by_schema
        self.calls = []

    def list_aspects(self, *, schema, entity, include_content, limit):
        self.calls.append(schema)
        content = self._aspects.get(schema, [])
        return FakeIter(SimpleNamespace(aspect=c) for c in content)


def _service(ivcap):
    return Service(ivcap, id=SERVICE_ID)


def test_request_model_uses_request_schema_from_service_aspect():
    ivcap = FakeIvcap(
        {"urn:ivcap:schema.service.2": [{"request-schema": REQUEST_SCHEMA}]}
    )
    Model = _service(ivcap).request_model

    m = Model(targets=[{"sequence": "ACGT"}])
    assert m.mismatches == 3
    assert m.targets[0].sequence == "ACGT"
    assert ivcap.calls == ["urn:ivcap:schema.service.2"]


def test_request_model_rejects_missing_required_field():
    ivcap = FakeIvcap(
        {"urn:ivcap:schema.service.2": [{"request-schema": REQUEST_SCHEMA}]}
    )
    Model = _service(ivcap).request_model
    with pytest.raises(ValidationError):
        Model(mismatches=2)


def test_request_model_falls_back_to_ai_tool_aspect():
    ivcap = FakeIvcap(
        {
            "urn:ivcap:schema.service.2": [{"name": "no-request-schema"}],
            "urn:sd-core:schema.ai-tool.1": [{"fn_schema": FN_SCHEMA}],
        }
    )
    Model = _service(ivcap).request_model

    assert Model(text="hi").text == "hi"
    assert ivcap.calls == [
        "urn:ivcap:schema.service.2",
        "urn:sd-core:schema.ai-tool.1",
    ]


def test_request_model_raises_when_no_schema_found():
    ivcap = FakeIvcap({})
    with pytest.raises(ValueError, match="cannot find request schema"):
        _service(ivcap).request_model
