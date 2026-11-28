#!/usr/bin/env bash
set -euo pipefail

echo "==> [1/5] Checking Django & production database configuration..."
python -c "
import os, sys, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'syllabus_tracker.settings')
django.setup()
from django.conf import settings
from django.db import connection

engine = settings.DATABASES['default']['ENGINE']
if not settings.DEBUG and 'sqlite3' in engine:
    sys.stderr.write('ERROR: SQLite is not permitted in production (DEBUG=False).\n')
    sys.exit(1)

connection.ensure_connection()
print(f'Database connection OK ({connection.vendor})')
"

echo "==> [2/5] Running Django system checks..."
python manage.py check

echo "==> [3/5] Applying pending database migrations..."
python manage.py migrate --noinput

echo "==> [4/5] Collecting static files..."
python manage.py collectstatic --noinput

echo "==> [5/5] Starting Gunicorn on 0.0.0.0:${PORT:-8000}..."
exec gunicorn syllabus_tracker.wsgi:application \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --timeout 120 \
  --access-logfile - \
  --error-logfile -

