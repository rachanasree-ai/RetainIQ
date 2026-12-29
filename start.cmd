@echo off
rem Starts RetainIQ: updates the database tables, then opens the API and the web app.
cd /d "%~dp0backend"
.venv\Scripts\python.exe -m app.cli migrate
if errorlevel 1 (
  echo RetainIQ did not start. Read the message above.
  pause
  exit /b 1
)
start "RetainIQ API" cmd /k .venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --reload
cd /d "%~dp0frontend"
if not exist node_modules call npm install
npm run dev -- --open
