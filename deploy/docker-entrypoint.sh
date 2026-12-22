#!/bin/sh
set -eu

: "${DJANGO_SECRET_KEY:?DJANGO_SECRET_KEY must be set}"

python manage.py migrate --noinput
exec "$@"
