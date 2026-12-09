# Schema-tagged Pydantic models and aspect references

`ivcap_client.with_schema` tags a Pydantic model with a fixed IVCAP aspect
schema URN. It does not require `ivcap-service`.

```python
from pydantic import BaseModel, Field
from ivcap_client import with_schema

@with_schema("urn:example:schema:measurement.1")
class Measurement(BaseModel):
    depth: int = Field(gt=0)

measurement = Measurement(depth=12)
assert measurement.schema_ == "urn:example:schema:measurement.1"
assert measurement.model_dump()["$schema"] == measurement.schema_
# A different incoming $schema raises a Pydantic ValidationError.
```

The decorator adds `schema_` aliased as `$schema`, provides a default when
omitted, and validates an explicitly supplied value. `model_dump()` and
`model_dump_json()` serialize by alias by default. The URN is an **identifier**,
not a URL that an editor can fetch as a JSON Schema.

## Resolve referenced aspect values explicitly

By default, `with_schema` enables aspect-reference substitution **only when**
a resolver is supplied in Pydantic's validation context. A reference is an
aspect URN followed by `#` and a JSON Pointer, e.g.
`urn:ivcap:aspect:<uuid>#/depth`; `#` alone selects the whole aspect content.
Resolution happens *before* field validation, so type and range constraints
are checked against the resolved value. Without a resolver, no aspect is
fetched and an unresolved reference must satisfy the field's normal type.

```python
from ivcap_client import ASPECT_RESOLVER_CONTEXT_KEY, IVCAP, make_aspect_resolver

ivcap = IVCAP.local(base_dir="/tmp/my-ivcap-artifacts")
aspect = ivcap.add_aspect(
    entity="urn:example:measurement:1",
    aspect={"$schema": "urn:example:schema:depth.1", "depth": 12},
)
measurement = Measurement.model_validate(
    {"depth": f"{aspect.id}#/depth"},
    context={ASPECT_RESOLVER_CONTEXT_KEY: make_aspect_resolver(ivcap)},
)
assert measurement.depth == 12
```

`make_aspect_resolver` caches each aspect's content for that resolver instance;
it works with local or remote IVCAP clients. Pointer traversal also works
inside nested models, dictionaries and lists. Failed lookups or invalid
pointers raise `ValidationError` during model validation. A **bare** aspect
URN without `#` is not substituted. Mark fields that intentionally carry
aspect URNs as `AspectUrn` so they remain references:

```python
from ivcap_client import AspectUrn, with_schema
from pydantic import BaseModel

@with_schema("urn:example:schema:link.1")
class Link(BaseModel):
    target: AspectUrn
```

Use `@with_schema("urn:example:schema:link.1", aspect_refs=False)` if *all*
fields should remain unchanged even when a resolver context is supplied.
`DatasetAspect` uses this setting because its entries may contain
`aspect_urn` values that are meant to stay as references. For models that
need reference resolution but no `$schema` field, use `with_aspect_refs`.

See [Dataset aspects and loaders](datasets.md) for the dataset use case and
the [Schema API reference](../api/schema.md) for the callable interfaces.