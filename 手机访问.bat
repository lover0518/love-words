@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 单词小情书 · 手机公网访问

echo.
echo   ============================================
echo      单词小情书 · 一键生成公网访问链接
echo   ============================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo   [错误] 未检测到 Python，请先安装 Python 3 并勾选 "Add Python to PATH"
  echo   下载地址：https://www.python.org/downloads/
  echo.
  pause
  exit /b
)

where cloudflared >nul 2>nul
if errorlevel 1 (
  echo   [提示] 本机尚未安装 cloudflared，无法一键生成公网链接。
  echo.
  echo   请按以下步骤操作：
  echo     1. 下载 Windows 版 cloudflared：
  echo        https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
  echo        下载 cloudflared-windows-amd64.exe，重命名为 cloudflared.exe
  echo        放到本文件夹，或放到任意已加入 PATH 的目录
  echo     2. 重新双击本脚本即可自动生成公网链接
  echo.
  echo   手动命令（安装好 cloudflared 后，在两个命令行窗口分别执行）：
  echo     窗口 1：python server.py 8000
  echo     窗口 2：cloudflared tunnel --url http://localhost:8000
  echo.
  echo   仅同一 Wi-Fi 下手机访问，无需 cloudflared：
  echo     先双击「run.bat」，再用手机打开窗口里打印的 http://电脑IP:8000
  echo.
  pause
  exit /b
)

echo   [1/2] 正在启动服务（端口 8000，会另开一个窗口）...
start "单词小情书 服务" cmd /k "chcp 65001 >nul && python server.py 8000"
timeout /t 2 /nobreak >nul

echo   [2/2] 正在申请公网链接，请稍候...
echo.
echo   --------------------------------------------
echo   等下方出现 https://xxxx.trycloudflare.com 后，
echo   复制整条链接发给 TA，两人打开同一个链接即可一起用
echo   --------------------------------------------
echo.
cloudflared tunnel --url http://localhost:8000

echo.
echo   隧道已停止，按任意键关闭窗口。
pause
