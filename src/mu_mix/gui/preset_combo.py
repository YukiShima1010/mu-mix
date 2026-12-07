"""モードプリセットのプルダウン（M-16）。選ばれているプリセットの色で、背景と枠の色を変える。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QWidget

from mu_mix.gui import theme
from mu_mix.presets import PRESETS, Preset

CUSTOM_TEXT = "カスタム"
CUSTOM_TIP = "カスタム（フェーダーを手で調整中）"


def preset_color(preset: Preset) -> str:
    return theme.STEM_COLORS[preset.color_stem] if preset.color_stem else theme.ACCENT


def _rgba(hex_: str, alpha: float) -> str:
    c = QColor(hex_)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {alpha})"


class _ColorDelegate(QStyledItemDelegate):
    """一覧の項目を、それぞれのプリセットの色で描く。

    枠に付けた文字色（スタイルシート）が一覧にも及び、項目ごとの色が消えるのを防ぐ。
    """

    def paint(self, painter, option, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        painter.save()
        if opt.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(opt.rect, QColor(theme.BORDER))
        painter.setPen(QColor(preset_color(PRESETS[index.row()])))
        font = opt.font
        font.setBold(True)
        painter.setFont(font)
        rect = opt.rect.adjusted(8, 0, -8, 0)
        painter.drawText(rect, Qt.AlignmentFlag.AlignVCenter, opt.text)
        painter.restore()

    def sizeHint(self, option, index):  # noqa: N802
        size = super().sizeHint(option, index)
        size.setHeight(max(size.height(), option.fontMetrics.height() + 10))
        return size


class PresetCombo(QComboBox):
    presetChosen = Signal(str)  # プリセットの key

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setPlaceholderText(CUSTOM_TEXT)  # どれも選ばれていないときの表示
        for i, preset in enumerate(PRESETS):
            self.addItem(preset.label, preset.key)
            self.setItemData(i, preset.tip, Qt.ItemDataRole.ToolTipRole)
        self.setItemDelegate(_ColorDelegate(self))
        # activated は利用者が選んだときだけ出る（set_current では出ない）
        self.activated.connect(lambda i: self.presetChosen.emit(self.itemData(i)))
        self.current: Preset | None = None
        self.set_current(None)

    def set_current(self, preset: Preset | None) -> None:
        """選ばれているプリセットを表示する（None はカスタム）。"""
        self.current = preset
        self.setCurrentIndex(-1 if preset is None else PRESETS.index(preset))
        if preset is None:
            text, bg, line = theme.TEXT, theme.TROUGH, theme.BORDER
            self.setToolTip(CUSTOM_TIP)
        else:
            text = line = preset_color(preset)
            bg = _rgba(line, 0.22)
            self.setToolTip(preset.tip)
        self.setStyleSheet(
            f"QComboBox {{ background: {bg}; border: 1px solid {line}; color: {text};"
            " font-weight: 700; min-width: 76px; }"
            f"QComboBox:disabled {{ background: {theme.PANEL}; border-color: {theme.BORDER};"
            f" color: {theme.SUBTEXT}; }}"
        )

    def border_color(self) -> str:
        """テスト用: 今の枠線の色。"""
        return preset_color(self.current) if self.current else theme.BORDER

    def wheelEvent(self, e) -> None:  # noqa: N802
        # ホイールで切り替わると、手で調整した音量がうっかり上書きされる
        e.ignore()
