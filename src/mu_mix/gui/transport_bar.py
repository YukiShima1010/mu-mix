"""再生操作・A-B ループ・速度（M-04, M-09, M-10）。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSlider, QWidget

from mu_mix.gui import theme


def format_time(sec: float) -> str:
    sec = max(sec, 0.0)
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d}"


class TransportBar(QWidget):
    playToggled = Signal()
    stopRequested = Signal()
    setARequested = Signal()
    setBRequested = Signal()
    loopToggled = Signal(bool)
    speedChanged = Signal(float)  # 0.5〜1.5

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        self.play_btn = self._button("▶", "再生 / 一時停止（Space）")
        self.stop_btn = self._button("■", "停止して先頭へ")
        self.time_label = QLabel("0:00 / 0:00")
        self.time_label.setFont(theme.mono_font(13))
        self.time_label.setMinimumWidth(112)

        self.a_btn = self._button("A", "現在の位置を A 点にする（[）")
        self.b_btn = self._button("B", "現在の位置を B 点にする（]）")
        self.loop_btn = self._button("⟳ ループ", "A-B ループ ON/OFF（L）")
        self.loop_btn.setCheckable(True)
        self.loop_label = QLabel("区間なし")
        self.loop_label.setObjectName("sub")
        self.loop_label.setFont(theme.mono_font(11))
        self.reset_btn = self._button(
            "リセット", "全パート 0 dB・ミュート/ソロ解除・速度 100%・ループなしに戻す"
        )
        self.reset_btn.setStyleSheet("font-size: 13px;")

        speed_title = QLabel("速度")
        speed_title.setObjectName("sub")
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(10, 30)  # 5% 刻み: 値 × 5 = %
        self.speed_slider.setValue(20)
        self.speed_slider.setMinimumWidth(70)
        self.speed_slider.setMaximumWidth(180)
        self.speed_slider.setToolTip("再生速度（音程は変わりません）。ダブルクリックで 100%")
        self.speed_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.speed_label = QLabel("100%")
        self.speed_label.setFont(theme.mono_font(13))
        self.speed_label.setMinimumWidth(48)
        self.speed_reset = self._button("100%", "速度を 100% に戻す")

        for w in (self.play_btn, self.stop_btn, self.time_label):
            lay.addWidget(w)
        lay.addSpacing(8)
        for w in (self.a_btn, self.b_btn, self.loop_btn, self.loop_label):
            lay.addWidget(w)
        lay.addSpacing(8)
        lay.addWidget(self.reset_btn)
        lay.addStretch()
        for w in (speed_title, self.speed_slider, self.speed_label, self.speed_reset):
            lay.addWidget(w)

        self.play_btn.clicked.connect(self.playToggled)
        self.stop_btn.clicked.connect(self.stopRequested)
        self.a_btn.clicked.connect(self.setARequested)
        self.b_btn.clicked.connect(self.setBRequested)
        self.loop_btn.toggled.connect(self.loopToggled)
        self.speed_slider.valueChanged.connect(self._on_speed)
        self.speed_reset.clicked.connect(lambda: self.speed_slider.setValue(20))

    def _button(self, text: str, tip: str) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("transport")
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return b

    def _on_speed(self, v: int) -> None:
        self.speed_label.setText(f"{v * 5}%")
        self.speedChanged.emit(v * 5 / 100)

    def set_playing(self, playing: bool) -> None:
        self.play_btn.setText("❚❚" if playing else "▶")

    def set_time(self, pos: float, duration: float) -> None:
        self.time_label.setText(f"{format_time(pos)} / {format_time(duration)}")

    def set_loop(self, loop: tuple[float, float] | None, enabled: bool) -> None:
        self.loop_label.setText(
            "区間なし" if loop is None else f"{format_time(loop[0])} 〜 {format_time(loop[1])}"
        )
        self.loop_btn.blockSignals(True)
        self.loop_btn.setChecked(enabled)
        self.loop_btn.blockSignals(False)

    def reset(self) -> None:
        self.speed_slider.setValue(20)
        self.set_playing(False)
        self.set_loop(None, False)
