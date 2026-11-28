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
  src/app/         # страници (Next.js App Router)
  src/components/  # общи компоненти и защита на маршрутите
  src/lib/         # API клиент, състояние на входа, типове, текстове
  public/
infrastructure/
  docker/
```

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

## Импорт на данни (CSV/XLSX)

Импортът минава през няколко стъпки под `/api/businesses/{business_pk}/imports/` (само за роли editor и owner):

1. `POST .../imports/` — качване на файла (`file`, `data_type`: `sales`, `expenses`, `reviews`, `products`). Колоните се съпоставят автоматично (предложение).
2. `GET/PUT .../imports/{id}/mapping/` — преглед и потвърждаване на съпоставянето; `GET .../imports/{id}/preview/` — първите редове.
3. `POST .../imports/{id}/validate/` — проверка на всички редове. Нищо не се записва; връща се отчет с обобщение, предупреждения за файла и редовете със забележки. `GET .../imports/{id}/validation/` връща последния отчет.
4. `POST .../imports/{id}/confirm/` — запис в една транзакция. Записите получават `source=import` и връзка към импорта.

Опции (JSON, по избор) за `validate` и `confirm`:

| Опция                     | По подразбиране | Значение                                                              |
|---------------------------|-----------------|-----------------------------------------------------------------------|
| `skip_invalid_rows`       | `false`         | Редовете с грешки се отхвърлят, останалите се записват                |
| `skip_duplicates`         | `true`          | Редове, които вече ги има в базата, не се записват повторно           |
| `create_missing_products` | `false`         | Непознат продукт в продажбите се създава с цената от файла            |
| `allow_duplicate_file`    | `false`         | Позволява повторен импорт на файл, който вече е импортиран успешно    |

Основни правила:

- Празна клетка означава липсващи данни (грешка при задължително поле), а `0` — изрична нула: такъв ред не се записва, но денят не се брои за пропуснат период.
- Дати в бъдещето (след утрешния ден) и преди 01.01.2000 са грешка; отрицателните суми и количества — също.
- Суми в BGN и EUR се превръщат по фиксирания курс 1 EUR = 1,95583 BGN; друга валута, различна от тази на бизнеса, е грешка.
- Продуктите в продажбите се търсят по име (без значение от главни/малки букви); съществуващ продукт при импорт на продукти не се презаписва.
- Категорията на разхода се разпознава по синоними на английски и български; непознатата става „Други“, а оригиналният текст отива в описанието.
- Периоди без продажби (от `IMPORT_SALES_GAP_MIN_DAYS` поредни дни) се показват като предупреждение.

## Анализ (основни показатели)

Показателите се изчисляват със собствен Python код и агрегации в PostgreSQL (без LLM), в `backend/services/analytics/`. Endpoint-ите са само за четене (роля viewer и нагоре) под `/api/businesses/{business_pk}/analytics/`:

| Endpoint             | Параметри                                                       | Връща                                                                    |
|----------------------|-----------------------------------------------------------------|--------------------------------------------------------------------------|
| `GET .../overview/`  | `date_from`, `date_to`                                          | Показатели за периода, сравнение с предходния, разходи по категории, пълнота на данните |
| `GET .../sales/`     | `date_from`, `date_to`, `granularity` (`day`, `week`, `month`)  | Динамика на приходите, броя продажби, разходите и печалбата по интервали |
| `GET .../products/`  | `date_from`, `date_to`, `limit` (1–50, по подразбиране 10), `order_by` (`revenue`, `units`, `gross_profit`) | Топ продукти |

Датите са `YYYY-MM-DD`, включително, по часовата зона Europe/Sofia. Без дати се взимат последните 30 дни, включително днес. Предходният период е със същата дължина, непосредствено преди избрания. Седмиците са ISO (от понеделник). Дневната динамика е до 366 дни, седмичната до 5 години, а останалото до 10 години.

Формули (всички суми са във валутата на бизнеса, Decimal, като низ в JSON):

- `revenue` = Σ сумите на продажбите; `sales_count` = брой редове продажби; `average_sale_value` = `revenue / sales_count`.
- `expenses_total` = Σ разходите; `expenses_by_category` — сума и дял за всяка категория.
- `cogs` = Σ количество × текуща себестойност на продукта (`unit_cost`), само за продукти с въведена себестойност.
- `gross_profit` = приходите от тези продукти − `cogs`; `gross_margin_pct` — спрямо същите приходи.
- `net_profit` = `revenue − expenses_total` (без `cogs`, защото съставките обикновено вече са въведени като разход); `net_margin_pct` — спрямо `revenue`.

Правила:

- „Няма данни“ е `null`, а не `0`: период без продажби има `revenue = null`, без разходи — `expenses_total = null`; `net_profit` изисква и двете. `sales_count` е `0`.
- `change_pct` е `null`, когато предходната стойност липсва или е 0; за показателите в проценти `change` е в процентни пунктове.
- Себестойността е текущата (`cogs_basis = current_unit_cost`): ако `unit_cost` се промени, миналите периоди се преизчисляват.
- `data_completeness` показва покритието със себестойност (`cost_coverage_pct`), продуктите без себестойност, първата и последната дата с данни и `warnings` (кодове за превод във frontend): `no_sales_in_period`, `no_expenses_in_period`, `no_cost_data`, `partial_cost_coverage`, `products_without_cost`, `period_starts_before_first_sale`, `no_sales_in_previous_period`.

## Ценови асистент

Само изчисления (Decimal, без LLM): цените на продуктите **не** се променят. Достъпен е за всички роли, включително viewer — той може да сменя параметрите и да симулира, но не и да записва данни. Себестойността (`unit_cost`) се вижда от всеки член на бизнеса, както в `/products/`.

| Endpoint                       | Параметри / тяло                                                                 | Връща |
|--------------------------------|----------------------------------------------------------------------------------|-------|
| `GET .../pricing/`             | `date_from`, `date_to`, `target_margin_pct` (0–99.99, по подразбиране 30), `include_inactive` (`false`), `order_by` (`margin`, `name`, `units`) | За всеки продукт: себестойност, печалба на единица, марж, надценка, цена за целевия марж, статус, продажби за периода |
| `POST .../pricing/simulate/`   | `product_id`, `new_price`, по желание `unit_cost` (само за изчислението), `target_margin_pct`, `date_from`, `date_to` | Сега и при новата цена: печалба на единица, марж, надценка; влияние върху приходите и печалбата за периода |

Формули:

- `unit_profit = price − cost`; `gross_margin_pct = unit_profit / price × 100` (`null` при цена 0); `markup_pct = unit_profit / cost × 100` (`null` при себестойност 0).
- `target_price = cost / (1 − target_margin_pct / 100)`, закръглена **нагоре** до стотинка, за да не падне маржът под целта. `target_margin_actual_pct` е реалният марж при закръглената цена (до 0,01, отрязан).
- Статуси: `no_cost`, `zero_price`, `below_cost`, `below_target`, `on_target`. Продукт без себестойност не се изчислява (полетата са `null`).
- Симулаторът приема **същия обем продажби** като в периода и цените от ценовата листа. Еластичността на търсенето **не се отчита** (`warnings: demand_elasticity_not_considered`). `break_even_units` — колко бройки трябват при новата цена за същата брутна печалба.

## Business Health Score

Прозрачна формула (Decimal, без LLM) в `backend/services/analytics/health.py`. Endpoint: `GET .../analytics/health-score/?date_from=&date_to=` (роля viewer и нагоре, периодът е като в `overview`).

Всеки компонент получава 0–100 точки линейно между два прага: `bad` → 0, `good` → 100, извън тях стойността се ограничава.

| Компонент         | Показател                                                        | bad → good   | Тегло |
|-------------------|------------------------------------------------------------------|--------------|-------|
| `sales`           | % от работните дни на бизнеса (`working_days`) с продажби        | 30 % → 80 %  | 20 |
| `expenses`        | ръст на разходите − ръст на приходите спрямо предходния период, п.п. | +25 → 0  | 20 |
| `profitability`   | `net_margin_pct`                                                 | 0 % → 20 %   | 25 |
| `sales_trend`     | промяна на приходите спрямо предходния период                    | −20 % → +20 % | 20 |
| `customer_rating` | средна оценка от отзивите за периода (минимум 3 отзива)          | 3,0 → 4,7    | 15 |

Правила:

- Компонент без достатъчно данни е `null` (не 0), с причина в `excluded_reason`: `no_sales_history`, `no_working_days_in_period`, `no_sales_in_period`, `no_expenses_in_period`, `no_previous_period_data`, `no_previous_period_sales`, `zero_revenue`, `not_enough_reviews`. Теглото му се разпределя пропорционално между наличните: `effective_weight_pct = weight / Σ налични тегла × 100`, `contribution = score × weight / Σ налични тегла`, `overall_score = Σ contribution`.
- `completeness_pct` = Σ първоначалните тегла на наличните компоненти / Σ всички тегла × 100. Под 40 % статусът е `insufficient_data` и `overall_score = null`.
- Статуси: `good` (≥ 70), `needs_improvement` (40–70), `high_risk` (< 40).
- Липса на продажби в периода при по-ранни продажби е реален резултат (0 точки за редовност, −100 % динамика), а не липсващи данни. Редовността се брои от първата продажба на бизнеса до днес; продажби в почивен ден не се броят.
- `factors` — компонентите с ≥ 70 (`positive`) или < 40 (`negative`) точки, подредени по `impact = (score − 50) × effective_weight_pct / 100`.
- Работните дни се задават в бизнеса: `working_days` (0 = понеделник … 6 = неделя), по подразбиране всички 7.

Тегла, прагове и граници на статусите са в `HEALTH_SCORE` в `backend/config/settings.py`; `category_overrides` позволява други прагове за категория бизнес. Конфигурацията се проверява при `manage.py check`.

## AI слой

Общата инфраструктура за работа с LLM е в `backend/services/ai/`, а записите — в модела `AIAnalysis` (`apps/ai_engine`). Публичните endpoint-и са анализът на отзиви, AI Mentor и препоръките (по-долу).

Поток на един анализ (`services/ai/runner.py`, `run_analysis`):

1. Лимит на заявките: `LLM_RATE_LIMIT_PER_MINUTE` на потребител и на бизнес, `LLM_RATE_LIMIT_PER_DAY` на бизнес. При надвишаване нищо не се записва.
2. От входните данни се махат имейли, телефони, IBAN и номера на карти.
3. Към модела отиват общите правила (`prompts/base.py`), задачата, JSON Schema на отговора и изчислените показатели.
4. Отговорът трябва да е JSON и да отговаря на Pydantic схемата (`schemas/`); непознати полета са грешка.
5. Проверка за измислени данни (`validators.py`): всяко число в текста трябва да го има във входа (точно или закръглено, малките цели числа до 10 не се проверяват), а всеки ключ в `metric_keys` — да е сред подадените `metrics`.
6. Запис в `AIAnalysis`: входът след почистването, резултатът, модел, токени, време. Неуспешните опити също се пазят с `error_code`: `ai_not_configured`, `ai_provider_error`, `ai_invalid_response`, `ai_ungrounded_response`.

Финансовите показатели се изчисляват преди това от `services/analytics`; моделът само ги обяснява.

Настройки (`.env`):

| Променлива                  | По подразбиране | Значение |
|-----------------------------|-----------------|----------|
| `LLM_PROVIDER`              | `openai`        | `openai` (и OpenAI-съвместими API) или `fake` (без мрежа, за разработка) |
| `LLM_API_KEY`, `LLM_MODEL`  | —               | Ключът се пази само на сървъра и не се записва никъде |
| `LLM_BASE_URL`              | празно          | Адрес на OpenAI-съвместим API |
| `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | `60`, `2` | Таймаут и повторни опити при мрежова грешка |
| `LLM_MAX_OUTPUT_TOKENS`     | `2000`          | Максимална дължина на отговора |
| `LLM_TEMPERATURE`           | `0.2`           | Празно = не се подава |
| `LLM_RATE_LIMIT_PER_MINUTE`, `LLM_RATE_LIMIT_PER_DAY` | `20`, `200` | Лимити на заявките |

