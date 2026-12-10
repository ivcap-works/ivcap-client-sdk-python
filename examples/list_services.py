
from _common import ivcap, pp

service_ids = set()
total = 0
for i, s in enumerate(ivcap.list_services(limit=None)):
    total += 1
    service_ids.add(s.id)
    print(f"===== {i}: {s.id} {s.name}")
    # for n, p in s.parameters.items():
    #     print(f".. {n}: {p}")
print(f"Services returned: {total}; unique service IDs: {len(service_ids)}")

aspect_ids = set()
aspect_entities = set()
aspect_total = 0
for i, aspect in enumerate(
    ivcap.list_aspects(schema="urn:ivcap:schema.service.2", limit=None)
):
    aspect_total += 1
    aspect_ids.add(aspect.id)
    aspect_entities.add(aspect.entity)
    #print(f"===== aspect {i}: {aspect.id} entity={aspect.entity}")

print(
    f"Service aspects returned: {aspect_total}; unique aspect IDs: {len(aspect_ids)}; "
    f"unique service entities: {len(aspect_entities)}"
)
