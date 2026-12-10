from fastapi import Depends, FastAPI

from .service import authenticate, list_notes

app = FastAPI()


@app.post("/api/account/login")
def login(user: str):
    return authenticate(user)


@app.get("/api/notes")
def notes(user=Depends(authenticate)):  # noqa: B008 - this fixture declares a FastAPI dependency.
    return list_notes(user)
