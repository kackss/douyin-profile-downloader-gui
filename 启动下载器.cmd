@echo off
cd /d "%~dp0"
if not exist "%~dp0douyin-downloader\.venv\Scripts\pythonw.exe" (
  echo 请先运行 安装依赖.cmd
  pause
  exit /b 1
)
"%~dp0douyin-downloader\.venv\Scripts\pythonw.exe" "%~dp0app.py"
