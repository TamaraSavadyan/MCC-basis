from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from app.models.payment import Currency, Payment, PaymentStatus
from app.schemas.events import PaymentNewEvent
from app.services.payment_processing_service import PaymentProcessingService

PROCESSED_PAYMENT = Payment(
    id=uuid4(),
    amount=Decimal("1500.00"),
    currency=Currency.RUB,
    description="Оплата заказа",
    idempotency_key="order-123",
    webhook_url="https://example.com/webhook",
    status=PaymentStatus.SUCCEEDED,
    processed_at=datetime.now(UTC),
)

PENDING_PAYMENT = Payment(
    id=uuid4(),
    amount=Decimal("1500.00"),
    currency=Currency.RUB,
    description="Оплата заказа",
    idempotency_key="order-456",
    webhook_url="https://example.com/webhook",
    status=PaymentStatus.PENDING,
)

EVENT = PaymentNewEvent(
    payment_id=PENDING_PAYMENT.id,
    amount="1500.00",
    currency=Currency.RUB,
    webhook_url="https://example.com/webhook",
)


@pytest.fixture
def session() -> AsyncMock:
    return AsyncMock()


@pytest.mark.asyncio
async def test_process_skips_already_finalized_payment(session: AsyncMock) -> None:
    """Идемпотентный consumer пропускает gateway и webhook для не-pending платежей."""
    service = PaymentProcessingService(session)
    service._payments.get_payment = AsyncMock(return_value=PROCESSED_PAYMENT)
    service._payments.update_status = AsyncMock()

    with (
        patch(
            "app.services.payment_processing_service.gateway_process_payment",
            new_callable=AsyncMock,
        ) as gateway_mock,
        patch.object(service._webhook, "send", new_callable=AsyncMock) as webhook_mock,
    ):
        await service.process(
            PaymentNewEvent(
                payment_id=PROCESSED_PAYMENT.id,
                amount="1500.00",
                currency=Currency.RUB,
                webhook_url="https://example.com/webhook",
            )
        )

    gateway_mock.assert_not_called()
    webhook_mock.assert_not_called()
    service._payments.update_status.assert_not_called()


@pytest.mark.asyncio
async def test_process_raises_when_payment_not_found(session: AsyncMock) -> None:
    """Отсутствующий платёж вызывает ValueError."""
    service = PaymentProcessingService(session)
    service._payments.get_payment = AsyncMock(return_value=None)

    with pytest.raises(ValueError, match="not found"):
        await service.process(EVENT)


@pytest.mark.asyncio
async def test_process_updates_status_and_sends_webhook(session: AsyncMock) -> None:
    """Успешный сценарий: результат gateway сохранён и webhook отправлен."""
    finalized = Payment(
        id=PENDING_PAYMENT.id,
        amount=PENDING_PAYMENT.amount,
        currency=PENDING_PAYMENT.currency,
        description=PENDING_PAYMENT.description,
        idempotency_key=PENDING_PAYMENT.idempotency_key,
        webhook_url=PENDING_PAYMENT.webhook_url,
        status=PaymentStatus.SUCCEEDED,
        processed_at=datetime.now(UTC),
    )
    service = PaymentProcessingService(session)
    service._payments.get_payment = AsyncMock(return_value=PENDING_PAYMENT)
    service._payments.update_status = AsyncMock(return_value=finalized)

    with (
        patch(
            "app.services.payment_processing_service.gateway_process_payment",
            new_callable=AsyncMock,
            return_value=PaymentStatus.SUCCEEDED,
        ) as gateway_mock,
        patch.object(service._webhook, "send", new_callable=AsyncMock) as webhook_mock,
    ):
        await service.process(EVENT)

    gateway_mock.assert_called_once()
    service._payments.update_status.assert_called_once()
    webhook_mock.assert_called_once()
    assert webhook_mock.call_args.args[1]["status"] == "succeeded"
