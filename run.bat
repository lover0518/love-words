@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo   正在启动「单词小情书」...
echo   启动后浏览器打开 http://localhost:8000
echo   同局域网手机打开 http://本机IP:8000
echo.
python server.py 8000
pause
