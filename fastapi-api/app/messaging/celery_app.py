from urllib.parse import quote

from celery import Celery

from app.settings import RabbitMQSettings

APPROVAL_TASK_NAME = "articles.process_approval"
APPROVAL_QUEUE = "article.approvals"

settings = RabbitMQSettings()

# Encode special characters in credentials before placing them in the URL.
username = quote(settings.rabbitmq_user, safe="")
password = quote(settings.rabbitmq_password.get_secret_value(), safe="")

# The trailing slash names RabbitMQ's default virtual host.
broker_url = (
    f"amqp://{username}:{password}"
    f"@{settings.rabbitmq_host}:{settings.rabbitmq_port}//"
)

celery_app = Celery(
    "article_shop",
    broker=broker_url,
    include=["app.messaging.approval_tasks"],
)

celery_app.conf.update(
    task_default_queue=APPROVAL_QUEUE,
    task_serializer="json",
    accept_content=["json"],
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    # Wait for RabbitMQ's confirmation before marking an outbox row as sent.
    broker_transport_options={"confirm_publish": True},
    worker_prefetch_multiplier=1,
)
