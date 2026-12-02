# ArticleShop · Python

Окремий бекенд для практики з Python 3.12, FastAPI, Pydantic v2, RabbitMQ та PostgreSQL. У прикладі FastAPI приймає текст статті, RabbitMQ передає задачу воркеру, а воркер записує кількість слів у PostgreSQL через асинхронний SQLAlchemy.

## Запуск у Docker

З кореня репозиторію в PowerShell виконай:

```powershell
docker compose up --build -d --wait
```

Compose чекає на PostgreSQL і RabbitMQ та запускає API і воркер після успішної міграції Alembic. Свій стан PostgreSQL і RabbitMQ зберігають у Docker volumes.

| Сервіс | Адреса | Локальний доступ |
|--------|--------|------------------|
| FastAPI Swagger UI | http://127.0.0.1:8000/docs | Інтерактивна документація |
| RabbitMQ Management | http://127.0.0.1:15672 | `articles` / `rabbit_dev` |
| RabbitMQ AMQP | `127.0.0.1:5672` | `articles` / `rabbit_dev` |
| PostgreSQL | `127.0.0.1:5433` | База `articleshop_python`, `articles` / `articles_dev` |

Щоб перевизначити порти або локальні облікові дані, виконай `Copy-Item .env.example .env` і відредагуй `.env`. Початкові облікові дані PostgreSQL і RabbitMQ застосовуються під час ініціалізації порожніх томів.

```powershell
docker compose ps
docker compose logs -f api worker
docker compose down
```

## Запит до API

```powershell
$body = @{title = 'FastAPI notes'; text = 'FastAPI works with RabbitMQ'} | ConvertTo-Json
$job = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/article-analyses -ContentType 'application/json' -Body $body
Invoke-RestMethod "http://127.0.0.1:8000/article-analyses/$($job.id)"
```

- `POST /article-analyses` повертає `202 Accepted`, ідентифікатор задачі та заголовок `Location` після підтвердження публікації брокером. Некоректний запит отримує `422`.
- `GET /article-analyses/{id}` повертає `id`, `title` і `word_count`. Поки результату ще немає, API повертає `404`. Повтори GET за мить.
- `GET /health/live` перевіряє HTTP-процес, а `GET /health/ready` перевіряє стан підключення до RabbitMQ та виконує `SELECT 1` у PostgreSQL.

Воркер підтверджує повідомлення після коміту в PostgreSQL. Якщо RabbitMQ повторно доставить задачу з тим самим UUID, PostgreSQL збереже один рядок завдяки `ON CONFLICT DO NOTHING`. Повідомлення, які воркер відхиляє через помилку валідації або запису, потрапляють у чергу `article.analysis.failed`.

## Локальна розробка

Потрібен `uv`. PostgreSQL і RabbitMQ можна залишити в Docker, а API запустити на хості з автоперезавантаженням. Команди виконуй із кореня репозиторію.

```powershell
docker compose up -d --wait postgres rabbitmq
uv sync --locked
uv run --locked alembic upgrade head
uv run --locked uvicorn app.main:app --reload
```

В іншому терміналі в тій самій теці запусти воркер командою `uv run --locked python -m app.worker`. Версії залежностей зафіксовано в `uv.lock`.

Після зміни схеми в `app/db.py` згенеруй і переглянь міграцію, а потім застосуй її.

```powershell
uv run --locked alembic revision --autogenerate -m "describe schema change"
uv run --locked alembic upgrade head
uv run --locked ruff check .
uv run --locked ruff format --check .
```
