#
# Copyright (c) 2023-2026 Commonwealth Scientific and Industrial Research Organisation (CSIRO). All rights reserved.
# Use of this source code is governed by a BSD-style license that can be
# found in the LICENSE file. See the AUTHORS file for names of contributors.
#
"""Resolve references to aspect values inside request models.

A request field may hold, instead of a literal value, a reference of the form

    urn:ivcap:aspect:<uuid>#<json-pointer>

where the fragment is an RFC 6901 JSON Pointer (e.g. '#/depth' or
'#/items/0/name') selecting a value inside the aspect's content. An empty
pointer ('urn:ivcap:aspect:<uuid>#') selects the whole content. The '#' is
required: a bare aspect URN is never replaced (a warning is logged instead,
as it most likely is a reference missing its path).

Fields that legitimately hold an aspect URN are declared with the
'AspectUrn' type (or 'Annotated[str, ASPECT_URN]'); their values are never
resolved and don't trigger a warning.

Models opt in with '@with_schema(...)' (enabled by default, disable with
'aspect_refs=False') or '@with_aspect_refs'. When such a model is validated
with a resolver in the validation context (key 'resolve_aspect', see
'ASPECT_RESOLVER_CONTEXT_KEY'), references anywhere in the raw input -
including inside nested models, lists and dicts - are replaced by the
referenced value *before* pydantic's normal parsing, so all type coercions
and field constraints apply to the resolved value. The walk follows the
model's field types to find 'AspectUrn' declarations. Resolved values are
not themselves scanned for further references.

Without a resolver in the context the input is left untouched, so a model can
still be validated offline (references then simply fail type validation for
non-string fields).
"""

from __future__ import annotations

import logging
import types
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Annotated, Any, Union, cast, get_args, get_origin
from urllib.parse import unquote

from pydantic import BaseModel, ValidationInfo, model_validator
from pydantic.fields import FieldInfo

if TYPE_CHECKING:
    from ivcap_client.ivcap import IVCAP

ASPECT_URN_PREFIX = "urn:ivcap:aspect:"
ASPECT_RESOLVER_CONTEXT_KEY = "resolve_aspect"

# Set on model classes which carry the resolving validator themselves.
_ASPECT_REFS_FLAG = "__ivcap_aspect_refs__"

logger = logging.getLogger("ivcap.aspect_ref")


class _AspectUrnMarker:
    """Annotation marker declaring a value to be an aspect URN in its own
    right, i.e. never to be resolved."""

    def __repr__(self) -> str:
        return "ASPECT_URN"


ASPECT_URN = _AspectUrnMarker()
"""Marker for 'Annotated[str, ASPECT_URN]'."""

AspectUrn = Annotated[str, ASPECT_URN]
"""A field type for values which *are* aspect URNs and must not be resolved,
e.g. 'source: AspectUrn' or 'sources: list[AspectUrn]'."""

AspectResolver = Callable[[str], Any]
"""Maps a reference ('urn:ivcap:aspect:<uuid>[#<pointer>]') to the referenced
value. Must raise 'ValueError' if the reference cannot be resolved, so the
failure is reported as a regular pydantic 'ValidationError'."""


def is_aspect_urn(v: Any) -> bool:
    """True if 'v' is a string starting with 'urn:ivcap:aspect:'."""
    return isinstance(v, str) and v.startswith(ASPECT_URN_PREFIX)


def is_aspect_ref(v: Any) -> bool:
    """True if 'v' is an aspect reference, i.e. an aspect URN with a '#'
    fragment (JSON Pointer) selecting a value inside the aspect."""
    return is_aspect_urn(v) and "#" in v


def split_aspect_ref(ref: str) -> tuple[str, str]:
    """Split 'urn:ivcap:aspect:<uuid>#<pointer>' into (urn, pointer).
    The pointer is percent-decoded (RFC 6901, section 6) and '' if absent."""
    urn, _, fragment = ref.partition("#")
    return urn, unquote(fragment)


