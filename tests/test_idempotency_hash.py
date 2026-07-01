from decimal import Decimal

from app.models import Currency
from app.schemas import PaymentCreate
from app.services.payments import request_hash


def _payment(**over):
    base = dict(
        amount=Decimal("100.00"),
        currency=Currency.RUB,
        description="x",
        metadata={"a": 1},
        webhook_url="http://c/wh",
    )
    base.update(over)
    return PaymentCreate(**base)


def test_same_body_same_hash():
    assert request_hash(_payment()) == request_hash(_payment())


def test_different_amount_changes_hash():
    assert request_hash(_payment()) != request_hash(_payment(amount=Decimal("200.00")))


def test_different_webhook_changes_hash():
    assert request_hash(_payment()) != request_hash(_payment(webhook_url="http://c/other"))
