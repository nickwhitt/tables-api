from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from tables.jsonapi.document import Error, ErrorDocument, ErrorSource, JsonApiResponse


class JsonApiError(Exception):
    def __init__(
        self, status: int, title: str, detail: str | None = None, *, parameter: str | None = None
    ) -> None:
        super().__init__(detail or title)
        self.status = status
        self.error = Error(
            status=str(status),
            title=title,
            detail=detail,
            source=ErrorSource(parameter=parameter) if parameter else None,
        )


def error_response(status: int, errors: list[Error]) -> JsonApiResponse:
    return JsonApiResponse(ErrorDocument(errors=errors).model_dump(mode="json"), status_code=status)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(JsonApiError)
    async def _jsonapi_error(_: Request, exc: JsonApiError) -> JsonApiResponse:
        return error_response(exc.status, [exc.error])

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JsonApiResponse:
        title = HTTPStatus(exc.status_code).phrase
        detail = exc.detail if isinstance(exc.detail, str) and exc.detail != title else None
        return error_response(
            exc.status_code, [Error(status=str(exc.status_code), title=title, detail=detail)]
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JsonApiResponse:
        # JSON:API requires 400, not 422, for invalid query parameters.
        errors = []
        for err in exc.errors():
            loc = err.get("loc", ())
            parameter = str(loc[1]) if len(loc) > 1 and loc[0] in ("query", "path") else None
            errors.append(
                Error(
                    status="400",
                    title="Invalid parameter",
                    detail=err.get("msg"),
                    source=ErrorSource(parameter=parameter) if parameter else None,
                )
            )
        return error_response(400, errors)
