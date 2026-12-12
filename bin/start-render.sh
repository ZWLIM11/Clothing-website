#!/bin/sh
set -eu

python manage.py migrate --noinput
python manage.py seed
python manage.py bootstrap_admin

# One process owns the in-memory change stream. Render terminates HTTPS.
exec uvicorn studio.render:application --host 0.0.0.0 --port "${PORT:-10000}" \
  --workers 1 --no-proxy-headers --no-access-log --lifespan off --timeout-graceful-shutdown 10
