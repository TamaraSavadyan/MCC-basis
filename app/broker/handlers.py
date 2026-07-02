import logging

from faststream.rabbit import RabbitMessage

from app.broker.setup import (
    broker,
    dlq_queue,
    dlx_exchange,
    payments_exchange,
    payments_queue,
)
from app.config import settings
from app.database import async_session_factory
from app.schemas.events import PaymentNewEvent
from app.services.payment_processing_service import PaymentProcessingService

logger = logging.getLogger(__name__)

MAX_MESSAGE_RETRIES = 3
RETRY_HEADER = "x-retry-count"


async def publish_to_dlq(event: PaymentNewEvent, reason: str) -> None:
    """Отправить неуспешное сообщение в dead-letter queue с причиной ошибки."""
    await broker.publish(
        {**event.model_dump(mode="json"), "dlq_reason": reason},
        exchange=settings.payments_dlx,
        routing_key=settings.payments_dlq,
    )
    logger.error(
        "Message moved to DLQ",
        extra={"payment_id": str(event.payment_id), "reason": reason},
    )


@broker.subscriber(payments_queue, payments_exchange)
async def handle_payment_new(
    event: PaymentNewEvent,
    message: RabbitMessage,
) -> None:
    """Обработать payments.new: обработка платежа; retry или DLQ при ошибке."""
    retry_count = int(message.headers.get(RETRY_HEADER, 0))

    try:
        async with async_session_factory() as session:
            service = PaymentProcessingService(session)
            await service.process(event)
    except Exception as exc:
        logger.exception(
            "Payment processing failed",
            extra={
                "payment_id": str(event.payment_id),
                "retry_count": retry_count,
            },
        )

        if retry_count >= MAX_MESSAGE_RETRIES - 1:
            await publish_to_dlq(event, str(exc))
            return

        await broker.publish(
            event.model_dump(mode="json"),
            exchange=settings.payments_exchange,
            routing_key=settings.payments_queue,
            headers={RETRY_HEADER: retry_count + 1},
        )


@broker.subscriber(dlq_queue, dlx_exchange)
async def handle_dlq_message(payload: dict[str, object]) -> None:
    """Залогировать сообщения, попавшие в dead-letter queue."""
    logger.warning(
        "DLQ message received",
        extra={
            "payment_id": payload.get("payment_id"),
            "reason": payload.get("dlq_reason"),
        },
    )
