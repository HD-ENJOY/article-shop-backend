from redis import Redis

from flask import Flask, current_app

HEARTBEAT_SECONDS = 15


def notice_channel(author_id: int) -> str:
    return f"notifications:author:{author_id}"


def init_redis(app: Flask, redis_url: str | None) -> None:
    if redis_url:
        client = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )

        app.extensions["redis_client"] = client
        app.extensions["notification_redis"] = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=HEARTBEAT_SECONDS + 5,
        )


def get_redis() -> Redis | None:
    return current_app.extensions.get("redis_client")

