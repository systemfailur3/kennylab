@echo off
echo Starting KENNYLAB Webapp...
cd webapp
python -m uvicorn server:app --reload --host 0.0.0.0 --port 8000
pause

