from uuid import UUID

from pydantic import BaseModel

from app.models.payment import Currency


class PaymentNewEvent(BaseModel):
    """Payload сообщения для очереди payments.new и outbox."""
    payment_id: UUID
    amount: str
    currency: Currency
    webhook_url: str
