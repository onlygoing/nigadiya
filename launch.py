"""Run the Windows release from this folder with local Ollama."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener
import webbrowser

ROOT = Path(__file__).resolve().parent
API = "http://127.0.0.1:8000"
SITE = "http://127.0.0.1:8080/"
OLLAMA = "http://127.0.0.1:11434"
MODEL = "gemma4:e4b"
client = build_opener(ProxyHandler({}))


def read(url):
    with client.open(url, timeout=2) as response:
        return response.read()


def ensure_service(url, expected, args, cwd, env, started):
    try:
        actual = read(url)
    except URLError:
        actual = None
    if actual is not None:
        if not expected(actual):
            raise RuntimeError(f"Адрес занят другим приложением: {url}")
        return
    process = subprocess.Popen(args, cwd=cwd, env=env)
    started.append(process)
    for _ in range(40):
        if process.poll() is not None:
            break
        try:
            if expected(read(url)):
                return
        except URLError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Сервис не запустился: {url}. См. сообщения выше.")


def main():
    dist = ROOT / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        raise RuntimeError("Сначала запусти SETUP.cmd.")
    try:
        models = json.loads(read(OLLAMA + "/api/tags"))
    except URLError:
        raise RuntimeError("Открой Ollama через меню Пуск и повтори запуск.") from None
    if MODEL not in {model["name"] for model in models["models"]}:
        raise RuntimeError(f"Выполни: ollama pull {MODEL}")
    env = os.environ.copy()
    env.update(NO_PROXY="localhost,127.0.0.1,::1", PRECHECK_LOCAL_BASE_URL=OLLAMA + "/v1",
               PRECHECK_MODEL_MODE="local", PRECHECK_LOCAL_MODEL=MODEL,
               PRECHECK_DB_PATH=str(ROOT / "runtime" / "precheck.sqlite3"))
    started = []
    try:
        ensure_service(API + "/openapi.json",
                       lambda b: "/api/checks" in json.loads(b).get("paths", {}),
                       [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
                       ROOT / "backend", env, started)
        index = (dist / "index.html").read_bytes()
        ensure_service(SITE, lambda b: b == index,
                       [shutil.which("node") or "node", "--dns-result-order=ipv4first", "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1", "--port", "8080", "--strictPort"], ROOT / "frontend", env, started)
        print(f"Сайт готов: {SITE}  Сними галочку «Использовать демоответ».", flush=True)
        webbrowser.open(SITE)
        if started:
            print("Оставь окно открытым. Для остановки нажми Ctrl+C.", flush=True)
            while all(process.poll() is None for process in started):
                time.sleep(1)
            raise RuntimeError("Один из сервисов завершился. Проверь сообщения в окне.")
    finally:
        for process in reversed(started):
            if process.poll() is None:
                process.terminate()
                process.wait()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))