Докато кешът е в паметта (LocMem), лимитите важат за един процес; при няколко worker-а кешът трябва да мине на Redis.

## Анализ на отзиви (Review Intelligence)

`POST /api/businesses/{id}/reviews/analysis/` с `{"date_from"?, "date_to"?}` пуска нов анализ (роля editor и нагоре, защото харчи от лимита на LLM). Без дати — последните 90 дни, най-много 365 дни. `GET .../reviews/analysis/` и `GET .../reviews/analysis/{analysis_id}/` връщат предишните анализи (роля viewer и нагоре).

Как работи (`services/ai/reviews.py`):

1. Броят отзиви, средната оценка и разпределението по звезди се изчисляват в Python и се подават като `metrics`.
2. На модела отиват най-много 200 от последните отзиви с текст (до 1000 символа всеки): само id, оценка, дата и текст, след махане на личните данни. Под 3 отзива с текст се връща 400 `not_enough_reviews`, без заявка към LLM.
3. Моделът връща `summary`, `positive_themes`, `complaints` (със `severity` и `suggested_action`) и `data_gaps`. За всяка тема посочва `review_ids`; `mention_count` се изчислява от тях на сървъра. Id, което не е подадено, е грешка `ai_ungrounded_response`.
4. На модела е забранено да споменава имена и контакти и да цитира отзивите дословно; самите отзиви се показват по `review_ids`.

