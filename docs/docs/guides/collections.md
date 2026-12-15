# Collections

A **Collection** is a named group of entity URNs, such as artifacts. Use it
when you want membership management rather than the ordered, labeled entries
of a [DatasetAspect](datasets.md). `DatasetCollection` is a client-side wrapper
for dataset entries; it does not manage Datafabric collection membership.

Collections require a platform connection; `LocalIVCAP` does not implement
the collection API.

## Create and manage a collection

```python
from ivcap_client import IVCAP
import uuid

ivcap = IVCAP()  # configure IVCAP_URL and IVCAP_TOKEN first
urn = f"urn:ivcap:collection:{uuid.uuid4()}"  # save this URN for later use
collection = ivcap.create_collection(
    urn, name="Ocean survey", description="Samples from the voyage"
)

item_urn = "urn:ivcap:artifact:<uuid>"
added = collection.add_item(item_urn)  # None when already a member
for item in collection.items(limit=None):
    print(item.item)

removed = collection.remove_item(item_urn)  # False when not a member
```

Creating a collection with an existing URN updates its definition without
removing members. `add_item` checks existing membership before adding it.
You can use equivalent client methods `ivcap.add_to_collection(urn, item_urn)`
and `ivcap.remove_from_collection(urn, item_urn)`.

## Find collections and members

```python
collection = ivcap.get_collection(urn)
for collection in ivcap.list_collections(limit=None):
    print(collection.urn, collection.name)
```

Use `name_filter='== "Ocean survey"'` with `list_collections` to filter names.
Use `at_time=<timezone-aware datetime>` with `get_collection` or
`list_collections` to read a historical snapshot. `limit=None` traverses all
pages; a numeric limit caps the total results.

## Retract a collection

```python
count = ivcap.retract_collection(urn)
print(f"Retracted {count} aspect records")
```

This retracts the definition and membership aspects; it does **not** delete the
artifacts or other entities in the collection. The returned count includes the
definition aspect. See the [Collection API reference](../api/collection.md) for
method signatures and [Aspects](aspects.md) for metadata operations.
