"""アプリのログ（L-01〜L-04）。保存先・設定・出力の差し替え・読み出し。"""

from __future__ import annotations

import logging
import os
import platform
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

from mu_mix import __version__

MAX_LOG_BYTES = 1_000_000
FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

log = logging.getLogger(__name__)
_handlers: list[logging.Handler] = []


def log_path() -> Path:
    override = os.environ.get("MU_MIX_LOG")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "mu-mix"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Logs" / "mu-mix"
    else:
        base = Path.home() / ".local" / "state" / "mu-mix"
    return base / "mu-mix.log"


def hide_home(text: str) -> str:
    """L-04: ホームフォルダを ``~`` にして、ユーザー名を残さない。"""
    home = str(Path.home())
    if len(home) <= 1:
        return text
    # Windows は区切り文字が \ / \\（repr）のどれでも現れる
    for variant in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        text = text.replace(variant, "~")
    return text


class _Formatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return hide_home(super().format(record))


class _LogStream:
    """コンソールの無いアプリで ``print`` や進捗表示の出力先にする。"""

    encoding = "utf-8"
    errors = "replace"

    def __init__(self, level: int) -> None:
        self._level = level
        self._buffer = ""
        self._logger = logging.getLogger("mu_mix.output")

    def write(self, text: str) -> int:
        *lines, self._buffer = (self._buffer + text).split("\n")
        for line in lines:
            # \r で上書きされる進捗表示は、最後の状態だけ残す
            line = line.rstrip("\r").rsplit("\r", 1)[-1]
            if line.strip():
                self._logger.log(self._level, line)
        self._buffer = self._buffer.rsplit("\r", 1)[-1]
        return len(text)

    def flush(self) -> None:
        pass

    def isatty(self) -> bool:
        return False


def _log_uncaught(exc_type, exc, tb) -> None:
    log.error("捕まえていないエラー", exc_info=(exc_type, exc, tb))


def setup() -> Path | None:
    """ログファイルへの記録を始める。何度呼んでもよい。書けないときは None。"""
    path = log_path()
    if _handlers:
        return path
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            path, maxBytes=MAX_LOG_BYTES, backupCount=1, encoding="utf-8", errors="replace"
        )
    except OSError:
        return None
    file_handler.setFormatter(_Formatter(FORMAT))
    _handlers.append(file_handler)
    # コンソールがあるときは、警告以上を今までどおり画面にも出す
    if sys.stderr is not None and not isinstance(sys.stderr, _LogStream):
        console = logging.StreamHandler()
        console.setLevel(logging.WARNING)
        _handlers.append(console)

    root = logging.getLogger()
    for handler in _handlers:
        root.addHandler(handler)
    logging.getLogger("mu_mix").setLevel(logging.INFO)

    previous_hook = sys.excepthook

    def excepthook(exc_type, exc, tb):
        _log_uncaught(exc_type, exc, tb)
        if previous_hook is not sys.__excepthook__:
            previous_hook(exc_type, exc, tb)

    sys.excepthook = excepthook
    threading.excepthook = lambda a: _log_uncaught(a.exc_type, a.exc_value, a.exc_traceback)

    log.info(
        "起動: mu-mix %s / Python %s / %s %s (%s)",
        __version__,
        platform.python_version(),
        platform.system(),
        platform.release(),
        platform.machine(),
    )
    return path


def redirect_output() -> None:
    """配布版向け: ``sys.stdout`` / ``sys.stderr`` が None ならログに流す。

    None のままだと、モデルのダウンロードの進捗表示などが書き込もうとして落ちる。
    """
    missing_out, missing_err = sys.stdout is None, sys.stderr is None
    if missing_out:
        sys.stdout = _LogStream(logging.INFO)
    if missing_err:
        sys.stderr = _LogStream(logging.WARNING)
    if setup() is None and (missing_out or missing_err):
        # ログファイルが書けないときは、出力を捨てる
        logging.getLogger().addHandler(logging.NullHandler())


def read_log() -> str:
    try:
        return log_path().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
