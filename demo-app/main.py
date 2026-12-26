import os

from fastapi import FastAPI

PAYMENT_URL = os.getenv("PAYMENT_URL")
if not PAYMENT_URL:
    raise RuntimeError("PAYMENT_URL is missing. Set it before starting checkout-api.")

app = FastAPI(title="checkout-api")


@app.get("/health")
def health():
    return {"status": "ok"}