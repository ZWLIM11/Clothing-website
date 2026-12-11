#!/bin/sh
set -eu

python manage.py migrate --noinput
python manage.py seed
python manage.py bootstrap_admin

exec waitress-serve --listen="0.0.0.0:${PORT:-10000}" --threads=2 \
  --url-scheme=https --trusted-proxy='*' --trusted-proxy-count=1 \
  --trusted-proxy-headers=x-forwarded-for studio.wsgi:application
