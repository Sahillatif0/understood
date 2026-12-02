class RecordStore:
    def lookup(self, order_id: str) -> dict[str, str]:
        return {"order_id": order_id, "status": "ready"}


def lookup_record(order_id: str) -> dict[str, str]:
    return {"order_id": order_id, "status": "ready"}
