from typing import Literal

from fastapi import FastAPI, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import get_engine

app = FastAPI(title="Understood", version="0.1.0")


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
