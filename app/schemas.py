from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints


class ArticleAnalysisRequest(BaseModel):
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)
    ]


class ArticleAnalysisJob(ArticleAnalysisRequest):
    id: UUID


class ArticleAnalysisAccepted(BaseModel):
    id: UUID


class ArticleAnalysisResult(BaseModel):
    id: UUID
    title: str
    word_count: int
