from fastapi import FastAPI

from .store import lookup_record

app = FastAPI()


@app.get("/orders/{order_id}")
def load_order(order_id: str) -> dict[str, str]:
    return lookup_record(order_id)