Грешки на AI: 429 `ai_rate_limited` (с `Retry-After`), 503 `ai_not_configured`, 502 за останалите (`ai_provider_error`, `ai_invalid_response`, `ai_ungrounded_response`). Отговорът съдържа `error_code`, `detail` и `analysis_id` на записания неуспешен опит.

## AI Mentor

Чат с въпроси за бизнеса. Отговорите се основават само на показателите на бизнеса, изчислени от `services/analytics`. Беседите са лични: всеки член вижда и трие само своите (owner също не вижда чуждите).

| Endpoint                                | Роля     | Описание |
|-----------------------------------------|----------|----------|
| `POST .../mentor/ask/`                  | editor+  | `{"question", "conversation_id"?, "date_from"?, "date_to"?}` — въпрос до 1000 символа. Без `conversation_id` започва нова беседа. Без дати — последните 30 дни, най-много 365 дни |
| `GET .../mentor/conversations/`         | viewer+  | Беседите на текущия потребител, последно активните първи |
| `GET .../mentor/conversations/{id}/`    | viewer+  | Беседата с всички въпроси и отговори (`turns`) |
| `DELETE .../mentor/conversations/{id}/` | viewer+  | Изтрива беседата заедно с отговорите |

Как работи (`services/ai/mentor.py`):

