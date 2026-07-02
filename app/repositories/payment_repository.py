from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payment import Payment


class PaymentRepository:
    """Слой доступа к Payment; без бизнес-правил."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find_by_idempotency_key(self, key: str) -> Payment | None:
        """Поиск платежа по уникальному idempotency key."""
        result = await self._session.execute(
            select(Payment).where(Payment.idempotency_key == key)
        )
        return result.scalar_one_or_none()

    async def find_by_id(self, payment_id: UUID) -> Payment | None:
        """Поиск платежа по primary key."""
        result = await self._session.execute(
            select(Payment).where(Payment.id == payment_id)
        )
        return result.scalar_one_or_none()

    async def add(self, payment: Payment) -> None:
        """Добавить payment и flush для получения сгенерированных полей."""
        self._session.add(payment)
        await self._session.flush()

    async def refresh(self, payment: Payment) -> None:
        """Перечитать состояние payment из БД после commit."""
        await self._session.refresh(payment)
