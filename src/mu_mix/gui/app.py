"""GUI の起動処理 ``mu-mix [曲のファイル]``。"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from mu_mix import __version__, applog
from mu_mix.gui.main_window import MainWindow
from mu_mix.gui.theme import apply_theme


def _set_windows_app_id() -> None:
    """Windows のタスクバーで Python ではなく mu-mix のアイコンを出す。"""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("YukiShima1010.mu-mix")


def _install_japanese(app: QApplication) -> None:
    """確認ダイアログの Yes / No などの、Qt 標準の文言を日本語にする（U-06）。"""
    translator = QTranslator(app)
    folder = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
    if translator.load("qtbase_ja", folder):
        app.installTranslator(translator)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    applog.setup()
    _set_windows_app_id()
    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("mu-mix")
    app.setApplicationVersion(__version__)
    apply_theme(app)
    _install_japanese(app)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "icon.png")))
    window = MainWindow()
    window.show()
    window.detect_gpu()
    files = [a for a in argv[1:] if not a.startswith("-")]
    if files:
        window.open_file(Path(files[0]).expanduser())
    else:
        window.show_start()
    code = app.exec()
    if window.has_running_workers():
        # 中止しきれない処理（モデルのダウンロードなど）がある。動いている QThread を
        # 破棄すると落ちるので、後片付けをせずに終わる
        logging.getLogger(__name__).warning("処理の中止を待たずに終了します")
        logging.shutdown()
        os._exit(code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
