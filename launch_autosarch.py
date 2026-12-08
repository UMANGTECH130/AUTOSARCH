import ctypes
import json
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen


APP_DIR = Path(__file__).resolve().parent
APP_URL = "http://127.0.0.1:8000"
STATUS_URL = APP_URL + "/api/status"
LOG_PATH = APP_DIR / "autosarch.log"


def server_is_running() -> bool:
    try:
        with urlopen(STATUS_URL, timeout=1) as response:
            status = json.loads(response.read())
        return isinstance(status, dict) and isinstance(status.get("indexed"), int)
    except (URLError, TimeoutError, OSError, json.JSONDecodeError):
        return False


def start_server() -> bool:
    if server_is_running():
        return True

    try:
        log_file = LOG_PATH.open("a", encoding="utf-8")
        try:
            subprocess.Popen(
                [sys.executable, str(APP_DIR / "app.py")],
                cwd=str(APP_DIR),
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        finally:
            log_file.close()
    except OSError as exc:
        show_error("AUTOSARCH start nahi ho saka:\n{}".format(exc))
        return False

    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if server_is_running():
            return True
        time.sleep(0.25)
    show_error(
        "AUTOSARCH server start nahi hua. Python install/check karein. "
        "Details ke liye autosarch.log dekhein."
    )
    return False


def show_error(message: str):
    ctypes.windll.user32.MessageBoxW(None, message, "AUTOSARCH", 0x10)


if __name__ == "__main__" and start_server():
    if "--background" not in sys.argv[1:]:
        webbrowser.open(APP_URL)
