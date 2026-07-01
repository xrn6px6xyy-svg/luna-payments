from decimal import Decimal

import pytest

from app.main import app
from app.models import Currency
from app.schemas import PaymentCreate


def test_routes_registered():
    paths = set(app.openapi()["paths"].keys())
    assert "/api/v1/payments" in paths
    assert "/api/v1/payments/{payment_id}" in paths
    assert "/health" in paths


def test_payment_create_rejects_non_positive_amount():
    with pytest.raises(Exception):
        PaymentCreate(amount=Decimal("0"), currency=Currency.RUB, webhook_url="http://x")


def test_payment_create_accepts_valid():
    p = PaymentCreate(
        amount=Decimal("100.50"),
        currency=Currency.USD,
        description="test",
        metadata={"order_id": 1},
        webhook_url="http://client/webhook",
    )
    assert p.amount == Decimal("100.50")
    assert p.currency is Currency.USD
