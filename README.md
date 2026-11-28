<h1 align="center">GrowthBuddy AI</h1>

<p align="center">
  <b>AI платформа за развитие на малкия бизнес</b><br/>
  <i>Дигитален бизнес консултант за магазини, кафенета, пекарни, салони и самостоятелно заети лица</i>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/TypeScript-3178C6?style=flat&logo=typescript&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=flat&logo=tailwindcss&logoColor=white"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Django-092E20?style=flat&logo=django&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/DRF-A30000?style=flat&logo=django&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/Next.js-000000?style=flat&logo=nextdotjs&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/React-20232A?style=flat&logo=react&logoColor=61DAFB"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/PostgreSQL-4169E1?style=flat&logo=postgresql&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/Docker-2496ED?style=flat&logo=docker&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/Pydantic-E92063?style=flat&logo=pydantic&logoColor=white"/>&nbsp;&nbsp;<img src="https://img.shields.io/badge/DeepSeek-4D6BFE?style=flat&logo=deepseek&logoColor=white"/>
</p>

<br/>

Потребителят добавя данни за бизнеса си (продукти, продажби, разходи, отзиви) ръчно или чрез CSV/XLSX файлове. Финансовите показатели се изчисляват със собствен Python код, а LLM само ги обяснява, анализира отзивите и предлага препоръки.

**MVP:** регистрация и профил на бизнеса · ръчно въвеждане и импорт на CSV/XLSX · продукти, продажби, разходи · Business Health Score · Pricing Assistant · Review Intelligence · AI Mentor · система за препоръки.

---

## Структура на проекта

```bash
backend/                         # Django + Django REST Framework
├── manage.py                    # Основен Django файл
├── requirements.txt             # Python зависимости
├── config/                      # Настройки, URL адреси, WSGI/ASGI
├── apps/                        # Django apps (модули на монолита)
│   ├── accounts/                # Регистрация, вход, пароли
│   ├── businesses/              # Бизнеси, роли, демо данни (seed_demo)
│   ├── products/                # Продукти
│   ├── sales/                   # Продажби
│   ├── expenses/                # Разходи
│   ├── reviews/                 # Отзиви и анализ на отзиви
│   ├── data_import/             # Импорт на CSV/XLSX
│   ├── analytics/               # Аналитика, Health Score, ценови асистент
│   ├── ai_engine/               # AI анализи и AI Mentor
│   └── recommendations/         # Препоръки
├── services/                    # Бизнес логика
│   ├── analytics/               # Финансови изчисления (без LLM)
│   ├── imports/                 # Четене, съпоставяне и проверка на файлове
│   ├── ai/                      # LLM клиент, промптове, Pydantic схеми
│   └── recommendations/         # Сигнали за препоръките
└── tests/                       # Unit, интеграционни и security тестове

frontend/                        # Next.js (App Router) + TypeScript
├── package.json                 # Node зависимости
└── src/
    ├── app/                     # Страници
    ├── components/              # UI компоненти и графики (Recharts)
    └── lib/                     # API клиент, типове, текстове

infrastructure/docker/           # Dockerfile-и за backend и frontend
docs/api.md                      # API, формули и правила на изчисленията
docker-compose.yml               # PostgreSQL, backend, frontend (+ Redis)
.env.example                     # Пример за локални променливи на средата
```

---

## Ръководство за стартиране

### 1. Конфигурация

> Копирайте `.env.example` като `.env` в корена на репото и попълнете своите стойности. Не качвайте реални тайни в git.

```bash
cp .env.example .env
```

Основните променливи:

```env
DJANGO_SECRET_KEY=your-secret-key-here
DJANGO_DEBUG=True
POSTGRES_DB=growthbuddy
POSTGRES_USER=growthbuddy
POSTGRES_PASSWORD=your-db-password
POSTGRES_HOST=db                 # localhost, ако backend се пуска без Docker
LLM_PROVIDER=deepseek            # fake — без мрежа, за разработка
LLM_API_KEY=your-api-key-here    # ключ от platform.deepseek.com
LLM_MODEL=                       # празно = deepseek-flash
NEXT_PUBLIC_API_URL=http://localhost:8000/api
```

### 2. Разгръщане на приложенията

#### 2.1. Всичко наведнъж (Docker Compose)
Изпълнете следната команда, за да стартирате базата данни, backend и frontend:

```bash
docker compose up --build
```

| Услуга     | Адрес                 | Описание                                       |
|------------|-----------------------|------------------------------------------------|
| `frontend` | http://localhost:3000 | Next.js (dev сървър)                           |
| `backend`  | http://localhost:8000 | Django + DRF, миграциите се пускат автоматично |
| `db`       | localhost:5432        | PostgreSQL 16 (достъпен само от localhost)     |

Redis (за Celery) е изключен по подразбиране и се включва с `docker compose --profile redis up --build`.

#### 2.2. Уеб сървър (Django) без Docker
Нужен е работещ PostgreSQL и `POSTGRES_HOST=localhost` в `.env`:

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python3 manage.py migrate
python3 manage.py runserver
```

#### 2.3. Интерфейс (Next.js) без Docker
Изпълнете следните команди, за да стартирате frontend:

```bash
cd frontend
npm ci
npm run dev
```

### 3. Демо данни

Командата създава демо потребител и пекарна с 90 дни продажби, разходи и отзиви: поръчките са стабилни, съставките поскъпват, един продукт се продава под себестойността, а клиентите се оплакват от доставката.

```bash
cd backend
DEMO_PASSWORD='your-demo-password' python3 manage.py seed_demo
```

С Docker: `docker compose exec -e DEMO_PASSWORD='your-demo-password' backend python manage.py seed_demo`.

Вход: `demo@example.com` с паролата от `DEMO_PASSWORD` (без нея се генерира случайна и се показва веднъж). `--reset` създава демо бизнеса наново. С `LLM_PROVIDER=fake` AI функциите връщат тестов отговор; за истински анализи задайте `LLM_PROVIDER=deepseek` и `LLM_API_KEY`.

### 4. Тестове

```bash
cd backend
python3 manage.py test
```

```bash
cd frontend
npm run typecheck && npm run lint && npm run build
```

Тестовете на backend изискват PostgreSQL. Освен unit тестовете има:

- `tests/test_integration_flow.py` — целият път на потребителя през API с истински CSRF: регистрация, бизнес, импорт на CSV/XLSX, аналитика, анализ на отзиви, препоръки, AI Mentor;
- `tests/test_security.py` — всички endpoint-и на бизнеса се намират автоматично и се проверяват с чужд, анонимен и viewer потребител; злонамерени параметри; CSRF, сесия, CORS и защитни заглавия.

Подробно описание на API, формулите и правилата — в [docs/api.md](docs/api.md).

---

<p align="center">
  <b>GrowthBuddy AI</b> &copy; 2026
</p>
