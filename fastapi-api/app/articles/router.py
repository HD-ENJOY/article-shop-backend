from fastapi import APIRouter

router = APIRouter(prefix="/articles", tags=["articles"])


@router.get("")
def list_articles():
    return [{"id": 1, "title": "first article"}]
