@echo off
rem INTERIA AI ni ishga tushirish (Windows). Python 3.11+ kerak.
cd /d "%~dp0"
if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
cd backend
echo Brauzerda oching: http://localhost:8000
python -m uvicorn app.main:app --port 8000
pause
