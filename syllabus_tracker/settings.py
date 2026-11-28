"""
Django settings for syllabus_tracker project.
"""

from pathlib import Path
import os
import sys
from urllib.parse import unquote, urlparse
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

IS_RAILWAY = bool(
    os.getenv('RAILWAY_ENVIRONMENT')
    or os.getenv('RAILWAY_PROJECT_ID')
    or os.getenv('RAILWAY_PUBLIC_DOMAIN')
)

# SECURITY WARNING: don't run with debug turned on in production!
# On Railway, default DEBUG to False unless explicitly enabled.
DEBUG = os.getenv('DEBUG', 'False' if IS_RAILWAY else 'True').lower() in ('true', '1', 'yes')

_IS_COLLECTSTATIC = len(sys.argv) > 1 and sys.argv[1] == 'collectstatic'

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv('SECRET_KEY', '').strip()
if not SECRET_KEY:
    if DEBUG or _IS_COLLECTSTATIC:
        SECRET_KEY = 'django-dev-only-insecure-key-change-in-production'
    else:
        raise ImproperlyConfigured('SECRET_KEY environment variable must be set in production.')

ALLOWED_HOSTS = [
    h.strip() for h in os.getenv(
        'ALLOWED_HOSTS',
        '127.0.0.1,localhost,10.0.2.2,.up.railway.app,.onrender.com'
    ).split(',') if h.strip()
]
_railway_domain = os.getenv('RAILWAY_PUBLIC_DOMAIN', '').strip()
if _railway_domain and _railway_domain not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_railway_domain)
if DEBUG and '*' not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append('*')

CSRF_TRUSTED_ORIGINS = [
    origin.strip() for origin in os.getenv(
        'CSRF_TRUSTED_ORIGINS',
        'https://web-production-afb628a3.up.railway.app,https://*.up.railway.app,https://syllabus-tracker-l115.onrender.com,http://127.0.0.1,http://localhost'
    ).split(',') if origin.strip()
]
if _railway_domain:
    _railway_origin = f'https://{_railway_domain}'
    if _railway_origin not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(_railway_origin)

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django_extensions',
    'accounts.apps.AccountsConfig',
    'courses.apps.CoursesConfig',
    'progress.apps.ProgressConfig',
    'report.apps.ReportConfig',
    'api.apps.ApiConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'syllabus_tracker.middleware.NoCacheAuthenticatedMiddleware',
]

ROOT_URLCONF = 'syllabus_tracker.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'syllabus_tracker.wsgi.application'

# Database
# Uses PostgreSQL when DATABASE_URL (or PG* vars) is configured.
# Never silently falls back to SQLite in production (not DEBUG or IS_RAILWAY).
DATABASE_URL = (
    os.getenv('DATABASE_URL', '').strip()
    or os.getenv('DATABASE_PRIVATE_URL', '').strip()
    or os.getenv('POSTGRES_URL', '').strip()
)
_PGHOST = os.getenv('PGHOST', '').strip()
_PGDATABASE = os.getenv('PGDATABASE', '').strip()
_PGUSER = os.getenv('PGUSER', '').strip()
_PGPASSWORD = os.getenv('PGPASSWORD', '').strip()
_PGPORT = os.getenv('PGPORT', '5432').strip() or '5432'

if DATABASE_URL:
    _parsed = urlparse(DATABASE_URL)
    if _parsed.scheme not in ('postgres', 'postgresql', 'pgsql'):
        raise ImproperlyConfigured(
            f"Unsupported DATABASE_URL scheme '{_parsed.scheme}'. Expected postgresql:// or postgres://."
        )
    _pg_host = _parsed.hostname or 'localhost'
    _pg_sslmode = os.getenv('PGSSLMODE', '').strip() or (
        'disable' if _pg_host.endswith('.railway.internal') else 'prefer'
    )
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': unquote(_parsed.path.lstrip('/')),
            'USER': unquote(_parsed.username or ''),
            'PASSWORD': unquote(_parsed.password or ''),
            'HOST': _pg_host,
            'PORT': str(_parsed.port or 5432),
            'CONN_MAX_AGE': 600,
            'CONN_HEALTH_CHECKS': True,
            'OPTIONS': {
                'connect_timeout': 10,
                'sslmode': _pg_sslmode,
            },
        }
    }
elif _PGHOST and _PGDATABASE and _PGUSER:
    _pg_sslmode = os.getenv('PGSSLMODE', '').strip() or (
        'disable' if _PGHOST.endswith('.railway.internal') else 'prefer'
    )
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': _PGDATABASE,
            'USER': _PGUSER,
            'PASSWORD': _PGPASSWORD,
            'HOST': _PGHOST,
            'PORT': _PGPORT,
            'CONN_MAX_AGE': 600,
            'CONN_HEALTH_CHECKS': True,
            'OPTIONS': {
                'connect_timeout': 10,
                'sslmode': _pg_sslmode,
            },
        }
    }
elif (not DEBUG or IS_RAILWAY) and not _IS_COLLECTSTATIC:
    raise ImproperlyConfigured(
        'PostgreSQL configuration is missing in production. '
        'Set DATABASE_URL (e.g. ${{Postgres.DATABASE_URL}}) on the Railway web service; '
        'SQLite fallback is disabled in production.'
    )
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'
USE_I18N = True
USE_TZ = True

# Custom User Model
AUTH_USER_MODEL = 'accounts.CustomUser'

# Media Files (set MEDIA_ROOT=/app/media when mounting a Railway persistent Volume)
MEDIA_URL = '/media/'
MEDIA_ROOT = os.getenv('MEDIA_ROOT', os.path.join(BASE_DIR, 'media'))

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')
STATICFILES_DIRS = [
    BASE_DIR / "static"
]
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# Authentication URLs
LOGIN_REDIRECT_URL = 'home'
LOGOUT_REDIRECT_URL = 'login'
LOGIN_URL = 'login'

# Upload limits (10 MB max)
DATA_UPLOAD_MAX_MEMORY_SIZE = 10485760
FILE_UPLOAD_MAX_MEMORY_SIZE = 10485760

# Production Security & HTTPS Settings
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = os.getenv('SECURE_SSL_REDIRECT', 'True').lower() in ('true', '1', 'yes')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'simple': {
            'format': '[{levelname}] {asctime} {name}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': os.getenv('LOG_LEVEL', 'INFO'),
    },
}
