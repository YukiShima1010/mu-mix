"""画面右側のプレイリスト（PL-01〜PL-05）。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from mu_mix.gui import theme

PATH_ROLE = Qt.ItemDataRole.UserRole
STATUS_ROLE = Qt.ItemDataRole.UserRole + 1
CURRENT_ROLE = Qt.ItemDataRole.UserRole + 2

REPEAT_MODES = ["off", "all", "one"]
REPEAT_LABELS = {"off": "リピート: なし", "all": "リピート: 全曲", "one": "リピート: 1 曲"}


class _ItemDelegate(QStyledItemDelegate):
    """曲名（左）と状態（右）を 1 行に描く。"""

    def sizeHint(self, option, index) -> QSize:  # noqa: N802, ARG002
        return QSize(100, 30)

    def paint(self, painter: QPainter, option, index) -> None:
        painter.save()
        r = option.rect
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if selected:
            painter.fillRect(r, theme.qcolor(theme.BORDER))
        current = bool(index.data(CURRENT_ROLE))
        status = index.data(STATUS_ROLE) or ""
        name = index.data(Qt.ItemDataRole.DisplayRole) or ""

        font = painter.font()
        font.setBold(current)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        status_w = metrics.horizontalAdvance(status) + 8 if status else 0
        left = r.left() + 6
        painter.setPen(theme.qcolor(theme.ACCENT))
        if current:
            painter.drawText(
                QRect(left, r.top(), 16, r.height()), Qt.AlignmentFlag.AlignVCenter, "♪"
            )
        left += 18
        name_rect = QRect(left, r.top(), r.right() - left - status_w - 4, r.height())
        missing = status == "見つかりません"
        painter.setPen(
            theme.qcolor(theme.ACCENT if current else theme.SUBTEXT if missing else theme.TEXT)
        )
        elided = metrics.elidedText(name, Qt.TextElideMode.ElideRight, name_rect.width())
        painter.drawText(name_rect, Qt.AlignmentFlag.AlignVCenter, elided)
        if status:
            busy = status.startswith("分離中")
            painter.setPen(theme.qcolor(theme.ACCENT if busy else theme.SUBTEXT))
            font.setBold(False)
            font.setPointSizeF(max(font.pointSizeF() - 1, 7))
            painter.setFont(font)
            painter.drawText(
                QRect(r.right() - status_w - 4, r.top(), status_w, r.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                status,
            )
        painter.restore()


class PlaylistPanel(QFrame):
    openRequested = Signal(object)  # Path
    addRequested = Signal()
    batchToggled = Signal()
    prevRequested = Signal()
    nextRequested = Signal()
    repeatChanged = Signal(str)
    changed = Signal()  # 曲の追加・削除・並べ替え（保存用）

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("panel")
        self.setMinimumWidth(220)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        head = QHBoxLayout()
        title = QLabel("プレイリスト")
        title.setStyleSheet("font-weight: 700;")
        self.count_label = QLabel("")
        self.count_label.setObjectName("sub")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(self.count_label)
        lay.addLayout(head)

        self.list = QListWidget()
        self.list.setItemDelegate(_ItemDelegate(self.list))
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setUniformItemSizes(True)
        self.list.setStyleSheet(
            f"QListWidget {{ background: {theme.BG}; border: 1px solid {theme.BORDER};"
            " border-radius: 6px; }"
        )
        self.empty = QLabel("曲をここにドラッグ＆ドロップするか、\n［追加］を押してください")
        self.empty.setObjectName("sub")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.list, stretch=1)
        lay.addWidget(self.empty)

        nav = QHBoxLayout()
        self.prev_btn = self._button("|◀", "前の曲")
        self.next_btn = self._button("▶|", "次の曲")
        self.repeat_btn = self._button(
            REPEAT_LABELS["off"], "リピートの切り替え（なし → 全曲 → 1 曲）"
        )
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.next_btn)
        nav.addWidget(self.repeat_btn, stretch=1)
        lay.addLayout(nav)

        actions = QHBoxLayout()
        self.add_btn = self._button("追加", "曲をリストに追加（複数選べます）")
        self.remove_btn = self._button("削除", "選んだ曲をリストから外す（ファイルは消えません）")
        self.batch_btn = self._button("まとめて分離", "まだ分離していない曲を、裏で 1 曲ずつ分離")
        actions.addWidget(self.add_btn)
        actions.addWidget(self.remove_btn)
        actions.addWidget(self.batch_btn, stretch=1)
        lay.addLayout(actions)

        self._repeat = "off"
        self.list.itemActivated.connect(lambda item: self.openRequested.emit(self._path(item)))
        self.list.model().rowsMoved.connect(lambda *_: self.changed.emit())
        self.list.itemSelectionChanged.connect(self._update_buttons)
        self.add_btn.clicked.connect(self.addRequested)
        self.remove_btn.clicked.connect(self.remove_selected)
        self.batch_btn.clicked.connect(self.batchToggled)
        self.prev_btn.clicked.connect(self.prevRequested)
        self.next_btn.clicked.connect(self.nextRequested)
        self.repeat_btn.clicked.connect(self._cycle_repeat)
        delete = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list)
        delete.setContext(Qt.ShortcutContext.WidgetShortcut)
        delete.activated.connect(self.remove_selected)
        self._update_buttons()

    def _button(self, text: str, tip: str) -> QPushButton:
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return b

    # ---- 中身 ----
    @staticmethod
    def _path(item: QListWidgetItem) -> Path:
        return Path(item.data(PATH_ROLE))

    def _items(self) -> list[QListWidgetItem]:
        return [self.list.item(i) for i in range(self.list.count())]

    def paths(self) -> list[Path]:
        return [self._path(item) for item in self._items()]

    def set_paths(self, paths: list[Path]) -> None:
        self.list.clear()
        self.add_paths(paths, emit=False)

    def add_paths(self, paths: list[Path], emit: bool = True) -> list[Path]:
        """重複を除いて末尾に足す。足した曲を返す。"""
        have = set(self.paths())
        added = []
        for path in paths:
            if path in have:
                continue
            have.add(path)
            item = QListWidgetItem(path.stem)
            item.setData(PATH_ROLE, str(path))
            item.setToolTip(str(path))
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsDropEnabled)
            self.list.addItem(item)
            added.append(path)
        if added and emit:
            self.changed.emit()
        self._update_buttons()
        return added

    def remove_selected(self) -> None:
        rows = sorted((self.list.row(i) for i in self.list.selectedItems()), reverse=True)
        for row in rows:
            self.list.takeItem(row)
        if rows:
            self.changed.emit()
        self._update_buttons()

    def _find(self, path: Path) -> QListWidgetItem | None:
        return next((i for i in self._items() if self._path(i) == path), None)

    def set_status(self, path: Path, text: str) -> None:
        item = self._find(path)
        if item is not None and item.data(STATUS_ROLE) != text:
            item.setData(STATUS_ROLE, text)

    def status(self, path: Path) -> str:
        item = self._find(path)
        return (item.data(STATUS_ROLE) or "") if item else ""

    def set_current(self, path: Path | None) -> None:
        for item in self._items():
            item.setData(CURRENT_ROLE, path is not None and self._path(item) == path)

    def neighbor(self, path: Path | None, step: int, wrap: bool) -> Path | None:
        """``path`` の前後の曲。リストに無ければ先頭。端で ``wrap`` でなければ None。"""
        paths = self.paths()
        if not paths:
            return None
        if path not in paths:
            return paths[0]
        i = paths.index(path) + step
        if 0 <= i < len(paths):
            return paths[i]
        return paths[i % len(paths)] if wrap else None

    # ---- リピート・まとめて分離 ----
    def repeat(self) -> str:
        return self._repeat

    def set_repeat(self, mode: str) -> None:
        self._repeat = mode if mode in REPEAT_MODES else "off"
        self.repeat_btn.setText(REPEAT_LABELS[self._repeat])
        self.repeat_btn.setChecked(False)

    def _cycle_repeat(self) -> None:
        i = REPEAT_MODES.index(self._repeat)
        self.set_repeat(REPEAT_MODES[(i + 1) % len(REPEAT_MODES)])
        self.repeatChanged.emit(self._repeat)

    def set_batch_running(self, running: bool) -> None:
        self.batch_btn.setText("中止" if running else "まとめて分離")
        self.batch_btn.setToolTip(
            "まとめて分離を中止する" if running else "まだ分離していない曲を、裏で 1 曲ずつ分離"
        )

    def _update_buttons(self) -> None:
        count = self.list.count()
        self.count_label.setText(f"{count} 曲" if count else "")
        self.empty.setVisible(count == 0)
        self.remove_btn.setEnabled(bool(self.list.selectedItems()))
        for b in (self.prev_btn, self.next_btn):
            b.setEnabled(count > 0)
