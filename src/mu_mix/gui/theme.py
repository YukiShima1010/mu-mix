"""色・スタイルシート・フォント（U-01〜U-04）。"""

from __future__ import annotations

import sys

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

BG = "#121214"
PANEL = "#1b1b1f"
TROUGH = "#26262c"
BORDER = "#2e2e36"
TEXT = "#e8e8ec"
SUBTEXT = "#8a8a96"
ACCENT = "#4fc3f7"
MUTE_ON = "#ffd23f"
SOLO_ON = "#4cd97b"
CLIP = "#ff3b3b"

STEM_COLORS = {
    "vocals": "#ff5fa2",
    "drums": "#ff9f43",
    "bass": "#a66bff",
    "guitar": "#ff4d4d",
    "piano": "#4fd1ff",
    "other": "#4cd97b",
    "master": "#e8e8ec",
}


def qcolor(hex_: str, alpha: int = 255) -> QColor:
    c = QColor(hex_)
    c.setAlpha(alpha)
    return c


def mono_font(size: int = 11) -> QFont:
    """時刻・dB 表示用の等幅フォント。"""
    f = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    f.setPointSize(size)
    return f


STYLESHEET = f"""
QMainWindow, QWidget#central {{ background: {BG}; }}
QWidget {{ color: {TEXT}; }}
QFrame#panel {{ background: {PANEL}; border: 1px solid {BORDER}; border-radius: 10px; }}
QLabel#title {{ font-size: 16px; font-weight: 600; }}
QLabel#sub {{ color: {SUBTEXT}; }}
QLabel#hint {{ color: {SUBTEXT}; font-size: 18px; }}
QPushButton {{
    background: {TROUGH}; border: 1px solid {BORDER}; border-radius: 6px;
    padding: 6px 14px; color: {TEXT};
}}
QPushButton:hover {{ border-color: {ACCENT}; }}
QToolButton {{
    background: {TROUGH}; border: 1px solid {BORDER}; border-radius: 6px;
    padding: 5px 12px; color: {TEXT};
}}
QToolButton:hover {{ border-color: {ACCENT}; }}
QToolButton:disabled {{ color: {SUBTEXT}; border-color: {TROUGH}; }}
QToolButton[popupMode="1"] {{ padding-right: 22px; }}
QToolButton::menu-button {{ border-left: 1px solid {BORDER}; width: 18px; }}
QSplitter::handle {{ background: transparent; }}
QCheckBox {{ spacing: 6px; }}
QCheckBox:disabled {{ color: {SUBTEXT}; }}
QPushButton:pressed {{ background: {BORDER}; }}
QMenu {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 5px 22px; }}
QMenu::item:selected {{ background: {BORDER}; }}
QMenu::item:disabled {{ color: {SUBTEXT}; }}
QPushButton:disabled {{ color: {SUBTEXT}; border-color: {TROUGH}; }}
QPushButton:checked {{ background: {ACCENT}; color: {BG}; border-color: {ACCENT}; }}
QPushButton#transport {{ min-width: 36px; font-size: 16px; padding: 4px 10px; }}
QPushButton#mute {{ min-width: 26px; max-width: 26px; padding: 3px 0; font-weight: 700; }}
QPushButton#mute:checked {{ background: {MUTE_ON}; color: {BG}; border-color: {MUTE_ON}; }}
QPushButton#solo {{ min-width: 26px; max-width: 26px; padding: 3px 0; font-weight: 700; }}
QPushButton#solo:checked {{ background: {SOLO_ON}; color: {BG}; border-color: {SOLO_ON}; }}
QComboBox {{
    background: {TROUGH}; border: 1px solid {BORDER}; border-radius: 6px; padding: 5px 10px;
}}
QComboBox QAbstractItemView {{ background: {PANEL}; selection-background-color: {ACCENT}; }}
QSlider::groove:horizontal {{ height: 4px; background: {TROUGH}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {TEXT}; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px;
}}
QProgressBar {{
    background: {TROUGH}; border: none; border-radius: 4px; height: 8px; text-align: center;
}}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}
QStatusBar {{ background: {PANEL}; color: {SUBTEXT}; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {BORDER}; }}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in [
        (QPalette.ColorRole.Window, BG),
        (QPalette.ColorRole.Base, PANEL),
        (QPalette.ColorRole.AlternateBase, TROUGH),
        (QPalette.ColorRole.Text, TEXT),
        (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.Button, TROUGH),
        (QPalette.ColorRole.ButtonText, TEXT),
        (QPalette.ColorRole.Highlight, ACCENT),
        (QPalette.ColorRole.HighlightedText, BG),
        (QPalette.ColorRole.ToolTipBase, PANEL),
        (QPalette.ColorRole.ToolTipText, TEXT),
    ]:
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(STYLESHEET)
    family_size = {"darwin": ("Hiragino Sans", 13), "win32": ("Yu Gothic UI", 10)}.get(sys.platform)
    if family_size is not None:
        font = QFont(family_size[0])
        font.setPointSize(family_size[1])
        app.setFont(font)
