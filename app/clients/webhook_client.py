import asyncio
import logging

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


class WebhookClient:
    """HTTP-клиент для webhook-уведомлений с exponential backoff retry."""

    async def send(
        self,
        url: str,
        payload: dict[str, object],
        *,
        max_retries: int | None = None,
        base_delay: float | None = None,
    ) -> None:
        """POST JSON payload на webhook URL; retry при ошибке.

        Raises:
            RuntimeError: исчерпаны все попытки retry.
        """
        retries = max_retries or settings.webhook_max_retries
        delay = base_delay or settings.webhook_retry_base_delay_seconds
        last_error: Exception | None = None

        async with httpx.AsyncClient(timeout=10.0) as client:
            for attempt in range(retries):
                try:
                    response = await client.post(url, json=payload)
                    response.raise_for_status()
                    return
                except Exception as exc:
                    last_error = exc
                    if attempt < retries - 1:
                        wait = delay * (2**attempt)
                        logger.warning(
                            "Webhook delivery failed, retrying",
                            extra={
                                "url": url,
                                "attempt": attempt + 1,
                                "wait_seconds": wait,
                            },
                        )
                        await asyncio.sleep(wait)

        raise RuntimeError(
            f"Webhook delivery failed after {retries} attempts"
        ) from last_error
