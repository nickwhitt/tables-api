from collections.abc import Iterator
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from tables.jsonapi.document import ErrorDocument, JsonApiModel, JsonApiResponse
from tables.jsonapi.query import Fieldsets, apply_fieldsets


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


def render(document: JsonApiModel, fieldsets: Fieldsets | None = None) -> JsonApiResponse:
    payload = document.model_dump(mode="json")
    return JsonApiResponse(apply_fieldsets(payload, fieldsets or {}))


ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorDocument, "description": "Invalid query parameter"},
    404: {"model": ErrorDocument, "description": "Not found"},
}
