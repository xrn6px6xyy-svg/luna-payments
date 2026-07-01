import logging

from fastapi import FastAPI

from app.api.payments import router as payments_router
from app.config import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="Luna Payments", version="1.0.0")
app.include_router(payments_router)


@app.get("/health", tags=["infra"])
async def health() -> dict:
    return {"status": "ok"}


if settings.debug:

    @app.post("/debug/webhook-sink", tags=["infra"])
    async def webhook_sink(payload: dict) -> dict:
        logging.getLogger("webhook-sink").info("received webhook: %s", payload)
        return {"received": True}
