from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_session_factory


def session() -> Iterator[Session]:
    with get_session_factory().begin() as connection:
        yield connection


Database = Annotated[Session, Depends(session, scope="function")]


def fail(status: int, code: str, message: str) -> HTTPException:
    return HTTPException(status, detail={"code": code, "message": message})
