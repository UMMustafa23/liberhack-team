# GrowthBuddy AI

AI платформа за развитие на малкия бизнес: дигитален бизнес консултант за магазини, кафенета, пекарни, салони и самостоятелно заети лица.

Потребителят добавя данни за бизнеса си (продукти, продажби, разходи, отзиви) ръчно или чрез CSV/XLSX файлове. Системата изчислява финансовите показатели със собствен Python код и използва LLM за обяснения, анализ на отзиви и препоръки.

## MVP

1. Регистрация и профил на бизнеса.
2. Ръчно въвеждане и импорт на CSV/XLSX с преглед и проверка на данните.
3. Продукти, продажби, разходи.
4. Business Health Score (прозрачна формула).
5. Pricing Assistant.
6. Review Intelligence.
7. AI Mentor с контекст от данните на бизнеса.
8. Система за препоръки.

След MVP: Marketing Generator, Sales Forecast, Business Match, Local Boost, външни интеграции.

## Технологии

- **Backend:** Python, Django, Django REST Framework
- **База данни:** PostgreSQL
- **Frontend:** Next.js, React, TypeScript, Tailwind CSS, Recharts
- **Данни и AI:** Pandas, NumPy, OpenPyXL, Pydantic, LLM API
- **Инфраструктура:** Docker, Docker Compose, Redis + Celery (при нужда)

## Структура

```text
backend/
  config/        # настройки на Django проекта
  apps/          # Django apps: accounts, businesses, products, sales, expenses,
                 # reviews, data_import, analytics, ai_engine, recommendations,
                 # marketing, integrations
  services/      # бизнес логика: analytics, imports, ai, forecasting
  tests/
frontend/
  src/
  public/
infrastructure/
  docker/
docs/
  architecture.md
  database.md
  api.md
```

## Документация

- [Архитектура](docs/architecture.md)
- [База данни](docs/database.md)
- [API](docs/api.md)

## Стартиране

Изисквания: Docker и Docker Compose v2.

```bash
cp .env.example .env        # попълни своите стойности
docker compose up --build
```

Услуги:

| Услуга     | Адрес                 | Описание                                       |
|------------|-----------------------|------------------------------------------------|
| `frontend` | http://localhost:3000 | Next.js (dev сървър)                           |
| `backend`  | http://localhost:8000 | Django + DRF, миграциите се пускат автоматично |
| `db`       | localhost:5432        | PostgreSQL 16 (достъпен само от localhost)     |
| `redis`    | localhost:6379        | Изключен по подразбиране                       |

Redis (за Celery) се включва с профил:

```bash
docker compose --profile redis up --build
```

Полезни команди:

```bash
docker compose exec backend python manage.py createsuperuser
docker compose logs -f backend
docker compose down          # спира контейнерите
docker compose down -v       # спира ги и изтрива данните (volumes)
```

Dockerfile-ите са в `infrastructure/docker/`. Портовете на хоста се сменят в `.env` (`BACKEND_PORT`, `FRONTEND_PORT`, `POSTGRES_HOST_PORT`, `REDIS_HOST_PORT`).
