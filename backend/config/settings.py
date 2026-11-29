"""
Настройки на Django за Growlytics.

Всички тайни и стойности, зависещи от средата, се четат от променливи на
средата (файл .env в корена на репото, вж. .env.example). В Docker те се
подават чрез env_file в docker-compose.yml.
"""
from pathlib import Path
import os

from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
REPO_DIR = BASE_DIR.parent

# Локално (без Docker) зареждаме .env от корена на репото.
# Вече зададени променливи на средата НЕ се презаписват.
load_dotenv(REPO_DIR / ".env", override=False)


def env_str(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None or value == "":
        raise ImproperlyConfigured(f"Липсва задължителната променлива на средата {name}.")
    return value


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    try:
        return int(value)
    except ValueError:
        raise ImproperlyConfigured(f"Променливата на средата {name} трябва да е цяло число.")


# --- Сигурност ---
SECRET_KEY = env_str("DJANGO_SECRET_KEY")
DEBUG = env_bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS")

# Адрес на frontend (Next.js) — за линковете в имейлите.
FRONTEND_URL = env_str("FRONTEND_URL", "http://localhost:3000")

INSECURE_VALUES = {"change-me", "changeme", "secret", "password"}

if not DEBUG:
    # Production: блокираме стартирането при несигурна конфигурация.
    problems = []
    if SECRET_KEY.lower() in INSECURE_VALUES or SECRET_KEY.startswith("django-insecure"):
        problems.append("DJANGO_SECRET_KEY е стойност по подразбиране")
    elif len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5:
        problems.append("DJANGO_SECRET_KEY е твърде кратък (минимум 50 символа)")
    if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
        problems.append("DJANGO_ALLOWED_HOSTS е празен или съдържа '*'")
    if os.environ.get("POSTGRES_PASSWORD", "").lower() in INSECURE_VALUES | {""}:
        problems.append("POSTGRES_PASSWORD е празна или стойност по подразбиране")
    if not FRONTEND_URL.startswith("https://"):
        problems.append("FRONTEND_URL трябва да започва с https://")
    if problems:
        raise ImproperlyConfigured(
            "Несигурна production конфигурация (DJANGO_DEBUG=False): " + "; ".join(problems)
        )

    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"


# --- Приложения ---
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "corsheaders",
]

