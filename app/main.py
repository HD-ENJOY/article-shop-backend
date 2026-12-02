from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import Resources, router
from app.db import create_engine
from app.messaging import connect_broker, declare_queues
from app.settings import Settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = Settings()
    engine = create_engine(settings)
    try:
        async with await connect_broker(settings) as broker:
            channel = await broker.channel(
                publisher_confirms=True, on_return_raises=True
            )
            await declare_queues(channel)
            app.state.resources = Resources(
                engine=engine, broker=broker, channel=channel
            )
            yield
    finally:
        await engine.dispose()


app = FastAPI(title="ArticleShop Python", lifespan=lifespan)
app.include_router(router)
