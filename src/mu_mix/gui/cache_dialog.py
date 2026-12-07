"""保存した分離結果を選んで削除するダイアログ（E-05）。"""

from __future__ import annotations

import logging
import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from mu_mix.cache import delete_cache, format_size, list_cache

log = logging.getLogger(__name__)


class CacheDialog(QDialog):
    def __init__(
        self, output_root: Path, in_use: set[str] | None = None, parent: QWidget | None = None
    ) -> None:
        """``in_use`` の曲（開いている・処理中）は選べない。"""
        super().__init__(parent)
        self.output_root = output_root
        self.in_use = in_use or set()
        self.setWindowTitle("保存データの整理")
        self.resize(640, 420)

        lay = QVBoxLayout(self)
        note = QLabel(
            "分離した音声を削除して、ディスクの空きを増やします。\n"
            "元の曲と書き出したファイルは消えません。消した曲は、次に開くとき分離し直します。"
        )
        note.setWordWrap(True)
        lay.addWidget(note)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["曲名", "分離", "サイズ", "更新日"])
        self.tree.setRootIsDecorated(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tree.header().setStretchLastSection(False)
        lay.addWidget(self.tree, stretch=1)

        self.total_label = QLabel("")
        self.total_label.setObjectName("sub")
        lay.addWidget(self.total_label)

        self.settings_box = QCheckBox("曲ごとの設定（フェーダー・速度・ループ）も削除する")
        lay.addWidget(self.settings_box)

        buttons = QHBoxLayout()
        self.all_btn = QPushButton("すべて選択")
        self.folder_btn = QPushButton("保存フォルダを開く")
        self.delete_btn = QPushButton("選んだ曲を削除")
        close_btn = QPushButton("閉じる")
        buttons.addWidget(self.all_btn)
        buttons.addWidget(self.folder_btn)
        buttons.addStretch()
        buttons.addWidget(self.delete_btn)
        buttons.addWidget(close_btn)
        lay.addLayout(buttons)

        self.all_btn.clicked.connect(self.select_all)
        self.folder_btn.clicked.connect(self.open_folder)
        self.delete_btn.clicked.connect(self.delete_selected)
        close_btn.clicked.connect(self.accept)
        self.tree.itemChanged.connect(lambda *_: self._update_total())
        self.reload()

    def reload(self) -> None:
        self.songs = {s.name: s for s in list_cache(self.output_root)}
        self.tree.blockSignals(True)
        self.tree.clear()
        for song in self.songs.values():
            busy = song.name in self.in_use
            item = QTreeWidgetItem(
                [
                    f"{song.name}（使用中）" if busy else song.name,
                    " / ".join(m.label_ja for m in song.modes),
                    format_size(song.size_bytes),
                    time.strftime("%Y-%m-%d", time.localtime(song.modified)),
                ]
            )
            item.setData(0, Qt.ItemDataRole.UserRole, song.name)
            item.setCheckState(0, Qt.CheckState.Unchecked)
            if busy:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(item)
        self.tree.blockSignals(False)
        for column in (1, 2, 3):
            self.tree.resizeColumnToContents(column)
        self._update_total()

    def _items(self) -> list[QTreeWidgetItem]:
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]

    def selected_names(self) -> list[str]:
        return [
            item.data(0, Qt.ItemDataRole.UserRole)
            for item in self._items()
            if item.checkState(0) == Qt.CheckState.Checked
            and item.data(0, Qt.ItemDataRole.UserRole) not in self.in_use
        ]

    def select_all(self) -> None:
        for item in self._items():
            if item.data(0, Qt.ItemDataRole.UserRole) not in self.in_use:
                item.setCheckState(0, Qt.CheckState.Checked)

    def _update_total(self) -> None:
        total = sum(s.size_bytes for s in self.songs.values())
        selected = self.selected_names()
        freed = sum(self.songs[n].size_bytes for n in selected)
        text = f"全体: {len(self.songs)} 曲 / {format_size(total)}"
        if selected:
            text += f"　　選択中: {len(selected)} 曲 / {format_size(freed)}"
        self.total_label.setText(text)
        self.delete_btn.setEnabled(bool(selected))
        self.all_btn.setEnabled(any(n not in self.in_use for n in self.songs))

    def delete_selected(self) -> None:
        names = self.selected_names()
        if not names:
            return
        freed = sum(self.songs[n].size_bytes for n in names)
        extra = "\n曲ごとの設定も削除します。" if self.settings_box.isChecked() else ""
        answer = QMessageBox.question(
            self,
            "mu-mix",
            f"{len(names)} 曲の分離した音声（{format_size(freed)}）を削除しますか？\n"
            f"元に戻せません。{extra}",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        failed = []
        for name in names:
            try:
                delete_cache(self.output_root, name, self.settings_box.isChecked())
            except (OSError, ValueError) as e:
                failed.append(f"{name}: {e}")
        log.info("分離した音声を削除: %d 曲", len(names) - len(failed))
        for message in failed:
            log.error("削除できません: %s", message)
        self.reload()
        if failed:
            QMessageBox.warning(self, "mu-mix", "削除できませんでした:\n" + "\n".join(failed))

    def open_folder(self) -> None:
        self.output_root.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.output_root)))
