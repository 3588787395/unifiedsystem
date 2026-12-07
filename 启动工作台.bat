@echo off
chcp 936 >nul
title 统一体量化交易系统工作台
set PYTHONUTF8=1
cd /d "%~dp0"

rem ---- 幂等探测：8765 已监听则直接开浏览器退出，不重复起服 ----
powershell -NoProfile -Command "$c=New-Object Net.Sockets.TcpClient; try{$c.Connect('127.0.0.1',8765); exit 0}catch{exit 1}finally{$c.Close()}"
if %errorlevel%==0 (
  echo [工作台] 检测到 http://127.0.0.1:8765/ 已在运行，直接打开浏览器…
  start "" http://127.0.0.1:8765/
  timeout /t 2 >nul
  exit /b 0
)

rem ---- python 存在性检查（勿闪退）----
where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 python。请安装 Python 3.11+ 并将其加入 PATH 后重试本脚本。
  pause
  exit /b 1
)

echo [工作台] 正在启动引擎与工作台服务（约 10 秒，请稍候）…
start "" /b python run.py

rem ---- 就绪探测：端口通即开浏览器；最多约 60 秒，0.5 秒步进 ----
set /a tries=0
:wait_ready
powershell -NoProfile -Command "$c=New-Object Net.Sockets.TcpClient; try{$c.Connect('127.0.0.1',8765); exit 0}catch{exit 1}finally{$c.Close()}"
if %errorlevel%==0 goto ready
set /a tries+=1
if %tries% geq 120 goto timeout_fail
ping -n 1 -w 500 127.0.0.1 >nul
goto wait_ready

:ready
echo [工作台] 服务就绪：http://127.0.0.1:8765/ ，正在打开浏览器…
start "" http://127.0.0.1:8765/
echo.
echo 浏览器打开后即可使用工作台。关闭本窗口（或按 Ctrl+C）即停止系统。
pause
exit /b 0

:timeout_fail
echo [错误] 等待服务就绪超时（约 60 秒）。请检查上方启动日志排查后重试。
pause
exit /b 1
