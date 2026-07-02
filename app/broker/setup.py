from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from app.config import settings

broker = RabbitBroker(settings.rabbitmq_url)

payments_exchange = RabbitExchange(
    settings.payments_exchange,
    type=ExchangeType.DIRECT,
    durable=True,
)

dlx_exchange = RabbitExchange(
    settings.payments_dlx,
    type=ExchangeType.DIRECT,
    durable=True,
)

payments_queue = RabbitQueue(
    settings.payments_queue,
    durable=True,
    routing_key=settings.payments_queue,
    arguments={
        "x-dead-letter-exchange": settings.payments_dlx,
        "x-dead-letter-routing-key": settings.payments_dlq,
    },
)

dlq_queue = RabbitQueue(
    settings.payments_dlq,
    durable=True,
    routing_key=settings.payments_dlq,
)
