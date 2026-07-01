import uuid

import httpx

from app.config import settings


class WebhookError(Exception):
    pass


async def send_webhook(url: str, payment_id: uuid.UUID, status: str) -> None:
    payload = {"event_id": str(payment_id), "payment_id": str(payment_id), "status": status}
    try:
        async with httpx.AsyncClient(timeout=settings.webhook_timeout_seconds) as client:
            resp = await client.post(url, json=payload)
    except httpx.HTTPError as exc:
        raise WebhookError(f"webhook request failed: {exc}") from exc

    if resp.status_code >= 300:
        raise WebhookError(f"webhook returned status {resp.status_code}")
