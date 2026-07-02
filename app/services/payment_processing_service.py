from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.clients.payment_gateway import process_payment as gateway_process_payment
from app.clients.webhook_client import WebhookClient
from app.models.payment import PaymentStatus
from app.schemas.events import PaymentNewEvent
from app.services.payment_service import PaymentService


class PaymentProcessingService:
    """Оркестрация обработки платежа из очереди.

    Эмуляция gateway → обновление status → webhook; пропуск уже завершённых платежей.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._payments = PaymentService(session)
        self._webhook = WebhookClient()

    async def process(self, event: PaymentNewEvent) -> None:
        """Обработать событие payments.new: gateway, сохранение status, webhook.

        Raises:
            ValueError: платёж не найден.
        """
        payment = await self._payments.get_payment(event.payment_id)
        if payment is None:
            raise ValueError(f"Payment {event.payment_id} not found")
        if payment.status != PaymentStatus.PENDING:
            return

        status = await gateway_process_payment()
        processed_at = datetime.now(UTC)

        payment = await self._payments.update_status(
            event.payment_id, status, processed_at
        )
        if payment is None:
            raise ValueError(f"Payment {event.payment_id} not found")

        await self._webhook.send(
            event.webhook_url,
            {
                "payment_id": str(event.payment_id),
                "status": status.value,
                "amount": event.amount,
                "currency": event.currency.value,
                "processed_at": processed_at.isoformat(),
            },
        )
