#!/usr/bin/env bash
set -euo pipefail
export GARDEN_PUBLIC=1
python manage.py check --deploy --fail-level ERROR
python manage.py migrate --noinput
python manage.py bootstrap
python manage.py public_examples
exec gunicorn garden.wsgi:application --workers 1 --threads 6 --timeout 60 --bind "0.0.0.0:${PORT:-10000}"
