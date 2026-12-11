@echo off
cd /d C:\Users\AK\Desktop\AI-SEM-PRJ
C:\Users\AK\Desktop\AI-SEM-PRJ\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010 > logs\api.out.log 2> logs\api.err.log
