@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ========================================
echo   Forsaty - Complete Content Setup
echo ========================================
echo.
python -m pip install -r requirements.txt
if errorlevel 1 goto error
if exist db.sqlite3 if not exist db.sqlite3.before_content_completion.bak copy db.sqlite3 db.sqlite3.before_content_completion.bak >nul
python manage.py migrate
if errorlevel 1 goto error
python manage.py seed_courses
if errorlevel 1 goto error
python manage.py seed_sample_quiz
if errorlevel 1 goto error
python manage.py complete_forsaty_content
if errorlevel 1 goto error
python manage.py enrich_forsaty_lessons
if errorlevel 1 goto error
python manage.py check
if errorlevel 1 goto error
echo.
echo Setup completed. Start the platform with: python manage.py runserver
echo Open: http://127.0.0.1:8000/
pause
exit /b 0
:error
echo.
echo An error occurred. Copy the full message and send it for review.
pause
exit /b 1
