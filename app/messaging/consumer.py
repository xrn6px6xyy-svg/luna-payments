import asyncio
import logging
import random
import uuid
from datetime import datetime, timezone

from faststream.rabbit import RabbitMessage

from app.config import settings
from app.db import async_session_factory
from app.messaging.broker import (
    ATTEMPTS_HEADER,
    broker,
    dlx_exchange,
    new_queue,
    payments_exchange,
    retry_routing_key,
)
from app.models import Payment, PaymentStatus
from app.webhook import WebhookError, send_webhook

logger = logging.getLogger("consumer")


async def _emulate_and_persist(payment_id: uuid.UUID) -> Payment | None:
    async with async_session_factory() as session:
        payment = await session.get(Payment, payment_id)
        if payment is None:
            return None
        if payment.status != PaymentStatus.pending.value:
            return payment

    await asyncio.sleep(random.uniform(settings.process_min_seconds, settings.process_max_seconds))
    result = (
        PaymentStatus.succeeded if random.random() < settings.success_rate else PaymentStatus.failed
    ).value

    async with async_session_factory() as session:
        async with session.begin():
            payment = await session.get(Payment, payment_id, with_for_update=True)
            if payment is None:
                return None
            if payment.status == PaymentStatus.pending.value:
                payment.status = result
                payment.processed_at = datetime.now(timezone.utc)
        return payment


async def _mark_webhook_delivered(payment_id: uuid.UUID) -> None:
    async with async_session_factory() as session:
        async with session.begin():
            payment = await session.get(Payment, payment_id, with_for_update=True)
            if payment is not None and payment.webhook_delivered_at is None:
                payment.webhook_delivered_at = datetime.now(timezone.utc)


async def _route_failure(payload: dict, attempts: int, error: str) -> None:
    if attempts < settings.max_delivery_attempts:
        logger.warning(
            "payment %s: attempt %d failed (%s), scheduling retry",
            payload.get("payment_id"), attempts, error,
        )
        await broker.publish(
            payload,
            exchange=payments_exchange,
            routing_key=retry_routing_key(attempts),
            persist=True,
            headers={ATTEMPTS_HEADER: attempts + 1},
        )
    else:
        logger.error(
            "payment %s: exhausted %d attempts (%s), -> DLQ",
            payload.get("payment_id"), attempts, error,
        )
        await broker.publish(
            {**payload, "error": error, "attempts": attempts},
            exchange=dlx_exchange,
            routing_key="dead",
            persist=True,
        )


@broker.subscriber(new_queue)
async def process_payment(payload: dict, msg: RabbitMessage) -> None:
    try:
        attempts = int(msg.headers.get(ATTEMPTS_HEADER, 1))
        payment_id = uuid.UUID(str(payload["payment_id"]))
    except (KeyError, ValueError, TypeError) as exc:
        logger.error("poison message %r: %s -> DLQ", payload, exc)
        await broker.publish(
            {"payload": payload, "error": f"poison: {exc}"},
            exchange=dlx_exchange,
            routing_key="dead",
            persist=True,
        )
        return

    try:
        payment = await _emulate_and_persist(payment_id)
        if payment is None:
            logger.error("payment %s not found, dropping", payment_id)
            return
        if payment.webhook_delivered_at is not None:
            logger.info("payment %s webhook already delivered, skipping", payment.id)
            return
        await send_webhook(payment.webhook_url, payment.id, payment.status)
        await _mark_webhook_delivered(payment.id)
        logger.info("payment %s processed: %s, webhook delivered", payment.id, payment.status)
    except WebhookError as exc:
        await _route_failure(payload, attempts, str(exc))
    except Exception as exc:
        logger.exception("payment %s: unexpected error", payment_id)
        await _route_failure(payload, attempts, repr(exc))
