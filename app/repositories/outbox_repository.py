from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.outbox import OutboxEvent


class OutboxRepository:
    """Слой доступа к таблице outbox; без логики публикации в RabbitMQ."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, event: OutboxEvent) -> None:
        """Добавить outbox event в текущую session."""
        self._session.add(event)

    async def fetch_unpublished(self, limit: int = 50) -> list[OutboxEvent]:
        """Заблокировать и вернуть неопубликованные events (SKIP LOCKED).

        Для publisher.
        """
        result = await self._session.execute(
            select(OutboxEvent)
            .where(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.created_at)
            .with_for_update(skip_locked=True)
            .limit(limit)
        )
        return list(result.scalars().all())
