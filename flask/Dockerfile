# Беремо офіційний Linux-образ із Python 3.12.
FROM python:3.12-slim

# Наступні команди виконуються в каталозі /app усередині образу.
WORKDIR /app

# Копіюємо залежності окремо, щоб Docker повторно використовував цей шар.
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt

# Копіюємо код застосунку з урахуванням .dockerignore.
COPY . .

# Слухаємо на всіх інтерфейсах контейнера, щоб Docker міг передати HTTP-запит.
CMD ["python", "-m", "flask", "--app", "app:create_app", "run", "--host", "0.0.0.0", "--port", "5000"]