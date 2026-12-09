# Schema and aspect-reference API

The schema decorator and resolver helpers are available from `ivcap_client`
without installing `ivcap-service`. See the
[schema-tagged model guide](../guides/schema-models.md) for examples.

::: ivcap_client.schema.with_schema

::: ivcap_client.aspect_ref.make_aspect_resolver

::: ivcap_client.aspect_ref.resolve_aspect_refs

::: ivcap_client.aspect_ref.resolve_json_pointer

::: ivcap_client.aspect_ref.with_aspect_refs

`ASPECT_RESOLVER_CONTEXT_KEY` is `"resolve_aspect"`. Use `AspectUrn` for
fields that hold literal aspect URNs, not values to be resolved.