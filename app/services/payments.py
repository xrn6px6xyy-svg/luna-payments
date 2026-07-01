import hashlib
import json
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OutboxEvent, Payment, PaymentStatus
from app.schemas import PaymentCreate


class IdempotencyConflict(Exception):
    pass


def request_hash(data: PaymentCreate) -> str:
    canonical = json.dumps(
        {
            "amount": str(data.amount),
            "currency": data.currency.value,
            "description": data.description,
            "metadata": data.metadata,
            "webhook_url": data.webhook_url,
        },
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def get_by_id(session: AsyncSession, payment_id: uuid.UUID) -> Payment | None:
    return await session.get(Payment, payment_id)


async def get_by_idempotency_key(session: AsyncSession, key: str) -> Payment | None:
    res = await session.execute(select(Payment).where(Payment.idempotency_key == key))
    return res.scalar_one_or_none()


def _reconcile_existing(existing: Payment, req_hash: str) -> tuple[Payment, bool]:
    if existing.request_hash != req_hash:
        raise IdempotencyConflict("Idempotency-Key already used with a different request body")
    return existing, False


async def create_payment(
    session: AsyncSession, data: PaymentCreate, idempotency_key: str
) -> tuple[Payment, bool]:
    req_hash = request_hash(data)

    existing = await get_by_idempotency_key(session, idempotency_key)
    if existing is not None:
        return _reconcile_existing(existing, req_hash)

    payment = Payment(
        id=uuid.uuid4(),
        amount=data.amount,
        currency=data.currency.value,
        description=data.description,
        meta=data.metadata,
        status=PaymentStatus.pending.value,
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        webhook_url=data.webhook_url,
    )
    session.add(payment)
    session.add(
        OutboxEvent(
            id=uuid.uuid4(),
            aggregate_id=payment.id,
            type="payment.created",
            payload={"payment_id": str(payment.id)},
        )
    )
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        existing = await get_by_idempotency_key(session, idempotency_key)
        if existing is None:
            raise
        return _reconcile_existing(existing, req_hash)

    await session.refresh(payment)
    return payment, True
