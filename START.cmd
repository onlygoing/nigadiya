@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env"
docker compose --profile ollama up --build
if errorlevel 1 (
  echo.
  echo Запуск завершился с ошибкой.
  pause
)
