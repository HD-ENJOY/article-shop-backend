from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CreateArticleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=200)
    excerpt: str = Field(min_length=1, max_length=500)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)


class ArticleResponse(BaseModel):
    id: int
    title: str
    excerpt: str
    price: float
    publishedAt: datetime
    likes: int
    likedByMe: bool
    authorId: int
    authorName: str


class UpdateArticleRequest(CreateArticleRequest):
    ...
