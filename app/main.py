import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.payments import router as payments_router
from app.broker.setup import broker
from app.config import settings
from app.database import async_session_factory
from app.services.outbox_publisher import OutboxPublisher

logger = logging.getLogger(__name__)

BROKER_CONNECT_RETRIES = 10
BROKER_CONNECT_DELAY_SECONDS = 1.0


async def connect_broker() -> None:
    """Подключение к RabbitMQ с retry при временных DNS/network сбоях на старте."""
    last_error: Exception | None = None
    for attempt in range(BROKER_CONNECT_RETRIES):
        try:
            await broker.connect()
            return
        except Exception as exc:
            last_error = exc
            if attempt < BROKER_CONNECT_RETRIES - 1:
                logger.warning(
                    "RabbitMQ connection failed, retrying",
                    extra={
                        "attempt": attempt + 1,
                        "delay_seconds": BROKER_CONNECT_DELAY_SECONDS,
                    },
                )
                await asyncio.sleep(BROKER_CONNECT_DELAY_SECONDS)

    raise RuntimeError("Failed to connect to RabbitMQ") from last_error


async def outbox_publisher_loop(stop_event: asyncio.Event) -> None:
    """Опрашивать outbox и публиковать pending events до сигнала stop_event."""
    publisher = OutboxPublisher()
    while not stop_event.is_set():
        try:
            async with async_session_factory() as session:
                await publisher.publish_pending(session)
        except Exception:
            logger.exception("Outbox publisher iteration failed")

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=settings.outbox_poll_interval_seconds,
            )
        except TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """FastAPI lifespan: подключение broker и фоновый outbox publisher."""
    stop_event = asyncio.Event()

    await connect_broker()
    publisher_task = asyncio.create_task(outbox_publisher_loop(stop_event))

    yield

    stop_event.set()
    await publisher_task
    await broker.close()  # type: ignore[attr-defined]


def create_app() -> FastAPI:
    """Собрать и настроить FastAPI-приложение."""
    app = FastAPI(
        title="Payment Processing Service",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.include_router(payments_router, prefix="/api/v1")
    return app


app = create_app()
