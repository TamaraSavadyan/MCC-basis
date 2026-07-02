import asyncio
import random

from app.models.payment import PaymentStatus


async def process_payment() -> PaymentStatus:
    """Эмуляция внешнего payment gateway: задержка 2–5 с, 90% success rate."""
    await asyncio.sleep(random.uniform(2, 5))
    return PaymentStatus.SUCCEEDED if random.random() < 0.9 else PaymentStatus.FAILED
