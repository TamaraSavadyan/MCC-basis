import logging
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.broker.setup import broker, payments_exchange
from app.config import settings
from app.repositories.outbox_repository import OutboxRepository

logger = logging.getLogger(__name__)


class OutboxPublisher:
    """Публикует неотправленные outbox-события в RabbitMQ.

    SELECT FOR UPDATE SKIP LOCKED; останавливает batch при первой ошибке publish.
    """

    async def publish_pending(self, session: AsyncSession) -> int:
        """Опубликовать неотправленные записи outbox.

        Returns:
            Количество успешно опубликованных events.
        """
        repository = OutboxRepository(session)
        events = await repository.fetch_unpublished()
        published_count = 0

        for event in events:
            try:
                await broker.publish(
                    event.payload,
                    exchange=payments_exchange,
                    routing_key=settings.payments_queue,
                )
                event.published_at = datetime.now(UTC)
                published_count += 1
                logger.info(
                    "Published outbox event",
                    extra={
                        "outbox_id": str(event.id),
                        "event_type": event.event_type,
                        "aggregate_id": str(event.aggregate_id),
                    },
                )
            except Exception:
                logger.exception(
                    "Failed to publish outbox event",
                    extra={"outbox_id": str(event.id)},
                )
                break

        if published_count:
            await session.commit()

        return published_count
