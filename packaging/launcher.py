"""配布版（PyInstaller）の起動口。

コンソールの無いアプリでは ``sys.stdout`` / ``sys.stderr`` が None になり、
モデルのダウンロード表示などが書き込もうとして落ちる。先にログへ向ける（``mu_mix.applog``）。
"""

from __future__ import annotations

import multiprocessing

from mu_mix import applog


def main() -> int:
    multiprocessing.freeze_support()
    applog.redirect_output()

    from mu_mix.gui.app import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
