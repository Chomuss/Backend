import os
import secrets
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

# =====================================================
# Carga de variables de entorno
# =====================================================
load_dotenv()

# =====================================================
# Paths / Base
# =====================================================
BASE_DIR = Path(__file__).resolve().parent.parent

# =====================================================
# Debug / Secret / Hosts
# =====================================================
DEBUG = os.getenv("DEBUG", "1") == "1"

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-" + secrets.token_urlsafe(50)
    else:
        raise RuntimeError("SECRET_KEY vacío en producción")

ALLOWED_HOSTS = [h for h in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h]

# =====================================================
# Aplicaciones
# =====================================================
INSTALLED_APPS = [
    # Core Django
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    # Terceros
    "corsheaders",
    "rest_framework",
    "django_filters",
    "django_celery_beat",
    "django_celery_results",
    "guardian",
    "drf_spectacular",

    # Apps propias
    "usuarios",
    "academico",
    "horarios",
    "asistencia",
    "evaluaciones",
    "mensajeria",
    "notificaciones",
    "salas",
    "inventario",
    "observaciones",
    "pda",
    "auditoria",
    "biblioteca",
    "core",
    "documentos",
    "matriculas",
    "reportes",
]

# =====================================================
# Middleware
# =====================================================
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "crum.CurrentRequestUserMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# =====================================================
# URLs / WSGI
# =====================================================
ROOT_URLCONF = "sis_escolar.urls"
WSGI_APPLICATION = "sis_escolar.wsgi.application"

# =====================================================
# Templates
# =====================================================
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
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

# =====================================================
# OpenAPI (drf-spectacular)
# =====================================================
SPECTACULAR_SETTINGS = {
    "TITLE": "Sis-Escolar API",
    "DESCRIPTION": "Backend escolar en Django/DRF.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
}

# =====================================================
# JWT
# =====================================================
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "BLACKLIST_AFTER_ROTATION": False,
    "UPDATE_LAST_LOGIN": True,
}

# =====================================================
# Base de datos (DEV por defecto)
# =====================================================
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# =====================================================
# Autenticación / Usuarios
# =====================================================
AUTH_USER_MODEL = "usuarios.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

AUTHENTICATION_BACKENDS = (
    "django.contrib.auth.backends.ModelBackend",
    "guardian.backends.ObjectPermissionBackend",
)
ANONYMOUS_USER_NAME = None

# =====================================================
# i18n / TZ
# =====================================================
LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

# =====================================================
# Archivos estáticos / media
# =====================================================
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"] if (BASE_DIR / "static").exists() else []

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# =====================================================
# Django REST Framework (CONSOLIDADO)
# =====================================================
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_VERSIONING_CLASS": "rest_framework.versioning.NamespaceVersioning",
    "DATETIME_FORMAT": "%Y-%m-%dT%H:%M:%S%z",
    # Throttling: User/Anon + Scoped + custom de documentos
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        # Generales
        "user": "2000/day",
        "anon": "200/day",
        # Auth/Users
        "login": "10/min",
        "user-invite": "20/hour",
        "password-reset": "10/hour",
        "user-write": "100/hour",
        "device_register": "20/hour",
        # Feeds
        "feed": "120/min",
        # Evaluaciones
        "eval_bulk": "60/min",
        "eval_export": "20/min",
        "eval_close_period": "10/min",
        # Asistencia
        "asistencia_bulk": "120/min",
        "asistencia_export": "30/min",
        "asistencia_close": "60/min",
        # Observaciones
        "obs_attachment_upload": "20/minute",
        "obs_bulk": "120/hour",
        "obs_export": "30/hour",
        "obs_command": "100/day",
        "obs_list": "300/hour",
        # Horarios
        "horarios_bulk": "10/minute",
        "horarios_export": "30/minute",
        "horarios_exc": "60/minute",
        # Administración / Core
        "admin_write": "60/min",
        "flag_change": "30/min",
        "token_ops": "15/min",
        "core_export": "10/min",
        "maintenance_ops": "10/min",
        # Auditoría
        "audit_search": "120/min",
        "audit_ingest": "30/min",
        "audit_export": "20/min",
        # Notificaciones
        "notif_burst": "20/min",
        "notif_sustained": "200/hour",
        "notif_export": "10/hour",
        # Inventario
        "inventory_export": "10/minute",
        "inventory_moves": "60/minute",
        # Salas/Espacios
        "space_write": "30/min",
        "booking_action": "60/min",
        "occupancy_log": "120/min",
    },
}
if not DEBUG:
    REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = ["rest_framework.renderers.JSONRenderer"]

