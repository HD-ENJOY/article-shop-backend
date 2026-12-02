from aio_pika import DeliveryMode, Message, connect_robust
from aio_pika.abc import (
    AbstractRobustChannel,
    AbstractRobustConnection,
    AbstractRobustQueue,
)

from app.schemas import ArticleAnalysisJob
from app.settings import Settings

QUEUE = "article.analysis"
DEAD_LETTER_QUEUE = "article.analysis.failed"


async def connect_broker(settings: Settings) -> AbstractRobustConnection:
    return await connect_robust(
        host=settings.rabbitmq_host,
        port=settings.rabbitmq_port,
        login=settings.rabbitmq_user,
        password=settings.rabbitmq_password.get_secret_value(),
        timeout=5,
    )


async def declare_queues(channel: AbstractRobustChannel) -> AbstractRobustQueue:
    await channel.declare_queue(DEAD_LETTER_QUEUE, durable=True)
    return await channel.declare_queue(
        QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": DEAD_LETTER_QUEUE,
        },
    )


async def publish_analysis(
    channel: AbstractRobustChannel, job: ArticleAnalysisJob
) -> None:
    await channel.default_exchange.publish(
        Message(
            body=job.model_dump_json().encode("utf-8"),
            content_type="application/json",
            delivery_mode=DeliveryMode.PERSISTENT,
            message_id=str(job.id),
        ),
        routing_key=QUEUE,
        mandatory=True,
        timeout=5,
    )
