"""ログをアプリ内で見るダイアログ（L-02）。"""

from __future__ import annotations

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from mu_mix import applog
from mu_mix.gui import theme

REFRESH_MS = 1000


class LogDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("ログ")
        self.resize(820, 480)

        lay = QVBoxLayout(self)
        note = QLabel(
            "不具合を知らせるときは［コピー］して貼り付けてください。\n"
            "曲名が含まれるので、公開の場に貼る前に確認してください。"
        )
        note.setWordWrap(True)
        lay.addWidget(note)

        self.view = QPlainTextEdit()
        self.view.setReadOnly(True)
        self.view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.view.setFont(theme.mono_font(11))
        self.view.setPlaceholderText("まだログはありません")
        lay.addWidget(self.view, stretch=1)

        buttons = QHBoxLayout()
        self.copy_btn = QPushButton("コピー")
        self.folder_btn = QPushButton("フォルダを開く")
        close_btn = QPushButton("閉じる")
        buttons.addWidget(self.copy_btn)
        buttons.addWidget(self.folder_btn)
        buttons.addStretch()
        buttons.addWidget(close_btn)
        lay.addLayout(buttons)

        self.copy_btn.clicked.connect(self.copy)
        self.folder_btn.clicked.connect(self.open_folder)
        close_btn.clicked.connect(self.accept)

        self._text = ""
        self.copy_btn.setEnabled(False)
        self.reload()
        self.timer = QTimer(self)  # 分離中などの追記を反映する
        self.timer.timeout.connect(self.reload)
        self.timer.start(REFRESH_MS)
        self.finished.connect(self.timer.stop)  # 閉じたら読み直しをやめる

    def reload(self) -> None:
        text = applog.read_log()
        if text == self._text:
            return
        bar = self.view.verticalScrollBar()
        follow = not self._text or bar.value() >= bar.maximum()
        position = bar.value()
        self._text = text
        self.view.setPlainText(text)
        if follow:
            self.view.moveCursor(QTextCursor.MoveOperation.End)
            self.view.moveCursor(QTextCursor.MoveOperation.StartOfLine)
            bar.setValue(bar.maximum())
        else:
            bar.setValue(position)
        self.copy_btn.setEnabled(bool(text))

    def copy(self) -> None:
        QGuiApplication.clipboard().setText(self._text)

    def open_folder(self) -> None:
        folder = applog.log_path().parent
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
