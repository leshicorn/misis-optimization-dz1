# Сервис записи на приём

FastAPI и PostgreSQL, вариант 08. Запись пациентов к специалистам.

## Запуск

    cp .env.example .env
    docker compose up -d --build
    docker compose exec -T api python db/seed.py --volume large
