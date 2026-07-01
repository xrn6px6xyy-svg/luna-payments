import datetime
import uuid
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.auth import require_api_key
from app.models import Currency
from app.schemas import PaymentCreate, PaymentOut


def test_amount_normalized_to_two_places():
    p = PaymentCreate(amount=Decimal("100.5"), currency=Currency.RUB, webhook_url="http://x")
    assert p.amount == Decimal("100.50")


def test_webhook_url_scheme_rejected():
    with pytest.raises(Exception):
        PaymentCreate(amount=Decimal("10.00"), currency=Currency.RUB, webhook_url="not a url")


def test_payment_out_uses_public_keys():
    class Row:
        id = uuid.uuid4()
        amount = Decimal("100.50")
        currency = "RUB"
        description = "x"
        meta = {"k": 1}
        status = "succeeded"
        idempotency_key = "k"
        webhook_url = "http://c/wh"
        created_at = datetime.datetime.now(datetime.timezone.utc)
        processed_at = None
        webhook_delivered_at = None

    dumped = PaymentOut.model_validate(Row()).model_dump()
    assert "payment_id" in dumped
    assert "metadata" in dumped
    assert "webhook_delivered_at" in dumped
    assert "id" not in dumped
    assert "meta" not in dumped


async def test_non_ascii_api_key_returns_401_not_500():
    with pytest.raises(HTTPException) as exc:
        await require_api_key("Ключ")
    assert exc.value.status_code == 401
