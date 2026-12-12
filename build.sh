#!/usr/bin/env bash
set -o errexit
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
if [ -n "$SEED_ADMIN_PASSWORD" ]; then
  python manage.py seed --admin-password "$SEED_ADMIN_PASSWORD" --driver-password "$SEED_DRIVER_PASSWORD"
fi