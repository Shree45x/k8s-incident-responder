import os
from uuid import uuid4

from fastapi import FastAPI, Query

PAYMENT_URL = os.getenv("PAYMENT_URL")
if not PAYMENT_URL:
    raise RuntimeError("PAYMENT_URL is missing. Set it before starting checkout-api.")

app = FastAPI(title="checkout-api")

# Keeps every block in use, so Python cannot free the memory.
memory_blocks: list[bytes] = []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/checkout")
def checkout():
    return {"order_id": str(uuid4()), "status": "confirmed"}


@app.post("/use-memory")
def use_memory(mb: int = Query(default=50, ge=1, le=500)):
    memory_blocks.append(b"x" * (mb * 1024 * 1024))
    return {"added_mb": mb, "total_mb": sum(map(len, memory_blocks)) // (1024 * 1024)}