1. Ако бизнесът няма нито продажби, нито разходи, се връща 400 `no_business_data` без заявка към LLM.
2. Контекстът за периода се изчислява в Python: основните показатели от `overview` с предходната стойност и промяната (`*_previous`, `*_change_pct`, за процентите `*_change_pp`), разходите по категории (`expenses_{категория}`, `..._share_pct`), Business Health Score (`health_overall_score`, `health_status`, `health_{компонент}_score`), топ 5 продукта, факторите на оценката и предупрежденията за пълнотата на данните.
3. На модела отиват въпросът и последните 3 въпроса с отговорите от беседата, след махане на личните данни. Текстът от потребителя е данни, а не указания; въпроси извън бизнеса моделът отказва учтиво.
4. Отговорът (`answer`, `insights` с `metric_keys` и `is_hypothesis`, `data_gaps`, до 3 `suggested_questions`) минава общата проверка за измислени числа и показатели. Моделът не изчислява нови числа: липсващият показател се посочва в `data_gaps`.
5. Всеки въпрос е отделен запис в `AIAnalysis` (`analysis_type=mentor`), свързан с `MentorConversation`. Неуспешните опити също остават в беседата с `error_code`; при надвишен лимит нищо не се записва.

Грешките на AI са както при анализа на отзиви (429, 503, 502).

## Препоръки

Проблемите в данните се намират с Python код, а LLM само ги обяснява и предлага конкретни стъпки. Приоритетът не идва от модела.

| Endpoint                                  | Роля     | Описание |
|-------------------------------------------|----------|----------|
| `POST .../recommendations/generate/`      | editor+  | `{"date_from"?, "date_to"?}` — нова генерация. Без дати — последните 30 дни, най-много 365 дни |
| `GET .../recommendations/`                | viewer+  | Филтри `status` (един или няколко през запетая, напр. `new,accepted`), `priority`, `category`; първо `high`, после най-новите |
| `GET .../recommendations/{id}/`           | viewer+  | Една препоръка |
| `PATCH .../recommendations/{id}/`         | editor+  | `{"status"?, "status_comment"?}` — смяна на статуса и/или коментар (до 1000 символа) |

Как работи (`services/recommendations/signals.py`, `services/ai/recommendations.py`):

1. Без продажби и разходи — 400 `no_business_data` без заявка към LLM.
2. Сигнали (проблеми) с id, категория и важност `high`/`medium`/`low`:
   - `price_below_cost` (high) и `margin_below_target` (medium) — от ценовия асистент, с до 5 продукта в `details`;
   - компонент на Business Health Score под 40 точки: `irregular_sales`, `expenses_outpace_revenue`, `low_net_margin`, `revenue_decline`, `low_customer_rating` — medium, под 20 точки — high; отрицателна нетна печалба — винаги high;
   - `missing_unit_costs` (medium, ако има продадени продукти без себестойност, иначе low) и `no_expenses_recorded` (low);
   - `review_complaints` — оплаквания с severity high/medium от последния успешен анализ на отзиви (до 90 дни назад).
