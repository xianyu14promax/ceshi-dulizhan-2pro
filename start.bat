@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  call :rebuild_venv
  if errorlevel 1 (
    pause
    exit /b 1
  )
) else (
  ".venv\Scripts\python.exe" -c "import flask, psycopg" >nul 2>&1
  if errorlevel 1 (
    call :rebuild_venv
    if errorlevel 1 (
      pause
      exit /b 1
    )
  )
)

echo.
echo 正在启动 PurrFeeder 动态网站...
echo 浏览器打开：http://127.0.0.1:5000
echo 演示账号：admin / 123456（登录页可一键填入）
echo 按 Ctrl+C 可停止服务。
echo.
if not "%PF_NO_BROWSER%"=="1" start "" powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:5000'"
".venv\Scripts\python.exe" app.py
pause
exit /b 0

:rebuild_venv
if exist ".venv" (
  move ".venv" ".venv_bak_%RANDOM%%RANDOM%" >nul
  if errorlevel 1 (
    echo.
    echo 旧虚拟环境被占用，无法安全改名。请关闭所有正在使用 .venv 的窗口后重试。
    pause
    exit /b 1
  )
)
set "PY_CMD="
if not defined PY_CMD (
  py -3.13 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
  if not errorlevel 1 set "PY_CMD=py -3.13"
)
if not defined PY_CMD (
  py -3.11 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
  if not errorlevel 1 set "PY_CMD=py -3.11"
)
if not defined PY_CMD (
  python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
  if not errorlevel 1 set "PY_CMD=python"
)
if not defined PY_CMD (
  echo 未找到可用的 Python 3.11 / 3.13，请先安装 Python 3.11 或 3.13 后重试。
  pause
  exit /b 1
)
echo 正在重建虚拟环境（使用 %PY_CMD%）...
%PY_CMD% -m venv .venv
if errorlevel 1 (
  echo 创建虚拟环境失败，请检查 Python 安装后重试。
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo 安装依赖失败，请检查网络或 requirements.txt 后重试。
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import flask, psycopg" >nul 2>&1
if errorlevel 1 (
  echo 依赖安装完成但导入检查失败，请重试。
  pause
  exit /b 1
)
exit /b 0