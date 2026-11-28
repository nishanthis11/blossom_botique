#!/usr/bin/env bash
# One-command local setup: ./setup.sh   (then: python manage.py runserver)
set -e
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python manage.py makemigrations shop
python manage.py migrate
python manage.py seed_demo --demo-orders
echo
echo "Done. Start the shop with:  . .venv/bin/activate && python manage.py runserver"
echo "Shop: http://127.0.0.1:8000/    Owner panel: http://127.0.0.1:8000/owner/"
