from redis import Redis

from flask import Flask, current_app


def init_redis(app: Flask, redis_url: str | None) -> None:
    if redis_url:
        client = Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=0.5,
            socket_timeout=0.5,
        )

        app.extensions["redis_client"] = client


def get_redis() -> Redis | None:
    return current_app.extensions.get("redis_client")

