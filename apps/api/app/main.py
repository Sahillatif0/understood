from typing import Literal

from fastapi import FastAPI

app = FastAPI(title="Understood", version="0.1.0")


@app.get("/healthz", tags=["system"])
def health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}
