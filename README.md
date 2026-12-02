# ArticleShop · Python

Навчальний репозиторій бекендів ArticleShop на Python. Поточна реалізація FastAPI розташована в `fastapi-api/`. Для майбутніх реалізацій передбачено окремі теки `flask-api/` і `django-api/`.

## Запуск FastAPI

Із кореня репозиторію виконай:

```powershell
Set-Location fastapi-api
docker compose up --build -d
```

API доступне за адресою http://127.0.0.1:8000, документація — http://127.0.0.1:8000/docs. Налаштування PostgreSQL беруться з локального файлу `fastapi-api/.env`.

## Міграції FastAPI

Виконуй команди з теки `fastapi-api`. Локальне середовище Python для FastAPI розташоване в fastapi-api/.venv.

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
```
