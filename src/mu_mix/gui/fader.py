"""レベルメーター付きの縦フェーダー（M-01, M-07, M-08, U-04）。

標準の QSlider ではなく paintEvent で描く。値は dB（float）、-∞ は None。
"""

from __future__ import annotations

import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from mu_mix.audio.mixer import MAX_DB, MIN_DB, Db, clamp_db
from mu_mix.gui import theme

# フェーダー位置（0=下端, 1=上端）と dB の対応。区間内は直線補間。
TAPER: list[tuple[float, float]] = [
    (0.03, MIN_DB),
    (0.25, -30.0),
    (0.50, -12.0),
    (0.75, 0.0),
    (1.00, MAX_DB),
]
SCALE_MARKS: list[Db] = [12.0, 6.0, 0.0, -6.0, -12.0, -24.0, -40.0, None]

_POS = np.array([p for p, _ in TAPER])
_DB = np.array([d for _, d in TAPER])


def pos_to_db(pos: float) -> Db:
    """フェーダー位置 → dB。最下端付近（< 0.03）は -∞。"""
    if pos < TAPER[0][0]:
        return None
    return float(np.interp(min(pos, 1.0), _POS, _DB))


def db_to_pos(db: Db) -> float:
    db = clamp_db(db)
    if db is None:
        return 0.0
    return float(np.interp(db, _DB, _POS))


def peak_to_pos(peak: float) -> float:
    """メーター用: ピーク（1.0 = 0 dBFS）→ 位置。フェーダーの目盛りと揃える。"""
    if peak <= 1e-6:
        return 0.0
    return db_to_pos(20 * np.log10(peak))


