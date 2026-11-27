import inspect
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from fastapi import Query, Request

from tables.jsonapi.document import Links
from tables.jsonapi.errors import JsonApiError

Fieldsets = dict[str, set[str]]


def include_param(*allowed: str) -> Callable[..., set[str]]:
    """`?include=a,b` -> {"a", "b"}; 400 for any path not in `allowed`."""
    description = "Comma-separated related resources to include: " + ", ".join(allowed)

    def dependency(include: str | None = Query(None, description=description)) -> set[str]:
        if not include:
            return set()
        paths = {p.strip() for p in include.split(",") if p.strip()}
        if unknown := paths - set(allowed):
            raise JsonApiError(
                400,
                "Unsupported include",
                f"Cannot include {', '.join(sorted(unknown))}. Allowed: {', '.join(allowed)}.",
                parameter="include",
            )
        return paths

    return dependency


def known_filters(*allowed: str) -> Callable[..., None]:
    """Rejects `filter[name]` parameters whose name is not in `allowed`."""

    def dependency(request: Request) -> None:
        for key in request.query_params:
            if key.startswith("filter[") and key.endswith("]") and key[7:-1] not in allowed:
                raise JsonApiError(
                    400,
                    "Unsupported filter",
                    f"Cannot filter by '{key[7:-1]}'. Allowed: {', '.join(allowed)}.",
                    parameter=key,
                )

    return dependency


def fieldsets_param(known: Mapping[str, frozenset[str]]) -> Callable[..., Fieldsets]:
    """`known` maps each resource type to its valid field names."""

    def dependency(request: Request, **_: Any) -> Fieldsets:
        fieldsets: Fieldsets = {}
        for key, value in request.query_params.items():
            if not (key.startswith("fields[") and key.endswith("]")):
                continue
            type_ = key[len("fields[") : -1]
            if type_ not in known:
                raise JsonApiError(
                    400, "Unsupported fieldset", f"This endpoint has no '{type_}'.", parameter=key
                )
            fields = {f.strip() for f in value.split(",") if f.strip()}
            if unknown := fields - known[type_]:
                raise JsonApiError(
                    400,
                    "Unknown field",
                    f"'{type_}' has no field(s): {', '.join(sorted(unknown))}.",
                    parameter=key,
                )
            fieldsets[type_] = fields
        return fieldsets

    # Expose one documented `fields[type]` query parameter per resource type.
    params = [
        inspect.Parameter("request", inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Request)
    ]
    params += [
        inspect.Parameter(
            f"fields_{i}",
            inspect.Parameter.KEYWORD_ONLY,
            annotation=str | None,
            default=Query(
                None,
                alias=f"fields[{type_}]",
                description=f"Comma-separated fields of '{type_}' to return: "
                + ", ".join(sorted(names)),
            ),
        )
        for i, (type_, names) in enumerate(known.items())
    ]
    dependency.__signature__ = inspect.Signature(params)  # type: ignore[attr-defined]
    return dependency


def apply_fieldsets(document: dict[str, Any], fieldsets: Fieldsets) -> dict[str, Any]:
    """Prune attributes/relationships of a serialized document in place."""
    if not fieldsets:
        return document
    data = document.get("data")
    resources = (data if isinstance(data, list) else [data] if data else []) + document.get(
        "included", []
    )
    for resource in resources:
        wanted = fieldsets.get(resource["type"])
        if wanted is None:
            continue
        for member in ("attributes", "relationships"):
            if member in resource:
                resource[member] = {k: v for k, v in resource[member].items() if k in wanted}
                if not resource[member]:
                    del resource[member]
    return document


@dataclass(frozen=True)
class Page:
    number: int
    size: int

    @property
    def offset(self) -> int:
        return (self.number - 1) * self.size

    def links(self, request: Request, total: int) -> Links:
        last = max(1, math.ceil(total / self.size))

        def at(n: int) -> str:
            return str(
                request.url.include_query_params(**{"page[number]": n, "page[size]": self.size})
            )

        return Links(
            self_=at(self.number),
            first=at(1),
            last=at(last),
            prev=at(self.number - 1) if self.number > 1 else None,
            next=at(self.number + 1) if self.number < last else None,
        )


def page_param(
    number: int = Query(1, ge=1, alias="page[number]"),
    size: int = Query(25, ge=1, le=100, alias="page[size]"),
) -> Page:
    return Page(number=number, size=size)
