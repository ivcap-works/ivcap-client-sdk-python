from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import Any, TypeVar

from attrs import define as _attrs_define
from attrs import field as _attrs_field
from dateutil.parser import isoparse

from ..types import UNSET, Unset

T = TypeVar("T", bound="Readqueueresponse")


@_attrs_define
class Readqueueresponse:
    """
    Example:
        {'bytes': 8823655499316616494, 'consumer-count': 3537273299306973285, 'created-at': '1996-12-19T16:39:57-08:00',
            'description': 'Events for the event service', 'first-time': '1996-12-19T16:39:57-08:00', 'id':
            'urn:ivcap:queue:123e4567-e89b-12d3-a456-426614174000', 'last-time': '1996-12-19T16:39:57-08:00', 'name':
            'events', 'total-messages': 12593076062238485984}

    Attributes:
        created_at (datetime.datetime): Timestamp when the queue was created Example: 1996-12-19T16:39:57-08:00.
        id (str): ID Example: urn:ivcap:queue:123e4567-e89b-12d3-a456-426614174000.
        name (str): Name of the queue. Example: events.
        bytes_ (int | Unset): Number of bytes in the queue Example: 7409664754160475411.
        consumer_count (int | Unset): Number of consumers Example: 8220973392880417104.
        description (str | Unset): Description of the queue. Example: Events for the event service.
        first_time (datetime.datetime | Unset): Timestamp of the first message in the queue Example:
            1996-12-19T16:39:57-08:00.
        last_time (datetime.datetime | Unset): Timestamp of the last message in the queue Example:
            1996-12-19T16:39:57-08:00.
        total_messages (int | Unset): Number of messages sent to the queue Example: 18085974087404329575.
    """

    created_at: datetime.datetime
    id: str
    name: str
    bytes_: int | Unset = UNSET
    consumer_count: int | Unset = UNSET
    description: str | Unset = UNSET
    first_time: datetime.datetime | Unset = UNSET
    last_time: datetime.datetime | Unset = UNSET
    total_messages: int | Unset = UNSET
    additional_properties: dict[str, Any] = _attrs_field(init=False, factory=dict)

    def to_dict(self) -> dict[str, Any]:
        created_at = self.created_at.isoformat()

        id = self.id

        name = self.name

        bytes_ = self.bytes_

        consumer_count = self.consumer_count

        description = self.description

        first_time: str | Unset = UNSET
        if not isinstance(self.first_time, Unset):
            first_time = self.first_time.isoformat()

        last_time: str | Unset = UNSET
        if not isinstance(self.last_time, Unset):
            last_time = self.last_time.isoformat()

        total_messages = self.total_messages

        field_dict: dict[str, Any] = {}
        field_dict.update(self.additional_properties)
        field_dict.update(
            {
                "created-at": created_at,
                "id": id,
                "name": name,
            }
        )
        if bytes_ is not UNSET:
            field_dict["bytes"] = bytes_
        if consumer_count is not UNSET:
            field_dict["consumer-count"] = consumer_count
        if description is not UNSET:
            field_dict["description"] = description
        if first_time is not UNSET:
            field_dict["first-time"] = first_time
        if last_time is not UNSET:
            field_dict["last-time"] = last_time
        if total_messages is not UNSET:
            field_dict["total-messages"] = total_messages

        return field_dict

    @classmethod
    def from_dict(cls: type[T], src_dict: Mapping[str, Any]) -> T:
        d = dict(src_dict)
        created_at = isoparse(d.pop("created-at"))

        id = d.pop("id")

        name = d.pop("name")

        bytes_ = d.pop("bytes", UNSET)

        consumer_count = d.pop("consumer-count", UNSET)

        description = d.pop("description", UNSET)

        _first_time = d.pop("first-time", UNSET)
        first_time: datetime.datetime | Unset
        if _first_time is None or isinstance(_first_time, Unset):
            first_time = UNSET
        else:
            first_time = isoparse(_first_time)

        _last_time = d.pop("last-time", UNSET)
        last_time: datetime.datetime | Unset
        if _last_time is None or isinstance(_last_time, Unset):
            last_time = UNSET
        else:
            last_time = isoparse(_last_time)

        total_messages = d.pop("total-messages", UNSET)

        readqueueresponse = cls(
            created_at=created_at,
            id=id,
            name=name,
            bytes_=bytes_,
            consumer_count=consumer_count,
            description=description,
            first_time=first_time,
            last_time=last_time,
            total_messages=total_messages,
        )

        readqueueresponse.additional_properties = d
        return readqueueresponse

    @property
    def additional_keys(self) -> list[str]:
        return list(self.additional_properties.keys())

    def __getitem__(self, key: str) -> Any:
        return self.additional_properties[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.additional_properties[key] = value

    def __delitem__(self, key: str) -> None:
        del self.additional_properties[key]

    def __contains__(self, key: str) -> bool:
        return key in self.additional_properties
