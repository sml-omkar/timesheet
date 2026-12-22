@echo off
setlocal
cd /d C:\Timesheet
set DJANGO_DEBUG=0
set DJANGO_ALLOWED_HOSTS=timesheet.example.com,localhost,127.0.0.1
set PGLITE_STATE_DIR=C:\TimesheetData
if not defined DJANGO_SECRET_KEY exit /b 1
call .venv\Scripts\waitress-serve.exe --listen=127.0.0.1:8000 --threads=1 --url-scheme=https timesheet_site.wsgi:application
exit /b %errorlevel%
