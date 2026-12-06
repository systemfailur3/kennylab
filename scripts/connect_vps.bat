@echo off
REM Windows batch script to connect to VPS and deploy
echo Connecting to VPS...
echo.
echo IP: %VPS_HOST%
echo User: root
echo.
echo After connecting, run these commands:
echo   1. mkdir -p /opt/kennylab
echo   2. Upload your project files to /opt/kennylab
echo   3. cd /opt/kennylab
echo   4. chmod +x quick_deploy.sh
echo   5. ./quick_deploy.sh
echo.
pause
ssh root@%VPS_HOST%

