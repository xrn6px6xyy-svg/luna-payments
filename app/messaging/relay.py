import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import settings
from app.db import async_session_factory
from app.messaging.broker import ATTEMPTS_HEADER, broker, payments_exchange
from app.models import OutboxEvent


logger = logging.getLogger("relay")


async def _fetch_unpublished() -> list[tuple]:
    async with async_session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(OutboxEvent)
                    .where(OutboxEvent.published_at.is_(None))
                    .order_by(OutboxEvent.created_at)
                    .limit(settings.outbox_batch_size)
                )
            )
            .scalars()
            .all()
        )
        return [(event.id, event.payload) for event in rows]


async def _mark_published(event_id) -> None:
    async with async_session_factory() as session:
        async with session.begin():
            event = await session.get(OutboxEvent, event_id)
            if event is not None and event.published_at is None:
                event.published_at = datetime.now(timezone.utc)


async def _publish_batch() -> int:
    events = await _fetch_unpublished()
    for event_id, payload in events:
        await broker.publish(
            payload,
            exchange=payments_exchange,
            routing_key="new",
            persist=True,
            headers={ATTEMPTS_HEADER: 1},
        )
        await _mark_published(event_id)
    if events:
        logger.info("outbox relay published %d event(s)", len(events))
    return len(events)


async def run_outbox_relay(stop: asyncio.Event) -> None:
    logger.info("outbox relay started")
    while not stop.is_set():
        try:
            published = await _publish_batch()
        except Exception:
            logger.exception("outbox relay batch failed")
            published = 0
        if published == 0:
            try:
                await asyncio.wait_for(stop.wait(), timeout=settings.outbox_poll_interval_seconds)
            except asyncio.TimeoutError:
                pass
    logger.info("outbox relay stopped")