class Fader(QWidget):
    valueChanged = Signal(object)  # float | None

    THUMB_W = 30
    THUMB_H = 18
    SCALE_W = 26
    METER_W = 4  # L / R の 2 本（M-07）
    METER_GAP = 2
    MARGIN = 6

    def __init__(self, color: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.color = color
        self._db: Db = 0.0
        self._meters = [0.0, 0.0]  # 表示中の左右のピーク（減衰付き）
        self._clip_until = 0.0
        self._dragging = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(130)
        self.setToolTip("ドラッグ・ホイールで音量、ダブルクリックで 0 dB")

    # ---- 値 ----
    def value(self) -> Db:
        return self._db

    def setValue(self, db: Db, emit: bool = False) -> None:  # noqa: N802 (Qt 流儀)
        db = clamp_db(db)
        if db is not None:
            db = round(db, 1)
        if db == self._db:
            return
        self._db = db
        self.update()
        if emit:
            self.valueChanged.emit(db)

    def set_level(self, peak: float | tuple[float, float]) -> None:
        """30 fps 程度で呼ぶ。``(L, R)`` か、両方同じ値。上がるときは即座、下がるときは減衰。"""
        pair = (peak, peak) if isinstance(peak, int | float) else peak
        self._meters = [max(float(p), m * 0.8) for p, m in zip(pair, self._meters, strict=True)]
        if max(pair) > 1.0:
            self._clip_until = time.monotonic() + 1.0
        self.update()

    @property
    def _meter(self) -> float:
        """左右の大きいほう（テスト・互換用）。"""
        return max(self._meters)

    # ---- 寸法 ----
    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._width(), 260)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(self._width(), 130)

    def _width(self) -> int:
        return self.SCALE_W + self.THUMB_W + self.METER_W * 2 + self.METER_GAP + 16

    def _track(self) -> tuple[float, float]:
        top = self.MARGIN + self.THUMB_H / 2
        bottom = self.height() - self.MARGIN - self.THUMB_H / 2
        return top, bottom

    def _y_for_pos(self, pos: float) -> float:
        top, bottom = self._track()
        return bottom - pos * (bottom - top)

    def _pos_for_y(self, y: float) -> float:
        top, bottom = self._track()
        return float(np.clip((bottom - y) / max(bottom - top, 1.0), 0.0, 1.0))

    def _track_x(self) -> float:
        return self.SCALE_W + self.THUMB_W / 2 + 4

    # ---- 描画 ----
    def paintEvent(self, event) -> None:  # noqa: N802, ARG002
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        top, bottom = self._track()
        cx = self._track_x()

        # 目盛り
        p.setFont(theme.mono_font(8))
        for db in SCALE_MARKS:
            y = self._y_for_pos(db_to_pos(db))
            major = db == 0.0
            p.setPen(
                QPen(theme.qcolor(theme.TEXT if major else theme.SUBTEXT, 230 if major else 160))
            )
            label = "-∞" if db is None else f"{db:+.0f}" if db else "0"
            p.drawText(
                QRectF(0, y - 7, self.SCALE_W - 4, 14),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            p.setPen(QPen(theme.qcolor(theme.SUBTEXT, 90), 1))
            p.drawLine(QPointF(cx - 11, y), QPointF(cx - 6, y))
            p.drawLine(QPointF(cx + 6, y), QPointF(cx + 11, y))

        # 溝
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qcolor(theme.TROUGH))
        p.drawRoundedRect(QRectF(cx - 3, top - 4, 6, bottom - top + 8), 3, 3)
        # 0 dB〜現在値まで色を塗る
        y_val = self._y_for_pos(db_to_pos(self._db))
        p.setBrush(theme.qcolor(self.color, 150))
        p.drawRoundedRect(QRectF(cx - 3, y_val, 6, bottom - y_val + 4), 3, 3)

        # メーター（左 = L、右 = R）
        right = self.width() - 4
        clip = time.monotonic() < self._clip_until
        grad = QLinearGradient(0, bottom, 0, top)
        grad.setColorAt(0.0, theme.qcolor(self.color, 200))
        grad.setColorAt(0.72, theme.qcolor(self.color, 255))
        grad.setColorAt(0.76, theme.qcolor(theme.MUTE_ON))
        grad.setColorAt(1.0, theme.qcolor(theme.CLIP))
        for i, level in enumerate(self._meters):
            mx = right - (2 - i) * self.METER_W - (1 - i) * self.METER_GAP
            p.setBrush(theme.qcolor(theme.TROUGH))
            p.drawRoundedRect(QRectF(mx, top - 4, self.METER_W, bottom - top + 8), 2, 2)
            level_y = self._y_for_pos(peak_to_pos(level))
            if level_y < bottom:
                p.setBrush(grad)
                p.drawRoundedRect(QRectF(mx, level_y, self.METER_W, bottom + 4 - level_y), 2, 2)
            if clip:
                p.setBrush(theme.qcolor(theme.CLIP))
                p.drawRoundedRect(QRectF(mx, top - 8, self.METER_W, 5), 1, 1)

        # つまみ
        r = QRectF(cx - self.THUMB_W / 2, y_val - self.THUMB_H / 2, self.THUMB_W, self.THUMB_H)
        grad = QLinearGradient(r.topLeft(), r.bottomLeft())
        grad.setColorAt(0.0, theme.qcolor(self.color).lighter(130))
        grad.setColorAt(1.0, theme.qcolor(self.color).darker(140))
        p.setBrush(grad)
        border = theme.TEXT if self.hasFocus() else "#000000"
        p.setPen(QPen(theme.qcolor(border, 160), 1))
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QPen(theme.qcolor("#ffffff", 230), 2))
        p.drawLine(QPointF(r.left() + 6, y_val), QPointF(r.right() - 6, y_val))
        p.end()

    # ---- 操作 ----
    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self.setValue(pos_to_db(self._pos_for_y(e.position().y())), emit=True)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._dragging:
            self.setValue(pos_to_db(self._pos_for_y(e.position().y())), emit=True)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802, ARG002
        self._dragging = False

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802, ARG002
        self.setValue(0.0, emit=True)  # M-08

    def wheelEvent(self, e) -> None:  # noqa: N802
        steps = e.angleDelta().y() / 120
        if steps:
            fine = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self._nudge(steps * (0.1 if fine else 0.5))
        e.accept()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._nudge(0.5 if e.key() == Qt.Key.Key_Up else -0.5)
        else:
            super().keyPressEvent(e)

    def _nudge(self, delta_db: float) -> None:
        current = MIN_DB if self._db is None else self._db
        new = current + delta_db
        self.setValue(None if new < MIN_DB else new, emit=True)
