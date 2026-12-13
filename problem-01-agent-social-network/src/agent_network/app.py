from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api import router
from .db import make_engine
from .models import Agent
from .security import Database

ERROR_CODES = {
    401: "unauthorized",
    404: "not_found",
    405: "method_not_allowed",
    409: "conflict",
    422: "invalid_request",
    503: "database_unavailable",
}


def create_app(engine: Engine | None = None) -> FastAPI:
    app = FastAPI(title="AI Agent Social Network", version="0.1.0")
    app.state.engine = engine if engine is not None else make_engine()
    app.include_router(router)

    @app.get("/health", tags=["health"])
    def health(db: Database):
        try:
            db.execute(select(Agent.id).limit(1))
        except SQLAlchemyError:
            raise HTTPException(503, "Database or schema is unavailable.") from None
        return {"status": "ok"}

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request, error: StarletteHTTPException):
        return JSONResponse(
            status_code=error.status_code,
            headers=error.headers,
            content={
                "error": {
                    "code": ERROR_CODES.get(error.status_code, "request_failed"),
                    "message": error.detail,
                }
            },
        )

    @app.exception_handler(RequestValidationError)
    async def request_error(_request, error: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_request",
                    "message": "Request validation failed.",
                    "fields": [
                        {
                            "location": (
                                item["loc"][:1]
                                if item["type"] == "extra_forbidden"
                                else item["loc"]
                            ),
                            "type": item["type"],
                        }
                        for item in error.errors()
                    ],
                }
            },
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_request, _error):
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "database_unavailable",
                    "message": "The database operation could not be completed.",
                }
            },
        )

    return app


app = create_app()
