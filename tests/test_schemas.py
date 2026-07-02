from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.models.payment import Currency, PaymentStatus
from app.schemas.payment import CreatePaymentRequest


def test_create_payment_request_valid() -> None:
    request = CreatePaymentRequest(
        amount=Decimal("1500.00"),
        currency=Currency.RUB,
        description="Оплата заказа",
        metadata={"order_id": "123"},
        webhook_url="https://example.com/webhook",
    )
    assert request.currency == Currency.RUB
    assert request.amount == Decimal("1500.00")


def test_create_payment_request_rejects_non_positive_amount() -> None:
    with pytest.raises(ValidationError):
        CreatePaymentRequest(
            amount=Decimal("0"),
            currency=Currency.USD,
            description="test",
            webhook_url="https://example.com/webhook",
        )


def test_payment_status_values() -> None:
    assert PaymentStatus.PENDING.value == "pending"
    assert PaymentStatus.SUCCEEDED.value == "succeeded"
    assert PaymentStatus.FAILED.value == "failed"