# =============================
# Caché
# =============================
if os.getenv("REDIS_URL"):
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": os.getenv("REDIS_URL"),
            "TIMEOUT": 300,
        }
    }

# =====================================================
# CORS / CSRF
# =====================================================
CORS_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",")
    if o.strip()
]
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# =====================================================
# Email
# =====================================================
if not DEBUG and os.getenv("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.getenv("EMAIL_HOST")
    EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER")
    EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD")
    EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "1") == "1"
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "no-reply@sis-escolar.local")

# =====================================================
# Config de Notificaciones (dominio)
# =====================================================
NOTIF_DEFAULT_CHANNELS = ["WEB"]
NOTIF_BACKENDS = {
    "WEB": "notificaciones.backends.web_backend.WebBackend",
    "EML": "notificaciones.backends.email_backend.EmailBackend",
    "PSH": "notificaciones.backends.push_backend.PushBackend",
    "SMS": "notificaciones.backends.sms_backend.SMSBackend",
}
NOTIF_SILENT_HOURS = {"start": 22, "end": 7}

# =====================================================
# Integración entre apps (dominio)
# =====================================================
ROOM_MODEL = "salas.Room"

INVENTORY_ROLES = {
    "staff_groups": ("inventario", "bodega", "ti"),
    "requester_groups": ("docentes", "profesores"),
    "manager_perms": ("inventario.manage",),
}

OBS_STUDENT_MODEL = "academico.Student"
OBS_COURSE_MODEL = "academico.Course"

PDA_POLICIES = {
    "PDA_MANAGER_GROUPS": ("pda", "utp", "direccion"),
    "ALLOW_GUARDIAN_READ": False,
}

ACADEMICO_STUDENT_MODEL = "academico.Student"
ACADEMICO_COURSE_MODEL = "academico.Course"

# =====================================================
# Logging
# =====================================================
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "[{levelname}] {asctime} {name}: {message}", "style": "{"},
        "simple": {"format": "[{levelname}] {message}", "style": "{"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "notificaciones": {"level": "INFO"},
        "mensajeria": {"level": "INFO"},
    },
}

# =====================================================
# Seguridad extra en producción
# =====================================================
if not DEBUG:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# =====================================================
# Celery
# =====================================================
from celery.schedules import crontab  # noqa: E402

CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = "django-db"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "America/Santiago"

CELERY_BEAT_SCHEDULE = {
    # Asistencia
    "asistencia_tareas_automaticas": {
        "task": "asistencia.tareas_automaticas",
        "schedule": crontab(hour=3, minute=0),
    },
    # Usuarios
    "usuarios.cleanup_old_audit_logs_daily": {
        "task": "usuarios.tasks.process.cleanup_old_audit_logs_task",
        "schedule": 24 * 60 * 60,
        "args": (365,),
    },
    "usuarios.deactivate_stale_invited_users_daily": {
        "task": "usuarios.tasks.process.deactivate_stale_invited_users_task",
        "schedule": 24 * 60 * 60,
        "args": (30,),
    },
    "usuarios.purge_unverified_users_daily": {
        "task": "usuarios.tasks.process.purge_unverified_users_task",
        "schedule": 24 * 60 * 60,
        "args": (90,),
    },
    # Reportes
    "reportes.schedule_due_reports_each_minute": {
        "task": "reportes.tasks.process.schedule_due_reports_task",
        "schedule": 60,
    },
    "reportes.daily_digest_08am": {
        "task": "reportes.tasks.alerts.daily_digest_task",
        "schedule": 24 * 60 * 60,
        "options": {"expires": 3600},
    },
}
