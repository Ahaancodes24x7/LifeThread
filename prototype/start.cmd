@echo off
rem LifeThread prototype: starts the API (dev mode) and the app in two windows, then opens it
rem DEV MODE shows one-time codes on screen. Never use dev mode with real users.
cd /d "%~dp0"
start "LifeThread API" cmd /k "cd backend && set LIFETHREAD_DEV=1&& set PYTHONIOENCODING=utf-8&& set HF_HUB_DISABLE_SYMLINKS_WARNING=1&& (pip show faster-whisper >nul 2>&1 || pip install -r requirements.txt) && python -m uvicorn app.main:app --port 8000"
start "LifeThread app" cmd /k "cd frontend && (if not exist node_modules npm install) && npm run dev"
timeout /t 7 /nobreak >nul
start "" "http://localhost:5173/"
