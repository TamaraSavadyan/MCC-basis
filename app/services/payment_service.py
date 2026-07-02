from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox import OutboxEvent
from app.models.payment import Payment, PaymentStatus
from app.repositories.outbox_repository import OutboxRepository
from app.repositories.payment_repository import PaymentRepository
from app.schemas.events import PaymentNewEvent
from app.schemas.payment import CreatePaymentRequest


class PaymentService:
    """Бизнес-логика платежей.

    Создаёт payment и outbox event в одной транзакции; обеспечивает idempotency.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._payments = PaymentRepository(session)
        self._outbox = OutboxRepository(session)

    async def get_by_idempotency_key(self, key: str) -> Payment | None:
        """Найти платёж по idempotency key клиента."""
        return await self._payments.find_by_idempotency_key(key)

    async def get_payment(self, payment_id: UUID) -> Payment | None:
        """Вернуть платёж по id или None."""
        return await self._payments.find_by_id(payment_id)

    async def create_payment(
        self, data: CreatePaymentRequest, idempotency_key: str
    ) -> Payment:
        """Создать платёж или вернуть существующий по idempotency key.

        Raises:
            IntegrityError: гонка при insert и платёж не найден после rollback.
        """
        existing = await self.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            return existing

        payment = Payment(
            amount=data.amount,
            currency=data.currency,
            description=data.description,
            metadata_=data.metadata,
            idempotency_key=idempotency_key,
            webhook_url=str(data.webhook_url),
        )

        await self._payments.add(payment)

        outbox_event = OutboxEvent(
            aggregate_id=payment.id,
            event_type="payments.new",
            payload=PaymentNewEvent(
                payment_id=payment.id,
                amount=str(data.amount),
                currency=data.currency,
                webhook_url=str(data.webhook_url),
            ).model_dump(mode="json"),
        )
        await self._outbox.add(outbox_event)

        try:
            await self._session.commit()
        except IntegrityError:
            await self._session.rollback()
            existing = await self.get_by_idempotency_key(idempotency_key)
            if existing is None:
                raise
            return existing

        await self._payments.refresh(payment)
        return payment

    async def update_status(
        self,
        payment_id: UUID,
        status: PaymentStatus,
        processed_at: datetime | None = None,
    ) -> Payment | None:
        """Обновить status и processed_at; None если платёж не найден."""
        payment = await self.get_payment(payment_id)
        if payment is None:
            return None

        payment.status = status
        payment.processed_at = processed_at or datetime.now(UTC)
        await self._session.commit()
        await self._payments.refresh(payment)
        return payment
