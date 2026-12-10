# ArticleShop · Python

Навчальний репозиторій бекендів ArticleShop на Python. Поточна реалізація FastAPI розташована в `fastapi-api/`. Для майбутніх реалізацій передбачено окремі теки `flask-api/` і `django-api/`.

## Запуск FastAPI

Із кореня репозиторію виконай:

```powershell
Set-Location fastapi-api
docker compose up --build -d
```

API доступне за адресою http://127.0.0.1:8000, документація — http://127.0.0.1:8000/docs. Налаштування PostgreSQL беруться з локального файлу `fastapi-api/.env`.

## Фонова обробка схвалень через Celery

`outbox-worker` відправляє задачі `articles.process_approval` у чергу RabbitMQ
`article.approvals`. Сервіс `celery-worker` виконує їх і пише сповіщення в PostgreSQL.
Логи обох процесів можна переглянути з теки `fastapi-api`.

```powershell
docker compose logs -f outbox-worker celery-worker
```

Якщо після оновлення в старій черзі `article.events` залишилися схвалення,
звичайний запуск оброблятиме нові задачі Celery, а стару чергу можна дочитати
окремим сервісом. Спочатку запусти оновлений Compose, щоб замінити старий
outbox-воркер, потім виконай:

```powershell
docker compose --profile legacy-approvals up -d --build approval-consumer
docker compose exec rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged
docker compose --profile legacy-approvals stop approval-consumer
```

Останню команду виконай, коли обидва лічильники для `article.events` дорівнюють нулю.

## Міграції FastAPI

Виконуй команди з теки `fastapi-api`. Локальне середовище Python для FastAPI розташоване в fastapi-api/.venv.

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
```
