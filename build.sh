#!/usr/bin/env bash
set -o errexit
python -m pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
python manage.py seed_courses
python manage.py seed_sample_quiz
python manage.py complete_forsaty_content
python manage.py enrich_forsaty_lessons
python manage.py check
