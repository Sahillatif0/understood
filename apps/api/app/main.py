from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.architecture.routes import router as architecture_router
from app.assessments.routes import router as assessments_router
from app.core.config import get_settings
from app.core.database import get_engine
from app.experience import changes as experience_changes  # noqa: F401
from app.experience.provider_routes import router as provider_router
from app.experience.routes import router as experience_router
from app.intelligence.providers import (
    automatic_generation_allowed,
    remote_source_allowed,
    remote_source_repository,
)
from app.learning.routes import router as learning_router
from app.mastery.routes import router as mastery_router
from app.repositories.routes import router
from app.retrieval.routes import router as retrieval_router

_settings = get_settings()
app = FastAPI(title="Understood", version="0.1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(_settings.allowed_hosts))
app.include_router(router)
app.include_router(architecture_router)
app.include_router(retrieval_router)
app.include_router(learning_router)
app.include_router(mastery_router)
app.include_router(assessments_router)
app.include_router(experience_router)
app.include_router(provider_router)


@app.middleware("http")
async def restrict_mutations(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        try:
            parsed = urlsplit(origin) if origin is not None else None
            allowed = parsed is None or (
                parsed.scheme in {"http", "https"}
                and parsed.hostname in _settings.allowed_origin_hosts
                and parsed.port in _settings.allowed_origin_ports
                and parsed.username is None
                and parsed.password is None
                and not parsed.path
                and not parsed.query
                and not parsed.fragment
            )
        except ValueError:
            allowed = False
        if not allowed or request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse(
                {"code": "invalid_origin", "message": "Use a local Understood client."},
                403,
                headers={"Cache-Control": "no-store"},
            )
    token = remote_source_allowed.set(True)
    repo_token = remote_source_repository.set(None)
    auto_token = automatic_generation_allowed.set(True)
    try:
        response = await call_next(request)
        if request.url.path.startswith("/api/v1/"):
            response.headers["Cache-Control"] = "no-store"
        return response
    finally:
        automatic_generation_allowed.reset(auto_token)
        remote_source_repository.reset(repo_token)
        remote_source_allowed.reset(token)


@app.exception_handler(PoolTimeout)
async def pool_busy(_request: Request, _exc: PoolTimeout) -> JSONResponse:
    return JSONResponse(
        {"code": "database_busy", "message": "Database busy. Try again shortly."},
        status_code=503,
        headers={"Retry-After": "3"},
    )


@app.exception_handler(HTTPException)
async def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
    payload = (
        exc.detail
        if isinstance(exc.detail, dict)
        else {
            "code": "request_failed",
            "message": str(exc.detail),
        }
    )
    return JSONResponse(payload, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        {
            "code": "invalid_input",
            "message": "Check the request fields.",
            "details": [
                {"field": ".".join(map(str, error["loc"])), "type": error["type"]}
                for error in exc.errors()
            ],
        },
        status_code=422,
    )


@app.get("/healthz", tags=["system"])
def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}


@app.get("/readyz", tags=["system"], responses={503: {"description": "Database unavailable"}})
def readiness(response: Response) -> dict[str, Literal["ready", "unavailable"]]:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        response.status_code = 503
        return {"status": "unavailable"}
    return {"status": "ready"}
