# Example: Service Discovery

These examples show how to find and inspect IVCAP services. The script also
compares returned service IDs with service aspect entity URNs to help spot
duplicate results across pages.

## List All Services (`list_services.py`)

```python
from _common import ivcap

service_ids = set()
for i, service in enumerate(ivcap.list_services(limit=None)):
    service_ids.add(service.id)
    print(i, service.id, service.name)
print("Unique service IDs:", len(service_ids))

aspect_ids = set()
entities = set()
for i, aspect in enumerate(ivcap.list_aspects(schema="urn:ivcap:schema.service.2", limit=None)):
    aspect_ids.add(aspect.id)
    entities.add(aspect.entity)
    print(i, aspect.id, aspect.entity)
print("Unique service aspect IDs:", len(aspect_ids))
print("Unique service entities:", len(entities))
```

The repository script also prints total rows, so you can compare them with
the unique-ID counts. The aspect ID identifies a metadata record; its `entity`
identifies the service it describes. Several aspects may describe one entity.

**What it demonstrates:**
- The first page is fetched on call; the iterator follows `next` links for more pages.
- `limit=None` traverses all pages; numeric limits cap total results.
- Service IDs, aspect IDs and aspect entity URNs identify different things.

**Run it:**

```bash
cd examples/
python list_services.py
```

## Find a Service by Name (`find_service_by_name.py`)

```python
from _common import ivcap, pp
from ivcap_client.exception import ResourceNotFound, AmbiguousRequest

service_name = "hello-world-python"

try:
    service = ivcap.get_service_by_name(service_name)
    pp.pprint(service)

    # Inspect request model
    Model = service.request_model
    print(Model.model_json_schema())

except ResourceNotFound:
    print(f"No service found with name '{service_name}'")
except AmbiguousRequest:
    print(f"Multiple services match '{service_name}' — use get_service() with a URN")
```

**What it demonstrates:**
- `get_service_by_name()` raises `ResourceNotFound` or `AmbiguousRequest`
- `service.request_model` dynamically fetches the Pydantic schema from the Datafabric

**Expected output:**
```
Service(
  id='urn:ivcap:service:<uuid>',
  name='hello-world-python',
  description='...',
  ...
)
```

## See Also

- [Guide: Discovering Services](../guides/services.md)
- [API: Service](../api/service.md)
- [API: IVCAP Client](../api/ivcap.md)
