"""配布版（PyInstaller）の起動口。

コンソールの無いアプリでは ``sys.stdout`` / ``sys.stderr`` が None になり、
モデルのダウンロード表示などが書き込もうとして落ちる。先にログファイルへ向ける。
"""

from __future__ import annotations

import logging
import multiprocessing
import os
import sys
from pathlib import Path

MAX_LOG_BYTES = 1_000_000


def log_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "mu-mix"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Logs" / "mu-mix"
    else:
        base = Path.home() / ".local" / "state" / "mu-mix"
    return base / "mu-mix.log"


def redirect_output() -> None:
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        # 大きくなりすぎたら作り直す
        mode = "w" if path.exists() and path.stat().st_size > MAX_LOG_BYTES else "a"
        stream = open(path, mode, encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        stream = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = sys.stdout or stream
    sys.stderr = sys.stderr or stream


def main() -> int:
    multiprocessing.freeze_support()
    redirect_output()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )

    from mu_mix.gui.app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