def resolve_json_pointer(doc: Any, pointer: str) -> Any:
    """Return the value in 'doc' identified by the RFC 6901 JSON Pointer
    'pointer' ('' denotes the whole document). Raises 'ValueError' if the
    pointer is malformed or does not identify a value."""
    if pointer == "":
        return doc
    if not pointer.startswith("/"):
        raise ValueError(f"invalid JSON pointer {pointer!r} - must start with '/'")
    cur = doc
    for raw in pointer[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict):
            if token not in cur:
                raise ValueError(f"JSON pointer {pointer!r}: no member {token!r}")
            cur = cur[token]
        elif isinstance(cur, list):
            if not token.isdigit() or (len(token) > 1 and token[0] == "0"):
                raise ValueError(f"JSON pointer {pointer!r}: invalid index {token!r}")
            idx = int(token)
            if idx >= len(cur):
                raise ValueError(f"JSON pointer {pointer!r}: index {idx} out of range")
            cur = cur[idx]
        else:
            raise ValueError(
                f"JSON pointer {pointer!r}: cannot descend into {type(cur).__name__}"
            )
    return cur


def fetch_aspect_content(ivcap: IVCAP, urn: str) -> Any:
    """Return the content of aspect 'urn' using the IVCAP client 'ivcap'.
    Works with both the remote 'IVCAP' and the file-based 'LocalIVCAP'."""
    get_aspect: Any = getattr(ivcap, "get_aspect", None)  # only on LocalIVCAP
    if get_aspect is not None:
        return get_aspect(urn).content
    from ivcap_client.aspect import Aspect

    return Aspect(ivcap, id=urn).content  # lazily fetched on first access


def make_aspect_resolver(
    ivcap: IVCAP | Callable[[], IVCAP] | None,
    *,
    fetch: Callable[[Any, str], Any] = fetch_aspect_content,
) -> AspectResolver:
    """Create an 'AspectResolver' backed by an IVCAP client.

    Each aspect is fetched at most once per resolver, however many references
    (with different pointers) point into it.

    Args:
        ivcap: The IVCAP client, or a zero-argument callable returning it
            (e.g. 'lambda: job_context.ivcap') so the client is only created
            when the first reference is encountered. May be None if 'fetch'
            doesn't need a client (e.g. in tests).
        fetch: 'fetch(client, urn)' returning the content of aspect 'urn'.
            Defaults to 'fetch_aspect_content'.

    Returns:
        A function mapping a reference to the referenced value, raising
        'ValueError' if it cannot be resolved.
    """
    cache: dict[str, Any] = {}

    def resolve(ref: str) -> Any:
        urn, pointer = split_aspect_ref(ref)
        if urn not in cache:
            client = ivcap() if callable(ivcap) else ivcap
            try:
                cache[urn] = fetch(client, urn)
            except Exception as e:
                raise ValueError(f"cannot resolve aspect '{urn}': {e}") from e
        try:
            return resolve_json_pointer(cache[urn], pointer)
        except ValueError as e:
            raise ValueError(f"cannot resolve '{ref}': {e}") from e

    return resolve


def resolve_aspect_refs(
    data: Any, resolver: AspectResolver, model: type[BaseModel] | None = None
) -> Any:
    """Return a copy of 'data' with every aspect reference (see
    'is_aspect_ref') replaced by 'resolver(ref)'.

    If 'model' is given, 'data' is the raw input for that model and its field
    types are followed to skip values declared as 'AspectUrn'. Bare aspect
    URNs (without '#') outside such fields are left as is, with a warning.
    """
    if model is not None and isinstance(data, dict):
        return _walk_model(data, model, resolver, "")
    return _walk(data, None, resolver, "")


def _unwrap(tp: Any) -> tuple[Any, list[Any]]:
    """Strip (possibly nested) 'Annotated[...]', returning (type, metadata)."""
    meta: list[Any] = []
    while get_origin(tp) is Annotated:
        args = get_args(tp)
        tp, meta = args[0], meta + list(args[1:])
    return tp, meta


def _is_marked(meta: Sequence[Any]) -> bool:
    return any(isinstance(m, _AspectUrnMarker) for m in meta)


def _is_union(tp: Any) -> bool:
    return get_origin(tp) in (Union, types.UnionType)


def _is_model(tp: Any) -> bool:
    return isinstance(tp, type) and issubclass(tp, BaseModel)


