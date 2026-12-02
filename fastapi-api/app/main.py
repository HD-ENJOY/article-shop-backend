from fastapi import FastAPI

from app.articles.router import router as articles_router
from app.users.auth_router import router as auth_router
from app.users.profile_router import router as profiles_router

app = FastAPI()

app.include_router(auth_router)
app.include_router(profiles_router)
app.include_router(articles_router)


@app.get("/health")
async def health():
    return {"status": "ok"}
