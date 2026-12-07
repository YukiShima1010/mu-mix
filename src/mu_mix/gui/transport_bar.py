"""再生操作・A-B ループ・速度・キー（M-04, M-09, M-10, M-13〜M-15）。2 段で並べる。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from mu_mix.audio.timestretch import MAX_SEMITONES, MIN_SEMITONES
from mu_mix.gui import theme

LOOP_GAPS = [0, 1, 2, 3, 4]  # 秒（M-14）


def format_time(sec: float) -> str:
    sec = max(sec, 0.0)
    m, s = divmod(int(sec), 60)
    return f"{m}:{s:02d}"


def format_semitones(v: int) -> str:
    return "±0" if v == 0 else f"{v:+d}"


class TransportBar(QWidget):
    playToggled = Signal()
    stopRequested = Signal()
    setARequested = Signal()
    setBRequested = Signal()
    loopToggled = Signal(bool)
    speedChanged = Signal(float)  # 0.5〜1.5
    semitonesChanged = Signal(int)  # -6〜+6
    loopGapChanged = Signal(float, bool)  # (秒, カウント音)
    mixToggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(8)
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        rows.addLayout(top)
        rows.addLayout(bottom)

        # ---- 1 段目: 再生・速度・キー ----
        self.play_btn = self._button("▶", "再生 / 一時停止（Space）")
        self.stop_btn = self._button("■", "停止して先頭へ")
        self.time_label = QLabel("0:00 / 0:00")
        self.time_label.setFont(theme.mono_font(13))
        self.time_label.setMinimumWidth(112)

        speed_title = QLabel("速度")
        speed_title.setObjectName("sub")
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(10, 30)  # 5% 刻み: 値 × 5 = %
        self.speed_slider.setValue(20)
        self.speed_slider.setMinimumWidth(70)
        self.speed_slider.setMaximumWidth(180)
        self.speed_slider.setToolTip("再生速度（音程は変わりません）")
        self.speed_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # 今の速度を表示し、押すと 100% に戻す
        self.speed_reset = self._button("100%", "押すと速度を 100% に戻す")
        self.speed_reset.setFont(theme.mono_font(12))
        self.speed_reset.setMinimumWidth(62)
        self.speed_label = self.speed_reset

        key_title = QLabel("キー")
        key_title.setObjectName("sub")
        self.key_down = self._button("−", "半音下げる")
        self.key_label = self._button("±0", "押すとキーを元に戻す")
        self.key_label.setFont(theme.mono_font(12))
        self.key_label.setMinimumWidth(48)
        self.key_up = self._button("+", "半音上げる")
        for b in (self.key_down, self.key_up):
            b.setStyleSheet("min-width: 22px; padding: 4px 6px;")
        self._semitones = 0

        for w in (self.play_btn, self.stop_btn, self.time_label):
            top.addWidget(w)
        top.addStretch()
        for w in (speed_title, self.speed_slider, self.speed_reset):
            top.addWidget(w)
        top.addSpacing(10)
        for w in (key_title, self.key_down, self.key_label, self.key_up):
            top.addWidget(w)

        # ---- 2 段目: ループ・区間・間・ミックス ----
        self.a_btn = self._button("A", "現在の位置を A 点にする（[）")
        self.b_btn = self._button("B", "現在の位置を B 点にする（]）")
        self.loop_btn = self._button("⟳ ループ", "A-B ループ ON/OFF（L）")
        self.loop_btn.setCheckable(True)
        self.loop_label = QLabel("区間なし")
        self.loop_label.setObjectName("sub")
        self.loop_label.setFont(theme.mono_font(11))
        self.region_btn = QToolButton()
        self.region_btn.setText("区間")
        self.region_btn.setToolTip("区間に名前を付けて保存・呼び出し")
        self.region_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.region_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.gap_combo = QComboBox()
        for sec in LOOP_GAPS:
            self.gap_combo.addItem("間なし" if sec == 0 else f"間 {sec} 秒", sec)
        self.gap_combo.setToolTip("ループで先頭に戻る前に入れる無音（楽器を構え直す時間）")
        self.gap_combo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.count_box = QCheckBox("カウント")
        self.count_box.setToolTip("間のあいだ、1 秒ごとにカウント音を鳴らす")
        self.count_box.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self.mix_btn = self._button("ミックス", "パートごとのフェーダーを開く / 閉じる")
        self.mix_btn.setCheckable(True)
        self.reset_btn = self._button(
            "リセット", "全パート 0 dB・ミュート/ソロ解除・速度 100%・キー ±0・ループなしに戻す"
        )
        for b in (self.mix_btn, self.reset_btn):
            b.setStyleSheet("font-size: 13px;")

        for w in (self.a_btn, self.b_btn, self.loop_btn, self.loop_label, self.region_btn):
            bottom.addWidget(w)
        for w in (self.gap_combo, self.count_box):
            bottom.addWidget(w)
        bottom.addStretch()
        bottom.addWidget(self.mix_btn)
        bottom.addWidget(self.reset_btn)

        self.play_btn.clicked.connect(self.playToggled)
        self.stop_btn.clicked.connect(self.stopRequested)
        self.a_btn.clicked.connect(self.setARequested)
        self.b_btn.clicked.connect(self.setBRequested)
        self.loop_btn.toggled.connect(self.loopToggled)
        self.speed_slider.valueChanged.connect(self._on_speed)
        self.speed_reset.clicked.connect(lambda: self.speed_slider.setValue(20))
        self.key_down.clicked.connect(lambda: self.set_semitones(self._semitones - 1, emit=True))
        self.key_up.clicked.connect(lambda: self.set_semitones(self._semitones + 1, emit=True))
        self.key_label.clicked.connect(lambda: self.set_semitones(0, emit=True))
        self.gap_combo.currentIndexChanged.connect(self._on_gap)
        self.count_box.toggled.connect(self._on_gap)
        self.mix_btn.toggled.connect(self.mixToggled)
        self._update_gap_ui()

    def _button(self, text: str, tip: str) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("transport")
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return b

    # ---- 速度・キー ----
    def _on_speed(self, v: int) -> None:
        self.speed_reset.setText(f"{v * 5}%")
        self.speedChanged.emit(v * 5 / 100)

    def semitones(self) -> int:
        return self._semitones

    def set_semitones(self, value: int, emit: bool = False) -> None:
        value = max(MIN_SEMITONES, min(MAX_SEMITONES, int(value)))
        changed = value != self._semitones
        self._semitones = value
        self.key_label.setText(format_semitones(value))
        self.key_down.setEnabled(value > MIN_SEMITONES)
        self.key_up.setEnabled(value < MAX_SEMITONES)
        if emit and changed:
            self.semitonesChanged.emit(value)

    # ---- ループ前の間 ----
    def loop_gap(self) -> tuple[float, bool]:
        return float(self.gap_combo.currentData()), self.count_box.isChecked()

    def set_loop_gap(self, seconds: float, click: bool) -> None:
        """保存された設定を表示に反映する（シグナルは出さない）。"""
        for w in (self.gap_combo, self.count_box):
            w.blockSignals(True)
        index = self.gap_combo.findData(int(seconds))
        self.gap_combo.setCurrentIndex(max(index, 0))
        self.count_box.setChecked(click)
        for w in (self.gap_combo, self.count_box):
            w.blockSignals(False)
        self._update_gap_ui()

    def _on_gap(self, *_) -> None:
        self._update_gap_ui()
        self.loopGapChanged.emit(*self.loop_gap())

    def _update_gap_ui(self) -> None:
        self.count_box.setEnabled(self.gap_combo.currentData() != 0)

    # ---- 表示 ----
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

    def set_mix_open(self, on: bool) -> None:
        self.mix_btn.blockSignals(True)
        self.mix_btn.setChecked(on)
        self.mix_btn.blockSignals(False)

    def reset(self) -> None:
        self.speed_slider.setValue(20)
        self.set_semitones(0, emit=True)
        self.set_playing(False)
        self.set_loop(None, False)
