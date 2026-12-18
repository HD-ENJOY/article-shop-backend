from urllib.parse import quote

from celery import Celery
from celery.signals import worker_init
from kombu.entity import Exchange, Queue
from settings import RabbitMQSettings

settings = RabbitMQSettings()  # pyright: ignore[reportCallIssue]

username = quote(settings.rabbitmq_default_user, safe="")
password = quote(
    settings.rabbitmq_default_pass.get_secret_value(),
    safe="",
)

broker_url = (
    f"amqp://{username}:{password}@{settings.rabbitmq_host}:{settings.rabbitmq_port}//"
)

celery_app = Celery(
    "article_shop",
    broker=broker_url
)

approval_exchange = Exchange(
    name="articles",
    type="direct",
    durable=True,
)

APPROVAL_QUEUE = "article.approvals"
APPROVAL_ROUTING_KEY = "article.approved"
APPROVAL_DLX = "articles.dlx"
APPROVAL_DLQ = "article.approvals.dlq"
APPROVAL_DLQ_ROUTING_KEY = "article.approved.failed"

approval_dead_letter_exchange = Exchange(
    name=APPROVAL_DLX,
    type="direct",
    durable=True,
)
approval_dead_letter_queue = Queue(
    name=APPROVAL_DLQ,
    exchange=approval_dead_letter_exchange,
    routing_key=APPROVAL_DLQ_ROUTING_KEY,
    durable=True,
)

approval_queue = Queue(
    name=APPROVAL_QUEUE,
    exchange=approval_exchange,
    routing_key=APPROVAL_ROUTING_KEY,
    durable=True,
)


APPROVAL_TASK_NAME = "articles.record_approval"

celery_app.conf.update(
    imports=("messaging.approval_tasks",),

    task_queues=(approval_queue,),

    task_routes={
        APPROVAL_TASK_NAME: {
            "queue": APPROVAL_QUEUE,
            "exchange": approval_exchange.name,
            "routing_key": APPROVAL_ROUTING_KEY,
        },
    },

    task_default_queue=APPROVAL_QUEUE,
    task_default_exchange=approval_exchange.name,
    task_default_exchange_type=approval_exchange.type,
    task_default_routing_key=APPROVAL_ROUTING_KEY,

    task_create_missing_queues=False,

    task_serializer="json",
    accept_content=["json"],

    broker_transport_options={
        "confirm_publish": True,
    },

    worker_prefetch_multiplier=1,
)


@worker_init.connect
def declare_dead_letter_queue(**kwargs) -> None:
    # Declare the destination without subscribing the worker to failed tasks.
    with celery_app.connection_for_write() as connection:
        with connection.channel() as channel:
            approval_dead_letter_queue(channel).declare()
