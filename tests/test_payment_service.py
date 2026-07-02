from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.payment import Currency, Payment, PaymentStatus
from app.schemas.payment import CreatePaymentRequest
from app.services.payment_service import PaymentService

PAYMENT_REQUEST = CreatePaymentRequest(
    amount=Decimal("1500.00"),
    currency=Currency.RUB,
    description="Оплата заказа",
    metadata={"order_id": "123"},
    webhook_url="https://example.com/webhook",
)


@pytest.fixture
def session() -> AsyncMock:
    mock = AsyncMock()
    mock.commit = AsyncMock()
    mock.rollback = AsyncMock()
    return mock


async def _assign_payment_id(payment: Payment) -> None:
    """Тестовый helper: имитация flush в БД с присвоением payment id."""
    if payment.id is None:
        payment.id = uuid4()


@pytest.mark.asyncio
async def test_create_payment_returns_existing_by_idempotency_key(
    session: AsyncMock,
) -> None:
    """Повторный idempotency key возвращает существующий платёж без commit."""
    existing = Payment(
        id=uuid4(),
        amount=Decimal("1500.00"),
        currency=Currency.RUB,
        description="Оплата заказа",
        idempotency_key="order-123",
        webhook_url="https://example.com/webhook",
        status=PaymentStatus.PENDING,
    )
    service = PaymentService(session)
    service._payments.find_by_idempotency_key = AsyncMock(return_value=existing)

    result = await service.create_payment(PAYMENT_REQUEST, "order-123")

    assert result is existing
    session.commit.assert_not_called()


@pytest.mark.asyncio
async def test_create_payment_persists_payment_and_outbox_event(
    session: AsyncMock,
) -> None:
    """Новый платёж сохраняет и payment, и outbox event."""
    service = PaymentService(session)
    service._payments.find_by_idempotency_key = AsyncMock(return_value=None)
    service._payments.add = AsyncMock(side_effect=_assign_payment_id)
    service._payments.refresh = AsyncMock()
    service._outbox.add = AsyncMock()

    await service.create_payment(PAYMENT_REQUEST, "order-new")

    service._payments.add.assert_called_once()
    service._outbox.add.assert_called_once()
    session.commit.assert_called_once()


@pytest.mark.asyncio
async def test_create_payment_handles_integrity_error_race(session: AsyncMock) -> None:
    """Гонка при concurrent insert: rollback и возврат победившего платежа."""
    existing = Payment(
        id=uuid4(),
        amount=Decimal("1500.00"),
        currency=Currency.RUB,
        description="Оплата заказа",
        idempotency_key="order-race",
        webhook_url="https://example.com/webhook",
        status=PaymentStatus.PENDING,
    )
    service = PaymentService(session)
    service._payments.find_by_idempotency_key = AsyncMock(side_effect=[None, existing])
    service._payments.add = AsyncMock(side_effect=_assign_payment_id)
    service._payments.refresh = AsyncMock()
    service._outbox.add = AsyncMock()
    session.commit = AsyncMock(
        side_effect=IntegrityError("insert", {}, Exception("duplicate key"))
    )

    result = await service.create_payment(PAYMENT_REQUEST, "order-race")

    assert result is existing
    session.rollback.assert_called_once()
    service._payments.refresh.assert_not_called()
