import asyncio
import logging

from aio_pika.abc import AbstractIncomingMessage
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db import article_analyses, create_engine
from app.messaging import connect_broker, declare_queues
from app.schemas import ArticleAnalysisJob
from app.settings import Settings

logger = logging.getLogger(__name__)


async def process_analysis(
    message: AbstractIncomingMessage, engine: AsyncEngine
) -> None:
    try:
        job = ArticleAnalysisJob.model_validate_json(message.body)
        word_count = len(job.text.split())
        statement = (
            insert(article_analyses)
            .values(id=job.id, title=job.title, word_count=word_count)
            .on_conflict_do_nothing(index_elements=[article_analyses.c.id])
        )
        async with engine.begin() as connection:
            await connection.execute(statement)
    except ValidationError:
        logger.warning("Invalid analysis message id=%s", message.message_id)
        await message.reject(requeue=False)
    except (SQLAlchemyError, OSError):
        logger.exception("Could not save analysis id=%s", message.message_id)
        await message.reject(requeue=False)
    else:
        await message.ack()
        logger.info("Acknowledged analysis id=%s", job.id)


async def main() -> None:
    settings = Settings()
    logging.basicConfig(level=settings.log_level.upper())
    engine = create_engine(settings)
    try:
        async with await connect_broker(settings) as broker:
            channel = await broker.channel()
            await channel.set_qos(prefetch_count=1)
            queue = await declare_queues(channel)
            async with queue.iterator() as messages:
                logger.info("Waiting for messages on %s", queue.name)
                async for message in messages:
                    await process_analysis(message, engine)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