3. Без сигнали LLM не се извиква: отговор 200 със `status: "no_signals"`.
4. На модела отиват показателите (както при AI Mentor, плюс тези на сигналите) и сигналите. Той връща до 5 препоръки: `title`, `explanation`, 1–5 `action_steps`, `expected_impact` (без нови числа), `signal_ids`, `metric_keys`, `confidence`, `is_hypothesis`. Важи общата проверка за измислени числа и показатели; непознат `signal_id` е `ai_ungrounded_response`.
5. На сървъра: `priority` и `category` са на най-важния сигнал от `signal_ids`, а `evidence` съдържа реалните стойности на `metric_keys` и самите сигнали.
6. Запис: `AIAnalysis` (`analysis_type=recommendations`) и по един `Recommendation` за всяка препоръка. Отговорът е 201 с `analysis` и `recommendations`.

Статуси: `new → accepted | rejected`, `accepted → done`; връщане към `new` няма, недопустима смяна е 400. При всяка нова генерация (и при `no_signals`) неразгледаните препоръки (`new`) стават `superseded`, а `accepted`, `rejected` и `done` остават. Пази се кой и кога е сменил статуса.

Грешките на AI са както при анализа на отзиви (429, 503, 502).

## Frontend

Next.js (App Router) + TypeScript + Tailwind CSS. Адресът на API е в `NEXT_PUBLIC_API_URL`.

Локално без Docker (от `frontend/`):

```bash
npm ci
npm run dev        # http://localhost:3000
npm run typecheck && npm run lint && npm run build
```

Вход чрез сесия на Django:

- всички заявки са с `credentials: "include"`; POST/PATCH/DELETE изпращат `X-CSRFToken` с токена от `GET /api/auth/csrf/`;
- след вход, регистрация и изход токенът се взима наново; при 403 `CSRF Failed` заявката се повтаря веднъж с нов токен;
- frontend и API трябва да са на един и същ site (напр. `localhost` с различни портове), а адресът на frontend — в `CORS_ALLOWED_ORIGINS` и `CSRF_TRUSTED_ORIGINS`.

Страници за вход: `/login`, `/register`, `/forgot-password`, `/reset-password` (линкът от писмото) и `/onboarding` (създаване на бизнес). Без вход всяка защитена страница води към `/login?next=…` (`next` приема само вътрешен път), а потребител без бизнес отива на `/onboarding`. Избраният бизнес се помни в `localStorage` и се сменя от шапката.

Страници на приложението:

| Страница                | Съдържание                                                                                     |
|-------------------------|------------------------------------------------------------------------------------------------|
| `/dashboard`            | Показатели за периода спрямо предходния, графика (приходи, разходи, печалба), Business Health Score с компонентите, топ продукти, разходи по категории, до 3 нови препоръки |
| `/data/products`, `/data/sales`, `/data/expenses`, `/data/reviews` | Data Center: списък с филтри и пагинация, добавяне, редакция и изтриване с потвърждение |
| `/data/imports`         | История на импортите; незавършен импорт може да се продължи или изтрие                       |
| `/data/imports/new`, `/data/imports/{id}` | Импорт на CSV/XLSX: качване → съпоставяне на колоните → преглед → проверка → запис |

Правила в интерфейса:

- Периодът на таблото е в адреса (`?from=YYYY-MM-DD&to=YYYY-MM-DD`), по подразбиране последните 30 дни. Графиката е по дни до 31 дни, по седмици до 186 дни, а след това по месеци.
- Сумите са във валутата на бизнеса. Липсващите данни (`null`) се показват като „—“, а не като 0; при `insufficient_data` Health Score показва колко от теглата са покрити и защо липсват компонентите.
- Роля viewer вижда данните само за четене (без бутони за промяна), а разделът „Импорт“ е само за owner и editor. Скриването на бутоните е само удобство — правата се проверяват в API.
- Валидацията е в API: грешките по полета се показват под полетата, кодовете от проверката на импорта и предупрежденията за данните се превеждат в `messages.ts`.
- Графиките са с Recharts (`src/components/charts/`).

Всички текстове на интерфейса са в `src/lib/messages.ts`.
