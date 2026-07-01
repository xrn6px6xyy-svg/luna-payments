from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from app.config import settings

broker = RabbitBroker(settings.amqp_url)

payments_exchange = RabbitExchange("payments", type=ExchangeType.DIRECT, durable=True)
dlx_exchange = RabbitExchange("payments.dlx", type=ExchangeType.DIRECT, durable=True)

new_queue = RabbitQueue("payments.new", durable=True, routing_key="new")
dlq_queue = RabbitQueue("payments.dlq", durable=True, routing_key="dead")

ATTEMPTS_HEADER = "x-attempts"


def backoff_ms(attempt: int) -> int:
    return int(settings.retry_base_seconds * (2 ** (attempt - 1)) * 1000)


RETRY_DELAYS_MS = sorted({backoff_ms(a) for a in range(1, settings.max_delivery_attempts)})


def retry_routing_key(attempt: int) -> str:
    return f"retry.{backoff_ms(attempt)}"


def _retry_queue(ms: int) -> RabbitQueue:
    return RabbitQueue(
        f"payments.retry.{ms}",
        durable=True,
        routing_key=f"retry.{ms}",
        arguments={
            "x-message-ttl": ms,
            "x-dead-letter-exchange": "payments",
            "x-dead-letter-routing-key": "new",
        },
    )


retry_queues = {ms: _retry_queue(ms) for ms in RETRY_DELAYS_MS}


async def setup_topology() -> None:
    exchange = await broker.declare_exchange(payments_exchange)
    dlx = await broker.declare_exchange(dlx_exchange)

    q_new = await broker.declare_queue(new_queue)
    await q_new.bind(exchange, routing_key="new")

    q_dlq = await broker.declare_queue(dlq_queue)
    await q_dlq.bind(dlx, routing_key="dead")

    for ms, queue in retry_queues.items():
        q_retry = await broker.declare_queue(queue)
        await q_retry.bind(exchange, routing_key=f"retry.{ms}")
