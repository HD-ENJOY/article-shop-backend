import asyncio
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID, uuid4

from aio_pika.abc import AbstractRobustChannel, AbstractRobustConnection
from aio_pika.exceptions import AMQPException, ChannelInvalidStateError
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from app.db import article_analyses
from app.messaging import publish_analysis
from app.schemas import (
    ArticleAnalysisAccepted,
    ArticleAnalysisJob,
    ArticleAnalysisRequest,
    ArticleAnalysisResult,
)

router = APIRouter()


@dataclass
class Resources:
    engine: AsyncEngine
    broker: AbstractRobustConnection
    channel: AbstractRobustChannel


def get_resources(request: Request) -> Resources:
    return request.app.state.resources


AppResources = Annotated[Resources, Depends(get_resources)]


@router.get("/health/live", tags=["health"])
async def live() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/health/ready", tags=["health"])
async def ready(resources: AppResources) -> dict[str, str]:
    if not resources.broker.connected.is_set() or resources.channel.is_closed:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "RabbitMQ unavailable")

    try:
        async with asyncio.timeout(2), resources.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError) as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "PostgreSQL unavailable"
        ) from exc

    return {"status": "ready"}


@router.post(
    "/article-analyses", status_code=status.HTTP_202_ACCEPTED, tags=["articles"]
)
async def submit_article_analysis(
    payload: ArticleAnalysisRequest,
    request: Request,
    response: Response,
    resources: AppResources,
) -> ArticleAnalysisAccepted:
    job = ArticleAnalysisJob(id=uuid4(), title=payload.title, text=payload.text)
    try:
        async with asyncio.timeout(5):
            await publish_analysis(resources.channel, job)
    except (AMQPException, ChannelInvalidStateError, OSError, TimeoutError) as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Could not confirm publication"
        ) from exc

    response.headers["Location"] = request.app.url_path_for(
        "get_article_analysis", analysis_id=job.id
    )
    return ArticleAnalysisAccepted(id=job.id)


@router.get("/article-analyses/{analysis_id}", tags=["articles"])
async def get_article_analysis(
    analysis_id: UUID, resources: AppResources
) -> ArticleAnalysisResult:
    async with resources.engine.connect() as connection:
        result = await connection.execute(
            select(article_analyses).where(article_analyses.c.id == analysis_id)
        )
        row = result.mappings().one_or_none()

    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Analysis result not available")
    return ArticleAnalysisResult.model_validate(row)