def _walk(value: Any, tp: Any, resolver: AspectResolver, path: str) -> Any:
    """Resolve references in 'value', which is expected to be of type 'tp'
    ('None' if unknown, in which case everything is scanned)."""
    tp, meta = _unwrap(tp)
    if _is_marked(meta):
        return value

    if _is_union(tp):
        raw_arms = [a for a in get_args(tp) if a is not type(None)]
        arms = [_unwrap(a) for a in raw_arms]
        if isinstance(value, str) and any(_is_marked(m) for _, m in arms):
            return value  # e.g. 'AspectUrn | None'
        if len(raw_arms) == 1:
            return _walk(value, raw_arms[0], resolver, path)  # 'X | None'
        models = [a for a, _ in arms if _is_model(a)]
        # a dict against exactly one model arm is taken to be that model;
        # otherwise the union is ambiguous - scan without type guidance
        tp = models[0] if isinstance(value, dict) and len(models) == 1 else None

    if isinstance(value, str):
        if is_aspect_ref(value):
            return resolver(value)
        if is_aspect_urn(value):
            logger.warning(
                f"'{path or '/'}': aspect URN '{value}' without '#<json-pointer>' is "
                "not resolved - append '#' (whole aspect) or '#/path' to resolve it, "
                "or declare the field as 'AspectUrn' if it is meant to be a URN"
            )
        return value

    origin = get_origin(tp)
    args = get_args(tp)
    if isinstance(value, dict):
        if _is_model(tp):
            if getattr(tp, _ASPECT_REFS_FLAG, False):
                return value  # resolved by that model's own validator
            return _walk_model(value, tp, resolver, path)
        vt = (
            args[1]
            if isinstance(origin, type)
            and issubclass(origin, Mapping)
            and len(args) == 2
            else None
        )
        return {k: _walk(v, vt, resolver, f"{path}/{k}") for k, v in value.items()}

    if isinstance(value, list):
        if origin is tuple and args and not (len(args) == 2 and args[1] is Ellipsis):
            ets = [args[i] if i < len(args) else None for i in range(len(value))]
        else:
            et = (
                args[0]
                if isinstance(origin, type)
                and issubclass(origin, (Sequence, set, frozenset))
                and args
                else None
            )
            ets = [et] * len(value)
        return [
            _walk(v, et, resolver, f"{path}/{i}")
            for i, (v, et) in enumerate(zip(value, ets))
        ]

    return value


def _field_keys(name: str, fi: FieldInfo) -> list[str]:
    keys = [name]
    for alias in (fi.alias, fi.validation_alias):
        if isinstance(alias, str):
            keys.append(alias)
    return keys


def _walk_model(
    data: dict[str, Any], model: type[BaseModel], resolver: AspectResolver, path: str
) -> dict[str, Any]:
    fields: dict[str, FieldInfo] = {}
    for name, fi in model.model_fields.items():
        for k in _field_keys(name, fi):
            fields[k] = fi
    out: dict[str, Any] = {}
    for k, v in data.items():
        fi = fields.get(k)
        p = f"{path}/{k}"
        if fi is None:
            out[k] = _walk(v, None, resolver, p)  # unknown/extra field
        elif _is_marked(fi.metadata):
            out[k] = v
        else:
            out[k] = _walk(v, fi.annotation, resolver, p)
    return out


def _resolve_refs_validator(cls, data: Any, info: ValidationInfo) -> Any:
    resolver = (info.context or {}).get(ASPECT_RESOLVER_CONTEXT_KEY)
    if resolver is None:
        return data
    return resolve_aspect_refs(data, resolver, model=cls)


def aspect_refs_namespace() -> dict[str, Any]:
    """Class-namespace entries installing the reference-resolving 'before'
    validator. Used when creating a (sub)class with 'type(...)'."""
    return {
        _ASPECT_REFS_FLAG: True,
        "_resolve_aspect_refs": model_validator(mode="before")(
            cast(Any, classmethod(_resolve_refs_validator))
        ),
    }


def with_aspect_refs(cls):
    """Class decorator enabling aspect references for a pydantic model.

    Pydantic only collects validators at class creation, so this returns a
    subclass of 'cls' (same name, qualname, module and doc) with the
    resolving validator added. It runs before any 'mode="before"' validators
    defined on 'cls' itself, which therefore see the resolved values.
    """
    ns = {
        "__module__": cls.__module__,
        "__qualname__": getattr(cls, "__qualname__", cls.__name__),
        "__doc__": cls.__doc__,
        **aspect_refs_namespace(),
    }
    return type(cls)(cls.__name__, (cls,), ns)
