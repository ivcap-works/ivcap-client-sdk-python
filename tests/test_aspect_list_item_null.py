from ivcap_client.models.aspect_list_item_rt import AspectListItemRT
from ivcap_client.types import UNSET

BASE = {
    "id": "urn:ivcap:aspect:1",
    "entity": "urn:e:1",
    "schema": "urn:s:1",
    "valid-from": "2026-10-30T06:17:55Z",
    "content-type": "application/json",
}


def test_valid_to_null_is_unset():
    item = AspectListItemRT.from_dict({**BASE, "valid-to": None})
    assert item.valid_to is UNSET


def test_valid_to_absent_is_unset():
    item = AspectListItemRT.from_dict(BASE)
    assert item.valid_to is UNSET


def test_valid_to_value_is_parsed():
    item = AspectListItemRT.from_dict({**BASE, "valid-to": "2026-11-01T00:00:00Z"})
    assert item.valid_to.year == 2026 and item.valid_to.month == 11
