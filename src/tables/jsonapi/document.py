from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, model_serializer
from pydantic_core.core_schema import SerializerFunctionWrapHandler
from starlette.responses import JSONResponse

MEDIA_TYPE = "application/vnd.api+json"


class JsonApiResponse(JSONResponse):
    media_type = MEDIA_TYPE


class JsonApiModel(BaseModel):
    """Omits None-valued members, except `null_if_set` fields explicitly set to None."""

    model_config = ConfigDict(validate_by_name=True, serialize_by_alias=True)
    null_if_set: ClassVar[frozenset[str]] = frozenset()

    @model_serializer(mode="wrap")
    def _omit_nulls(self, handler: SerializerFunctionWrapHandler) -> Any:
        data = handler(self)
        drop = {
            field.alias or name
            for name, field in type(self).model_fields.items()
            if getattr(self, name) is None
            and not (name in self.null_if_set and name in self.model_fields_set)
        }
        return {key: value for key, value in data.items() if key not in drop}


class JsonApiObject(JsonApiModel):
    version: str = "1.1"


class Links(JsonApiModel):
    self_: str | None = Field(None, alias="self")
    related: str | None = None
    first: str | None = None
    prev: str | None = None
    next: str | None = None
    last: str | None = None


class ResourceIdentifier(JsonApiModel):
    type: str
    id: str


class Relationship(JsonApiModel):
    null_if_set: ClassVar[frozenset[str]] = frozenset({"data"})

    data: ResourceIdentifier | list[ResourceIdentifier] | None = None
    links: Links | None = None


class Resource(JsonApiModel):
    type: str
    id: str
    attributes: BaseModel
    relationships: dict[str, Relationship] | None = None
    links: Links | None = None

    # Valid relationship names for `fields[...]`.
    relationship_names: ClassVar[frozenset[str]] = frozenset()


class Document[DataT](JsonApiModel):
    data: DataT
    included: list[Any] | None = None  # narrowed by subclasses
    links: Links | None = None
    meta: dict[str, Any] | None = None
    jsonapi: JsonApiObject = Field(default_factory=JsonApiObject)


class ErrorSource(JsonApiModel):
    parameter: str | None = None
    pointer: str | None = None


class Error(JsonApiModel):
    status: str
    title: str
    detail: str | None = None
    source: ErrorSource | None = None


class ErrorDocument(JsonApiModel):
    errors: list[Error]
    jsonapi: JsonApiObject = Field(default_factory=JsonApiObject)
