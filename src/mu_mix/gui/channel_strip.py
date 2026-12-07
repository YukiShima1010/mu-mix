"""チャンネルストリップ: パート名・M/S・フェーダー・dB 表示（U-02, U-03, M-03）。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from mu_mix.audio.mixer import Db, format_db
from mu_mix.gui import theme
from mu_mix.gui.fader import Fader
from mu_mix.separation.base import STEM_LABELS_JA

LABELS = {**STEM_LABELS_JA, "master": "マスター"}


class ChannelStrip(QFrame):
    gainChanged = Signal(str, object)  # (パート名, dB | None)
    muteToggled = Signal(str, bool)
    soloToggled = Signal(str, bool)

    def __init__(self, stem: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.stem = stem
        color = theme.STEM_COLORS[stem]
        self.setObjectName("panel")
        self.setMinimumWidth(100)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 10)
        layout.setSpacing(6)

        name = QLabel(LABELS[stem])
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 14px;")
        en = QLabel(stem.upper())
        en.setAlignment(Qt.AlignmentFlag.AlignCenter)
        en.setStyleSheet(f"color: {theme.SUBTEXT}; font-size: 9px; letter-spacing: 2px;")
        layout.addWidget(name)
        layout.addWidget(en)

        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.mute = QPushButton("M")
        self.mute.setObjectName("mute")
        self.mute.setCheckable(True)
        self.mute.setToolTip("ミュート")
        self.solo = QPushButton("S")
        self.solo.setObjectName("solo")
        self.solo.setCheckable(True)
        self.solo.setToolTip("ソロ（このパートだけ鳴らす）")
        for b in (self.mute, self.solo):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        buttons.addStretch()
        if stem != "master":
            buttons.addWidget(self.mute)
            buttons.addWidget(self.solo)
        else:
            spacer = QLabel(" ")
            spacer.setFixedHeight(self.mute.sizeHint().height())
            buttons.addWidget(spacer)
        buttons.addStretch()
        layout.addLayout(buttons)

        self.fader = Fader(color)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.fader)
        row.addStretch()
        layout.addLayout(row, stretch=1)

        self.db_label = QLabel(format_db(0.0))
        self.db_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.db_label.setFont(theme.mono_font(11))
        layout.addWidget(self.db_label)

        self.fader.valueChanged.connect(self._on_fader)
        self.mute.toggled.connect(lambda on: self.muteToggled.emit(self.stem, on))
        self.solo.toggled.connect(lambda on: self.soloToggled.emit(self.stem, on))

    def _on_fader(self, db: Db) -> None:
        self.db_label.setText(format_db(db))
        self.gainChanged.emit(self.stem, db)

    def set_state(self, db: Db, mute: bool = False, solo: bool = False) -> None:
        """保存された設定を表示に反映する（シグナルは出さない）。"""
        self.fader.setValue(db)
        self.db_label.setText(format_db(self.fader.value()))
        for b, on in ((self.mute, mute), (self.solo, solo)):
            b.blockSignals(True)
            b.setChecked(on)
            b.blockSignals(False)

    def reset(self) -> None:
        """新しい曲を開いたとき: 0 dB・M/S オフに戻す（シグナルは出さない）。"""
        self.fader.setValue(0.0)
        self.db_label.setText(format_db(0.0))
        for b in (self.mute, self.solo):
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        self.fader.set_level(0.0)