LOCAL_APPS = [
    "apps.accounts",
    "apps.businesses",
    "apps.products",
    "apps.sales",
    "apps.expenses",
    "apps.reviews",
    "apps.data_import",
    "apps.analytics",
    "apps.ai_engine",
    "apps.recommendations",
    "apps.marketing",
    "apps.integrations",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


# --- База данни: само PostgreSQL ---
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env_str("POSTGRES_DB"),
        "USER": env_str("POSTGRES_USER"),
        "PASSWORD": env_str("POSTGRES_PASSWORD"),
        "HOST": env_str("POSTGRES_HOST", "localhost"),
        "PORT": env_str("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {"connect_timeout": 5},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Собствен потребителски модел — задава се от самото начало,
# за да не се налага смяна след първите миграции.
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# --- Локализация и часови зони ---
LANGUAGE_CODE = "bg"
LANGUAGES = [
    ("bg", _("Bulgarian")),
    ("en", _("English")),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_I18N = True

# В базата всички дати се пазят в UTC; показват се в местното време.
TIME_ZONE = "Europe/Sofia"
USE_TZ = True


# --- Статични файлове ---
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"


# --- Сесии и CSRF (вход чрез сесия на Django) ---
# Frontend и API трябва да са на един и същ "site" (напр. app.example.bg и
# api.example.bg), иначе браузърът не изпраща cookie-тата при SameSite=Lax.
SESSION_COOKIE_AGE = env_int("SESSION_COOKIE_AGE", 60 * 60 * 24 * 14)  # 2 седмици
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
# JS на frontend чете CSRF токена и го изпраща в хедъра X-CSRFToken.
CSRF_COOKIE_HTTPONLY = False
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", os.environ.get("CORS_ALLOWED_ORIGINS", ""))


# --- CORS ---
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS")
# Позволява на браузъра да изпраща session и CSRF cookie към API.
CORS_ALLOW_CREDENTIALS = True
# Frontend показва след колко секунди може да се опита отново (429 на AI).
CORS_EXPOSE_HEADERS = ["Retry-After"]


# --- Кеш ---
# Засега локален кеш в паметта (ползва се от throttling). Лимитите важат за
# един процес; при няколко worker-а/контейнера кешът ще мине на Redis.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "growlytics",
    }
}


# --- Имейл ---
# В dev писмата се печатат в конзолата; в production — SMTP от .env.
EMAIL_BACKEND = env_str(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "Growlytics <no-reply@localhost>")

# Линкът за нова парола важи 1 час (по подразбиране в Django е 3 дни).
PASSWORD_RESET_TIMEOUT = env_int("PASSWORD_RESET_TIMEOUT", 60 * 60)
# Страница във frontend, към която води линкът (получава ?uid=...&token=...).
PASSWORD_RESET_FRONTEND_PATH = "/reset-password"


# --- Django REST Framework ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    # По подразбиране всеки endpoint изисква вход. Публичните endpoint-и
    # (health, регистрация, вход, възстановяване на парола) задават AllowAny изрично.
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
    ],
    "DATETIME_FORMAT": "iso-8601",
    # APIClient в тестовете изпраща JSON (единственият разрешен parser).
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    # Лимити за публичните auth endpoint-и (ScopedRateThrottle, по IP адрес).
    "DEFAULT_THROTTLE_RATES": {
        "login": os.environ.get("THROTTLE_RATE_LOGIN", "5/min"),
        "register": os.environ.get("THROTTLE_RATE_REGISTER", "5/hour"),
        "password_reset": os.environ.get("THROTTLE_RATE_PASSWORD_RESET", "3/hour"),
        "password_reset_confirm": os.environ.get("THROTTLE_RATE_PASSWORD_RESET_CONFIRM", "10/hour"),
        "password_change": os.environ.get("THROTTLE_RATE_PASSWORD_CHANGE", "5/hour"),
        # Качване на файлове за импорт (по потребител).
        "import_upload": os.environ.get("THROTTLE_RATE_IMPORT_UPLOAD", "30/hour"),
        # Валидация и потвърждаване на импорт (четат целия файл).
        "import_process": os.environ.get("THROTTLE_RATE_IMPORT_PROCESS", "60/hour"),
    },
    # Брой доверени reverse proxy-та пред Django. 0 = IP от REMOTE_ADDR,
    # без да се вярва на X-Forwarded-For (иначе лимитът се заобикаля лесно).
    "NUM_PROXIES": env_int("NUM_PROXIES", 0),
}

if DEBUG:
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"].append(
        "rest_framework.renderers.BrowsableAPIRenderer"
    )


# --- Импорт на файлове (CSV/XLSX) ---
def env_positive_int(name: str, default: int) -> int:
    value = env_int(name, default)
    if value <= 0:
        raise ImproperlyConfigured(f"Променливата на средата {name} трябва да е положително число.")
    return value


MB = 1024 * 1024
IMPORT_MAX_FILE_SIZE = env_positive_int("IMPORT_MAX_FILE_SIZE_MB", 15) * MB
# 15 MB CSV с продажби е ~330 000 реда (≈ 48 байта на ред); 400 000 оставя запас.
# Проверката и записът са синхронни: при 330 000 реда ~8 s + ~22 s и ~750 MB памет.
IMPORT_MAX_ROWS = env_positive_int("IMPORT_MAX_ROWS", 400_000)
IMPORT_MAX_COLUMNS = env_positive_int("IMPORT_MAX_COLUMNS", 100)
# Защита от zip бомби: XLSX е ZIP архив и трябва да се провери преди отваряне.
IMPORT_XLSX_MAX_UNCOMPRESSED_SIZE = env_positive_int("IMPORT_XLSX_MAX_UNCOMPRESSED_MB", 100) * MB
IMPORT_XLSX_MAX_COMPRESSION_RATIO = env_positive_int("IMPORT_XLSX_MAX_COMPRESSION_RATIO", 100)
IMPORT_XLSX_MAX_ENTRIES = 1000
# Валидация (стъпка 10): колко реда със забележки се пазят в отчета и от колко
# поредни дни без продажби файлът получава предупреждение за пропуснат период.
IMPORT_REPORT_MAX_ROWS = env_positive_int("IMPORT_REPORT_MAX_ROWS", 1000)
IMPORT_SALES_GAP_MIN_DAYS = env_positive_int("IMPORT_SALES_GAP_MIN_DAYS", 2)
# Частно хранилище за качените файлове: извън MEDIA_ROOT, без URL, не се сервира от web сървъра.
IMPORT_STORAGE_ROOT = Path(os.environ.get("IMPORT_STORAGE_ROOT") or BASE_DIR / "private_media")
# Права на файловете и папките на диска (само собственик + група).
FILE_UPLOAD_PERMISSIONS = 0o640
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o750


