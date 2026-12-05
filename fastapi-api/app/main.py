from fastapi import FastAPI

from app.articles.article_router import router as articles_router
from app.users.auth_router import router as auth_router
from app.users.profile_router import router as profiles_router
from app.articles.admin_router import router as admin_articles_router
from app.users.admin_router import router as admin_users_router
from contextlib import asynccontextmanager
from app.db import engine

import app.articles.models


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan)

app.include_router(auth_router)
app.include_router(profiles_router)
app.include_router(articles_router)
app.include_router(admin_articles_router)
app.include_router(admin_users_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