# --- Business Health Score (стъпка 13) ---
# Частична настройка върху стойностите по подразбиране от
# services/analytics/health.py (DEFAULT_HEALTH_SCORE); всичко незададено остава.
# Компоненти: sales, expenses, profitability, sales_trend, customer_rating —
# всеки с weight (тегло) и праговете bad (0 точки) и good (100 точки).
# category_overrides задава други прагове/тегла за категория бизнес (Business.category), напр.:
#     "category_overrides": {"bakery": {"profitability": {"bad": 0, "good": 15}}}
# Конфигурацията се проверява при `manage.py check` (грешка → ImproperlyConfigured).
HEALTH_SCORE = {
    "components": {
        "sales": {"weight": 20, "bad": 30, "good": 80},
        "expenses": {"weight": 20, "bad": 25, "good": 0},
        "profitability": {"weight": 25, "bad": 0, "good": 20},
        "sales_trend": {"weight": 20, "bad": -20, "good": 20},
        "customer_rating": {"weight": 15, "bad": "3.0", "good": "4.7"},
    },
    "category_overrides": {},
    "status_thresholds": {"good": 70, "needs_improvement": 40},
    "min_reviews": 3,
    "min_completeness_pct": 40,
}


# --- LLM / AI (стъпка 15) ---
# Ключът се чете само тук и не излиза извън сървъра (вж. services/ai/client.py).
# LLM_PROVIDER: openai (и OpenAI-съвместими API през LLM_BASE_URL), deepseek или fake (без мрежа).
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "openai").strip().lower()
if LLM_PROVIDER not in {"openai", "deepseek", "fake"}:
    raise ImproperlyConfigured("LLM_PROVIDER трябва да е openai, deepseek или fake.")
# Стойности по подразбиране за доставчика, ако LLM_MODEL / LLM_BASE_URL са празни.
LLM_PROVIDER_DEFAULTS = {
    "deepseek": {"model": "deepseek-flash", "base_url": "https://api.deepseek.com"},
}
_llm_defaults = LLM_PROVIDER_DEFAULTS.get(LLM_PROVIDER, {})
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "").strip()
if LLM_MODEL in {"", "your-model-name"}:
    LLM_MODEL = _llm_defaults.get("model", LLM_MODEL)
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "").strip() or _llm_defaults.get("base_url", "")
# DeepSeek: режимът „мислене“ е включен по подразбиране при доставчика. Изключваме го:
# задачите са кратки JSON обяснения на готови числа, а разсъжденията харчат лимита
# на изхода (LLM_MAX_OUTPUT_TOKENS) и игнорират temperature.
LLM_DEEPSEEK_THINKING = env_bool("LLM_DEEPSEEK_THINKING", default=False)
LLM_TIMEOUT_SECONDS = env_positive_int("LLM_TIMEOUT_SECONDS", 60)
LLM_MAX_RETRIES = env_int("LLM_MAX_RETRIES", 2)
# Препоръките (до 5 с обяснение и стъпки на български) заемат ~2100 токена; 4000 оставя запас.
LLM_MAX_OUTPUT_TOKENS = env_positive_int("LLM_MAX_OUTPUT_TOKENS", 4000)
# Ниска температура: обясненията трябва да са стабилни, а не „творчески“.
# Празно = не се подава (някои модели не я приемат).
_llm_temperature = os.environ.get("LLM_TEMPERATURE", "0.2").strip()
try:
    LLM_TEMPERATURE = float(_llm_temperature) if _llm_temperature else None
except ValueError:
    raise ImproperlyConfigured("LLM_TEMPERATURE трябва да е число.")
# Лимити: на потребител и на бизнес в минута, на бизнес на ден.
LLM_RATE_LIMIT_PER_MINUTE = env_positive_int("LLM_RATE_LIMIT_PER_MINUTE", 20)
LLM_RATE_LIMIT_PER_DAY = env_positive_int("LLM_RATE_LIMIT_PER_DAY", 200)


# --- Логове ---
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
